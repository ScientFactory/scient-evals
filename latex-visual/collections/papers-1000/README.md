# 1,000 arXiv source projects for LaTeX Visual

A fixed sample of 1,000 arXiv papers, in the LaTeX source packages
archived by arXiv, for testing how well a visual LaTeX editor handles real documents.

This folder holds the paper list, file digests and scripts. It does not contain
the papers. The downloader fetches them from a pinned public dataset and checks
every file.

## Get the papers

Needs Python 3.10 or later, about 2.2 GB of download and 2.2 GB of disk. No account is needed.
Run these commands from this folder.

```sh
pip install -r requirements.txt        # only does something before Python 3.14
python scripts/download.py             # writes corpus/
python scripts/verify.py --corpus corpus
```

For a quick trial, add `--limit 50` to both commands (`--dest` picks another
folder for the download). The papers are in a seeded random order, so the first
N are a random subset. You can stop and rerun the download at any time.

Git ignores `corpus/`. If you already have the papers elsewhere, pass that folder to the suite with `--corpus`. See the [suite guide](../../README.md) for measuring an editor.

**The papers are untrusted files.** The scripts only read and write bytes.
If you later compile a paper, do it in a sandbox without network access and with
shell escape off. Two packages ship a `latexmkrc`, which `latexmk` runs as Perl
code (`build-script-in-package` in `flags`).

Work on copies. `verify.py` reports changed, missing and extra files, and symlinks.

## What is in the sample

| | |
|---|---|
| Papers | 1,000 unique arXiv papers, March 2008 to July 2026 |
| Files | 15,352 files, 2.17 GB; median package 0.9 MB, largest 15 MB |
| Fields | 20 arXiv archives, 32 to 121 papers each |
| Periods | up to 2017: 209, 2018 to 2022: 255, 2023 to 2026: 536 |
| Licences | CC BY 4.0: 808, CC BY 3.0: 147, CC0 1.0: 45 |
| Structure | 149 main files include other files; 802 papers have figures; 99 document classes |

## How the papers were chosen

Source: [`secemp9/arxiv-complete`](https://huggingface.co/datasets/secemp9/arxiv-complete)
at revision `cee894837962fede5612cccf2a4c7cacf49b4c3a`. Its metadata was
harvested from arXiv on 2026-08-30 and its source packages come from arXiv's
bulk archive.

| Rule | Papers left |
|---|---|
| All papers in the snapshot | 3,148,796 |
| Licence recorded as CC BY 4.0, CC BY 3.0 or CC0 1.0 | 601,730 |
| Exactly one arXiv version | 369,279 |
| Not withdrawn or metadata-only | 369,223 |
| Package contains a `.tex` or `.ltx` file | 315,880 |
| At most 15 MB | 286,851 |
| At most 400 files | 286,746 |
| Paths stored as UTF-8 | 286,734 |
| Starts within the first 3 MB of its storage block | 38,800 |

The one-version rule matters because neither the source packages nor the
recorded licences are labelled by version. With one version, both can only be v1.
The last rule keeps the download small. A paper’s position in storage determines eligibility. This can introduce sampling bias.

Each field gets 25 papers plus a share that grows with the square root of its
size. Within a field, the target is 25% up to 2017, 25% from 2018 to 2022 and 50%
from 2023, adjusted where a period has too few papers. Papers are drawn in the
order of a seeded hash.

**No editor was run, and nothing was compiled, to choose the papers.** Of 1,017
papers drawn, 17 were replaced by the next in order:

| Reason | Papers |
|---|---|
| Source text conflicts with an open licence (publisher copyright or permission notice, NonCommercial or NoDerivatives terms) | 12 |
| No LaTeX main file (plain TeX, or a web page named `.tex`) | 4 |
| File names that collide on macOS or Windows | 1 |

`manifest/exclusions.csv` lists each one. Papers without `\documentclass` or
`\documentstyle`, with under 3,000 characters of body text, or that only wrap a
PDF would also be rejected.

## Layout

```
manifest/papers.jsonl       one paper per line, in benchmark order
manifest/files.jsonl        one file per line
manifest/attribution.csv    title, authors, link and licence for every paper
manifest/exclusions.csv     drawn papers that were rejected, with the reason
manifest/selection.json     rules, counts, quotas and licence totals
manifest/SHA256SUMS         digests of the files above
evidence/licence-crosscheck.csv
scripts/  tests/
corpus/<id>/...             created by the downloader: original files, original paths
```

### `papers.jsonl`

| Field | Meaning |
|---|---|
| `id` | Stable ID and folder name, such as `arxiv-2211.00664v1` |
| `order` | Benchmark order, 1 to 1,000 |
| `primary_root` | Main `.tex` file, relative to `corpus/<id>/` |
| `roots` | All possible main files, best first, with class, encoding, included files and missing inputs |
| `root_method`, `root_confidence` | How the main file was found. 984 are `high`; 16 are `medium` |
| `flags` | `missing-inputs`, `non-utf8-root`, `may-request-shell-or-lua`, `build-script-in-package` |
| `license` | SPDX ID, licence URL, value as recorded, harvest date |
| `title`, `authors`, `abs_url`, `doi`, `journal_ref` | Attribution |
| `first_version_date`, `primary_category`, `categories` | arXiv metadata |
| `stratum` | Field, period, draw position, eligible population and `weight` |
| `n_files`, `bytes`, `tree_sha256` | Package size and digest |
| `segments` | Byte ranges that the downloader reads |

`tree_sha256` is the SHA-256 of one `<sha256>  <path>` line per file, each ending
in a newline, sorted by path.

### `files.jsonl`

`id`, `path`, `size`, `sha256`, `role`, `segment` and `page_offset`. `role` is
`root`, `tex`, `bibliography`, `tex-support`, `figure`, `ancillary` or `other`.

## Reading results

Report the plain average for these 1,000 papers and the breakdown by field.
Small fields and older papers are over-represented on purpose. For a sensitivity
check, `stratum.weight` adjusts the mix of fields and years. It cannot correct
for exclusions by licence, size, version history, storage position or file
structure. Neither score generalizes to all of arXiv or all LaTeX.

## Limits

- Only openly licensed, single-version papers qualify. They are more recent than
  arXiv as a whole, and papers revised after posting are absent.
- Packages over 15 MB are excluded, which removes many image-heavy papers.
- Packages with ACM or IEEE permission notices are excluded, so ACM's class is
  under-represented (5 papers use `acmart`).
- Plain TeX is out of scope. Economics has no paper before 2018, because only
  five were eligible and none met the storage rule.
- Missing inputs were found by reading the text. Some are standard TeX files and
  some are real gaps. Nobody has checked that the papers compile.
- The packages are what arXiv stores, which can differ from what the author uploaded.
- The download relies on the pinned Hugging Face revision staying online. Keep
  your own copy of `corpus/` if you need it long term.

## Licences

See [NOTICE.md](NOTICE.md).

## Rebuild the list

This optional maintainer step needs a new, empty work directory. It downloads index files and requires more disk space than the ordinary download.

```sh
pip install -r requirements-maintainer.txt
python scripts/select_candidates.py --work WORK     # about 1.3 GB of index data
python scripts/build_corpus.py --work WORK --corpus WORK/corpus --manifest WORK/manifest
python scripts/check_licences.py --out licence-crosscheck.csv
python -m unittest discover -s tests
```
