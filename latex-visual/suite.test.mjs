// Offline: node --test latex-visual/suite.test.mjs
// With SCIENT_DESKTOP=/path/to/checkout it also measures real documents with that editor.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { parseCsv, readCases } from "./lib/cases.mjs";
import { judge } from "./lib/engines.mjs";
import { objects } from "./lib/objects.mjs";
import { pick } from "./lib/sample.mjs";
import { format, readRun, summarize } from "./report.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const source = String.raw`\documentclass{article}
\begin{document}
\section{Measured samples}
Water was collected in the morning and again after sunset, then stored in a cold dark cabinet for the week. % hiddenword
\begin{equation} a+b \end{equation}
\begin{theorem} Inner $z$ text \begin{equation} c \end{equation} \end{theorem}
\[ d \]
\end{document}`;

test("sampling repeats exactly and skips comments and commands", () => {
  const a = pick(source, "x", 50, 50);
  assert.deepEqual(a, pick(source, "x", 50, 50));
  const words = a.words.map((w) => w.word);
  assert.ok(words.includes("cabinet") && !words.includes("hiddenword") && !words.includes("equation"));
  for (const w of a.words) assert.equal(source.slice(w.at, w.at + w.word.length), w.word);
  assert.notDeepEqual(pick(source, "x", 3, 1).words, pick(source, "y", 3, 1).words);
});

test("objects are the outermost ones, at their source position", () => {
  const found = objects(source);
  assert.deepEqual(found.map((o) => o.kind).sort(), ["display math", "display math", "heading", "theorem-like"]);
  for (const o of found) assert.equal(source[o.at], "\\");
});

test("an edit is exact, local or altered", () => {
  assert.equal(judge("abcdefghijkl", "abcdefqghijkl", 6, "q"), "exact");
  assert.equal(judge("abcdefghijkl", "abcde{fq}ghijkl", 6, "q"), "local");
  assert.equal(judge("abcdefghijkl", "Xbcdefqghijkl", 6, "q"), "altered");
});

test("csv fields may hold commas and quotes", () => {
  assert.deepEqual(parseCsv('\ufeffa,b,c\r\n1,"x, ""y""",\r\n'), [{ a: "1", b: 'x, "y"', c: "" }]);
});

test("every listed collection has unique cases", () => {
  for (const [name, count] of [["constructed", 126], ["papers-1000", 1000]]) {
    const cases = readCases(join(here, "collections", name));
    assert.equal(cases.length, count);
    assert.equal(new Set(cases.map((c) => c.id)).size, count);
  }
  for (const c of readCases(join(here, "collections/constructed"))) assert.ok(existsSync(c.path), c.id);
});

const doc = (r, state, extra = {}) => ({ id: "p", blocks: { shown: 1, partial: 0, boxed: 0 }, title: "shown", unchanged: true, words: [{ at: 5, r, seen: "boxed" }], formulas: [], objects: [{ at: 9, kind: "figure", state }], ...extra });
const run = (label, d, meta = {}) => ({ meta: { label, engine: "x", commit: "0123456789abc", collection: "c", documents: 1, words: 1, formulas: 1, unicode: false, date: "2027-01-01", ...meta }, docs: new Map([["p", d]]) });

test("a comparison counts what was gained and lost", () => {
  const s = summarize(run("old", doc("exact", "boxed")), run("new", doc("nofield", "shown")));
  assert.deepEqual([s.words.all.gained, s.words.all.lost, s.objects.figure.gained, s.objects.figure.lost], [0, 1, 1, 0]);
  assert.match(format(s), /\| words \| 1 \| 100\.0% \| 0\.0% \| 0 \| 1 \|/);
});

test("runs that measured different things are refused", () => {
  const a = run("a", doc("exact", "shown"));
  assert.throws(() => summarize(a, run("b", doc("exact", "shown"), { words: 9 })), /differ in words/);
  assert.throws(() => summarize(a, run("b", doc("exact", "shown", { words: [{ at: 6, r: "exact" }] }))), /different targets/);
});

test("a failed document is reported and left out of both sides", () => {
  const s = summarize(run("a", doc("exact", "shown")), run("b", { id: "p", error: "boom" }));
  assert.deepEqual([s.compared, s.failed], [0, [[], ["p"]]]);
});

test("the runner explains what is missing", () => {
  const go = (...args) => spawnSync(process.execPath, [join(here, "run.mjs"), ...args], { encoding: "utf8" });
  assert.match(go().stderr, /Usage/);
  assert.match(go("--checkout", here, "--label", "x", "--collection", "constructed", "--commit", "abc").stderr, /No LaTeX Visual engine/);
  assert.match(go("--checkout", here, "--label", "x", "--corpus", join(here, "nowhere")).stderr, /not on this computer/);
});

test("a real editor can be measured", { skip: !process.env.SCIENT_DESKTOP }, () => {
  const folder = mkdtempSync(join(tmpdir(), "latex-visual-"));
  try {
    const out = join(folder, "run.jsonl");
    execFileSync(process.execPath, [join(here, "run.mjs"), "--checkout", process.env.SCIENT_DESKTOP, "--label", "t", "--commit", process.env.SCIENT_COMMIT ?? "test", "--collection", "constructed", "--limit", "12", "--out", out]);
    const s = summarize(readRun(out));
    assert.equal(s.compared, 12);
    assert.ok(s.words.all.outcomes[0].editable > 0);
    assert.ok(!readFileSync(out, "utf8").includes('"word"'));
  } finally { rmSync(folder, { recursive: true }); }
});
