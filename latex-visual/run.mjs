#!/usr/bin/env node
// Measure one Scient Desktop checkout on a collection of LaTeX documents.
//   node run.mjs --checkout ../../scient-desktop --label main --collection papers-1000 --limit 50
import { execFileSync, fork } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { readCases } from "./lib/cases.mjs";
import { detectEngine } from "./lib/load.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const { values: o } = parseArgs({
  options: {
    checkout: { type: "string" }, label: { type: "string" }, commit: { type: "string" },
    collection: { type: "string", default: "papers-1000" }, corpus: { type: "string" },
    limit: { type: "string" }, workers: { type: "string", default: "4" }, timeout: { type: "string", default: "120" },
    words: { type: "string", default: "4" }, formulas: { type: "string", default: "4" }, out: { type: "string" },
    unicode: { type: "boolean", default: false },
  },
});
const fail = (message) => { console.error(message); process.exit(2); };
if (!o.checkout || !o.label) fail("Usage: node run.mjs --checkout PATH --label NAME [--collection NAME] [--limit N] [--corpus DIR] [--workers N]");
if (!/^[\w.-]+$/.test(o.label)) fail("--label may hold letters, digits, dot, dash and underscore");
for (const k of ["limit", "workers", "timeout", "words", "formulas"]) if (o[k] !== undefined && !/^[1-9]\d*$/.test(o[k])) fail(`--${k} must be a positive number`);

const checkout = resolve(o.checkout);
const folder = join(here, "collections", o.collection);
if (!existsSync(join(folder, "cases.csv"))) fail(`No collection ${o.collection}: ${join(folder, "cases.csv")} is missing`);
const cases = readCases(folder, o.corpus && resolve(o.corpus)).slice(0, o.limit ? +o.limit : undefined);
const absent = cases.filter((c) => !existsSync(c.path));
if (absent.length) fail(`${absent.length} of ${cases.length} documents are not on this computer (first: ${absent[0].id}).\nDownload them as the collection's README explains, or pass --corpus.`);
// A changed document would make two runs incomparable, so refuse it up front.
const changed = cases.filter((c) => c.sha256 && createHash("sha256").update(readFileSync(c.path)).digest("hex") !== c.sha256);
if (changed.length) fail(`${changed.length} documents differ from cases.csv (first: ${changed[0].id}). Restore them before measuring.`);

function revision() {
  const git = (...args) => execFileSync("git", ["-C", checkout, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  if (o.commit) return { commit: o.commit, modified: null };
  try {
    if (resolve(git("rev-parse", "--show-toplevel")) !== checkout) throw new Error();
    return { commit: git("rev-parse", "HEAD"), modified: git("status", "--porcelain", "--", "packages", "apps/web/src") !== "" };
  } catch { return fail("The checkout is not a Git checkout. Pass --commit to record which version this is."); }
}
const meta = {
  label: o.label, ...revision(), engine: detectEngine(checkout), collection: o.collection, documents: cases.length,
  words: +o.words, formulas: +o.formulas, unicode: o.unicode, node: process.version, date: new Date().toISOString().slice(0, 10),
};
console.log(`${meta.label}: ${meta.engine} at ${meta.commit.slice(0, 11)}${meta.modified ? " with local changes" : ""}, ${cases.length} documents`);

const results = new Array(cases.length);
let next = 0, done = 0;
function worker() {
  return new Promise((finish, reject) => {
    let current = -1, timer, started = false;
    const child = fork(join(here, "lib/measure.mjs"), [checkout, o.words, o.formulas], {
      execArgv: ["--no-warnings"], env: { ...process.env, UNICODE: o.unicode ? "1" : "" },
    });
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

const out = resolve(o.out ?? join(here, "../runtime/latex-visual", o.collection, o.label + ".jsonl"));
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, [{ meta }, ...results].map((r) => JSON.stringify(r)).join("\n") + "\n");
const errors = results.filter((r) => r.error);
for (const r of errors.slice(0, 10)) console.log(`  failed ${r.id}: ${r.error}`);
console.log(`${errors.length} failed. Saved ${out}`);
