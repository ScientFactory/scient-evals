// List the objects of a LaTeX body (equations, figures, paragraphs...) by source position.
// Like sample.mjs, this knows nothing about any editor.
import { bounds, mask } from "./sample.mjs";

export const family = {
  figure: "figure", "figure*": "figure", wrapfigure: "figure",
  table: "table", "table*": "table", tabular: "table", "tabular*": "table", tabularx: "table", longtable: "table", wraptable: "table", sidewaystable: "table",
  algorithm: "algorithm", "algorithm*": "algorithm", algorithm2e: "algorithm",
  itemize: "list", enumerate: "list", description: "list",
  thebibliography: "bibliography (manual)", abstract: "abstract",
  lstlisting: "code", verbatim: "code", minted: "code", Verbatim: "code",
  tikzpicture: "tikz", tikzcd: "tikz", tcolorbox: "color box", frame: "slide", proof: "proof", multicols: "columns", minipage: "minipage",
};
for (const e of ["equation", "align", "alignat", "flalign", "gather", "multline", "eqnarray", "displaymath", "subequations"])
  family[e] = family[e + "*"] = "display math";

const headings = String.raw`\\(?:section|subsection|subsubsection|paragraph|chapter|part)\*?\s*[[{]`;
// Commands that may stand before a paragraph without being part of its text.
const lead = /^\s*\\(?:(?:noindent|indent|par|smallskip|medskip|bigskip|clearpage|newpage|cleardoublepage|maketitle|tableofcontents|centering|appendix|FloatBarrier|frontmatter|mainmatter|backmatter)(?![A-Za-z@])|(?:re|provide)?(?:newcommand|command)\*?\s*(?:\{\\[A-Za-z@]+\}|\\[A-Za-z@]+)\s*\{[^{}]*\}|(?:label|vspace|hspace|index|setcounter\s*\{[^{}]*\})\*?\s*\{[^{}]*\})/;

/** End of the bracketed arguments that follow `at`. */
function argumentsEnd(s, at) {
  let end = at, depth = 0;
  for (let i = at; i < s.length; i++) {
    const c = s[i];
    if (c === "\\") i++;
    else if (c === "{" || c === "[") depth++;
    else if (c === "}" || c === "]") { if (--depth <= 0) { end = i + 1; if (c === "}") return end; depth = 0; } }
    else if (!depth && !/\s/.test(c)) return end;
  }
  return end;
}

/** Outermost objects only: an equation inside a theorem counts as part of the theorem. */
export function objects(source) {
  const s = mask(source);
  const { from, to } = bounds(s);
  const theorems = new Set(
    [...s.matchAll(/\\newtheorem\*?\s*\{([^{}]+)\}/g)].map((m) => m[1])
      .concat("theorem", "lemma", "proposition", "corollary", "definition", "remark", "example", "claim", "conjecture"),
  );
  // A masked comment leaves an empty line that is not a paragraph break in the source.
  const isBreak = (at, text) => !/\S/.test(source.slice(at, at + text.length));
  const out = [], breaks = [];
  let top = null, depth = 0, inline = null;
  const start = (kind, at, closes) => { out.push({ kind, at }); top = closes; depth = 1; };
  const finish = (at) => { out.at(-1).end = at; top = null; };
  const token = new RegExp(String.raw`\n[ \t\r]*\n|\\(begin|end)\s*\{([^{}]+)\}|${headings}|\\bibliography\s*\{|\\printbibliography|\$\$|\$|\\[^]`, "g");
  token.lastIndex = from;
  for (let m; (m = token.exec(s)) && m.index < to; ) {
    const at = m.index, t = m[0], after = at + t.length;
    if (t[0] === "\n") {
      token.lastIndex = after - 1;
      if (!isBreak(at, t)) continue;
      breaks.push(at);
      // Mathematics cannot hold a blank line, so an unclosed delimiter ends here.
      inline = null;
      if (top === "$$" || top === "\\]") finish(at);
    } else if (m[1]) {
      if (inline || m[2] === "document") continue;
      if (m[1] === "begin") {
        if (!top) start(family[m[2]] ?? (theorems.has(m[2]) ? "theorem-like" : "other environment"), at, m[2]);
        else if (m[2] === top) depth++;
      } else if (m[2] === top && !--depth) finish(after);
    } else if (top) {
      if (t === top) finish(after);
    } else if (inline) {
      // In $a$$b$ the two dollars close one formula and open the next.
      if (t === inline) inline = null;
    } else if (t === "$" || t === "\\(") inline = t === "$" ? "$" : "\\)";
    else if (t === "$$" || t === "\\[") start("display math", at, t === "$$" ? "$$" : "\\]");
    else if (/^\\[A-Za-z]{2}/.test(t)) {
      const heading = !/^\\(?:bib|print)/.test(t);
      out.push({ kind: heading ? "heading" : "bibliography (.bib)", at, end: t.startsWith("\\print") ? after : argumentsEnd(s, after - 1) });
      if (heading) token.lastIndex = out.at(-1).end;
    }
  }
  // Prose: at least 80 letters between two breaks, with no other object inside.
  const edges = [...new Set([from, ...breaks, ...out.filter((o) => o.kind === "heading").flatMap((o) => [o.at, o.end]), to])].sort((a, b) => a - b);
  const others = out.slice();
  for (let i = 0; i + 1 < edges.length; i++) {
    let [a, b] = [edges[i], edges[i + 1]];
    for (let m; (m = lead.exec(s.slice(a, b))); ) a += m[0].length;
    const text = s.slice(a, b);
    if (text.replace(/[^A-Za-z]/g, "").length < 80 || /^\s*\\(?:title|author|affil|address|thanks|date|email|institute|bibitem)/.test(text)) continue;
    a += text.search(/\S/);
    if (!others.some((o) => o.at < b && (o.end ?? to) > a)) out.push({ kind: "prose paragraph", at: a, end: b });
  }
  return out;
}

/** Does LaTeX print a title block? Decided from the source, so that every editor is asked about the same papers. */
export function hasTitle(source) {
  const s = mask(source), { from, to } = bounds(s), body = s.slice(from, to);
  return /\\maketitle(?![A-Za-z@])/.test(body) || (/\\begin\s*\{frontmatter\}/.test(body) && /\\title\s*[[{]/.test(body));
}
