#!/usr/bin/env node
// Summarize one run, or compare two runs on the same documents and targets.
//   node report.mjs ../runtime/latex-visual/papers-1000/main.jsonl [other.jsonl] [--json summary.json]
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

export function readRun(path) {
  const [head, ...docs] = readFileSync(path, "utf8").trim().split("\n").map((line) => JSON.parse(line));
  return { meta: head.meta, docs: new Map(docs.map((d) => [d.id, d])) };
}
const edit = (t) => (t.r === "exact" || t.r === "local" ? "editable" : t.r === "altered" ? "altered" : t.seen === "shown" ? "shown, not editable" : t.seen);
const good = new Set(["editable", "shown"]);
const measures = {
  words: { list: (d) => d.words, outcome: edit },
  formulas: { list: (d) => d.formulas, outcome: edit },
  objects: { list: (d) => d.objects, outcome: (t) => t.state, group: (t) => t.kind },
  titles: { list: (d) => [{ at: 0, state: d.title }], outcome: (t) => t.state },
};

/** Counts per run, and for two runs the targets gained and lost by the second. */
export function summarize(a, b) {
  const runs = b ? [a, b] : [a];
  if (b) for (const k of ["collection", "documents", "words", "formulas", "unicode"])
    if (a.meta[k] !== b.meta[k]) throw new Error(`The runs differ in ${k} (${a.meta[k]} and ${b.meta[k]}), so they cannot be compared`);
  if (b) {
    const missing = [...a.docs.keys()].find((id) => !b.docs.has(id)) ?? [...b.docs.keys()].find((id) => !a.docs.has(id));
    if (missing) throw new Error(`Only one of the runs measured ${missing}, so they cannot be compared`);
    for (const [id, d] of a.docs) {
      const other = b.docs.get(id);
      if (d.source && other.source && d.source !== other.source) throw new Error(`${id}: the document changed between the two runs. Measure both versions again on the same files`);
    }
  }
  const ids = [...a.docs.keys()].filter((id) => runs.every((r) => r.docs.has(id) && !r.docs.get(id).error));
  const out = {
    runs: runs.map((r) => r.meta), compared: ids.length,
    failed: runs.map((r) => [...r.docs.values()].filter((d) => d.error).map((d) => d.id)),
    notUnchanged: runs.map((r) => ids.filter((id) => r.docs.get(id).unchanged === false)),
    withoutBoxes: runs.map((r) => ids.filter((id) => !r.docs.get(id).blocks.boxed && !r.docs.get(id).blocks.partial).length),
  };
  for (const [name, m] of Object.entries(measures)) {
    const groups = {};
    for (const id of ids) {
      const lists = runs.map((r) => m.list(r.docs.get(id)));
      if (b && lists[0].length !== lists[1].length) throw new Error(`${id}: the two runs measured different targets`);
      lists[0].forEach((t, i) => {
        if (b && (lists[1][i].at !== t.at || lists[1][i].kind !== t.kind)) throw new Error(`${id}: the two runs measured different targets`);
        const got = lists.map((l) => m.outcome(l[i]));
        const g = (groups[m.group?.(t) ?? "all"] ??= { n: 0, outcomes: runs.map(() => ({})), gained: 0, lost: 0 });
        g.n++;
        got.forEach((x, k) => (g.outcomes[k][x] = (g.outcomes[k][x] ?? 0) + 1));
        if (b) { const sure = !got.includes("unknown"); g.gained += sure && !good.has(got[0]) && good.has(got[1]); g.lost += sure && good.has(got[0]) && !good.has(got[1]); }
      });
    }
    out[name] = groups;
  }
  return out;
}

export function format(s) {
  const two = s.runs.length === 2, lines = [];
  const row = (cells) => lines.push("| " + cells.join(" | ") + " |");
  const head = (title, first) => {
    lines.push("", "## " + title, "");
    row([first, "Count", ...s.runs.map((r) => r.label), ...(two ? ["Gained", "Lost"] : [])]);
    row(["---", ...Array(1 + s.runs.length + (two ? 2 : 0)).fill("---:")]);
  };
  const pct = (x, n) => (n ? (100 * (x ?? 0) / n).toFixed(1) + "%" : "");
  lines.push(`# LaTeX Visual: ${s.runs.map((r) => r.label).join(" and ")} on ${s.runs[0].collection}`, "");
  for (const r of s.runs) lines.push(`- **${r.label}:** ${r.engine}, commit \`${r.commit.slice(0, 11)}\`${r.modified ? " with local changes" : ""}, ${r.date}`);
  lines.push(`- **Documents measured:** ${s.compared} of ${s.runs[0].documents}`);
  s.runs.forEach((r, k) => {
    lines.push(`- **${r.label}:** ${s.failed[k].length} failed to open, ${s.notUnchanged[k].length} changed without an edit, ${s.withoutBoxes[k]} fully drawn`);
  });
  head("Can it be edited in place?", "Sampled target");
  for (const name of ["words", "formulas"]) { const g = s[name].all; if (g) row([name, g.n, ...g.outcomes.map((o) => pct(o.editable, g.n)), ...(two ? [g.gained, g.lost] : [])]); }
  for (const name of ["words", "formulas"]) {
    const g = s[name].all;
    if (!g) continue;
    for (const k of [...new Set(g.outcomes.flatMap(Object.keys))].filter((x) => x !== "editable").sort()) row([`${name}: ${k}`, "", ...g.outcomes.map((o) => pct(o[k], g.n)), ...(two ? ["", ""] : [])]);
  }
  head("Is it drawn?", "Object");
  for (const [k, g] of Object.entries(s.objects).sort((x, y) => y[1].n - x[1].n)) row([k, g.n, ...g.outcomes.map((o) => pct(o.shown, g.n)), ...(two ? [g.gained, g.lost] : [])]);
  const t = s.titles.all;
  if (t) row(["title block", t.n - Math.min(...t.outcomes.map((o) => o.none ?? 0)), ...t.outcomes.map((o) => o.shown ?? 0), ...(two ? [t.gained, t.lost] : [])]);
  return lines.join("\n") + "\n";
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: { json: { type: "string" } } });
  if (positionals.length < 1 || positionals.length > 2) { console.error("Usage: node report.mjs RUN.jsonl [OTHER.jsonl] [--json FILE]"); process.exit(2); }
  try {
    const summary = summarize(...positionals.map(readRun));
    if (values.json) writeFileSync(values.json, JSON.stringify(summary, null, 1) + "\n");
    process.stdout.write(format(summary));
  } catch (error) { console.error(error.message); process.exit(1); }
}
