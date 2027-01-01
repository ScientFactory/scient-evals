#!/usr/bin/env node
// The short answer above the full reports: what works, and what got better or worse.
//   node glance.mjs --run summary.json --edit edit-summary.json [--max-drop 1]
// With --max-drop, exit with 1 when something works that many percentage points less often than before.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { labels } from "./lib/editing.mjs";

/** One row for each thing a person can do or see: [name, attempts, share in each version, gained, lost]. */
export function rows(run, edit) {
  const out = [], share = (x, n) => (100 * (x ?? 0)) / n;
  for (const [name, g] of [...Object.keys(labels), ...Object.keys(edit.ops).filter((n) => !labels[n]).sort()].filter((n) => edit.ops[n]).map((n) => [n, edit.ops[n]])) out.push({ name: labels[name] ?? name.replace(/^in: /, "type a word in: "), n: g.n, shares: g.outcomes.map((o) => share(o.done, g.n)), gained: g.gained, lost: g.lost });
  for (const [name, g] of Object.entries(run.objects).sort((a, b) => b[1].n - a[1].n)) out.push({ name: `drawn in full: ${name}`, n: g.n, shares: g.outcomes.map((o) => share(o.shown, g.n)), gained: g.gained, lost: g.lost });
  const t = run.titles.all;
  if (t) out.push({ name: "drawn in full: title block", n: t.n, shares: t.outcomes.map((o) => share(o.shown, t.n)), gained: t.gained, lost: t.lost });
  return out;
}
/** Rows that got worse by more than `max` points. Few attempts move a lot by chance, so those need at least 5 more losses than gains. */
export const drops = (list, max) => list.filter((r) => r.shares.length > 1 && r.shares[0] - r.shares[1] > max && r.lost - r.gained >= 5);

export function format(run, edit, max) {
  const list = rows(run, edit), two = run.runs.length === 2, lines = [], names = run.runs.map((r) => `${r.label} (\`${r.commit.slice(0, 9)}\`)`);
  const failed = run.runs.map((r, k) => ({ label: r.label, n: new Set([...run.failed[k], ...edit.failed[k].map((f) => f.id)]).size }));
  lines.push("# LaTeX Visual at a glance", "", `Measured on ${run.runs[0].documents} documents. Each percentage is how often it worked exactly as it should. Higher is better.`, "");
  if (two) {
    const worse = drops(list, max), lost = list.reduce((t, r) => t + r.lost, 0), gained = list.reduce((t, r) => t + r.gained, 0);
    lines.push(worse.length ? `**Worse by more than ${max} point${max === 1 ? "" : "s"}:** ${worse.map((r) => `${r.name} (${r.shares[0].toFixed(1)}% to ${r.shares[1].toFixed(1)}%)`).join(", ")}.` : lost || gained ? `**Nothing got worse by more than ${max} point${max === 1 ? "" : "s"}.** ${gained} checks were gained and ${lost} were lost.` : "**No difference.** Every check gave the same result.", "");
  }
  if (failed.some((f) => f.n)) lines.push(`**Documents that could not be measured:** ${failed.map((f) => `${f.label} ${f.n}`).join(", ")}.`, "");
  lines.push(`| | Checks | ${names.join(" | ")} |${two ? " Gained | Lost |" : ""}`, `| --- | ---: |${names.map(() => " ---: |").join("")}${two ? " ---: | ---: |" : ""}`);
  for (const r of list) lines.push(`| ${r.name} | ${r.n} | ${r.shares.map((s) => s.toFixed(1) + "%").join(" | ")} |${two ? ` ${r.gained} | ${r.lost} |` : ""}`);
  return lines.join("\n") + "\n\n";
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values: o } = parseArgs({ options: { run: { type: "string" }, edit: { type: "string" }, "max-drop": { type: "string" } } });
  const [run, edit] = [o.run, o.edit].map((p) => JSON.parse(readFileSync(p, "utf8"))), max = +(o["max-drop"] ?? 1);
  process.stdout.write(format(run, edit, max));
  if (o["max-drop"] && drops(rows(run, edit), max).length) process.exitCode = 1;
}
