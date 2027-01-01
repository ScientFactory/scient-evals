// Reader-independent sampling of edit positions. Knows nothing about either editor.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { createHash } from "node:crypto";

const spaces = (s) => s.replace(/[^\n]/g, " ");
const literalEnv = "verbatim\\*?|Verbatim\\*?|BVerbatim|LVerbatim|lstlisting|minted|filecontents\\*?|comment";
// Names that start with \if but take their branches as arguments, so no \fi follows.
const noFi = /^(?:iff|ifthenelse|iftoggle|ifbool|ifblank|ifdef|ifundef|ifstr\w+|ifnumcomp|ifdimcomp|ifpackageloaded|IfFileExists)$/;
/** Blank what LaTeX does not read as text, and keep every other position: comments, literal code, \iffalse branches. */
export function mask(s) {
  const token = new RegExp(String.raw`%[^\n]*|\\verb(?![A-Za-z])\*?([^\s*]).*?\1|\\lstinline(?:\[[^\]\n]*\])?([^\sA-Za-z{\[*]).*?\2|\\begin\s*\{(${literalEnv})\}|\\(iffalse|iftrue)(?![A-Za-z@])|\\[A-Za-z@]+|\\[^]`, "g");
  let out = "", at = 0, m;
  const blank = (from, to) => { out += s.slice(at, from) + spaces(s.slice(from, to)); at = token.lastIndex = to; };
  while ((m = token.exec(s))) {
    const after = m.index + m[0].length;
    if (m[0][0] === "%" || m[1] || m[2]) blank(m.index, after);
    else if (m[3]) {
      const close = `\\end{${m[3]}}`, end = s.indexOf(close, after);
      if (end < 0) continue;
      if (m[3] === "comment") blank(m.index, end + close.length);
      else { blank(after, end); token.lastIndex = end + close.length; }
    } else if (m[4]) {
      const { other, fi } = branches(s, after);
      if (fi < 0) continue;
      if (m[4] === "iffalse") blank(m.index, other < 0 ? fi + 3 : other + 5);
      else if (other >= 0) { const rest = mask(s.slice(after, other)); out += s.slice(at, after) + rest; at = other; blank(other, fi + 3); }
    }
  }
  return out + s.slice(at);
}
/** The \else and \fi that belong to a conditional whose body starts at `from`. */
function branches(s, from) {
  const token = /%[^\n]*|\\(newif\s*\\if[A-Za-z@]*|if[A-Za-z@]*|else(?![A-Za-z@])|fi(?![A-Za-z@])|[A-Za-z@]+|[^])/g;
  token.lastIndex = from;
  let depth = 0, other = -1, m;
  while ((m = token.exec(s))) {
    const name = m[1];
    if (!name || name.startsWith("newif")) continue;
    if (name === "fi") { if (!depth--) return { other, fi: m.index }; }
    else if (name === "else") { if (!depth && other < 0) other = m.index; }
    else if (/^if/.test(name) && !noFi.test(name)) depth++;
  }
  return { other, fi: -1 };
}
/** Where the text starts and ends. LaTeX stops reading at the first \end{document}. `s` must be masked. */
export function bounds(s) {
  const begin = /\\begin\s*\{document\}/.exec(s);
  const from = begin ? begin.index + begin[0].length : 0;
  const end = s.indexOf("\\end{document}", from);
  return { begin: begin ? begin.index : 0, from, to: end < 0 ? s.length : end };
}
/** Same flattening for both sides: literal \input / \include of files that exist. */
export function assemble(path, depth = 0, root = dirname(path)) {
  const s = readFileSync(path, "latin1").includes("\u0000") ? "" : readText(path);
  if (depth > 6) return s;
  const clean = mask(s);
  let out = "", at = 0, files = 1;
  for (const m of clean.matchAll(/\\(?:input|include)\s*\{([^{}\\]+)\}/g)) {
    const base = resolve(root, m[1].trim());
    const hit = [base + ".tex", base].filter((p) => p.startsWith(resolve(root) + sep) && /\.(tex|ltx|tikz|pgf|bbl)$/i.test(p)).map((p) => stored(p, resolve(root))).find(Boolean);
    if (!hit) continue;
    let part = assemble(hit, depth + 1, root);
    // An included file that is a document of its own gives only its body, as the packages that allow this do.
    const own = mask(part);
    if (/\\begin\s*\{document\}/.test(own)) { const b = bounds(own); part = part.slice(b.from, b.to); }
    out += s.slice(at, m.index) + part;
    at = m.index + m[0].length;
    files++;
  }
  return out + s.slice(at);
}
/** The file at this path, in any letter case when none has this exact name. TeX finds those too, and macOS and Windows do not tell them apart, so every computer must read the same document. */
function stored(path, root) {
  if (existsSync(path)) return path;
  let at = root;
  for (const name of relative(root, path).split(sep)) {
    const found = existsSync(at) && readdirSync(at).sort().find((x) => x.toLowerCase() === name.toLowerCase());
    if (!found) return undefined;
    at = join(at, found);
  }
  return at;
}
function readText(p) {
  const b = readFileSync(p);
  const u = b.toString("utf8");
  return u.includes("\ufffd") ? b.toString("latin1") : u;
}
const keyArgs = /^(?:label|ref|eqref|pageref|cref|Cref|autoref|[cC]refrange|subref|cite\w*|[A-Za-z]*cite[pt]?|nocite|begin|end|includegraphics|graphicspath|url|href|input|include|bibliography\w*|usepackage|RequirePackage|bibitem|bibinfo|bibnamefont|bibfnamefont|hspace|vspace|color|textcolor|definecolor|newcommand|renewcommand|providecommand|def|DeclareMathOperator|newtheorem|setlength|addtolength|setcounter|addtocounter|hypersetup|pagestyle|thispagestyle|email|orcid\w*|ead|BibitemOpen|BibitemShut|Eprint|href@noop|newenvironment|tikzset|lstset|hyphenation|DOI|doi|ccsdesc|keywords|acm\w+|special|operatorname|mathrm|cline|cmidrule|multicolumn|multirow|resizebox|scalebox|rule|documentclass|svg\w*|epsfig|psfig|fontsize|selectlanguage|affiliation|address|institute|institution|affil|inst|fntext|cortext|pdfinfo|ensuremath|let|ifx|newcounter|refstepcounter|phantomsection|addcontentsline|markboth|counterwithin|numberwithin|theoremstyle|crefname|Crefname|creflabelformat|si|SI|unit|qty|num|ce|gls\w*|ac\w?|acrshort|acrfull|acrlong|newacronym)$/;
const mathEnv = /^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|subequations|dmath|IEEEeqnarray)\*?$/;
// Text commands. Inside mathematics, their argument is text again.
const textCmd = /^(?:text|mbox|hbox|textrm|textbf|textit|textsf|texttt|textnormal|intertext|tag)$/;
const skipEnv = /^(?:tikzpicture|tikzcd|pgfpicture|axis|verbatim\*?|lstlisting|minted|Verbatim|filecontents\*?|comment|picture|pspicture\*?|CCSXML|CJK\*?|asy|forest)$/;
// run.mjs --unicode sets UNICODE=1, which also samples Hebrew, Persian, accented and CJK words.
const U = process.env.UNICODE === "1";
const LETTER = U ? /[\p{L}\p{M}]/u : /[A-Za-z]/, WORD = U ? /^[\p{L}\p{M}]+/u : /^[A-Za-z]+/;
export function rng(seed) {
  let n = 0, buf = Buffer.alloc(0);
  return () => {
    if (n + 4 > buf.length) { buf = createHash("sha256").update(seed + ":" + (rng.k = (rng.k ?? 0) + 1)).digest(); n = 0; }
    const v = buf.readUInt32BE(n) / 2 ** 32; n += 4; return v;
  };
}
/** Walk the document once; return word and formula-character candidates with their construct. */
export function candidates(source) {
  const s = mask(source);
  const { begin: bodyFrom, to: bodyTo } = bounds(s);
  const words = [], maths = [], envs = [], cmds = [];
  let i = 0, math = null, lastCmd = null, mathId = -1;
  const mathStack = () => envs.some((e) => e.math);
  const open = (kind, at) => { math = { kind, at, depth: cmds.length }; mathId++; };
  const inText = () => { const from = math?.depth ?? envs.find((e) => e.math)?.depth; return from !== undefined && cmds.slice(from).some((x) => x && textCmd.test(x)); };
  while (i < bodyTo) {
    const c = s[i];
    if (c === "\\") {
      const m = /^\\([A-Za-z@]+)\*?/.exec(s.slice(i, i + 60));
      if (!m) {
        const two = s[i + 1];
        if (two === "[") open("display", i); else if (two === "(") open("inline", i);
        else if (two === "]" || two === ")") math = null;
        i += 2; lastCmd = null; continue;
      }
      if (m[1] === "begin" || m[1] === "end") {
        const e = /^\\(?:begin|end)\s*\{([^{}]*)\}/.exec(s.slice(i, i + 80));
        if (e) {
          if (m[1] === "begin") { const isM = mathEnv.test(e[1]); if (isM && !mathStack()) mathId++; envs.push({ name: e[1], math: isM, depth: cmds.length, skip: skipEnv.test(e[1]) }); }
          else { const k = envs.map((x) => x.name).lastIndexOf(e[1]); if (k >= 0) envs.length = k; }
          i += e[0].length; lastCmd = "begin";
          // tabular / figure arguments right after \begin are not text
          const a = /^\s*(?:\[[^\]]*\]|\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})/;
          if (m[1] === "begin" && /^(?:tabular|tabularx|tabu|array|longtable|minipage|wrapfigure|wraptable|threeparttable|adjustbox|multicols|thebibliography|subfigure|subtable)\*?$/.test(e[1])) { let g; while ((g = a.exec(s.slice(i, i + 400)))) i += g[0].length; }
          continue;
        }
      }
      i += m[0].length; lastCmd = m[1]; continue;
    }
    if (c === "$" && inText()) { i++; continue; } // $x$ inside \text{} of a formula belongs to that formula
    if (c === "$") {
      const dbl = s[i + 1] === "$";
      if (math) { const was = math; math = null; i += was.kind === "$$" && dbl ? 2 : 1; }
      else { open(dbl ? "$$" : "$", i); i += dbl ? 2 : 1; }
      lastCmd = null; continue;
    }
    if (c === "{") { cmds.push(lastCmd); lastCmd = null; i++; continue; }
    if (c === "}") { lastCmd = cmds.pop() ?? null; i++; continue; }
    if (c === "[" && lastCmd && !math) { // option of a command
      let d = 0, j = i; while (j < bodyTo && j < i + 400) { if (s[j] === "[" || s[j] === "{") d++; if (s[j] === "]" || s[j] === "}") { d--; if (!d) break; } j++; }
      if (s[j] === "]") { i = j + 1; continue; }
    }
    if (c === "\n" && s[i + 1] === "\n" && math?.kind === "$") math = null; // unbalanced; resync
    const inBody = i >= bodyFrom;
    const ctxCmd = cmds.filter(Boolean);
    const keyed = ctxCmd.some((x) => keyArgs.test(x));
    const skip = envs.some((e) => e.skip);
    const isMath = math || mathStack();
    if (LETTER.test(c) && !isMath) {
      const w = WORD.exec(s.slice(i, i + 60))[0];
      const meta = ctxCmd.some((x) => /^(title|author|thanks|abstract)$/.test(x));
      if (w.length >= 5 && w.length < 30 && !keyed && !skip && (inBody || meta) && s[i - 1] !== "\\" && s[i-1] !== "@")
        words.push({ at: i, word: w, env: envs.filter((e) => e.name !== "document").map((e) => e.name), cmd: ctxCmd.at(-1) ?? null, pre: !inBody });
      i += w.length; lastCmd = null; continue;
    }
    if (isMath && inBody && /[A-Za-z0-9]/.test(c) && !keyed && !skip && !inText())
      maths.push({ at: i, id: mathId, env: envs.filter((e) => e.name !== "document").map((e) => e.name), kind: math ? (math.kind === "$" || math.kind === "inline" ? "inline" : "display") : "display", cmd: ctxCmd.at(-1) ?? null });
    if (!/\s/.test(c)) lastCmd = null;
    i++;
  }
  return { words, maths, body: [bodyFrom, bodyTo] };
}
export function pick(source, id, nWords, nMath) {
  rng.k = 0;
  const r = rng(id);
  const c = candidates(source);
  const uniq = c.words.filter((w) => source.indexOf(w.word) === w.at && source.indexOf(w.word, w.at + 1) < 0);
  const take = (list, n) => { const a = list.slice(), out = []; while (a.length && out.length < n) out.push(a.splice(Math.floor(r() * a.length), 1)[0]); return out; };
  // one character per formula, so long displays do not dominate
  const byId = new Map(); for (const m of c.maths) (byId.get(m.id) ?? byId.set(m.id, []).get(m.id)).push(m);
  const forms = take([...byId.values()], nMath).map((l) => l[Math.floor(r() * l.length)]);
  return { words: take(uniq, nWords), maths: forms, counts: { words: c.words.length, uniq: uniq.length, formulas: byId.size }, body: c.body };
}
