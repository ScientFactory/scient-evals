// Find out why an editor boxes part of a document, by changing the source and asking the same editor again.
// A change counts only if it also works in the whole, otherwise unchanged document, and if the content stays.

/** End of the bracket that opens at `at`, or -1. `s` must be masked. */
export function closing(s, at) {
  const open = s[at], close = open === "{" ? "}" : "]";
  for (let i = at + 1, depth = 0; i < s.length; i++) {
    if (s[i] === "\\") i++;
    else if (s[i] === "{") depth++;
    else if (s[i] === "}" && depth) depth--;
    else if (s[i] === close && !depth) return i + 1;
    else if (s[i] === "}") return -1;
  }
  return -1;
}
const space = (s, at) => { while (/\s/.test(s[at] ?? "")) at++; return at; };
const standard = /^(?:newcommand|renewcommand|providecommand|DeclareRobustCommand|DeclareMathOperator|[gex]?def|let|newenvironment|renewenvironment|newtheorem|NewDocumentCommand|RenewDocumentCommand|DeclarePairedDelimiter(?:X|XPP)?)$/;

/** Commands and environments that the document defines: name, form, text and place. */
export function definitions(s) {
  const out = [];
  for (const m of s.matchAll(/\\([A-Za-z]+)\*?(?![A-Za-z@])/g)) {
    if (!standard.test(m[1])) continue;
    const word = m[1], env = /environment$|^newtheorem$/.test(word);
    let at = space(s, m.index + m[0].length);
    const named = env ? /^\{([^{}\\]+)\}/.exec(s.slice(at, at + 80)) : /^\{?\s*\\([A-Za-z@]+|[^A-Za-z])\s*\}?/.exec(s.slice(at, at + 80));
    if (!named) continue;
    at = space(s, at + named[0].length);
    const d = { name: named[1], env, word, from: m.index, args: 0, optional: false, delimited: false, body: null };
    if (word === "let") {
      const to = /^=?\s*(?:\\(?:[A-Za-z@]+|[^A-Za-z])|[^\s])/.exec(s.slice(at, at + 60));
      d.to = at + (to?.[0].length ?? 0);
    } else if (/def$/.test(word)) {
      const open = s.indexOf("{", at);
      if (open < 0 || open - at > 200) continue;
      const head = s.slice(at, open);
      d.args = (head.match(/#\d/g) ?? []).length;
      d.delimited = head.replace(/#\d/g, "").trim() !== "";
      const end = closing(s, open);
      if (end < 0) continue;
      d.body = s.slice(open + 1, end - 1); d.to = end;
    } else {
      for (let k = 0; s[at] === "[" && k < 2; k++) {
        const end = closing(s, at);
        if (end < 0) break;
        if (k) { d.optional = true; d.default = s.slice(at + 1, end - 1); } else d.args = +s.slice(at + 1, end - 1) || 0;
        at = space(s, end);
      }
      let end = at;
      const groups = [];
      for (let k = 0; k < (env || /Document|Paired/.test(word) ? 2 : 1) && s[at] === "{"; k++) {
        end = closing(s, at);
        if (end < 0) break;
        groups.push(s.slice(at + 1, end - 1));
        at = space(s, end);
      }
      if (end < 0) continue;
      if (/Document/.test(word)) d.args = (groups.shift() ?? "").replace(/\{[^{}]*\}/g, "").replace(/[^mrRoOdDstegGv]/g, "").length;
      if (/Paired/.test(word)) d.args = 1;
      d.body = groups[0] ?? null;
      d.to = end;
    }
    out.push(d);
  }
  return out;
}
/** What kind of definition it is. This describes an author's command without giving its name. */
export function form(d) {
  if (/theorem/.test(d.word)) return "author's theorem";
  if (d.env) return `author's environment${d.args ? " with arguments" : ""}`;
  if (d.word === "let") return "author's command made with \\let";
  if (/Operator/.test(d.word)) return "author's command made with \\DeclareMathOperator";
  if (/Document|Paired/.test(d.word)) return `author's command made with \\${d.word}${d.args || /Paired/.test(d.word) ? "" : ", no arguments"}`;
  const how = /def$/.test(d.word) ? "\\def" : "\\newcommand";
  return `author's command made with ${how}, ${d.delimited ? "delimited arguments" : d.optional ? "an optional argument" : d.args ? "arguments" : "no arguments"}`;
}

// Commands whose argument is not text on the page. Removing them removes the argument as well.
const silent = /^(?:label|tag|\w*ref|\w*cite\w*|nocite|vspace|hspace|color|setlength|addtolength|setcounter|addtocounter|input|index|thispagestyle|pagestyle|fontsize|captionsetup|phantom|vphantom|hphantom|linespread|renewcommand|addcontentsline|markboth|markright|hypersetup|graphicspath|bibliographystyle|special|hypertarget|phantomsection|arraystretch|tabcolsep|rule|stepcounter|refstepcounter|counterwithin|numberwithin|allowdisplaybreaks|enlargethispage)$/;
// How many settings stand before the argument that holds the content.
const settings = { resizebox: 2, scalebox: 1, adjustbox: 1, parbox: 1, textcolor: 1, colorbox: 1, rotatebox: 1, raisebox: 1, href: 1, multirow: 2, multicolumn: 2 };
// Commands that take arguments even without braces, as in \frac12 or \hat x.
const arity = { frac: 2, dfrac: 2, tfrac: 2, cfrac: 2, binom: 2, overset: 2, underset: 2, stackrel: 2 };
for (const x of "sqrt hat bar tilde vec dot ddot check breve acute grave mathring overline underline widehat widetilde overrightarrow overbrace underbrace mathbf mathrm mathcal mathbb mathfrak mathsf mathit mathtt mathscr boldsymbol bm pmb text textbf textit textrm textsf texttt textsc emph operatorname mbox hbox not slashed cancel ensuremath".split(" ")) arity[x] = 1;
const oneToken = /^(?:\\[A-Za-z@]+|\\.|[^\s{}$&])/;
// In mathematics a bracket after a command is usually part of the formula, as in \sin[x].
const mathOption = /^(?:sqrt|xrightarrow|xleftarrow|xleftrightarrow|tag|label)$/;
const spacing = /\\(?:[hv]space|vskip|hskip|kern|raisebox|setlength|addtolength|label|ref|eqref|cite\w*|color|rule|fontsize|renewcommand|setcounter|input|begin|end|includegraphics|epsfig|parbox|resizebox|scalebox|rotatebox|adjustbox)\*?(?![A-Za-z])(?:\s*(?:\[[^\]]*\]|\{[^{}]*\}))*/g;
/** Does this piece of source put words on the page? */
export const showsWords = (t) => /[A-Za-z]/.test(t.replace(spacing, " ").replace(/\\[A-Za-z@]+\*?/g, " ").replace(/-?[\d.]+\s*(?:pt|mm|cm|in|ex|em|mu|sp|bp|pc)(?![A-Za-z])/g, ""));
const smallTable = "\\begin{tabular}{ll} a & b \\\\ c & d \\end{tabular}";
// These carry the structure or the content itself, so they are never removed.
const structural = /^(?:begin|end|item|includegraphics|epsfig|psfig|caption|section|subsection|subsubsection|paragraph|subparagraph|chapter|part|bibitem|title|author|date|address|affiliation|affil|institute|email|keywords|documentclass|usepackage|maketitle)$/;
const dimension = /^\s*=?\s*-?\s*(?:\d*\.?\d+\s*(?:pt|mm|cm|in|ex|em|mu|sp|bp|pc)?|\\[A-Za-z]+)(?:\s*(?:plus|minus)\s*-?\d*\.?\d+\s*(?:pt|mm|cm|in|ex|em|fill?l?))*/;
const takesDimension = /^(?:kern|mkern|hskip|vskip|mskip|looseness|parindent|parskip|baselineskip|hsize|vsize|penalty|raise|lower|abovedisplayskip|belowdisplayskip|textwidth|columnwidth|tabcolsep|arraycolsep|itemsep|lineskip|linewidth|textheight|paperwidth|paperheight)$/;

/** Change `s` by [from, to, text] edits. */
export function apply(source, edits) {
  let out = "", at = 0;
  for (const [from, to, text] of edits.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    if (from < at) continue;
    out += source.slice(at, from) + text;
    at = to;
  }
  return out + source.slice(at);
}
/** Where a position lands after the same edits. */
export function moved(at, edits) {
  let shift = 0, last = 0;
  for (const [from, to, text] of edits.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    if (from < last) continue;
    if (to <= at) shift += text.length - (to - from);
    else if (from < at) return from + shift;
    last = to;
  }
  return at + shift;
}

/** Definitions by name. `at` is the place from which they are looked up. */
function meanings(defs) {
  const all = new Map();
  for (const d of defs) (all.get(d.name) ?? all.set(d.name, []).get(d.name)).push(d);
  return { at: 0, get(name) { return all.get(name)?.findLast((d) => d.from < this.at); }, has(name) { return this.get(name) !== undefined; } };
}

/** Single changes to the source in [from, to) that each take away one feature and keep the content.
 * `known(name)` says whether a command is public. */
export function changes(s, from, to, defs, known, kind) {
  // A command means what its last definition before this place says.
  const own = meanings(defs.filter((d) => !d.env && d.from < to)), ownEnv = meanings(defs.filter((d) => d.env && d.from < to));
  own.at = ownEnv.at = from;
  const places = new Map(defs.filter((d) => d.from >= from && d.from < to).map((d) => [d.from, d.to]));
  const found = new Map();
  const add = (feature, edit, keeps = true) => {
    const c = found.get(feature) ?? found.set(feature, { feature, edits: [], keeps }).get(feature);
    c.edits.push(edit);
    c.keeps &&= keeps;
  };
  const isMath = mathematics(s, from, to, own), isCaption = within(s, from, to, /\\caption\*?\s*(?:\[[^\]]*\]\s*)?\{/g);
  const cells = [...s.slice(from, to).matchAll(/\\begin\s*\{(tabular[x*]?|longtable|array)\}/g)].map((m) => [from + m.index, s.indexOf(`\\end{${m[1]}}`, from + m.index)]);
  const groups = [...s.slice(from, to).matchAll(/\\begin\s*\{((?:aligned|alignedat|gathered|split|array|d?cases)\*?)\}/g)].map((m) => [from + m.index, s.indexOf(`\\end{${m[1]}}`, from + m.index), m[1]]);
  /** Remember one or two instances of a feature, to try on a simple object. */
  const keep = (feature, at, text, place, plain) => {
    const c = found.get(feature), inside = /\\begin\{(tabular[x*]?)\}[^]*\\end\{\1\}/;
    if (/table|minipage|adjustbox|center|box/.test(feature)) text = text.replace(inside, smallTable);
    if (!place && kind === "table" && text.includes(smallTable)) place = "table";
    // What wraps an image takes its place. Beside it, it would be a second image.
    if (!place && kind === "figure" && /\\includegraphics/.test(text)) place = "image";
    if (!c || text.length > 400 || (c.probes ??= []).length >= 2) return;
    const math = isMath(at), cell = cells.some(([a, b]) => at > a && at < b);
    const key = place ?? (isCaption(at) ? (math ? "captionMath" : "caption") : cell ? (math ? "cellMath" : "cell") : math ? "math" : "text");
    if (!c.probes.some((x) => x[key] === text)) c.probes.push({ [key]: place ? text : " " + text + " ", ...(plain && plain !== text ? { plain: { [key]: place ? plain : " " + plain + " " } } : {}) });
  };
  /** Would an author's command still be correct LaTeX on its own, in the middle of a line? */
  const standsAlone = (d, depth = 0) => {
    const t = d.body ?? "";
    if (d.body === null || /\\(?:begin|end|item|hline|multicolumn|par|\\)(?![A-Za-z])|&/.test(t) || (t.match(/\\left(?![A-Za-z])/g)?.length ?? 0) !== (t.match(/\\right(?![A-Za-z])/g)?.length ?? 0) || (t.match(/\$/g)?.length ?? 0) % 2) return false;
    return depth > 4 || [...t.matchAll(/\\([A-Za-z@]+)/g)].every((m) => !own.has(m[1]) || own.get(m[1]) === d || standsAlone(own.get(m[1]), depth + 1));
  };
  /** Where the command that ends at `at` ends with its arguments, or -1 if they are not all here. */
  const complete = (name, at) => {
    if (!(name in arity)) return withArguments(at);
    let end = at, a = space(s, at);
    if (s[a] === "[") { const e = closing(s, a); if (e < 0) return -1; end = e; }
    for (let k = 0; k < arity[name]; k++) {
      a = space(s, end);
      if (s[a] === "{") { const e = closing(s, a); if (e < 0 || e > to) return -1; end = e; }
      else { const one = oneToken.exec(s.slice(a, Math.min(a + 60, to))); if (!one || (one[0].slice(1) in arity)) return -1; end = a + one[0].length; }
    }
    return end;
  };
  const withArguments = (at) => { let end = at; for (let k = 0; k < 4; k++) { const a = space(s, end); if (s[a] !== "{" && s[a] !== "[") break; if (s[a] === "[" && isMath(at)) break; const e = closing(s, a); if (e < 0 || e > to) break; end = e; } return end; };
  /** The same command with a letter for each argument, to tell a fault of the command from one in its arguments. */
  const plainArguments = (at, end, from = 0) => {
    let out = "", p = at, n = 0;
    while (p < end) {
      if (s[p] !== "{") { if (s[p] === "[") { const e = closing(s, p); if (e > 0 && e <= end) { out += s.slice(p, e); p = e; continue; } } out += s[p++]; continue; }
      const e = closing(s, p);
      if (e < 0 || e > end) return undefined;
      const held = s.slice(p, e);
      out += n++ < from ? held : /\\begin\{tabular/.test(held) ? `{${smallTable}}` : /\\includegraphics/.test(held) ? "{\\includegraphics{a.png}}" : "{z}"; p = e;
    }
    return out;
  };
  const label = (name) => (known(name) ? "\\" + name : "an uncommon command");
  /** The `n` arguments that follow `at` in `t`. The first may be optional. */
  const args = (t, at, d) => {
    const got = [];
    let p = at, n = d.args;
    if (d.optional) {
      const a = space(t, p), e = t[a] === "[" ? closing(t, a) : -1;
      got.push(e > 0 ? t.slice(a + 1, e - 1) : d.default);
      if (e > 0) p = e;
      n--;
    }
    for (let k = 0; k < n; k++) {
      const a = space(t, p);
      if (t[a] === "{") { const e = closing(t, a); if (e < 0) return null; got.push(t.slice(a + 1, e - 1)); p = e; }
      else { const one = /^(?:\\[A-Za-z@]+|\\.|[^\s{}])/.exec(t.slice(a, a + 60)); if (!one) return null; got.push(one[0]); p = a + one[0].length; }
    }
    return { got, end: p };
  };
  /** Write an author's command out, with those of the same form that it holds. */
  const expand = (t, d, at, depth = 0) => {
    if (d.body === null || d.delimited || /Paired|Document/.test(d.word)) return null;
    const a = args(t, at, d);
    if (!a) return null;
    const filled = d.body.replace(/#(\d)/g, (_, k) => a.got[k - 1] ?? "");
    // The braces keep a power or a font change in place. Around half an environment they would cut it in two.
    let text = /Operator/.test(d.word) ? `{\\operatorname{${d.body}}}` : /\\(?:begin|end)(?![A-Za-z])/.test(filled) ? filled + " " : `{${filled}}`;
    if (depth < 4) for (const m of [...text.matchAll(/\\([A-Za-z@]+)/g)].reverse()) {
      const inner = own.get(m[1]);
      if (!inner || inner === d || form(inner) !== form(d)) continue;
      const e = expand(text, inner, m.index + m[0].length, depth + 1);
      if (e) text = text.slice(0, m.index) + e.text + text.slice(e.end);
    }
    return { end: a.end, text };
  };
  const images = [];
  for (let i = from; i < to; i++) {
    own.at = ownEnv.at = i + 1;
    // A definition is not a use of what it defines.
    const declared = places.get(i);
    if (declared) { i = Math.min(declared, to) - 1; continue; }
    if (s[i] === "~") { const f = isMath(i) ? "~ in mathematics" : "~"; add(f, [i, i + 1, " "]); keep(f, i, "z~"); continue; }
    if (s[i] !== "\\") continue;
    const m = /^\\([A-Za-z@]+)(\*?)/.exec(s.slice(i, i + 80));
    if (!m) {
      if (s[i + 1] === "\\") { const o = /^\\\\\*?\s*\[[^\]\n]{0,30}\]/.exec(s.slice(i, i + 50)); if (o) { add("\\\\[…] (space after a line)", [i, i + o[0].length, "\\\\"]); if (isMath(i)) keep("\\\\[…] (space after a line)", i, o[0] + " z"); } }
      else if (/[,;:! >"'`^~=.%&#_{}|$-]/.test(s[i + 1] ?? "")) {
        // Spacing, accents and printed symbols. An accent keeps its letter.
        const c = s[i + 1], accent = /["'`^~=.]/.test(c) && !isMath(i), name = accent ? "an accent such as \\'e" : c === " " ? "\\␣ (a space)" : /[{}]/.test(c) ? "\\{ \\}" : "\\" + c;
        add(name, [i, i + 2, accent || /[,;:! >-]/.test(c) ? " ".repeat(accent ? 0 : 1) : ""]);
        keep(name, i, accent ? s.slice(i, i + 2) + (/^\s*(?:\{[^{}]*\}|\\?[A-Za-z])/.exec(s.slice(i + 2, i + 20))?.[0] ?? "") : /[{}]/.test(c) ? "\\{ z \\}" : "z" + s.slice(i, i + 2) + "z");
      }
      i++; continue;
    }
    const name = m[1], after = i + m[0].length - (m[2] && own.has(m[1]) ? 1 : 0);
    if (name === "begin" || name === "end") {
      const e = /^\\(?:begin|end)\s*\{([^{}]+)\}/.exec(s.slice(i, i + 120));
      if (!e) continue;
      const stop = i + e[0].length, d = ownEnv.get(e[1]), plain = e[1].replace(/\*$/, "");
      const shown = d ? form(d) : known("{" + e[1] + "}") ? `{${e[1]}}` : "an uncommon environment";
      if (name === "begin") {
        const open = space(s, stop);
        if (s[open] === "[") { const end = closing(s, open); if (end > 0 && end <= to) { add(`${shown} […] (its option)`, [open, end, ""]); if (i === from) keep(`${shown} […] (its option)`, i, s.slice(open, end), "option"); } }
        const close = s.indexOf(`\\end{${e[1]}}`, stop), end = close + e[1].length + 6;
        if (i > from && /^(?:tikzpicture|tikzcd|picture|pspicture|forest|axis|algorithmic|verbatim|lstlisting)$/.test(plain)) {
          if (close > 0 && close < to) { add(`${shown} inside another object`, [i, end, ""], false); keep(`${shown} inside another object`, i, `${s.slice(i, stop)}${plain === "tikzpicture" ? "\\draw (0,0) -- (1,1);" : ""}\\end{${e[1]}}`); i = end - 1; continue; }
        } else if (/^(?:tabular[x*]?|array|longtable)$/.test(e[1])) {
          let a = open;
          if (s[a] === "[") a = space(s, closing(s, a));
          if (e[1] !== "tabular" && /^tabular/.test(e[1])) a = space(s, closing(s, a));
          const z = s[a] === "{" ? closing(s, a) : -1;
          if (z > 0) for (const c of s.slice(a + 1, z - 1).matchAll(/([@!><])\{(?:[^{}]|\{[^{}]*\})*\}|([pmbXSD])(?:\{[^{}]*\}|\[[^\]]*\])*|(\|+)|(\*)\{/g)) {
            if (c[4]) continue;
            const at = a + 1 + c.index, kind = c[3] ? (c[3].length > 1 ? "||" : "|") : (c[1] ?? c[2]) + "{…}";
            const column = `column type ${kind} in {${e[1]}}`;
            add(column, [at, at + c[0].length, c[2] ? "l" : ""]);
            keep(column, i, c[0], "column");
          }
        } else if (i > from && !/^(?:matrix|[pbvBV]matrix|smallmatrix|d?cases|aligned|alignedat|gathered|split)\*?$/.test(plain)) {
          // Take away the environment and keep what it holds.
          let text = stop;
          if (/^(?:minipage|subfigure|subtable|wrapfigure|multicols|adjustbox|spacing|threeparttable|floatrow)$/.test(plain) || d?.args)
            for (let a = open; s[a] === "[" || s[a] === "{"; a = space(s, text)) { const z = closing(s, a); if (z < 0) break; text = z; }
          if (close > 0 && close < to) { add(`${shown} inside another object`, [i, text, ""]); add(`${shown} inside another object`, [close, end, ""]); const option = s[open] === "[" ? s.slice(open, closing(s, open)) : "", env = (o) => `${o ? s.slice(i, text) : s.slice(i, text).replace(option, "")} ${/\\includegraphics|\\epsfig/.test(s.slice(text, close)) ? "\\includegraphics{a.png}" : /\\begin\{tabular/.test(s.slice(text, close)) ? smallTable : isMath(i) ? "z" : "a few words"} \\end{${e[1]}}`;
            keep(`${shown} inside another object`, i, env(true), undefined, option ? env(false) : undefined);
            if (option) keep(`${shown} […] (its option)`, i, env(true), undefined, env(false)); }
        } else if (i > from && close > 0 && close < to) {
          // Matrices, cases and the like hold the formula itself, so they are only tried, never removed.
          const feature = `${shown} inside another object`;
          if (!found.has(feature)) found.set(feature, { feature, edits: [], keeps: true });
          const pre = /^alignedat/.test(plain) ? "{2}" : "";
          keep(feature, i, `\\begin{${e[1]}}${pre} a & b \\\\ c & d \\end{${e[1]}}`.replace(/&/g, /^(?:gathered)/.test(plain) ? "" : "&"));
        }
      }
      i = stop - 1; continue;
    }
    if (name === "includegraphics" || name === "epsfig") images.push(i);
    const open = space(s, after);
    const optional = s[after] === "[" && !own.has(name) && (isMath(i) ? mathOption.test(name) : name === "item" || name === "includegraphics" || /[[{]/.test(s[space(s, closing(s, after))] ?? ""));
    if (optional) {
      const end = closing(s, open);
      if (end > 0 && end <= to) {
        const keys = s.slice(open + 1, end - 1).split(",").map((x) => /^\s*([A-Za-z]+)\s*=/.exec(x)?.[1]);
        if (name === "includegraphics" && keys.every(Boolean)) {
          const parts = s.slice(open + 1, end - 1).split(",");
          for (const k of new Set(keys)) add(`\\includegraphics[${/^(?:width|height|scale|angle|trim|clip|keepaspectratio|page|bb|viewport|totalheight|origin)$/.test(k) ? k : "…"}]`, [open, end, parts.length > 1 ? `[${parts.filter((_, j) => keys[j] !== k).join(",")}]` : ""]);
          for (const [j, k] of keys.entries()) keep(`\\includegraphics[${/^(?:width|height|scale|angle|trim|clip|keepaspectratio|page|bb|viewport|totalheight|origin)$/.test(k) ? k : "…"}]`, i, `\\includegraphics[${parts[j].trim()}]{a.png}`, "image");
        } else if (!silent.test(name)) { add(`${label(name)}[…] (its option)`, [open, end, ""]); keep(`${label(name)}[…] (its option)`, i, name === "item" ? s.slice(open, end) : s.slice(i, withArguments(after)), name === "item" ? "item" : undefined); }
      }
    }
    const d = own.get(name), at0 = i;
    if (d) {
      const e = expand(s, d, after);
      if (e && e.end <= to) { add(form(d), [i, e.end, e.text]); i = e.end - 1; }
      else add(form(d), [i, after, "{}"], false);
      const stop = e && e.end <= to ? e.end : withArguments(after);
      if (standsAlone(d)) keep(form(d), at0, s.slice(at0, stop), undefined, d.args ? plainArguments(at0, stop) : undefined);
      continue;
    }
    if (structural.test(name)) continue;
    if (name === "left" || name === "right") { add("\\left … \\right", [i, after + (s[after] === "." ? 1 : 0), ""]); keep("\\left … \\right", i, "\\left( z \\right)"); continue; }
    if (takesDimension.test(name)) { const n = dimension.exec(s.slice(after, after + 80)); if (!n) continue; add(label(name), [i, after + (n?.[0].length ?? 0), " "]); keep(label(name), i, s.slice(i, after + (n?.[0].length ?? 0))); i = after + (n?.[0].length ?? 0) - 1; continue; }
    if (silent.test(name)) {
      let end = after;
      for (let k = 0; k < 3; k++) { const a = space(s, end); if (s[a] !== "{" && s[a] !== "[") break; if (k && s[a] === "{" && /^(?:label|tag|\w*ref|\w*cite\w*|vspace|hspace|color|index)$/.test(name) && s[end - 1] === "}") break; const e = closing(s, a); if (e < 0) break; end = e; }
      const group = /^(?:label|tag)$/.test(name) ? groups.find(([a, b]) => i > a && i < b) : null, what = group ? `${label(name)} inside {${group[2]}}` : label(name);
      add(what, [i, Math.min(end, to), /cite|ref$/.test(name) ? "0" : ""]);
      keep(what, i, group ? `\\begin{${group[2]}}${/^alignedat/.test(group[2]) ? "{2}" : ""} a = b ${s.slice(i, Math.min(end, to))} \\end{${group[2]}}` : s.slice(i, Math.min(end, to))); i = Math.min(end, to) - 1; continue;
    }
    add(label(name), [i, i, ""]);
    const place = /^(?:hline|toprule|midrule|bottomrule|cline|cmidrule|addlinespace|specialrule)$/.test(name) ? "rule" : name === "multicolumn" ? "row" : name === "multirow" ? "first" : undefined;
    const whole = complete(name, after);
    if (whole > 0) keep(label(name), i, /^(?:limits|nolimits)$/.test(name) ? "\\sum\\" + name + "_a" : name === "over" ? "{a \\over b}" : place === "row" ? s.slice(i, withArguments(after)).replace(/^\\multicolumn\s*(?:\{[^{}]*\}|\d)/, "\\multicolumn{2}") : s.slice(i, whole), place, place ? undefined : plainArguments(i, whole, settings[name]));
    if (name in settings) {
      let a = open;
      for (let k = 0; k < settings[name] && a >= 0; k++) { while (s[a] === "[") a = space(s, closing(s, a)); a = s[a] === "{" ? closing(s, a) : -1; if (a > 0) a = space(s, a); }
      while (s[a] === "[") a = space(s, closing(s, a));
      const e = s[a] === "{" ? closing(s, a) : -1;
      if (e > 0 && e <= to) { add(label(name), [i, a + 1, ""]); add(label(name), [e - 1, e, " "]); continue; }
    }
    // Take the command away and keep its arguments, without braces unless they belong to a power or an index.
    if (/[\^_]\s*$/.test(s.slice(Math.max(from, i - 3), i))) { add(label(name), [i, after, s[open] === "{" ? "" : "{}"]); continue; }
    add(label(name), [i, after, " "]);
    for (let a = open; s[a] === "{"; a = space(s, closing(s, a))) { const e = closing(s, a); if (e < 0 || e > to) break; add(label(name), [a, a + 1, ""]); add(label(name), [e - 1, e, " "]); }
  }
  if (images.length > 1) { for (const at of images.slice(1)) {
    let end = at + 16;
    for (let k = 0; k < 2; k++) { const a = space(s, end); if (s[a] === "[" || s[a] === "{") { const e = closing(s, a); if (e > 0) end = e; } }
    add("several images in one figure", [at, Math.min(end, to), ""], false);
  } keep("several images in one figure", images[0], "\\includegraphics{a.png}\n\\includegraphics{b.png}", "image"); }
  for (const c of found.values()) c.edits = c.edits.filter(([x, y, t]) => y > x || t);
  return [...found.values()];
}

const mathName = /^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|subequations)\*?$/;
/** Is each position of [from, to) in mathematics? */
function mathematics(s, from, to, own) {
  const ranges = [];
  let at = -1, until = null;
  own.at = to;
  const body = (t) => own.get(t.slice(1))?.body ?? "";
  const opens = (t) => !/\\end|\\\]/.test(body(t)) && (/\\begin\s*\{([^{}]+)\}/.exec(body(t))?.[1].match(mathName) || /\\\[\s*$/.test(body(t)));
  const closes = (t) => /\\end\s*\{([^{}]+)\}/.exec(body(t))?.[1].match(mathName) || /^\s*\\\]/.test(body(t));
  for (const m of s.slice(from, to).matchAll(/\$\$|\$|\\[()[\]]|\\(begin|end)\s*\{([^{}]+)\}|\\[A-Za-z]+|\\[^]/g)) {
    const t = m[0], i = from + m.index;
    if (until) { if (t === until || (until === "own" && closes(t))) { ranges.push([at, i]); until = null; } continue; }
    if (t === "$" || t === "$$") until = t; else if (t === "\\(") until = "\\)"; else if (t === "\\[") until = "\\]";
    else if (m[1] === "begin" && mathName.test(m[2])) until = `\\end{${m[2]}}`;
    else if (opens(t)) until = "own";
    if (until) at = i + t.length;
  }
  if (until) ranges.push([at, to]);
  return (i) => ranges.some(([a, b]) => i >= a && i < b);
}
const within = (s, from, to, start) => {
  const ranges = [...s.slice(from, to).matchAll(start)].map((m) => { const a = from + m.index + m[0].length; return [a, closing(s, a - 1)]; });
  return (i) => ranges.some(([a, b]) => i >= a && i < b);
};

/** The simplest healthy object like the one at `at`, with room for one piece of the original in it. */
export function host(s, kind, at) {
  const begin = /^\\begin\s*\{([^{}]+)\}/.exec(s.slice(at, at + 120)), env = begin?.[1];
  const wrap = (args, inside) => `\\begin{${env}}${args}\n${inside}\n\\end{${env}}`;
  const text = (p) => `Some plain text here${p.text ?? ""}${p.math ? ` $x ${p.math} y$` : ""} and some more of it.`;
  const caption = (p) => `\\caption{A short caption${p.caption ?? ""}${p.captionMath ? ` $x ${p.captionMath} y$` : ""}.}`;
  const table = (p) => p.table ?? `\\begin{tabular}{${!p.column ? "ll" : /^</.test(p.column) ? "l" + p.column + "l" : /^[|@!>]/.test(p.column) ? p.column + "ll" : p.column + "l"}}\n${p.first ?? "a"}${p.cell ?? ""}${p.cellMath ? ` $x ${p.cellMath} y$` : ""} & b \\\\${p.rule ? "\n" + p.rule : ""}${p.row ? "\n" + p.row + " \\\\" : ""}\nc & d${p.rule ? " \\\\" : ""}\n\\end{tabular}`;
  if (kind === "heading") { const h = /^\\[A-Za-z]+\*?/.exec(s.slice(at, at + 40))[0]; return (p) => `${h}{A short title${p.text ?? ""}${p.math ? ` $x ${p.math} y$` : ""}}`; }
  if (kind === "prose paragraph") return text;
  if (kind === "display math") {
    const plain = env?.replace("*", "");
    const inside = (p) => (plain === "eqnarray" ? `x &=& y ${p.math ?? ""}` : /^(?:align|alignat|flalign)$/.test(plain) ? `x &= y ${p.math ?? ""}` : plain === "subequations" ? `\\begin{equation} x = y ${p.math ?? ""} \\end{equation}` : `x = y ${p.math ?? ""}`);
    return env ? (p) => wrap(plain === "alignat" ? "{2}" : "", inside(p)) : s.startsWith("$$", at) ? (p) => `$$${inside(p)}$$` : (p) => `\\[ ${inside(p)} \\]`;
  }
  if (!env) return null;
  if (kind === "figure") return (p) => wrap(`${p.option ?? ""}${env === "wrapfigure" ? "{r}{5cm}" : ""}`, `\\centering\n${p.text ?? ""}${p.image ?? "\\includegraphics{a.png}"}\n${caption(p)}`);
  if (/^(?:tabular|array|longtable)/.test(env)) return (p) => table(p).replace(/\{tabular\}/g, `{${env}}`).replace(`\\begin{${env}}`, `\\begin{${env}}${/^tabular[x*]$/.test(env) ? "{8cm}" : ""}`);
  if (kind === "table") return (p) => wrap(p.option ?? "", `\\centering\n${caption(p)}\n${p.text ?? ""}${table(p)}`);
  if (kind === "list") return (p) => wrap(p.option ?? "", `\\item${p.item ?? (env === "description" ? "[One]" : "")} ${text(p)}\n\\item${env === "description" ? "[Two]" : ""} Another one.`);
  if (/^bibliography/.test(kind)) return (p) => wrap("{9}", `\\bibitem{a} ${text(p)}`);
  if (/^(?:tikz|code|algorithm|minipage|columns|color box|slide)$/.test(kind)) return null;
  return (p) => wrap(p.option ?? "", text(p));
}

const number = String.raw`(?:\x60\\?[^]|-?\d+|"[0-9A-F]+|'[0-7]+|\\[A-Za-z@]+)`;
const assignment = {
  code: new RegExp(String.raw`^\s*${number}\s*=?\s*${number}`),
  name: new RegExp(String.raw`^\s*\\(?:[A-Za-z@]+|[^A-Za-z])\s*=?\s*${number}`),
  value: new RegExp(String.raw`^\s*=?\s*${number}`),
  font: /^\s*\\[A-Za-z@]+\s*=?\s*[\w-]+(?:\s+(?:at|scaled)\s*[\w.]+)?/,
};
const assigns = { catcode: "code", mathcode: "code", lccode: "code", uccode: "code", sfcode: "code", mathchardef: "name", chardef: "name", endlinechar: "value", escapechar: "value", font: "font" };

/** The statements before `to` that can change how later text is read, each as [from, end, name]. */
export function statements(s, begin, to) {
  const out = [];
  const defs = definitions(s).filter((d) => d.from < to);
  let i = 0, next = 0;
  while (i < to) {
    while (next < defs.length && defs[next].from < i) next++;
    // \global and the like belong to the statement that follows.
    const prefix = s[i] === "\\" ? /^(?:\\(?:global|long|outer|protected)(?![A-Za-z@])\s*)+/.exec(s.slice(i, i + 80))?.[0].length ?? 0 : 0;
    const d = defs[next]?.from === i + prefix ? defs[next] : null;
    if (d) { out.push({ from: i, to: d.to, def: d }); i = d.to; continue; }
    const m = s[i] === "\\" && /^\\([A-Za-z@]+)\*?/.exec(s.slice(i + prefix, i + prefix + 60));
    if (!m) { i += s[i] === "\\" ? 2 : 1; continue; }
    const start = i;
    i += prefix;
    const inBody = i > begin;
    if (m[1] === "documentclass") {
      const c = /^\\documentclass\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}/.exec(s.slice(i, i + 600));
      if (c && !(c[1] === "article" && !c[0].includes("["))) out.push({ from: i, to: i + c[0].length, name: m[1], text: "\\documentclass{article}", className: c[1].trim() });
      i += c?.[0].length ?? m[0].length; continue;
    }
    if (/^(?:begin|end)$/.test(m[1])) { i += m[0].length; continue; }
    if (inBody && !/^(?:makeat\w+|\w*code|input|expandafter|csname|new\w+|set\w+|renew\w+|provide\w+|Declare\w+|AtBegin\w+|font|edef|gdef|xdef|if\w*|else|fi|lstset|tikzset|hypersetup|endlinechar|everymath|everypar|mathchardef|mathcode|chardef|allowdisplaybreaks|appendix|numberwithin|theoremstyle|counterwithin)$/.test(m[1])) { i += m[0].length; continue; }
    let end = i + m[0].length;
    if (m[1] in assigns) end += assignment[assigns[m[1]]].exec(s.slice(end, end + 120))?.[0].length ?? 0;
    else if (m[1] === "expandafter") {
      const line = s.indexOf("\n", end) < 0 ? s.length : s.indexOf("\n", end), brace = s.indexOf("{", end), e = brace > 0 && brace < line ? closing(s, brace) : -1;
      end = Math.min(e > 0 ? e : line, to);
    }
    else if (takesDimension.test(m[1])) end += dimension.exec(s.slice(end, end + 80))?.[0].length ?? 0;
    else for (let k = 0; k < 6; k++) {
      const a = space(s, end);
      if (s[a] === "{" || s[a] === "[") { const e = closing(s, a); if (e < 0) break; end = e; }
      else if (s[a] === "=" || (k === 0 && s[a] === "\\" && /^(?:set|addto)/.test(m[1]))) { const n = /^(?:\\[A-Za-z@]+|=?\s*-?\d*\.?\d*\s*[a-z]{0,2})/.exec(s.slice(a, a + 60)); if (!n?.[0]) break; end = a + n[0].length; }
      else break;
    }
    const list = /^(?:usepackage|RequirePackage)$/.test(m[1]) && /\{([^{}]*)\}\s*(?:\[[^\]]*\])?$/.exec(s.slice(i, end));
    const names = list ? list[1].split(",") : [];
    if (names.length > 1) {
      // One statement for each package, so that each can be taken away by itself.
      let at = i + list.index + 1;
      names.forEach((x, n) => { const stop = at + x.length + (n + 1 < names.length ? 1 : 0); if (x.trim()) out.push({ from: at, to: stop, name: m[1], package: x.trim() }); at = stop; });
    } else out.push({ from: start, to: Math.min(end, to), name: m[1], package: names[0]?.trim() });
    i = Math.max(end, i + 1);
  }
  return out;
}
