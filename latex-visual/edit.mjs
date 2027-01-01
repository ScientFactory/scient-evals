#!/usr/bin/env node
// Make the changes a person makes, in every document, and check what each one did to the source.
//   node edit.mjs --checkout ../../scient-desktop --label main --limit 50
//   node edit.mjs --report ../runtime/latex-visual/papers-1000/edit-main.jsonl [other.jsonl] [--json summary.json]
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { format, readRun, summarize } from "./lib/editing.mjs";
import { options, prepare, runAll, save } from "./lib/runner.mjs";

const { values: o, positionals } = parseArgs({ allowPositionals: true, options: { ...options, report: { type: "string" }, json: { type: "string" } } });
if (o.report) {
  const summary = summarize([o.report, ...positionals].map(readRun));
  if (o.json) writeFileSync(o.json, JSON.stringify(summary, null, 1) + "\n");
  process.stdout.write(format(summary));
} else {
  const { checkout, cases, meta } = prepare("edit.mjs", o);
  const results = await runAll("lib/edits.mjs", [checkout], cases, o);
  save(o.out ?? join(import.meta.dirname, "../runtime/latex-visual", o.collection, `edit-${o.label}.jsonl`), meta, results);
}
