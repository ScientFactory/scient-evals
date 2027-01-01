# Licences and attribution

**The papers.** Each paper belongs to its authors and keeps its own licence: CC BY 4.0,
CC BY 3.0 or CC0 1.0. `manifest/attribution.csv` gives the title, authors, arXiv
link and licence link for each one. The files are unmodified. If you share any
paper's source, keep its attribution and licence link and say what you changed.

**How the licences were checked.** The licence is the one the submitter chose on
arXiv, as harvested on 2026-08-30. On 2026-12-17 it was compared with a second
dataset's copy of arXiv's metadata
([`scholarweave/arxiv-latex`](https://huggingface.co/datasets/scholarweave/arxiv-latex),
revision `ec84d740ee21a502ebaa330dc450d777d5b027a8`): 999 matched, none differed, and one paper
(`arxiv-1707.09392v1`) was not in that dataset. arXiv's live metadata service did
not respond that day, so there was no live check.

**What is not certain.**

- The licence is the submitter's statement. Nobody has confirmed that they held all the rights.
- Papers with a conflicting notice in their TeX text were excluded by pattern matching.
  Notices inside images, PDFs or unusual wording can be missed.
- Packages often bundle journal classes, styles, fonts or third-party figures
  that may have their own terms. Classes and styles have the role `tex-support`
  in `manifest/files.jsonl`. Review them before redistributing paper sources.
  This kit redistributes none.

**The metadata.** arXiv releases its descriptive metadata under
[CC0 1.0](https://info.arxiv.org/help/license/index.html). The source dataset
releases its file index under CC0 1.0 as well.

**arXiv.** This project is not endorsed by arXiv. arXiv's
[API terms](https://info.arxiv.org/help/api/tou.html) allow serving e-prints only
where the paper's licence or copyright holder permits it.

**Removal.** If a paper is yours and you want it out of this list,
[open an issue](https://github.com/ScientFactory/scient-evals/issues).

**The scripts.** They are under this repository's [MIT License](../../../LICENSE), which does not cover the papers.
