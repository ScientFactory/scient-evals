#!/usr/bin/env node
// Write ../../../lib/known.json: the public LaTeX names that results may mention.
// A name counts as public when at least five of the 1,000 papers use it without defining it.
//   node collections/papers-1000/scripts/known_names.mjs [--corpus DIR]
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { readCases } from "../../../lib/cases.mjs";
import { definitions } from "../../../lib/causes.mjs";
import { assemble, mask } from "../../../lib/sample.mjs";

const here = dirname(fileURLToPath(import.meta.url)), { values: o } = parseArgs({ options: { corpus: { type: "string" } } });
const papers = {};
for (const c of readCases(join(here, ".."), o.corpus)) {
  const s = mask(assemble(c.path)), own = new Set(definitions(s).map((d) => (d.env ? `{${d.name}}` : "\\" + d.name))), seen = new Set();
  for (const m of s.matchAll(/\\(begin|end|usepackage|RequirePackage|documentclass|[A-Za-z]+)(?![A-Za-z@])\*?(?:\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\})?/g)) {
    if (m[1] === "begin" || m[1] === "end") seen.add(`{${m[2]}}`);
    else if (/package$/.test(m[1])) for (const x of (m[2] ?? "").split(",")) seen.add("package " + x.trim());
    else if (m[1] === "documentclass") seen.add("class " + (m[2] ?? "").trim());
    seen.add("\\" + m[1]);
  }
  for (const x of seen) if (!own.has(x) && /^(?:\\[A-Za-z]+|\{[A-Za-z]+\*?\}|(?:package|class) [\w./-]+)$/.test(x)) papers[x] = (papers[x] ?? 0) + 1;
}
const names = Object.keys(papers).filter((x) => papers[x] >= 5).sort();
writeFileSync(join(here, "../../../lib/known.json"), JSON.stringify(names, null, 0).replaceAll('","', '",\n"') + "\n");
console.log(`${names.length} names`);
