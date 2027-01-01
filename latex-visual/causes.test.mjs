// Offline: node --test latex-visual/causes.test.mjs
// An invented editor with known faults stands in for the real one, so the right answer is known.
import assert from "node:assert/strict";
import test from "node:test";
import { changes, definitions, form, apply, moved, statements } from "./lib/causes.mjs";
import { diagnose } from "./lib/diagnose.mjs";
import { features as featuresOf } from "./lib/features.mjs";
import { categories, averages, resample } from "./lib/groups.mjs";
import { hasTitle, objects } from "./lib/objects.mjs";
import { formatCauses, summarizeCauses } from "./lib/rank.mjs";
import { failure } from "./lib/runner.mjs";
import { bounds, mask } from "./lib/sample.mjs";

const r = String.raw;
/** An editor that boxes an object when `fault(object's source, everything before it)` says so. */
const editor = (fault, title = () => true) => (source) => {
  const all = objects(source), state = (o) => (fault(source.slice(o.at, o.end ?? o.at + 60), source.slice(0, o.at)) ? "boxed" : "shown");
  return {
    blocks: all.map((o) => ({ from: o.at, to: o.end ?? o.at + 60, state: state(o) })), title: title(source) ? "shown" : "boxed",
    object: (o) => { const x = all.find((y) => y.at === o.at || (o.at > y.at && o.at < (y.end ?? 0))); return x ? state(x) : "missing"; },
    reason: () => "reading: a command or option",
  };
};
const paper = (body, head = "") => r`\documentclass{article}` + `\n${head}\n\\begin{document}\n${body}\n\\end{document}\n`;
const causesOf = (fault, source, title) => diagnose(editor(fault, title), source, () => true).causes;

test("definitions are read in every form, and described without their name", () => {
  const s = mask(r`\newcommand{\aa}{x}\newcommand\bb[2][d]{#1#2}\def\cc#1{#1}\def\dd(#1){#1}\let\ee=\alpha\DeclareMathOperator*{\ff}{ff}\newtheorem{thm}{Theorem}\newenvironment{gg}[1]{a}{b} % \newcommand{\hidden}{x}`);
  assert.deepEqual(definitions(s).map((d) => [d.name, d.args, form(d)]), [
    ["aa", 0, r`author's command made with \newcommand, no arguments`], ["bb", 2, r`author's command made with \newcommand, an optional argument`],
    ["cc", 1, r`author's command made with \def, arguments`], ["dd", 1, r`author's command made with \def, delimited arguments`],
    ["ee", 0, r`author's command made with \let`], ["ff", 0, r`author's command made with \DeclareMathOperator`],
    ["thm", 0, "author's theorem"], ["gg", 1, "author's environment with arguments"],
  ]);
});

test("a change takes away one feature and keeps the content", () => {
  const change = (text, feature, head = "") => {
    const s = mask(head + text), c = changes(s, head.length, s.length, definitions(s), () => true).find((x) => x.feature === feature);
    return [apply(s, c.edits).slice(head.length).replace(/\s+/g, " ").trim(), c.keeps];
  };
  assert.deepEqual(change(r`\begin{figure}[h]\vspace{2mm}\includegraphics[width=3cm,scale=2]{a}\end{figure}`, r`\vspace`), [r`\begin{figure}[h]\includegraphics[width=3cm,scale=2]{a}\end{figure}`, true]);
  assert.deepEqual(change(r`\includegraphics[width=3cm,scale=2]{a}`, r`\includegraphics[scale]`), [r`\includegraphics[width=3cm]{a}`, true]);
  assert.deepEqual(change(r`\resizebox{3cm}{!}{\begin{tabular}{l}a\end{tabular}}`, r`\resizebox`), [r`\begin{tabular}{l}a\end{tabular}`, true]);
  assert.deepEqual(change(r`$\v{a}^\half$`, r`author's command made with \newcommand, arguments`, r`\newcommand{\v}[1]{\mathbf{#1}}\newcommand{\half}{1/2}`), ["${\\mathbf{a}}^\\half$", true]);
  assert.deepEqual(change(r`$a~b$`, "~ in mathematics"), ["$a b$", true]);
  assert.deepEqual(change(r`\begin{figure}\includegraphics{a}\includegraphics{b}\end{figure}`, "several images in one figure"), [r`\begin{figure}\includegraphics{a}\end{figure}`, false]);
});

test("positions follow an edit", () => {
  const edits = [[2, 5, "x"], [8, 8, "yy"]];
  assert.equal(apply("0123456789", edits), "01x567yy89");
  assert.deepEqual([0, 3, 5, 9].map((at) => moved(at, edits)), [0, 2, 3, 9]);
});

test("each package in a list can be taken away by itself", () => {
  const s = r`\documentclass[a4paper]{book}\usepackage{amsmath, tikz}\begin{document}`;
  const found = statements(s, s.indexOf(r`\begin`), s.length);
  assert.deepEqual(found.map((x) => x.className ?? x.package), ["book", "amsmath", "tikz"]);
  assert.equal(apply(s, [[found[1].from, found[1].to, ""]]), r`\documentclass[a4paper]{book}\usepackage{ tikz}\begin{document}`);
});

test("a cause inside the part is confirmed in the whole document", () => {
  const source = paper(r`\begin{figure}\vspace{1mm}\centering\includegraphics{a.png}\caption{One}\end{figure}` + "\n\n" + r`\begin{figure}\centering\includegraphics{b.png}\caption{Two}\end{figure}`);
  const [c, ...rest] = causesOf((text) => text.includes(r`\vspace`), source);
  assert.equal(rest.length, 0);
  assert.deepEqual(c.fixes.map((f) => [f.level, f.feature]), [["inside", r`\vspace`]]);
  assert.deepEqual(c.blockers, [r`\vspace`]);
});

test("a cause earlier in the document is found among many statements", () => {
  const head = Array.from({ length: 20 }, (_, i) => "\\usepackage{p" + String.fromCharCode(97 + i) + "}").join("\n");
  const [c] = causesOf((_, before) => /\{pm\}/.test(before), paper(r`\begin{equation} a \end{equation}`, head));
  assert.deepEqual(c.fixes.map((f) => [f.level, f.feature]), [["earlier", "package pm"]]);
});

test("two faults in one part are reported together and each as suspected", () => {
  const [c] = causesOf((text) => /\\vspace|\\hfill/.test(text), paper(r`\begin{figure}\vspace{1mm}\includegraphics{a.png}\hfill\caption{One}\end{figure}`));
  assert.deepEqual([c.fixes.length, c.several, c.blockers.sort()], [0, [r`\hfill`, r`\vspace`], [r`\hfill`, r`\vspace`]]);
});

test("a command is not blamed for what its argument holds", () => {
  const [c] = causesOf((text) => text.includes("~"), paper(r`\begin{equation} \sqrt{a~b} + ~ \hat{a~b} \end{equation}`));
  assert.deepEqual(c.blockers, ["~ in mathematics"]);
});

test("an object that the editor never draws is named as such", () => {
  const [c] = causesOf((text) => text.startsWith(r`\begin{description}`), paper(r`\begin{description}\item[One] two\end{description}`));
  assert.deepEqual(c.blockers, ["{description}, in any form"]);
});

test("what cannot be explained is left unexplained", () => {
  const [c] = causesOf((text) => text.length > 300, paper(r`\begin{equation} ` + "a + ".repeat(100) + r`b \end{equation}`));
  assert.deepEqual([c.fixes, c.several, c.blockers], [[], undefined, []]);
});

test("a title block names the part that is at fault", () => {
  const source = paper(r`\maketitle` + "\n\nText", r`\title{A $x$ title}\author{One}\author{Two}\date{May}`);
  const [c] = causesOf(() => false, source, (s) => !/\\title\{[^}]*\$/.test(s));
  assert.equal(c.kind, "title block");
  assert.ok(c.fixes.some((f) => f.feature === r`mathematics in \title`));
  assert.ok(c.blockers.includes(r`mathematics in \title`));
});

test("names that are not public are never stored", () => {
  const d = diagnose(editor((text) => /secret/.test(text)), paper(r`\begin{figure}\secretcommand{a}\begin{secretenv}b\end{secretenv}\includegraphics{secretfile.png}\end{figure}`, r`\usepackage{secretpackage}\newcommand{\secretmacro}{x}`), (x) => !/secret/.test(x));
  assert.ok(d.causes.length);
  assert.ok(!JSON.stringify(d).includes("secret"));
});

test("causes are ranked by documents, and a confirmed example comes first", () => {
  const cause = (at, fixes, blockers, more = {}) => ({ at, kind: "figure", items: 1, chars: 50, reason: "x", alone: true, tried: 1, fixes, blockers, ...more });
  const fix = (feature) => ({ level: "inside", feature, to: "shown", keeps: true });
  const doc = (id, ...causes) => ({ id, objects: 9, boxed: causes.length, parts: causes.length, opens: 1, gains: { "inside|A": { opened: 2, closed: 1 } }, uses: ["A", "B"], causes });
  const s = summarizeCauses([doc("p", cause(1, [], ["A"], { chars: 5 }), cause(2, [fix("A")], ["A"]), cause(3, [fix("A")], ["A"])), doc("q", cause(1, [], ["A"])), doc("r", cause(1, [], ["B"])), doc("s", cause(1, [], [])), { id: "t", error: "x" }]);
  const a = s.causes[0];
  assert.deepEqual([a.feature, a.documents, a.confirmed, a.using, a.opened, a.closed, a.example], ["A", 2, 1, 4, 2, 1, "p@2"]);
  assert.deepEqual([s.totals.confirmed, s.totals.suspected, s.totals.unexplained, s.failed], [2, 3, 1, ["t"]]);
  assert.match(formatCauses({ label: "l", collection: "c", engine: "e", commit: "0123", date: "d" }, s), /\| A \| 2 \| 1 \|  \| 2 \| 4 \|/);
});

test("the text ends at the first end of the document", () => {
  const s = r`\begin{document}a\end{document}b\end{document}`, b = bounds(s);
  assert.equal(s.slice(b.from, b.to), "a");
  assert.equal(hasTitle(r`\title{A}\begin{document}x\end{document}\maketitle`), false);
  assert.equal(hasTitle(r`\title{A}\begin{document}\maketitle\end{document}`), true);
  assert.equal(hasTitle(r`\begin{document}\begin{frontmatter}\title{A}\end{frontmatter}\end{document}`), true);
});

test("features describe the text, and ignore definitions that it never uses", () => {
  const f = featuresOf(paper(r`Text \used{a} \input{gone}`, r`\newcommand{\used}[1]{#1}\newcommand{\unused}{x}`).replace("{article}", "[twocolumn]{article}"));
  assert.deepEqual([f.commands, f.withArguments, f.columns, f.unresolved], [1, true, 2, true]);
});

test("each document counts once, and the range is repeatable", () => {
  const d = (word, n) => ({ words: Array.from({ length: n }, () => ({ r: word })), formulas: [], objects: [{ state: "unknown" }, { state: "shown" }], features: { length: 10, commands: 0, columns: 1 } });
  const a = { docs: new Map([["p", d("exact", 1)], ["q", d("nofield", 99)]]) }, ids = ["p", "q"];
  const scores = Object.fromEntries(ids.map((id) => [id, averages([a.docs.get(id)])]));
  const all = categories(ids, scores, a, { p: { family: "math" }, q: { family: "cs" } });
  assert.equal(all.All[0].words.runs[0].mean, 50);
  assert.equal(all.All[0].objects.runs[0].mean, 100);
  assert.equal(all.All[0].formulas.runs[0], null);
  assert.deepEqual(all.Field.map((g) => [g.name, g.documents]), [["cs", 1], ["math", 1]]);
  assert.deepEqual(resample([1, 2, 3, null], "s"), resample([1, 2, 3, null], "s"));
  const x = resample(Array.from({ length: 100 }, (_, i) => (i % 2) * 100), "s");
  assert.ok(x.low > 35 && x.low < 45 && x.high > 55 && x.high < 65, JSON.stringify(x));
});

// Each of these was a wrong answer that a review found.
const features = (c) => [...new Set([...c.fixes.map((f) => f.feature), ...(c.blockers ?? [])])].sort();

test("an edit that removes the object itself does not count as drawing it", () => {
  // The theorem is boxed after the words in front of it, and is drawn by itself.
  const fault = (text, before) => text.startsWith(r`\begin{thm}`) && /word $/.test(before);
  const [c] = causesOf(fault, paper(r`A word \begin{thm} Some text. \end{thm}`, r`\newtheorem{thm}{Theorem}`));
  assert.ok(!c.fixes.some((f) => /theorem/.test(f.feature)), JSON.stringify(c.fixes));
});

test("a bracket in a formula is not an option", () => {
  const [c] = causesOf((text) => text.includes("~"), paper(r`\begin{equation} \sin[x~y] + \alpha[1~2] \end{equation}`));
  assert.deepEqual(features(c), ["~ in mathematics"]);
});

test("a command without braces is tried with its arguments", () => {
  const [c] = causesOf((text) => text.includes("~") || /\\(?:frac|hat)\s*(?:$|y)/.test(text), paper(r`\begin{equation} \frac12 + \hat x + a~b \end{equation}`));
  assert.deepEqual(features(c), ["~ in mathematics"]);
});

test("a length is not text beside the figure", () => {
  const [c] = causesOf((text) => /\\vspace|words/.test(text), paper(r`\begin{figure}\vspace{2mm}\includegraphics{a.png}\caption{One}\end{figure}`));
  assert.deepEqual(features(c), [r`\vspace`]);
});

test("only the statement that matters is named, and only what each part needs", () => {
  const line = r`\global\def\mycmd{X} \catcode124=13`, fault = (text, before) => before.includes("catcode") || (text.includes("{lemma}") && before.includes(r`\usepackage{soul}`));
  const list = causesOf(fault, paper(r`\begin{lemma} One. \end{lemma}` + "\n\n" + r`\begin{equation} a \end{equation}`, line + "\n" + r`\usepackage{soul}\newtheorem{lemma}{Lemma}`));
  const equation = list.find((c) => c.kind === "display math"), lemma = list.find((c) => c.kind === "theorem-like");
  assert.deepEqual(equation.fixes.map((f) => [f.level, f.feature]), [["earlier", r`\catcode`]]);
  assert.deepEqual([lemma.fixes.length, lemma.several], [0, [r`\catcode (earlier)`, "package soul (earlier)"]]);
});

test("a command means what the last definition before it says", () => {
  const source = (after) => paper(r`\begin{equation} x + \foo*y \end{equation}`, r`\newcommand{\foo}{A}`) + after;
  for (const after of ["", r`\renewcommand{\foo}{a~b}`]) {
    const s = mask(source(after)), at = s.indexOf(r`\begin{equation}`), c = changes(s, at, s.indexOf(r`\end{equation}`), definitions(s), () => true).find((x) => /author/.test(x.feature));
    assert.match(apply(s, c.edits), /x \+ \{A\}\*y/);
  }
  assert.equal(featuresOf(paper(r`\newcommand{\foo}{A} Text`)).commands, 0);
});

test("a title in the text is confirmed like one before it", () => {
  const block = r`\title{A title}\author{One}\author{Two}`, title = (s) => (s.match(/\\author/g) ?? []).length < 2;
  for (const source of [paper(block + "\n" + r`\maketitle` + "\n\nText"), paper(r`\maketitle` + "\n\nText", block)])
    assert.ok(causesOf(() => false, source, title)[0].fixes.some((f) => f.feature === r`more than one \author`));
});

test("no name of the document's own is stored, however it is declared", () => {
  const source = paper(r`\begin{equation} \privatemacro \end{equation} \begin{lemma} x \end{lemma}`, r`\newcommand{\DeclarePairedDelimiterPrivateMarker}[2]{\newcommand{#1}{#2}}\DeclarePairedDelimiterPrivateMarker{\privatemacro}{x}\newtheorem{lemma}{PrivateLemma}`);
  const stored = JSON.stringify(diagnose(editor((text) => /private|lemma/.test(text)), source, (x) => !/private/i.test(x)));
  assert.ok(!/private|lemma/i.test(stored), stored);
  const error = new Error("PrivateMarker:12:34"), odd = new Error("x"); odd.stack = "Error: x\n    at run (/a/b/editor.ts:7:1)"; odd.name = "PrivateName";
  assert.ok(!/Private/.test(failure(error)));
  assert.equal(failure(odd), "Error in editor.ts:7");
});

test("a feature is counted wherever the document has it", () => {
  const d = diagnose(editor(() => false), paper(r`\vspace{1mm}` + "\n\n" + r`\begin{figure}\includegraphics{a.png}\end{figure}`, r`\usepackage{soul}`), () => true);
  assert.ok(d.uses.includes(r`\vspace`) && d.uses.includes("package soul (earlier)") && d.uses.includes("{figure}, in any form"));
  assert.ok(!d.uses.some((x) => /inside another/.test(x)));
});

test("two runs are compared on what both could answer", () => {
  const objects = (...states) => ({ words: [], formulas: [], objects: states.map((state) => ({ state })) });
  assert.deepEqual(averages([objects("shown", "boxed"), objects("shown", "unknown")]).map((x) => x.objects), [100, 100]);
});
