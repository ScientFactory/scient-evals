#!/usr/bin/env node
// Join the parts of one run that were measured with --part, in any order.
//   node merge.mjs --out main.jsonl part-1.jsonl part-2.jsonl ...
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

/** The run that one computer would have saved. Throws when a part is missing, repeated or from another run. */
export function merge(texts) {
  const runs = texts.map((t) => { const [{ meta }, ...docs] = t.trim().split("\n").map((l) => JSON.parse(l)); return { meta, docs }; }).sort((a, b) => a.meta.part - b.meta.part);
  const same = ({ part, documents, date, ...rest }) => JSON.stringify(rest), { parts } = runs[0].meta;
  if (runs.some((r) => same(r.meta) !== same(runs[0].meta))) throw new Error("The parts come from different runs");
  if (runs.length !== parts || runs.some((r, i) => r.meta.part !== i + 1)) throw new Error(`Need each of the ${parts} parts once, got ${runs.map((r) => r.meta.part).join(", ")}`);
  if (runs.some((r) => r.docs.length !== r.meta.documents)) throw new Error("A part is incomplete");
  // Parts take every Nth document, so taking one from each in turn restores the order.
  const docs = runs[0].docs.flatMap((_, i) => runs.map((r) => r.docs[i]).filter(Boolean));
  const { part: _, parts: __, ...meta } = runs[0].meta;
  return [{ meta: { ...meta, documents: docs.length } }, ...docs].map((r) => JSON.stringify(r)).join("\n") + "\n";
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: { out: { type: "string" } } });
  if (!values.out || !positionals.length) { console.error("Usage: node merge.mjs --out RUN.jsonl PART.jsonl ..."); process.exit(2); }
  try { writeFileSync(values.out, merge(positionals.map((p) => readFileSync(p, "utf8")))); } catch (error) { console.error(error.message); process.exit(1); }
}
