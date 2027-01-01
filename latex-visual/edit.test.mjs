// Checks for the editing suite, with an invented editor whose faults are known. node --test latex-visual/edit.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { format, labels, summarize } from "./lib/editing.mjs";
import { edit, expected, flat, judge, part, printed, targets } from "./lib/edits.mjs";
import { longPaper } from "./lib/long.mjs";
import { trimmed, typists, visible } from "./lib/typists.mjs";

const names = "amber basil cedar daisy ember fennel garnet hazel indigo jasper kiwano lemon".split(" ");
const long = (k) => names.map((w, i) => `plain${w}${"abcdefgh"[k]} is then followed by common words`).join(" and ") + ".";
const paper = `\\documentclass{article}\n\\begin{document}\n\\section{Opening chapters}\n\n${[0, 1, 2, 3].map(long).join("\n\n")}\n\n\\begin{itemize}\n\\item Listed separately\n\\end{itemize}\n\n${[4, 5, 6].map(long).join("\n\n")}\n\\end{document}\n`;

/** An editor that works on the source directly. `fault` changes what one kind of edit does. */
function invented(fault = {}) {
  return (start) => {
    let source = start, shown = start;
    const past = [];
    const put = (at, length, text) => source.slice(0, at) + text + source.slice(at + length);
    const escape = (t) => t.replace(/[%&_#${}]/g, "\\$&").replace(/\^/g, "\\textasciicircum{}").replace(/~/g, "\\textasciitilde{}");
    const make = {
      type: (o) => put(o.at, 0, escape(o.text)), remove: (o) => put(o.at, o.length, ""), split: (o) => put(o.at, 0, "\n\n"),
      join: (o) => put(o.gap, o.at - o.gap, " "), bold: (o) => put(o.at, o.length, `\\textbf{${o.word}}`), plain: (o) => source.replace(`\\textbf{${o.word}}`, o.word),
    };
    return {
      source: () => source,
      attempt(op, judge) {
        const next = (fault[op.kind] ?? make[op.kind])(op, source, make);
        if (next === undefined) return { r: "refused" };
        past.push(source);
        if (!fault.stale) shown = next;
        source = next;
        return { r: judge(source), ms: 1 };
      },
      agrees: () => shown === source,
      undo(want) { while (source !== want && past.length) source = past.pop(); return source === want; },
    };
  };
}
const results = (fault) => edit(invented(fault), "a", paper);
const rs = (d, name) => d.ops.filter((o) => o.name === name).map((o) => o.r);

test("a perfect editor gets full marks, in single changes and in a sitting", () => {
  const d = results();
  assert.ok(d.ops.length >= 13);
  assert.deepEqual([...new Set(d.ops.map((o) => o.r))], ["done"]);
  assert.ok(d.ops.every((o) => (o.undo === true || o.name === "key") && (o.back === undefined || o.back === "done")));
  assert.equal(d.sitting.length, 12);
  assert.ok(d.sitting.every((s) => s.r === "done"));
  assert.equal(d.agrees, true);
  for (const name of ["type", "remove", "symbols", "rare", "split", "bold", "join", "in: heading", "in: list item"]) assert.ok(rs(d, name).length, name);
});
test("the places do not depend on the editor and repeat", () => {
  const strip = (t) => [t.ops, t.sitting];
  assert.deepEqual(strip(targets(paper, "a")), strip(targets(paper, "a")));
  assert.notDeepEqual(strip(targets(paper, "a")), strip(targets(paper, "b")));
});
test("faults are seen", () => {
  assert.ok(rs(results({ split: (o, s) => s.slice(0, o.at) + "\n" + s.slice(o.at) }), "split").every((r) => r === "altered"), "Enter that adds only a space");
  assert.ok(rs(results({ join: () => undefined }), "join").every((r) => r === "refused"));
  const raw = results({ type: (o, s) => s.slice(0, o.at) + o.text + s.slice(o.at) });
  assert.deepEqual([...new Set(rs(raw, "symbols")), ...new Set(rs(raw, "type"))], ["altered", "done"], "an unescaped % hides the rest of the line");
  const damage = results({ remove: (o, s, make) => make.remove(o).replace("Opening", "Opning") });
  assert.ok(rs(damage, "remove").every((r) => r === "altered"));
  assert.ok(damage.ops.filter((o) => o.name === "type").every((o) => o.back === "altered"));
  assert.equal(results({ stale: true }).agrees, false, "a page that is out of step with the source");
});
test("another spelling that prints the same is told apart from damage", () => {
  const first = (fault) => [...new Set(rs(results(fault), "type"))];
  assert.deepEqual(first({ type: (o, s, make) => make.type(o).replace("\\item Listed", "\\item\nListed") }), ["rewrote"]);
  assert.deepEqual(first({ type: (o, s, make) => make.type(o).replace("\n\n\\begin{itemize}", "\n\\begin{itemize}") }), ["altered"], "an empty line ends a paragraph");
  const same = (a, b) => flat(a) === flat(b);
  assert.ok(same("a -- b ``c''", "a – b “c”") && same("Erd\\H{o}s caf\\'{e}", "Erd\\H{o}s café") && same("\\footnote {x}", "\\footnote{x}"));
  assert.ok(!same("One % note\ntwo", "One % note two"), "a comment must not swallow the next line");
  assert.ok(!same("\\begin{verbatim}\na  b\n\\end{verbatim}", "\\begin{verbatim}\na b\n\\end{verbatim}"));
  assert.ok(!same("\\footnote{x}", "\\footnote x"));
});
test("a right change that also damages a comment is not right", () => {
  const s = "Alpha beta gamma. % note\nMore words.", op = { kind: "type", word: "beta", at: 10, text: " new", length: 4 };
  assert.equal(judge(s, op)("Alpha beta new gamma. % note\nMore words."), "done");
  assert.equal(judge(s, op)("Alpha beta new gamma. % note More words."), "altered");
});
test("taking Enter back must leave one paragraph", () => {
  const back = (join) => rs({ ops: results({ join }).ops.map((o) => ({ ...o, r: o.back })) }, "split");
  assert.ok(back((o, s) => s).every((r) => r === "altered"), "the empty line is still there");
  assert.ok(back((o, s) => s.slice(0, o.at).trimEnd() + s.slice(o.at)).every((r) => r === "altered"), "the two words became one");
});
test("paragraphs are joined only where their border is plain text", () => {
  const body = (x) => `\\begin{document}\n${x}\n\\end{document}\n`, joins = (x) => targets(body(x), "a").ops.filter((o) => o.kind === "join");
  const [one, two] = [long(0), long(1)];
  const s = body(`${one}\n\n${two}`), [j] = joins(`${one}\n\n${two}`);
  assert.equal(s.slice(j.at, j.at + j.first.length), "plainamberb");
  assert.ok(j.gap < j.at && s.slice(j.gap, j.at) === "\n\n");
  for (const border of ["\\par\n\n", " \\LaTeX\n\n", "% note\n\n"]) assert.equal(joins(one + border + two).length, 0, border);
});
test("places: table cells only inside a table, and a word to type that is new", () => {
  assert.equal(part({ env: ["table"] }), undefined);
  assert.equal(part({ env: ["table", "tabular"] }), "table cell");
  assert.equal(targets(paper.replace("common", "quizzical"), "a").typed, "wobbegong");
  const full = edit(invented(), "a", paper.replace("common words", "quizzical wobbegong zugzwangs bumfuzzle flibberty"));
  assert.ok(full.skipped && full.ops.length === 0);
});
test("two pages are equal when they show the same", () => {
  const show = (x) => JSON.stringify(trimmed(visible({ items: x }, /^(?:from|to)$/))), run = (text, more) => ({ kind: "run", math: false, text, ...more }), x = { kind: "math", tex: "x" };
  assert.equal(show([run("one "), run("two", { from: 3 })]), show([run("one two")]));
  assert.equal(show([run("one"), { kind: "symbol", text: "\n" }, run("two")]), show([run("one two")]));
  assert.notEqual(show([run("left "), x, run(" right")]), show([run("left"), x, run("right")]), "spaces beside a formula print");
  assert.notEqual(show([run("one", { bold: true }), run(" two")]), show([run("one two")]));
  for (const other of [{ level: 2 }, { level: 1, number: null }]) assert.notEqual(JSON.stringify(visible({ level: 1, number: "1", text: "A" }, /^id$/)), JSON.stringify(visible({ text: "A", number: "1", ...other }, /^id$/)));
});
test("a place lost to an earlier fault counts against the sitting", () => {
  const d = results({ remove: (o, s) => s.replace(/plain\w+ is/g, "gone is") });
  assert.equal(d.sitting.length, 12);
  assert.ok(d.sitting.some((s) => s.r === "lost"));
});
test("refusals after an Enter are counted apart", () => {
  const d = edit((source) => { const t = invented()(source), attempt = t.attempt; let entered = false; t.attempt = (op, judge) => (entered ? { r: "refused" } : ((entered = op.kind === "split"), attempt.call(t, op, judge))); return t; }, "a", paper);
  const { enter } = summarize([{ meta: { collection: "x", documents: 1 }, docs: new Map([["a", d]]) }]).sitting[0], at = d.sitting.findIndex((s) => s.name === "split");
  assert.ok(at >= 0 && at < 11);
  assert.deepEqual(enter, { before: [0, at], after: [11 - at, 11 - at], documents: [1, 1] });
});
test("what LaTeX prints", () => {
  assert.equal(printed(String.raw` 50\% \& a\_b \#1 \$5`), " 50% & a_b #1 $5");
  assert.equal(printed(String.raw`x\textasciicircum{}2 \{y\} \textasciitilde{}z`), "x^2 {y} ~z");
  assert.equal(printed("50% & more"), undefined);
  assert.equal(printed("$x$"), undefined);
});
test("bold is accepted in any of its usual forms, and only around the word", () => {
  const s = "One two three.", op = { word: "two", at: 4, length: 3 };
  for (const x of ["\\textbf{two}", "{\\bfseries two}", "{\\bf two}"]) assert.ok(expected.bold(s, op, `One ${x} three.`));
  assert.ok(!expected.bold(s, op, "One \\textbf{two three}."));
});
test("the report pairs two runs, and times only what both did right", () => {
  const run = (label, fault, ms) => { const d = results(fault); d.ops.forEach((o) => { if (o.ms) o.ms = ms; }); return { meta: { label, engine: label, commit: "0".repeat(40), date: "2027-01-01", collection: "x", documents: 1 }, docs: new Map([["a", d]]) }; };
  const a = run("one", {}, 2), b = run("two", { split: () => undefined }, 1), s = summarize([a, b]), band = s.speed[0];
  assert.equal(s.ops.split.lost, s.ops.split.n);
  assert.equal(s.ops.type.lost + s.ops.type.gained, 0);
  assert.equal(Object.values(s.enter.split).reduce((n, g) => n + g.n, 0), s.ops.split.n);
  assert.deepEqual(band.changes.key.map((x) => [x.n, x.median]), [[1, 2], [1, 1]], "a letter is timed apart from other changes");
  assert.deepEqual(band.changes.split, [undefined, undefined], "a refusal is not timed");
  assert.equal(s.sitting[0].right, 1);
  const text = format(s);
  for (const title of [labels.split, "Any change, with undo", "Page right at the end", "Not reached"]) assert.ok(text.includes(title), title);
  assert.ok(!/undefined|NaN/.test(text));
  // What the suite could not reach is no loss, and a rewrite is not exact.
  b.docs.get("a").ops.filter((o) => o.name === "type").forEach((o, i) => (o.r = ["unfound", "rewrote"][i]));
  assert.equal(summarize([a, b]).ops.type.lost, 1);
  b.docs.get("a").plan = "other";
  assert.throws(() => summarize([a, b]), /different documents or targets/);
});
test("the invented long paper grows with its pages and has a place to type on each", () => {
  const p = longPaper(20);
  assert.ok(longPaper(40).length > 1.9 * p.length);
  for (const k of [1, 10, 20]) assert.equal(p.split(`Marker${k}x`).length, 2);
});
test("Enter asks for an empty line in a paragraph that the browser edits as one, and for a line break elsewhere", () => {
  const text = "one two";
  const press = (block) => {
    let source = text;
    const put = (from, to, value) => { source = source.slice(0, from.caret) + value + source.slice(to.caret); return true; };
    const paper = { length: 1, revision: 1, subscribe() {}, actions: () => [], block: () => ({ fields: [{ text }], ...block }), replaceSelection: (_, from, to, value) => put(from, to, value), replace: () => false };
    const session = { paper, source: () => source, blockSource: () => ({ from: 0, to: text.length }), offsetOfPoint: () => ({ from: 0 }) };
    typists.scientex({ createScientexSession: () => session }, text).attempt({ kind: "split", at: 4 }, () => "done");
    return source;
  };
  assert.equal(press({ richParagraph: true }), "one \n\ntwo");
  assert.equal(press({}), "one \ntwo");
  assert.equal(press({ richParagraph: true, placeholder: true }), "one \ntwo");
});
