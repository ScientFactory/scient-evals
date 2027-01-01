#!/usr/bin/env node
// Measure one Scient Desktop checkout on a collection of LaTeX documents.
//   node run.mjs --checkout ../../scient-desktop --label main --collection papers-1000 --limit 50
import { join } from "node:path";
import { parseArgs } from "node:util";
import { options, prepare, runAll, save } from "./lib/runner.mjs";

const { values: o } = parseArgs({ options: { ...options, words: { type: "string", default: "4" }, formulas: { type: "string", default: "4" }, unicode: { type: "boolean", default: false } } });
const { checkout, cases, meta } = prepare("run.mjs", o, ["words", "formulas"]);
Object.assign(meta, { words: +o.words, formulas: +o.formulas, unicode: o.unicode });
const results = await runAll("lib/measure.mjs", [checkout, o.words, o.formulas], cases, o, { UNICODE: o.unicode ? "1" : "" });
save(o.out ?? join(import.meta.dirname, "../runtime/latex-visual", o.collection, o.label + ".jsonl"), meta, results);
