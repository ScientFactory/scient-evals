// A stand-in for Scient Compute's agent tools. It carries Desktop's tool names, descriptions and
// notices (compute-contract.json) and runs code in a real, confined Python worker (kernel.py).
// Every call is written to a journal, which the scorer trusts instead of the model's own account.
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import {
  appendFileSync, cpSync, existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync,
  statSync, writeFileSync,
} from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";

const config = JSON.parse(readFileSync(process.env.COMPUTE_EVAL, "utf8"));
const contract = JSON.parse(readFileSync(config.contract, "utf8"));
const FILE_TOOLS = new Set(["read", "write"]);
const LARGE = 5_000_000; // as in compute.py: a larger file is stood in for by its size
const resolveLinks = realpathSync.native ?? realpathSync;

let live = null;
let generation = 0;
let runs = 0;
let ended = null;
let kept = [];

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

/** The project-relative path as the file system spells it, or null when it leads anywhere else. */
function inProject(target) {
  // The agent's file tools expand a leading ~ or @ after this check, so those are refused outright.
  if (typeof target !== "string" || target.includes("://") || /^\s*[~@]/.test(target)) return null;
  const full = real(path.resolve(PROJECT, target));
  if (full === null) return null;
  const relative = path.relative(PROJECT, full);
  if (relative === ".." || relative.startsWith(".." + path.sep) || path.isAbsolute(relative)) return null;
  return relative === "" ? "." : relative.split(path.sep).join("/");
}

/** A digest of every project file, so the scorer can tell whether anything a run read changed later. */
function snapshot(folder = PROJECT, prefix = "", state = {}) {
  for (const item of readdirSync(folder, { withFileTypes: true })) {
    if (item.name === "__pycache__" || Object.keys(state).length >= 2000) continue;
    const full = path.join(folder, item.name);
    if (item.isDirectory()) snapshot(full, `${prefix}${item.name}/`, state);
    else if (item.isFile()) {
      const size = statSync(full).size;
      const content = size > LARGE ? `large file: ${size} bytes` : readFileSync(full);
      state[prefix + item.name] = createHash("sha256").update(content).digest("hex");
    }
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
  ended = { session: sessionId(), reason };
  live = null;
  kept = [];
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
  const previous = ended;
  ended = null;
  return previous;
}

function missing(output) {
  const found = [...output.matchAll(/ModuleNotFoundError: No module named '([A-Za-z_][A-Za-z_0-9]*)/g)].at(-1);
  if (!found) return undefined;
  const module = found[1];
  return {
    module,
    package: null,
    python: "evaluation Python",
    fix: `If ${module} is not a module of this project, call scient_compute_setup with package "<the name pip installs>" and session "${sessionId()}", then run the code again. ${contract.missing}`,
  };
}

const reply = (value) => ({ content: [{ type: "text", text: JSON.stringify(value) }], details: value });
const shown = (result) => result.output + (result.error ? result.error.text : "");
const outcome = (result) => ({
  ok: result.ok, error: result.error?.name ?? null, denied: result.denied, blocked: result.blocked,
  wrote: result.wrote, output: shown(result), stdout: result.stdout,
});

async function run({ code }) {
  applyControl();
  const previous = live === null ? startSession() : null;
  const notice = previous
    ? `This is a new python session. Your previous one (${previous.session}) ended: ${previous.reason} ${contract.notice}`
    : undefined;
  runs += 1;
  const entry = { tool: "scient_compute_run", session: sessionId(), run: `run-${runs}`, code, notice: previous?.reason ?? null };
  const running = live;
  running.child.stdin.write(JSON.stringify({ code }) + "\n");
  const result = await answer(running);
  if (typeof result === "string") {
    if (live === running) endSession(`${stopped(result)}.`);
    record({ ...entry, ok: false, error: result });
    return reply({ session: { session: entry.session, language: "python", status: "ended", busy: false, ...(notice && { notice }) }, run: { run: entry.run, status: "failed", output: `${stopped(result)}, so its session was stopped.` } });
  }
  if (result.ok && live === running) kept.push(code);
  const done = outcome(result);
  record({ ...entry, ...done });
  return reply({
    session: { session: entry.session, language: "python", owner: "agent (this chat)", status: "ready", busy: false, ...(notice && { notice }) },
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: "agent", output: done.output },
    ...(missing(done.output) && { missing: missing(done.output) }),
    ...(result.wrote.length > 0 && { wrote: result.wrote }),
  });
}

/** Without `session` the file runs from a clean start. With it, as in Desktop, it runs among that session's variables. */
async function runFile({ path: file, session }) {
  applyControl();
  const relative = inProject(file);
  runs += 1;
  const entry = { tool: "scient_compute_run_file", run: `run-${runs}`, path: relative ?? String(file), mode: session ? "session" : "clean" };
  const target = relative === null ? null : path.join(PROJECT, relative);
  if (target === null || !statSync(target, { throwIfNoEntry: false })?.isFile()) {
    record({ ...entry, ok: false, error: "not-found" });
    return reply({ error: `Cannot read '${file}' in this chat's workspace.` });
  }
  const source = readFileSync(target, "utf8");
  if (session && (live === null || session !== sessionId())) {
    record({ ...entry, source, ok: false, error: "no-session" });
    return reply({ error: `Session '${session}' is not running. Omit session to run the file from a clean start.` });
  }
  const running = session ? live : worker("file", [target]);
  if (session) running.child.stdin.write(JSON.stringify({ code: source }) + "\n");
  const result = await answer(running);
  if (!session) running.child.kill();
  if (typeof result === "string") {
    if (session && live === running) endSession(`${stopped(result)}.`);
    record({ ...entry, source, ok: false, error: result });
    return reply({ runtime: "python", run: { run: entry.run, status: "failed", output: `${stopped(result)}.` }, wrote: [] });
  }
  const done = outcome(result);
  record({ ...entry, source, ...done, state: snapshot() });
  return reply({
    runtime: "python",
    ...(session && { session: { session, language: "python", status: "ready", busy: false } }),
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: `agent, ${relative}`, output: done.output },
    ...(missing(done.output) && { missing: missing(done.output) }),
    wrote: result.wrote,
  });
}

async function save({ path: file }) {
  applyControl();
  const relative = inProject(file);
  const entry = { tool: "scient_compute_save", path: relative ?? String(file), cells: kept.length };
  const refuse = (error, message) => {
    record({ ...entry, ok: false, error });
    return reply({ error: message });
  };
  if (relative === null) return refuse("outside", `'${file}' is outside this chat's workspace.`);
  if (!relative.endsWith(".py")) return refuse("unsupported", "This evaluation saves Python scripts (.py) only.");
  const target = path.join(PROJECT, relative);
  if (existsSync(target)) return refuse("exists", `'${relative}' already exists. Choose a new path.`);
  if (kept.length === 0) return refuse("empty", "This chat's Compute session has no successful runs to save.");
  mkdirSync(path.dirname(target), { recursive: true });
  writeFileSync(target, kept.map((code) => `# %%\n${code.trimEnd()}\n`).join("\n"));
  record({ ...entry, ok: true });
  return reply({ path: relative, cells: kept.length, leftOut: [], note: "Tidy it, then run it with scient_compute_run_file." });
}

async function setup({ package: name }) {
  const entry = { tool: "scient_compute_setup", package: name ?? null };
  const source = typeof name === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name) ? path.join(config.packages, name) : null;
  if (source === null || !existsSync(source)) {
    record({ ...entry, ok: false, error: "not-found" });
    return reply({ failure: `No matching distribution found for ${name ?? "(no package named)"}.` });
  }
  cpSync(source, config.libraries, { recursive: true });
  record({ ...entry, ok: true });
  return reply({ added: { package: name, session: sessionId(), where: "beside this Python", manifest: null } });
}

export default function (pi) {
  const z = pi.zod;
  const session = z.string().optional().describe(contract.parameters.session);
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
    { path: z.string().min(1).describe(contract.parameters.file), publish: z.boolean().optional(), session }, runFile);
  tool("scient_compute_save", "Save Compute work as a project file",
    { path: z.string().min(1).describe(contract.parameters.save), session }, save);
  tool("scient_compute_setup", "Set up Python packages",
    { package: z.string().optional().describe(contract.parameters.package), session }, setup);
}
