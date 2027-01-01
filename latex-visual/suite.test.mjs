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
import { adapters, judge, judgeCopy } from "./lib/engines.mjs";
import { objects } from "./lib/objects.mjs";
import { candidates, mask, pick } from "./lib/sample.mjs";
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

const r0 = String.raw;
const body = (text) => "\\begin{document}\n" + text + "\n\\end{document}";
const prose = "Water was collected in the morning and again after sunset, then stored in a cold dark cabinet for the whole week.";
const found = (text) => objects(body(text)).map((o) => [o.kind, body(text).slice(o.at, o.at + 5)]);

test("text that LaTeX skips is masked in place", () => {
  const r = String.raw;
  for (const [text, kept] of [
    [r`a % b`, "a    "], [r`a \\% b`, r`a \\   `], [r`5\% b`, r`5\% b`],
    [r`\begin{comment}$\end{comment}z`, " ".repeat(29) + "z"], [r`\begin{verbatim}%$\end{verbatim}`, r`\begin{verbatim}  \end{verbatim}`],
    [r`\verb|%$|z`, " ".repeat(9) + "z"], [r`\iffalse $ \ifx a \else b \fi c\else d\fi`, " ".repeat(37) + r`d\fi`], [r`\iftrue a\else $\fi b`, r`\iftrue a` + " ".repeat(10) + " b"],
    [r`\iffalse $\iff$ \fi z`, " ".repeat(20) + "z"],
  ]) { assert.equal(mask(text).trimEnd(), kept.trimEnd(), text); assert.equal(mask(text).length, text.length); }
  const c = candidates(body(r`\begin{comment} a $ b \end{comment} \section{Hidden heading} $n$ and \[ x \text{ if $y$ or } z \]`));
  assert.deepEqual(c.maths.map((m) => [m.kind, m.id]), [["inline", 0], ["display", 1], ["display", 1]]);
  assert.ok(c.words.some((w) => w.word === "heading"));
});

test("a paragraph starts at its own text", () => {
  for (const text of [r0`\section{One}` + prose, r0`\chapter[short]{One}\label{c}` + "\n% note\n" + prose, r0`\maketitle` + "\n" + prose])
    assert.ok(found(text).some(([k, t]) => k === "prose paragraph" && t === "Water"), text);
  assert.equal(found(prose + "\n% a comment is not a break\n" + prose).length, 1);
  assert.equal(found(prose + "\n\n" + prose).length, 2);
});

test("each display equation counts once", () => {
  assert.deepEqual(found("$$x=1$$"), [["display math", "$$x=1"]]);
  assert.deepEqual(found(r0`a \\[2mm] b \$\$ c $a$$b$ d`), []);
  assert.equal(found(r0`\[ \begin{gathered} \begin{cases} a \end{cases} \end{gathered} \] $\begin{matrix} a \end{matrix}$`).length, 1);
});

test("a placeholder is not counted as a drawn formula", () => {
  const text = "A $b$ and $c$.";
  const fields = [["A ", 0, 0], [" and ", 5, 3], ["c", 11, 9]].map(([t, source, from]) => ({ text: t, source, from }));
  const api = (chip) => ({ createScientexSession: () => ({
    paper: { length: 1, block: () => ({ tree: { items: [...fields.map((f) => ({ text: f.text, from: f.from, to: f.from + f.text.length })), { text: chip ? "\u2b1a" : "b", chip, from: 2, to: 3 }, { text: "\u2b1a", chip: true, from: 11, to: 12 }] }, fields }), replace: () => false },
    blockSource: () => ({ from: 0, to: text.length }), offsetOfPoint: ({ field }) => ({ from: fields[field].source }), source: () => text }) });
  assert.equal(adapters.scientex(api(true), text).math({ at: 3 }).seen, "boxed");
  assert.equal(adapters.scientex(api(false), text).math({ at: 3 }).seen, "shown");
});

test("an edit is exact, local or altered", () => {
  assert.equal(judge("abcdefghijkl", "abcdefqghijkl", 6, "q"), "exact");
  assert.equal(judge("abcdefghijkl", "abcde{fq}ghijkl", 6, "q"), "local");
  assert.equal(judge("abcdefghijkl", "Xbcdefqghijkl", 6, "q"), "altered");
  // Nothing typed, a letter lost, another letter typed, braces left open
  for (const got of ["abcdefghijkl", "abcdfqghijkl", "abcdefzghijkl", "abcdef{qghijkl"]) assert.equal(judge("abcdefghijkl", got, 6, "q"), "altered");
});

test("an exact edit of another copy is not damage", () => {
  const text = "$x$ and $x$ and more";
  assert.equal(judgeCopy(text, "$x$ and $x7$ and more", 2, "7", 2, 1), "elsewhere");
  assert.equal(judgeCopy(text, "$x7$ and $x$ and more", 2, "7", 2, 1), "exact");
  assert.equal(judgeCopy(text, "$x$ and $x7$ and mor", 2, "7", 2, 1), "altered");
  assert.equal(judgeCopy("$x$ and $y$", "$x$ and $y7$", 2, "7", 2, 1), "altered");
  // An editor that holds the formula twice. Each copy is asked for, and that copy must be the one changed.
  const source = body(text), from = source.indexOf("$"), to = from + text.length;
  const math = (tex) => ({ type: "inlineMath", attrs: { tex } });
  const node = { type: "paragraph", content: [math("x"), { type: "text", text: " and " }, math("x"), { type: "text", text: " and more" }] };
  const api = {
    projectLatexVisualDocument: () => ({ content: { content: [node] }, blocks: [{ from, to, source: text, node }] }),
    applyLatexVisualDocumentChange: (_, __, content) => ({ source: source.slice(0, from) + content.content[0].content.map((n) => n.text ?? "$" + n.attrs.tex + "$").join("") + source.slice(to) }),
  };
  for (const at of [from + 1, source.lastIndexOf("$x") + 1]) assert.equal(adapters.tiptap(api, source).math({ at, kind: "inline" }).r, "exact");
});

test("csv fields may hold commas and quotes", () => {
  assert.deepEqual(parseCsv('\ufeffa,b,c\r\n1,"x, ""y""",\r\n'), [{ a: "1", b: 'x, "y"', c: "" }]);
});

test("every listed collection has unique cases", () => {
  for (const [name, count] of [["constructed", 150], ["papers-1000", 1000]]) {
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
  assert.throws(() => summarize(run("a", doc("exact", "shown", { source: "1" })), run("b", doc("exact", "shown", { source: "2" }))), /document changed/);
  assert.throws(() => summarize(a, run("b", doc("exact", "shown", { objects: [{ at: 9, kind: "table", state: "shown" }] }))), /different targets/);
  const other = run("b", doc("exact", "shown"));
  other.docs = new Map([["q", other.docs.get("p")]]);
  assert.throws(() => summarize(a, other), /Only one of the runs/);
});

test("an unknown outcome is neither gained nor lost", () => {
  const g = summarize(run("a", doc("exact", "shown")), run("b", doc("exact", "unknown"))).objects.figure;
  assert.deepEqual([g.gained, g.lost], [0, 0]);
});

test("a failed document is reported and left out of both sides", () => {
  const s = summarize(run("a", doc("exact", "shown")), run("b", { id: "p", error: "boom" }));
  assert.deepEqual([s.compared, s.failed], [0, [[], ["p"]]]);
});

test("the runner explains what is missing", () => {
  const go = (...args) => spawnSync(process.execPath, [join(here, "run.mjs"), ...args], { encoding: "utf8" });
  assert.match(go().stderr, /Usage/);
  assert.match(go("--checkout", here, "--label", "x", "--collection", "constructed", "--commit", "0123abc").stderr, /No LaTeX Visual engine/);
  assert.match(go("--checkout", here, "--label", "x", "--collection", "constructed", "--commit", "my branch").stderr, /must be a commit hash/);
  assert.match(go("--checkout", here, "--label", "x", "--collection", "../elsewhere").stderr, /--collection may hold/);
  assert.match(go("--checkout", here, "--label", "x", "--corpus", join(here, "nowhere")).stderr, /not on this computer/);
});

test("a real editor can be measured", { skip: !process.env.SCIENT_DESKTOP }, () => {
  const folder = mkdtempSync(join(tmpdir(), "latex-visual-"));
  try {
    const out = join(folder, "run.jsonl");
    execFileSync(process.execPath, [join(here, "run.mjs"), "--checkout", process.env.SCIENT_DESKTOP, "--label", "t", "--commit", process.env.SCIENT_COMMIT ?? "0".repeat(40), "--collection", "constructed", "--limit", "12", "--out", out]);
    const s = summarize(readRun(out));
    assert.equal(s.compared, 12);
    assert.ok(s.words.all.outcomes[0].editable > 0);
    assert.ok(!readFileSync(out, "utf8").includes('"word"'));
  } finally { rmSync(folder, { recursive: true }); }
});
