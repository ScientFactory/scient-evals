// An invented paper of any length, for speed tests. About 3,000 characters of source make one printed page.
const words = "the model of a small system shows that every part can change while its total stays near some fixed value when we add new data and compare each result with an earlier one under the same plain conditions".split(" ");
export function longPaper(pages) {
  let seed = 7;
  const next = (n) => (seed = (seed * 48271) % 2147483647) % n;
  const sentence = () => { const s = Array.from({ length: 9 + next(12) }, () => words[next(words.length)]).join(" "); return s[0].toUpperCase() + s.slice(1); };
  const prose = (n) => Array.from({ length: n }, (_, i) => sentence() + (i % 3 === 1 ? ` $x_{${next(9)}} + \\alpha$` : i % 4 === 3 ? ` \\cite{work${next(40)}}` : "") + ".").join("\n");
  const body = [];
  for (let p = 1; p <= pages; p++) {
    if (p % 3 === 1) body.push(`\\section{Part ${p}}\\label{sec:${p}}`);
    // The marked word is where the speed test types.
    body.push(`Marker${p}x starts this paragraph. ` + prose(5), prose(6), `\\begin{equation}\\label{eq:${p}}\n  E_{${p}} = \\frac{a^2 + b}{\\sqrt{c}} + \\sum_{i=1}^{n} x_i\n\\end{equation}`, `As \\ref{eq:${p}} shows, ` + prose(6));
    body.push(p % 4 === 0 ? `\\begin{table}\n\\centering\n\\caption{Values ${p}.}\n\\begin{tabular}{lrr}\n\\hline\nName & First & Second \\\\\n\\hline\nOne & 1.5 & 2.5 \\\\\nTwo & 3.5 & 4.5 \\\\\n\\hline\n\\end{tabular}\n\\end{table}`
      : p % 4 === 2 ? `\\begin{itemize}\n\\item ${sentence()}.\n\\item ${sentence()}.\n\\end{itemize}` : `\\begin{figure}\n\\centering\n\\includegraphics[width=0.8\\textwidth]{plot${p}.pdf}\n\\caption{Plot ${p}.}\\label{fig:${p}}\n\\end{figure}`, prose(7));
  }
  return `\\documentclass{article}\n\\usepackage{graphicx,amsmath}\n\\title{An invented paper}\n\\author{Nobody}\n\\begin{document}\n\\maketitle\n\n${body.join("\n\n")}\n\n\\end{document}\n`;
}
