// What run.mjs, why.mjs and edit.mjs share: the options, the checks before a run, the worker processes and the saved file.
import { execFileSync, fork } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { readCases } from "./cases.mjs";
import { detectEngine } from "./load.mjs";

const here = join(dirname(fileURLToPath(import.meta.url)), "..");
const fail = (message) => { console.error(message); process.exit(2); };
export const options = {
  checkout: { type: "string" }, label: { type: "string" }, commit: { type: "string" },
  collection: { type: "string", default: "papers-1000" }, corpus: { type: "string" }, limit: { type: "string" }, part: { type: "string" },
  workers: { type: "string", default: "4" }, timeout: { type: "string", default: "120" }, out: { type: "string" },
};
const usage = (script) => `Usage: node ${script} --checkout PATH --label NAME [--collection NAME] [--limit N] [--part K/N] [--corpus DIR] [--workers N]`;

/** Check the options and the documents. `numbers` are further options that must be positive numbers. */
export function prepare(script, o, numbers = []) {
  if (!o.checkout || !o.label) fail(usage(script));
  if (!/^[\w.-]+$/.test(o.label)) fail("--label may hold letters, digits, dot, dash and underscore");
  for (const k of ["limit", "workers", "timeout", ...numbers]) if (o[k] !== undefined && !/^[1-9]\d*$/.test(o[k])) fail(`--${k} must be a positive number`);
  // These two go into files that are published.
  if (o.commit !== undefined && !/^[0-9a-f]{7,40}$/.test(o.commit)) fail("--commit must be a commit hash");
  if (!/^[\w.-]+$/.test(o.collection)) fail("--collection may hold letters, digits, dot, dash and underscore");
  // One of N equal shares, so that several computers can measure a collection together. merge.mjs joins them.
  const [part, parts] = (o.part ?? "1/1").split("/").map(Number);
  if (!/^\d+\/\d+$/.test(o.part ?? "1/1") || part < 1 || part > parts) fail("--part must be K/N, such as 2/8");
  const checkout = resolve(o.checkout), folder = join(here, "collections", o.collection);
  if (!existsSync(join(folder, "cases.csv"))) fail(`No collection ${o.collection}: ${join(folder, "cases.csv")} is missing`);
  const cases = readCases(folder, o.corpus && resolve(o.corpus)).slice(0, o.limit ? +o.limit : undefined).filter((_, i) => i % parts === part - 1);
  if (!cases.length) fail(`--part ${o.part} holds no documents`);
  const absent = cases.filter((c) => !existsSync(c.path));
  if (absent.length) fail(`${absent.length} of ${cases.length} documents are not on this computer (first: ${absent[0].id}).\nDownload them as the collection's README explains, or pass --corpus.`);
  // A changed document would make two runs incomparable, so refuse it up front.
  const changed = cases.filter((c) => c.sha256 && createHash("sha256").update(readFileSync(c.path)).digest("hex") !== c.sha256);
  if (changed.length) fail(`${changed.length} documents differ from cases.csv (first: ${changed[0].id}). Restore them before measuring.`);
  const git = (...args) => execFileSync("git", ["-C", checkout, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  const revision = () => {
    if (o.commit) return { commit: o.commit, modified: null };
    try {
      if (resolve(git("rev-parse", "--show-toplevel")) !== checkout) throw new Error();
      return { commit: git("rev-parse", "HEAD"), modified: git("status", "--porcelain", "--", "packages", "apps/web/src") !== "" };
    } catch { return fail("The checkout is not a Git checkout. Pass --commit to record which version this is."); }
  };
  const meta = { label: o.label, ...revision(), engine: detectEngine(checkout), collection: o.collection, documents: cases.length, node: process.version, date: new Date().toISOString().slice(0, 10), ...(parts > 1 && { part, parts }) };
  console.log(`${meta.label}: ${meta.engine} at ${meta.commit.slice(0, 11)}${meta.modified ? " with local changes" : ""}, ${cases.length} documents`);
  return { checkout, cases, meta };
}

/** Send each case to a worker process that runs `file`, and return the results in the same order. */
export async function runAll(file, args, cases, o, env = {}) {
  const results = new Array(cases.length);
  let next = 0, done = 0;
  function worker() {
    return new Promise((finish, reject) => {
      let current = -1, timer, started = false;
      const child = fork(join(here, file), args, { execArgv: ["--no-warnings"], env: { ...process.env, ...env } });
      const record = (result) => {
        clearTimeout(timer);
        results[current] = result;
        current = -1;
        if (++done % 50 === 0 || done === cases.length) console.log(`${done}/${cases.length}`);
      };
      const give = () => {
        if (next >= cases.length) return child.disconnect();
        current = next++;
        timer = setTimeout(() => child.kill("SIGKILL"), +o.timeout * 1000);
        child.send({ id: cases[current].id, path: cases[current].path });
      };
      child.on("message", (m) => { if (m.ready) started = true; else record(m); give(); });
      child.on("error", reject);
      child.on("exit", (code, signal) => {
        if (!started) return reject(new Error("The editor did not load. If a package is missing above, run `pnpm install` in the checkout first."));
        // A crash or timeout counts against this document only. Carry on in a new process.
        if (current >= 0) record({ id: cases[current].id, error: signal === "SIGKILL" ? `stopped after ${o.timeout} s or out of memory` : `process ended (${signal ?? code})` });
        next < cases.length ? worker().then(finish, reject) : finish();
      });
    });
  }
  try { await Promise.all(Array.from({ length: Math.min(+o.workers, cases.length) }, worker)); }
  catch (error) { fail(error.message); }
  return results;
}

/** Save one line for the run and one for each document. */
export function save(path, meta, results) {
  const out = resolve(path);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, [{ meta }, ...results].map((r) => JSON.stringify(r)).join("\n") + "\n");
  const errors = results.filter((r) => r.error);
  for (const r of errors.slice(0, 10)) console.log(`  failed ${r.id}: ${r.error}`);
  console.log(`${errors.length} failed. Saved ${out}`);
}
/** Say where an editor failed without repeating its message, which can quote the document. Only the stack's own lines are read. */
export function failure(error) {
  const stack = String(error?.stack ?? ""), message = String(error?.message ?? ""), frames = (message && stack.includes(message) ? stack.slice(stack.indexOf(message) + message.length) : stack).split("\n").filter((l) => /^\s+at /.test(l));
  const where = frames.map((l) => /([\w.-]+\.[cm]?[jt]sx?:\d+):\d+\)?$/.exec(l)?.[1]).find(Boolean);
  return `${/^[A-Z]\w*Error$/.test(error?.name) ? error.name : "Error"} in ${where ?? "the editor"}`;
}
