// Checks for measuring in parts and for the short summary. node --test latex-visual/github.test.mjs
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { drops, format, rows } from "./glance.mjs";
import { assemble } from "./lib/sample.mjs";
import { merge } from "./merge.mjs";

const ids = ["a", "b", "c", "d", "e", "f", "g"];
const part = (k, n, meta = {}) => { const docs = ids.filter((_, i) => i % n === k - 1).map((id) => ({ id })); return [{ meta: { label: "main", commit: "abc", documents: docs.length, date: "2027-01-01", part: k, parts: n, ...meta } }, ...docs].map((x) => JSON.stringify(x)).join("\n") + "\n"; };

test("parts join into the run that one computer would have saved", () => {
  for (const n of [2, 3, 7]) {
    const texts = Array.from({ length: n }, (_, i) => part(i + 1, n)).reverse(), [{ meta }, ...docs] = merge(texts).trim().split("\n").map((l) => JSON.parse(l));
    assert.deepEqual(docs.map((d) => d.id), ids);
    assert.deepEqual(meta, { label: "main", commit: "abc", documents: 7, date: "2027-01-01" });
  }
});
test("a missing, repeated, cut or foreign part is refused", () => {
  assert.throws(() => merge([part(1, 3), part(2, 3)]), /each of the 3 parts/);
  assert.throws(() => merge([part(1, 2), part(1, 2)]), /each of the 2 parts/);
  assert.throws(() => merge([part(1, 2), part(2, 2, { commit: "def" })]), /different runs/);
  assert.throws(() => merge([part(1, 2), part(2, 2).trim().split("\n").slice(0, -1).join("\n")]), /incomplete/);
});

const group = (before, after, n = 1000) => ({ n, outcomes: [{ done: before, shown: before }, { done: after, shown: after }], gained: Math.max(0, after - before), lost: Math.max(0, before - after) });
const summaries = (typed, drawn) => [{ runs: [{ label: "old", commit: "1".repeat(40), documents: 9 }, { label: "new", commit: "2".repeat(40), documents: 9 }], failed: [[], ["x"]], objects: { figure: drawn }, titles: {} }, { ops: { type: typed }, failed: [[], [{ id: "x" }, { id: "y" }]] }];

test("the summary says what got worse, and only that", () => {
  const [run, edit] = summaries(group(900, 850), group(500, 505));
  assert.deepEqual(drops(rows(run, edit), 1).map((r) => r.name), ["type a word"]);
  const text = format(run, edit, 1);
  assert.match(text, /\*\*Worse by more than 1 point:\*\* type a word \(90\.0% to 85\.0%\)\./);
  assert.match(text, /\| type a word \| 1000 \| 90\.0% \| 85\.0% \| 0 \| 50 \|/);
  assert.match(text, /could not be measured:\*\* old 0, new 2/);
});
test("a small drop, a gain and a few unlucky attempts do not fail a night", () => {
  for (const [a, b] of [[group(900, 895), group(5, 5)], [group(900, 990), group(5, 5)], [group(9, 8, 10), group(5, 5)]]) assert.equal(drops(rows(...summaries(a, b)), 1).length, 0);
  assert.match(format(...summaries(group(1, 1), group(1, 1)), 1), /No difference/);
});
test("an included file is found in any letter case, as on a Mac", () => {
  const folder = mkdtempSync(join(tmpdir(), "latex-visual-"));
  try {
    mkdirSync(join(folder, "Figures"));
    writeFileSync(join(folder, "Figures", "SAT-plot.tex"), "included text");
    writeFileSync(join(folder, "main.tex"), "\\input{./figures/sat-plot} and \\input{figures/absent}");
    assert.equal(assemble(join(folder, "main.tex")), "included text and \\input{figures/absent}");
  } finally { rmSync(folder, { recursive: true }); }
});
