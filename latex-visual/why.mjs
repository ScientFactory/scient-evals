#!/usr/bin/env node
// Find out why parts of documents are boxed, and rank the causes.
//   node why.mjs --checkout ../../scient-desktop --label main --limit 50
//   node why.mjs --report ../runtime/latex-visual/papers-1000/why-main.jsonl [other.jsonl]
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { adapters } from "./lib/engines.mjs";
import { formatCauses, summarizeCauses } from "./lib/rank.mjs";
import { options, failure, prepare, runAll, save } from "./lib/runner.mjs";

if (process.send) {
  // Worker: one document at a time.
  const { loadEngine } = await import("./lib/load.mjs"), { diagnose } = await import("./lib/diagnose.mjs"), { assemble } = await import("./lib/sample.mjs");
  const names = new Set(JSON.parse(readFileSync(join(import.meta.dirname, "lib/known.json"), "utf8")));
  const known = (x) => names.has(/^(?:\{|package |class )/.test(x) ? x : "\\" + x);
  const engine = await loadEngine(process.argv[2]), open = (source) => adapters[engine.name](engine.api, source);
  process.on("message", ({ id, path }) => {
    try { process.send({ id, ...diagnose(open, assemble(path), known) }); } catch (error) { process.send({ id, error: failure(error) }); }
  });
  process.send({ ready: engine.name });
} else {
  const { values: o, positionals } = parseArgs({ allowPositionals: true, options: { ...options, report: { type: "boolean", default: false }, top: { type: "string", default: "40" } } });
  const read = (path) => { const [head, ...docs] = readFileSync(path, "utf8").trim().split("\n").map((l) => JSON.parse(l)); return { meta: head.meta, docs }; };
  if (o.report) {
    if (!positionals.length) { console.error("Usage: node why.mjs --report RUN.jsonl [OTHER.jsonl] [--top N]"); process.exit(2); }
    process.stdout.write(positionals.map((p) => { const r = read(p); return formatCauses(r.meta, summarizeCauses(r.docs), +o.top); }).join("\n"));
  } else {
    const { checkout, cases, meta } = prepare("why.mjs", o);
    const results = await runAll("why.mjs", [checkout], cases, o);
    save(o.out ?? join(import.meta.dirname, "../runtime/latex-visual", o.collection, `why-${o.label}.jsonl`), { ...meta, causes: true }, results);
  }
}
