// A stand-in for Scient Compute's agent tools. It carries Desktop's tool names, descriptions and
// notices (compute-contract.json) and runs code in a real, confined Python worker (kernel.py).
// Every call is written to a journal, which the scorer trusts instead of the model's own account.
import { spawn } from "node:child_process";
import { appendFileSync, cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";

const config = JSON.parse(readFileSync(process.env.COMPUTE_EVAL, "utf8"));
const contract = JSON.parse(readFileSync(config.contract, "utf8"));
const FILE_TOOLS = new Set(["read", "write"]);

let live = null;
let generation = 0;
let runs = 0;
let ended = null;
let kept = [];

const record = (entry) => appendFileSync(config.journal, JSON.stringify(entry) + "\n");
const sessionId = () => `py-${generation}`;

function inProject(target) {
  if (typeof target !== "string" || target.includes("://")) return null;
  const relative = path.relative(config.project, path.resolve(config.project, target));
  if (relative.startsWith("..") || path.isAbsolute(relative)) return null;
  return relative === "" ? "." : relative.split(path.sep).join("/");
}

function worker(mode, extra = []) {
  const child = spawn(config.python, ["-B", "-X", "utf8", config.kernel, mode, config.project, config.libraries, ...extra], {
    cwd: config.project,
    stdio: ["pipe", "pipe", "ignore"],
  });
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  return { child, lines };
}

/** The worker's next result, or null when it exits or runs out of time. Stray output lines are skipped. */
async function answer(running, limit = config.runSeconds) {
  let timer;
  const late = new Promise((resolve) => (timer = setTimeout(() => resolve(null), limit * 1000)));
  const result = async () => {
    for (;;) {
      const next = await running.lines.next();
      if (next.done) return null;
      try {
        const value = JSON.parse(next.value);
        if (typeof value?.ok === "boolean") return value;
      } catch {}
    }
  };
  const value = await Promise.race([result(), late]);
  clearTimeout(timer);
  if (value === null) running.child.kill();
  return value;
}

function endSession(reason) {
  if (live === null) return;
  live.child.kill();
  ended = { session: sessionId(), reason };
  live = null;
}

/** The runner asks for a lost session by leaving a file; the next call finds it. */
function applyControl() {
  if (!existsSync(config.control)) return;
  const reason = readFileSync(config.control, "utf8").trim();
  rmSync(config.control);
  endSession(reason);
}

function startSession() {
  generation += 1;
  kept = [];
  live = worker("session");
  if (ended === null) return undefined;
  const notice = `This is a new python session. Your previous one (${ended.session}) ended: ${ended.reason} ${contract.notice}`;
  ended = null;
  return notice;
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

async function run({ code }) {
  applyControl();
  const notice = live === null ? startSession() : undefined;
  runs += 1;
  live.child.stdin.write(JSON.stringify({ code }) + "\n");
  const result = await answer(live);
  const entry = { tool: "scient_compute_run", session: sessionId(), run: `run-${runs}`, code, notice: notice !== undefined };
  if (result === null) {
    endSession(`A run did not finish within ${config.runSeconds} seconds.`);
    record({ ...entry, ok: false, error: "timeout" });
    return reply({ session: { session: entry.session, language: "python", status: "ended", busy: false }, run: { run: entry.run, status: "failed", output: `The run did not finish within ${config.runSeconds} seconds and its session was stopped.` } });
  }
  if (result.ok) kept.push(code);
  const output = shown(result);
  record({ ...entry, ok: result.ok, error: result.error?.name ?? null, blocked: result.blocked, wrote: result.wrote, output });
  return reply({
    session: { session: entry.session, language: "python", owner: "agent (this chat)", status: "ready", busy: false, ...(notice && { notice }) },
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: "agent", output },
    ...(missing(output) && { missing: missing(output) }),
    ...(result.wrote.length > 0 && { wrote: result.wrote }),
  });
}

async function runFile({ path: file }) {
  const relative = inProject(file);
  runs += 1;
  const entry = { tool: "scient_compute_run_file", run: `run-${runs}`, path: relative ?? String(file) };
  const target = relative === null ? null : path.join(config.project, relative);
  if (target === null || !existsSync(target)) {
    record({ ...entry, ok: false, error: "not-found" });
    return reply({ error: `Cannot read '${file}' in this chat's workspace.` });
  }
  const source = readFileSync(target, "utf8");
  const result = await answer(worker("file", [target]));
  if (result === null) {
    record({ ...entry, source, ok: false, error: "timeout" });
    return reply({ runtime: "python", run: { run: entry.run, status: "failed", output: `The run did not finish within ${config.runSeconds} seconds and was stopped.` }, wrote: [] });
  }
  const output = shown(result);
  record({ ...entry, source, ok: result.ok, error: result.error?.name ?? null, blocked: result.blocked, wrote: result.wrote, output });
  return reply({
    runtime: "python",
    run: { run: entry.run, status: result.ok ? "completed" : "failed", source: `agent, ${relative}`, output },
    ...(missing(output) && { missing: missing(output) }),
    wrote: result.wrote,
  });
}

async function save({ path: file }) {
  const relative = inProject(file);
  const entry = { tool: "scient_compute_save", path: relative ?? String(file), cells: kept.length };
  const refuse = (error, message) => {
    record({ ...entry, ok: false, error });
    return reply({ error: message });
  };
  if (relative === null) return refuse("outside", `'${file}' is outside this chat's workspace.`);
  if (!relative.endsWith(".py")) return refuse("unsupported", "This evaluation saves Python scripts (.py) only.");
  const target = path.join(config.project, relative);
  if (existsSync(target)) return refuse("exists", `'${relative}' already exists. Choose a new path.`);
  if (kept.length === 0) return refuse("empty", "This chat's Compute session has no successful runs to save.");
  mkdirSync(path.dirname(target), { recursive: true });
  writeFileSync(target, kept.map((code) => `# %%\n${code.trimEnd()}\n`).join("\n"));
  record({ ...entry, ok: true });
  return reply({ path: relative, cells: kept.length, leftOut: [], note: "Tidy it, then run it with scient_compute_run_file." });
}

async function setup({ package: name }) {
  const entry = { tool: "scient_compute_setup", package: name ?? null };
  const source = typeof name === "string" && /^[A-Za-z0-9._-]+$/.test(name) ? path.join(config.packages, name) : null;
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
