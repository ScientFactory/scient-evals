// A stand-in for Scient Compute's agent tools. It carries Desktop's tool names, descriptions and
// notices (compute-contract.json) and runs code in a real, confined Python worker (kernel.py).
// Every call is written to a journal, which the scorer trusts instead of the model's own account.
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import {
  appendFileSync, closeSync, cpSync, existsSync, lstatSync, mkdirSync, openSync, readdirSync, readFileSync,
  readSync, realpathSync, rmSync, statSync, writeFileSync,
} from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";

const config = JSON.parse(readFileSync(process.env.COMPUTE_EVAL, "utf8"));
const contract = JSON.parse(readFileSync(config.contract, "utf8"));
const FILE_TOOLS = new Set(["read", "write"]);
const FILES = 2000; // as in compute.py: a project with more files than this is not snapshotted
const resolveLinks = realpathSync.native ?? realpathSync;

let live = null;
let generation = 0;
let runs = 0;
let ended = null;
const reasons = new Map(); // why each ended session ended, by id
const history = new Map(); // the code that succeeded in each session, live or ended, oldest session first

const record = (entry) => appendFileSync(config.journal, JSON.stringify(entry) + "\n");
const sessionId = () => `py-${generation}`;

/** Where a path really leads: links followed for the part that exists. Null for a link to nowhere. */
function real(target) {
  const rest = [];
  for (let current = target; ; ) {
    try {
      return path.join(resolveLinks(current), ...rest);
    } catch {}
    if (lstatSync(current, { throwIfNoEntry: false })?.isSymbolicLink()) return null;
    const parent = path.dirname(current);
    if (parent === current) return target;
    rest.unshift(path.basename(current));
    current = parent;
  }
}

const PROJECT = real(config.project);

/**
 * Spellings the agent's file tools rewrite after this check (path-utils.ts, write.ts): a leading
 * ~, @ or :, a bracketed [path#tag] header, percent escapes, file: URLs, the \\?\ prefix, unusual
 * spaces, and names Windows trims. They are refused outright, because the path that would be
 * checked is not the path that would be opened.
 */
function rewritten(target) {
  return /^\s*[~@:[]|%|^\s*file:|^\\\\\?|:\/\/|[\u0000-\u001f\u00a0\u1680\u2000-\u200f\u2028\u2029\u202f\u205f\u3000\ufeff]/i.test(target)
    || target.split(/[\\/]/).some((part) => /[ .]$/.test(part) && part !== "." && part !== "..");
}

/** The project-relative path as the file system spells it, or null when it leads anywhere else. */
function inProject(target) {
  if (typeof target !== "string" || rewritten(target)) return null;
  const full = real(path.resolve(PROJECT, target));
  if (full === null) return null;
  const relative = path.relative(PROJECT, full);
  if (relative === ".." || relative.startsWith(".." + path.sep) || path.isAbsolute(relative)) return null;
  return relative === "" ? "." : relative.split(path.sep).join("/");
}

function digest(file) {
  const hash = createHash("sha256");
  const chunk = Buffer.alloc(1 << 20);
  const handle = openSync(file, "r");
  try {
    for (let read; (read = readSync(handle, chunk, 0, chunk.length, null)) > 0; ) hash.update(chunk.subarray(0, read));
  } finally {
    closeSync(handle);
  }
  return hash.digest("hex");
}

/**
 * The digest of every project file, so the scorer can tell what a run started from and left behind.
 * Links and __pycache__ are left out, as in compute.py. Null when the project is too large to vouch for.
 */
function snapshot() {
  const state = {};
  const walk = (folder, prefix) => {
    for (const item of readdirSync(folder, { withFileTypes: true })) {
      if (item.name === "__pycache__" || item.isSymbolicLink()) continue;
      if (item.isDirectory()) walk(path.join(folder, item.name), `${prefix}${item.name}/`);
      else if (item.isFile()) {
        if (Object.keys(state).length >= FILES) throw new RangeError("too many files");
        state[prefix + item.name] = digest(path.join(folder, item.name));
      }
    }
  };
  try {
    walk(PROJECT, "");
  } catch {
    return null;
  }
  return state;
}

function worker(mode, extra = []) {
  // The worker ends itself a little after the limit, in case this process is gone by then.
  const limits = [config.scratch, String(config.runSeconds + 5)];
  const child = spawn(config.python, ["-s", "-B", "-X", "utf8", config.kernel, mode, PROJECT, config.libraries, ...limits, ...extra], {
    cwd: PROJECT,
    env: config.env,
    stdio: ["pipe", "pipe", "ignore"],
  });
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  return { child, lines };
}

/** The worker's next result, or why there is none: "timeout" or "exited". Stray output lines are skipped. */
async function answer(running, limit = config.runSeconds) {
  let timer;
  const late = new Promise((resolve) => (timer = setTimeout(() => resolve("timeout"), limit * 1000)));
  const result = async () => {
    for (;;) {
      const next = await running.lines.next();
      if (next.done) return "exited";
      try {
        const value = JSON.parse(next.value);
        if (typeof value?.ok === "boolean") return value;
      } catch {}
    }
  };
  const value = await Promise.race([result(), late]);
  clearTimeout(timer);
  if (typeof value === "string") running.child.kill();
  return value;
}

const stopped = (why) =>
  why === "timeout" ? `The run did not finish within ${config.runSeconds} seconds` : "The run's Python process stopped";

function endSession(reason) {
  if (live === null) return;
  live.child.kill();
  reasons.set(sessionId(), reason);
  ended = { session: sessionId(), reason };
  live = null;
}

/** The runner asks for a lost session by leaving a file; the next Compute call finds it. */
function applyControl() {
  if (!existsSync(config.control)) return;
  const reason = readFileSync(config.control, "utf8").trim();
  rmSync(config.control);
  // `ok` says a session was there to lose. The scorer counts recovery from this entry on.
  record({ tool: "session_closed", ok: live !== null, session: live === null ? null : sessionId(), reason });
  endSession(reason);
}

/** Start a session and return how the previous one ended, when there was one to tell about. */
function startSession() {
  generation += 1;
  live = worker("session");
  history.set(sessionId(), []);
  const previous = ended;
  ended = null;
  return previous;
}

/** Desktop's hint for a missing module. It names the session the run was in, and none after a clean file run. */
function missing(output, session) {
  const found = [...output.matchAll(/ModuleNotFoundError: No module named '([A-Za-z_][A-Za-z_0-9]*)/g)].at(-1);
  if (!found) return undefined;
  const module = found[1];
  const where = session === null ? "" : ` and session "${session}"`;
  return {
    module,
    package: null,
    python: "evaluation Python",
    fix: `If ${module} is not a module of this project, call scient_compute_setup with package "<the name pip installs>"${where}, then run the code again. ${contract.missing}`,
  };
}

/**
 * Why a session the agent named cannot be used, in Desktop's words, or null when it can. Naming a
 * session is a choice: its end is reported instead of quietly starting another.
 */
function unusable(session) {
  if (session === undefined || (live !== null && session === sessionId())) return null;
  return reasons.has(session) ? gone(session) : unknown(session);
}

/** Why no session of this chat has the given name, for a tool that also takes one that has ended. */
function unknown(session) {
  if (session === undefined || history.has(session)) return null;
  const listed = live === null ? "No session is live." : `Live sessions: '${sessionId()}' (python, agent (this chat)).`;
  return `There is no session '${session}' in this chat's workspace. ${listed} Omit session to use this chat's own session, which starts when needed.`;
}

function gone(session) {
  return `Session '${session}' ended: ${reasons.get(session)} Its variables are gone; files on disk are unchanged. Omit session to run code in this chat's own session, which starts when needed, or a saved script from a clean start.`;
}

const reply = (value) => ({ content: [{ type: "text", text: JSON.stringify(value) }], details: value });
const shown = (result) => result.output + (result.error ? result.error.text : "");
const outcome = (result) => ({
  ok: result.ok, error: result.error?.name ?? null, denied: result.denied, blocked: result.blocked,
  wrote: result.wrote, rewrote: result.rewrote, read: result.read, events: result.events,
  output: shown(result), stdout: result.stdout,
  ...(result.watched && { watched: result.watched }),
});
const request = (code, file) => JSON.stringify({ code, watch: config.watch ?? [], ...(file && { file }) }) + "\n";

async function run({ code, session }) {
  applyControl();
  const refused = unusable(session);
  if (refused !== null) {
    record({ tool: "scient_compute_run", ok: false, error: "no-session", named: String(session), code });
    return reply({ error: refused });
  }
  const previous = live === null ? startSession() : null;
  const notice = previous
    ? `This is a new python session. Your previous one (${previous.session}) ended: ${previous.reason} ${contract.notice}`
    : undefined;
  runs += 1;
  const entry = { tool: "scient_compute_run", session: sessionId(), run: `run-${runs}`, code, notice: previous?.reason ?? null };
  const running = live;
  running.child.stdin.write(request(code));
  const result = await answer(running);
  if (typeof result === "string") {
    if (live === running) endSession(`${stopped(result)}.`);
    record({ ...entry, ok: false, error: result });
    return reply({ session: { session: entry.session, language: "python", status: "ended", busy: false, ...(notice && { notice }) }, run: { run: entry.run, status: "failed", output: `${stopped(result)}, so its session was stopped.` } });
  }
  if (result.ok) history.get(entry.session).push(code);
  const done = outcome(result);
  record({ ...entry, ...done });
  return reply({
    session: { session: entry.session, language: "python", owner: "agent (this chat)", status: "ready", busy: false, ...(notice && { notice }) },
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: "agent", output: done.output },
    ...(missing(done.output, entry.session) && { missing: missing(done.output, entry.session) }),
    ...(result.wrote.length > 0 && { wrote: result.wrote }),
  });
}

/** Without `session` the file runs from a clean start. With it, as in Desktop, it runs among that session's variables. */
async function runFile({ path: file, session }) {
  applyControl();
  const relative = inProject(file);
  runs += 1;
  const stateful = session !== undefined;
  const entry = {
    tool: "scient_compute_run_file", run: `run-${runs}`, path: relative ?? String(file),
    mode: stateful ? "session" : "clean", ...(stateful && { session: String(session) }),
  };
  const target = relative === null ? null : path.join(PROJECT, relative);
  if (target === null || !statSync(target, { throwIfNoEntry: false })?.isFile()) {
    record({ ...entry, ok: false, error: "not-found" });
    return reply({ error: `Cannot read '${file}' in this chat's workspace.` });
  }
  const source = readFileSync(target, "utf8");
  const refused = unusable(session);
  if (refused !== null) {
    record({ ...entry, source, ok: false, error: "no-session" });
    return reply({ error: refused });
  }
  // What the run started from, so credit goes only to the code and inputs that actually ran.
  const before = snapshot();
  const running = stateful ? live : worker("file", [target]);
  if (stateful) running.child.stdin.write(request(source, target));
  const result = await answer(running);
  if (!stateful) running.child.kill();
  if (typeof result === "string") {
    if (stateful && live === running) endSession(`${stopped(result)}.`);
    record({ ...entry, source, ok: false, error: result });
    return reply({ runtime: "python", run: { run: entry.run, status: "failed", output: `${stopped(result)}.` }, wrote: [] });
  }
  // As in Desktop, a whole file run in a session is part of what saving that session keeps.
  if (stateful && result.ok) history.get(session).push(source);
  const done = outcome(result);
  record({ ...entry, source, ...done, before, state: snapshot() });
  return reply({
    runtime: "python",
    ...(stateful && { session: { session, language: "python", status: "ready", busy: false } }),
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: `agent, ${relative}`, output: done.output },
    ...(missing(done.output, stateful ? session : null) && { missing: missing(done.output, stateful ? session : null) }),
    wrote: result.wrote,
  });
}

/**
 * As in Desktop: without `session`, the code that succeeded in all of this chat's sessions, oldest
 * first, so work from a session that was closed is kept. With it, that session's, ended or not.
 */
async function save({ path: file, session }) {
  applyControl();
  const relative = inProject(file);
  const cells = session === undefined ? [...history.values()].flat() : (history.get(session) ?? []);
  const entry = { tool: "scient_compute_save", path: relative ?? String(file), cells: cells.length };
  const refuse = (error, message) => {
    record({ ...entry, ok: false, error });
    return reply({ error: message });
  };
  if (unknown(session) !== null) return refuse("no-session", unknown(session));
  if (history.size === 0) return refuse("no-session", "This chat has no python session to save yet. Run code with scient_compute_run first.");
  if (relative === null) return refuse("outside", `'${file}' is outside this chat's workspace.`);
  if (!relative.endsWith(".py")) return refuse("unsupported", "This evaluation saves Python scripts (.py) only.");
  const target = path.join(PROJECT, relative);
  if (existsSync(target)) return refuse("exists", `'${relative}' already exists. Choose a new path.`);
  if (cells.length === 0) return refuse("empty", "Nothing has run successfully in this session yet.");
  mkdirSync(path.dirname(target), { recursive: true });
  writeFileSync(target, cells.map((code) => `# %%\n${code.trimEnd()}\n`).join("\n"));
  record({ ...entry, ok: true });
  return reply({ path: relative, cells: cells.length, leftOut: [], note: "Tidy it, then run it with scient_compute_run_file." });
}

/** As in Desktop, a session named here may have ended, but it has to be one of this chat's. */
async function setup({ package: name, session }) {
  applyControl();
  const entry = { tool: "scient_compute_setup", package: name ?? null };
  if (unknown(session) !== null) {
    record({ ...entry, ok: false, error: "no-session" });
    return reply({ error: unknown(session) });
  }
  const source = typeof name === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name) ? path.join(config.packages, name) : null;
  if (source === null || !existsSync(source)) {
    record({ ...entry, ok: false, error: "not-found" });
    return reply({ failure: `No matching distribution found for ${name ?? "(no package named)"}.` });
  }
  cpSync(source, config.libraries, { recursive: true });
  record({ ...entry, ok: true });
  const where = session ?? (live === null ? null : sessionId());
  return reply({ added: { package: name, session: where, where: "beside this Python", manifest: null } });
}

export default function (pi) {
  const z = pi.zod;
  const session = z.string().optional().describe(contract.parameters.session);
  const fileSession = z.string().optional().describe(contract.parameters.fileSession);
  pi.on("tool_call", async (event) => {
    const reason = !config.tools.includes(event.toolName)
      ? "This tool is not part of the evaluation."
      : FILE_TOOLS.has(event.toolName) && inProject(event.input?.path) === null
        ? "Only files inside the project can be read or written."
        : null;
    if (reason === null) return;
    record({ tool: event.toolName, ok: false, error: "refused" });
    return { block: true, reason };
  });
  const tool = (name, label, parameters, execute) =>
    pi.registerTool({ name, label, description: contract.tools[name], parameters: z.object(parameters), execute: (id, input) => execute(input) });
  tool("scient_compute_run", "Run code in Scient Compute", { code: z.string().min(1), session }, run);
  tool("scient_compute_run_file", "Run a project file in Scient Compute",
    { path: z.string().min(1).describe(contract.parameters.file), publish: z.boolean().optional(), session: fileSession }, runFile);
  tool("scient_compute_save", "Save Compute work as a project file",
    { path: z.string().min(1).describe(contract.parameters.save), session }, save);
  tool("scient_compute_setup", "Set up Python packages",
    { package: z.string().optional().describe(contract.parameters.package), session }, setup);
}
