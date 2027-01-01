// List the objects of a LaTeX body (equations, figures, paragraphs...) by source position.
// Like sample.mjs, this knows nothing about any editor.
import { blankComments } from "./sample.mjs";

const family = {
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

/** Outermost objects only: an equation inside a theorem counts as part of the theorem. */
export function objects(source) {
  const s = blankComments(source);
  const from = Math.max(0, s.search(/\\begin\s*\{document\}/));
  const end = s.lastIndexOf("\\end{document}");
  const body = s.slice(from, end < 0 ? undefined : end);
  const theorems = new Set(
    [...s.matchAll(/\\newtheorem\*?\s*\{([^{}]+)\}/g)].map((m) => m[1])
      .concat("theorem", "lemma", "proposition", "corollary", "definition", "remark", "example", "claim", "conjecture"),
  );
  const out = [];
  let depth = 0, top = null;
  for (const m of body.matchAll(/\\(begin|end)\s*\{([^{}]+)\}|\\\[|\\(?:section|subsection|subsubsection|paragraph|chapter|part)\*?\s*[[{]|\\bibliography\s*\{|\\printbibliography/g)) {
    const at = from + m.index;
    if (!m[1]) {
      if (!top) out.push({ kind: m[0].startsWith("\\[") ? "display math" : /bib/.test(m[0]) ? "bibliography (.bib)" : "heading", at });
    } else if (m[2] === "document") continue;
    else if (m[1] === "begin") {
      if (!top) {
        out.push({ kind: family[m[2]] ?? (theorems.has(m[2]) ? "theorem-like" : "other environment"), at });
        top = m[2];
        depth = 1;
      } else if (m[2] === top) depth++;
    } else if (m[2] === top && !--depth) {
      top = null;
      out.at(-1).end = at + m[0].length;
    }
  }
  // Prose: blank-line separated, at least 80 letters, outside every environment.
  const spans = [];
  let level = 0, start = 0;
  for (const m of body.matchAll(/\\(begin|end)\s*\{([^{}]+)\}/g)) {
    if (m[2] === "document") continue;
    if (m[1] === "begin") { if (!level++) start = from + m.index; }
    else if (level && !--level) spans.push([start, from + m.index]);
  }
  let p = from;
  for (const part of body.split(/(\n[ \t]*\n)/)) {
    const at = p + part.search(/\S/);
    if (!/\\begin|\\end|\\\[|\$\$/.test(part) && part.replace(/[^A-Za-z]/g, "").length >= 80 &&
      !/^\s*\\(?:title|author|affil|address|thanks|date|email|institute|bibitem|maketitle)/.test(part) &&
      !spans.some(([a, b]) => at > a && at < b))
      out.push({ kind: "prose paragraph", at, end: p + part.length });
    p += part.length;
  }
  return out;
}
