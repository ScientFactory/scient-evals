// What a person does to a document, as changes to its source: where each change is made, what the source should
// become, and the worker that asks an editor to make it. Places and expectations come from the source alone.
import { createHash } from "node:crypto";
import { loadEngine } from "./load.mjs";
import { objects } from "./objects.mjs";
import { failure } from "./runner.mjs";
import { assemble, candidates, mask, rng } from "./sample.mjs";
import { typists } from "./typists.mjs";

const splice = (s, at, length, text) => s.slice(0, at) + text + s.slice(at + length);
const digest = (x) => createHash("sha256").update(x).digest("hex");
const symbols = "50% & a_b #1 $5", rare = "x^2 {y} ~z";
// A word to type that the document does not have yet.
const spare = ["quizzical", "wobbegong", "zugzwangs", "bumfuzzle", "flibberty"];

/** The text that a piece of LaTeX prints, for the characters that `symbols` and `rare` use. Undefined if it is markup. */
export function printed(tex) {
  const names = { asciicircum: "^", asciitilde: "~", backslash: "\\", underscore: "_", dollar: "$", braceleft: "{", braceright: "}" };
  const token = /\\([%&_#${}])|\\text(asciicircum|asciitilde|backslash|underscore|dollar|braceleft|braceright)(?:\{\}|(?![A-Za-z])\s?)|\\([\^~])\{\}|([^\\%&_#${}~^])/gy;
  let out = "", m;
  while (token.lastIndex < tex.length && (m = token.exec(tex))) out += m[1] ?? names[m[2]] ?? m[3] ?? m[4];
  return m === null ? undefined : out;
}
/** What stands between `from` and `to` after a change, if everything outside is as before. */
function between(before, after, from, to) {
  const tail = before.slice(to);
  return after.length >= from + tail.length && after.startsWith(before.slice(0, from)) && after.endsWith(tail) ? after.slice(from, after.length - tail.length) : undefined;
}
const back = (s, at, space) => { while (at > 0 && space.test(s[at - 1])) at--; return at; };
/** For each kind of change: is this new source what the change should give, and nothing else? */
export const expected = {
  type: (s, op, got) => printed(between(s, got, op.at, op.at) ?? "\\") === op.text,
  // Two spaces print as one, so either or both may go with the word.
  remove: (s, op, got) => /^[ \t]*$/.test(between(s, got, op.length > op.word.length ? back(s, op.at, /[ \t]/) : op.at, op.at + op.length) ?? "x"),
  // An empty line. A space beside it may go, because LaTeX ignores it there, and \noindent may carry on.
  split(s, op, got) {
    const now = between(s, got, back(s, op.at, /[ \t\n]/), op.at) ?? "";
    return /^(?:[ \t]*\r?\n[ \t]*\r?\n\s*|\s*\\par(?:\s+|\{\}))$/.test(op.noindent ? now.replace(/\\noindent\s*$/, "") : now);
  },
  join: (s, op, got) => /^[ \t]*(?:\r?\n)?[ \t]*$/.test(between(s, got, op.gap, op.at) ?? "x"),
  bold: (s, op, got) => [`\\textbf{${op.word}}`, `{\\bfseries ${op.word}}`, `{\\bf ${op.word}}`].includes(between(s, got, op.at, op.at + op.length)),
};

const marks = { "'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307" };
/** The source with every spelling that prints the same made equal: white space, dashes, quotes and accents. Comments
 * and literal code stay as they are, because a moved line break there can hide text. */
export function flat(s) {
  return s.replace(/(\\begin\s*\{((?:verbatim|Verbatim|lstlisting|minted|comment|filecontents)\*?)\}[^]*?\\end\s*\{\2\}|%[^\n]*(?:\n|$)|\\verb\*?([^\sA-Za-z*]).*?\3)|\\(['`^"~=.])\s*(?:\{([A-Za-z])\}|([A-Za-z]))|(\\[A-Za-z@]+)[ \t]+(?=\{)|(\\[^])|(\s+)|---?|``|''|'/g,
    (all, keep, _env, _verb, mark, x, y, command, escaped, space) => keep ?? (mark ? ((x ?? y) + marks[mark]).normalize("NFC") : command ?? escaped ?? (space ? (/\n[ \t\r]*\n/.test(space) ? "\u0001" : " ") : { "--": "–", "---": "—", "``": "“", "''": "”", "'": "’" }[all])))
    .replace(/\{([À-ɏ])\}/g, "$1").replace(/([{\u0001]) | (?=[}\u0001])/g, "$1");
}
/** "done": exactly the change. "rewrote": the change, and other source now has another spelling that prints the same.
 * "altered": anything else. */
export const judge = (source, op) => (got) => {
  if (expected[op.kind](source, op, got)) return "done";
  const start = back(source, op.at, /[ \t\n]/), want = {
    type: () => splice(source, op.at, 0, op.text.replace(/[%&_#${}]/g, "\\$&").replace(/\^/g, "\\textasciicircum{}").replace(/~/g, "\\textasciitilde{}")),
    remove: () => splice(source, op.at, op.length, ""), bold: () => splice(source, op.at, op.length, `\\textbf{${op.word}}`),
    split: () => splice(source, start, op.at - start, "\n\n"), join: () => splice(source, op.gap, op.at - op.gap, " "),
  }[op.kind]?.();
  return want !== undefined && flat(got) === flat(want) ? "rewrote" : "altered";
};

const headings = /^(?:part|chapter|(?:sub)*section|(?:sub)?paragraph)$/, statements = /^(?:theorem|lemma|proposition|corollary|definition|remark|example|claim|conjecture)$/;
/** The part of a document that holds a word, for the parts people edit most. */
export function part(w) {
  const env = w.env.at(-1);
  if (w.cmd === "title") return "title";
  if (w.cmd === "caption") return "caption";
  if (w.cmd === "footnote") return "footnote";
  if (headings.test(w.cmd)) return "heading";
  if (w.cmd) return /^(?:emph|textbf|textit)$/.test(w.cmd) ? "bold or italic text" : undefined;
  if (w.pre) return;
  if (!env) return "paragraph";
  if (statements.test(env)) return "theorem";
  return { itemize: "list item", enumerate: "list item", description: "list item", abstract: "abstract", tabular: "table cell", tabularx: "table cell", "tabular*": "table cell", longtable: "table cell", proof: "proof" }[env];
}
/** What a paragraph holds besides words, hardest first. Enter and joining depend on it. */
const holds = (text) => (/\\[A-Za-z]/.test(text.replace(/\$[^$]*\$/g, "")) ? "with commands" : /\S[ \t]*\r?\n\s*\S/.test(text) ? "with line breaks" : text.includes("$") ? "with formulas" : "words only");

/** Choose the places. `seed` makes the choice repeatable, and no editor has a say in it. */
export function targets(source, seed, steps = 12) {
  const typed = spare.find((w) => !source.includes(w));
  if (!typed) return { ops: [], sitting: [], make: {}, typed };
  rng.k = 0;
  const random = rng("edits:" + seed), draw = (list) => list.splice(Math.floor(random() * list.length), 1)[0];
  const clean = mask(source), once = candidates(source).words.filter((w) => source.indexOf(w.word) === w.at && source.indexOf(w.word, w.at + 1) < 0);
  const paragraphs = objects(source).filter((o) => o.kind === "prose paragraph").sort((a, b) => a.at - b.at), own = (w) => paragraphs.find((p) => w.at >= p.at && w.at < p.end);
  const text = (p) => source.slice(p.at, p.end), plain = once.filter((w) => part(w) === "paragraph" && own(w)), left = plain.slice();
  const word = (w) => ({ word: w.word, at: w.at, length: w.word.length });
  const level = (s) => { let d = 0; for (const c of s.replace(/\\[^]/g, "")) d += c === "{" ? 1 : c === "}" ? -1 : 0; return d === 0; };
  // Enter is pressed before a word that follows another word outside any group, so that the place has one meaning.
  const inner = (w) => { const p = own(w), before = source.slice(p.at, w.at); return before.length > 20 && /[a-z,] $/.test(before) && !/\\[A-Za-z@]+ $/.test(before) && level(before); };
  const make = {
    type: (w) => ({ kind: "type", ...word(w), at: w.at + w.word.length, offset: w.word.length, text: " " + typed }),
    // The space before the word goes with it, unless LaTeX needs it to end a command.
    remove(w) { const space = / $/.test(source.slice(0, w.at)) && !/\\[A-Za-z@]+ +$/.test(source.slice(0, w.at)); return { kind: "remove", ...word(w), at: w.at - space, offset: -space, length: w.word.length + space }; },
    split: (w) => (inner(w) ? { kind: "split", ...word(w), length: 0, noindent: /\\noindent\s*$/.test(source.slice(0, own(w).at)) || text(own(w)).startsWith("\\noindent"), group: holds(text(own(w))) } : undefined),
    bold: (w) => ({ kind: "bold", ...word(w) }),
    beside: (w) => (/(?:\$|\}) $/.test(source.slice(w.at - 2, w.at)) ? { kind: "type", ...word(w), offset: 0, text: typed + " " } : undefined),
  };
  make.key = (w) => ({ ...make.type(w), text: "k" });
  make.symbols = (w) => ({ ...make.type(w), text: " " + symbols });
  make.rare = (w) => ({ ...make.type(w), text: " " + rare });
  const ops = [];
  const add = (name, n) => { for (let i = 0, tries = 0; i < n && left.length && tries < 60; tries++) { const w = draw(left), op = make[name](w); if (op) { ops.push({ name, ...op }); i++; } else left.push(w); } };
  for (const name of ["type", "remove", "symbols", "split", "bold"]) add(name, 2);
  for (const name of ["key", "rare", "beside"]) add(name, 1);
  // Two paragraphs with only an empty line between them, whose border is plain text, and a word to find the second by.
  const pairs = paragraphs.flatMap((p, i) => {
    const before = paragraphs[i - 1], gap = before && source.slice(0, p.at).trimEnd().length, first = plain.find((w) => own(w) === p && w.at < p.at + 200);
    const good = before && first && gap <= before.end && gap > before.at && /^[ \t]*\r?\n[ \t]*\r?\n\s*$/.test(source.slice(gap, p.at)) && clean.slice(gap - 1, gap) === source[gap - 1] && /(?:^|[^\\A-Za-z@])[A-Za-z]*[a-z.,:;?!)]$/.test(source.slice(Math.max(before.at, gap - 40), gap)) && /^[A-Za-z]{2}/.test(source.slice(p.at));
    return good ? [{ name: "join", kind: "join", word: first.word, first: /^[A-Za-z]+/.exec(source.slice(p.at))[0], at: p.at, gap, length: 0, group: ["with commands", "with line breaks", "with formulas", "words only"].find((g) => holds(text(before)) === g || holds(text(p)) === g) }] : [];
  });
  for (let i = 0; i < 2 && pairs.length; i++) ops.push(draw(pairs));
  const places = {};
  for (const w of once) if (part(w)) (places[part(w)] ??= []).push(w);
  for (const [name, list] of Object.entries(places)) if (name !== "paragraph") ops.push({ name: "in: " + name, ...make.type(draw(list)) });
  // A sitting: many changes one after the other in the same open document.
  const rest = left.slice(), sitting = [];
  while (rest.length && sitting.length < steps) {
    const w = draw(rest), name = ["type", "type", "remove", "split", "bold", "symbols"][Math.floor(random() * 6)], op = make[name](w) ?? make.type(w);
    sitting.push({ name: op.kind === "split" || name !== "split" ? name : "type", from: w.at, ...op });
  }
  return { ops, sitting, typed };
}

/** The change that takes `op` back, and the source it must give. It is made by hand, as a person would, without the history. */
function reverse(source, op, after, typed) {
  const exact = (got) => (got === source ? "done" : "altered");
  if (op.kind === "type" && op.text === " " + typed) return [{ kind: "remove", word: typed, at: op.at, offset: -1, length: after.length - source.length }, exact];
  if (op.kind === "bold") return [{ kind: "plain", word: op.word, at: after.indexOf(op.word, op.at), length: op.length }, exact];
  if (op.kind === "split") {
    const from = back(source, op.at, /[ \t\n]/), at = after.indexOf(op.word, from);
    // The two words must stand apart again, in one paragraph.
    return [{ kind: "join", word: op.word, first: op.word, at, gap: back(after, at, /[ \t\n]/), length: 0 }, (got) => (/^[ \t]*(?:[ \t]|\r?\n)[ \t]*$/.test(between(source, got, from, op.at) ?? "") ? "done" : "altered")];
  }
  return [];
}

export function edit(open, id, source) {
  const began = performance.now();
  let typist = open(source);
  const openMs = performance.now() - began, { ops, sitting, typed } = targets(source, id);
  const results = ops.map((op) => {
    if (typist.source() !== source) typist = open(source);
    const got = typist.attempt(op, judge(source, op)), result = { name: op.name, at: op.at, ...(op.group ? { group: op.group } : {}), ...got };
    if (got.r !== "done") return result;
    if (op.name === "key") {
      // More letters at the same place. The first ones warm up the code, and the middle one of the rest counts.
      const times = [];
      for (let i = 1; i < 8; i++) {
        const now = typist.source(), next = typist.attempt({ ...op, at: op.at + i }, (s) => (s === splice(now, op.at + i, 0, "k") || s === splice(now, op.at, 0, "k") ? "done" : "altered"));
        if (next.r !== "done") return { ...result, r: next.r, ms: undefined };
        if (i > 2) times.push(next.ms);
      }
      return { ...result, ms: times.sort((a, b) => a - b)[times.length >> 1] };
    }
    const after = typist.source(), [opposite, check] = reverse(source, op, after, typed);
    if (typist.undo) { result.undo = typist.undo(source); typist = open(source); typist.attempt(op, judge(source, op)); }
    if (opposite) result.back = typist.attempt(opposite, check).r;
    return result;
  });
  // The sitting. Each change is judged against the source that the one before left.
  typist = open(source);
  const steps = sitting.map(({ from, ...op }) => {
    const now = typist.source(), at = now.indexOf(op.word);
    if (at < 0 || now.indexOf(op.word, at + 1) >= 0) return { name: op.name, r: "lost" };
    const moved = { ...op, at: op.at + at - from };
    return { name: op.name, ...typist.attempt(moved, judge(now, moved)) };
  });
  const round = (x) => { if (x.ms !== undefined) x.ms = +x.ms.toFixed(3); return x; };
  return {
    id, source: digest(source), plan: digest(JSON.stringify([ops, sitting])).slice(0, 16), chars: source.length, openMs: Math.round(openMs), skipped: typed ? undefined : true,
    ops: results.map(round), sitting: steps.map(round), agrees: typist.source() === source ? undefined : typist.agrees(),
  };
}

if (process.send) {
  const engine = await loadEngine(process.argv[2]);
  process.on("message", ({ id, path }) => {
    try { process.send(edit((s) => typists[engine.name](engine.api, s), id, assemble(path))); }
    catch (error) { process.send({ id, error: failure(error) }); }
  });
  process.send({ ready: engine.name });
}
