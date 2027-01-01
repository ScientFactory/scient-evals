# LaTeX Visual evaluation

How much of a real LaTeX document can Scient's Visual editor draw, and how much can you edit in place without disturbing the rest of the source? This suite answers that for any Scient Desktop version and shows what a change gained and lost.

Use it before merging a change to the LaTeX reader or editor, when comparing two designs, and when adding support for a package.

## Quick start

You need Node 24 or later and Python 3.10 or later. Nothing here needs an install. Run these from `latex-visual/`.

```sh
# 1. A few seconds: 126 small documents that are already in this repository
node run.mjs --checkout ../../scient-desktop --label main --collection constructed

# 2. Real papers: download the first 50 (or leave out --limit for all 1,000, about 2.2 GB)
python3 collections/papers-1000/scripts/download.py --limit 50
node run.mjs --checkout ../../scient-desktop --label main --limit 50

# 3. Measure another version the same way, then compare
node run.mjs --checkout ../../my-branch --label my-branch --limit 50
node report.mjs ../runtime/latex-visual/papers-1000/main.jsonl ../runtime/latex-visual/papers-1000/my-branch.jsonl
```

`--checkout` is the folder of a Scient Desktop checkout, such as a worktree on the branch you want to measure. Run `pnpm install` there first. The editor does not need to be built or started.

Python 3.13 and earlier also need `pip install -r collections/papers-1000/requirements.txt` for the download.

## What it measures

| Question | How |
| --- | --- |
| Can it be edited in place? | For each document, up to 4 words and 4 formula characters are picked at random positions. One letter or digit is inserted at each through the editor's own code. It counts as editable when the source gains that insertion and nothing else changes except grouping braces or spaces within 4 characters. |
| Is it drawn? | Every outermost equation, figure, theorem, list, heading and prose paragraph is located in the source. Each is drawn or boxed, meaning shown only as source. |
| Is the title drawn? | One answer per document. |
| Is an untouched document left alone? | The document is opened and written back with no edit. |

Positions are chosen from the source alone, before any editor sees it. Comments, literal code and `\iffalse` branches are skipped. Every version gets the same targets, and repeat runs give the same answers. The report refuses to compare runs whose documents or targets differ. **Gained** and **lost** compare the same target in both versions, so read **lost** even when the percentage went up. "Unknown" means the engine could not say, and it counts as neither.

Words sampled from Hebrew, Persian, accented and CJK text need `--unicode`. Use it in both runs or neither.

## What it does not measure

- **How the page looks.** "Drawn" means the editor has a structured view of the object. The formula or figure can still look wrong, so compare important cases with the PDF.
- **The running app.** It calls the editor's document code. Typing speed, the caret, selection, keyboard shortcuts, input methods, saving and conflicts need their own tests.
- **All of LaTeX.** The 1,000 papers are a fixed sample of openly licensed arXiv papers. See [how they were chosen](collections/papers-1000/README.md#how-the-papers-were-chosen).
- **Conditions a document sets itself.** With `\newif\ifdraft`, both branches are measured.
- **Multi-file editing.** Included files are joined before the document is opened.

The Tiptap engine has no source position for its fields, so the suite finds them by their text. It misses some formulas that can be edited: in a hand check of 158 formulas counted as "shown, not editable", about 31 probably were editable. Treat a small formula difference between the two engines as a tie.

## Collections

| Collection | Documents | Use it for |
| --- | ---: | --- |
| [`constructed`](collections/constructed/cases.csv) | 126 small invented documents, one topic each | A fast check of one feature, and finding what broke |
| [`papers-1000`](collections/papers-1000/README.md) | 1,000 arXiv papers from 20 fields | How the editor does on documents nobody prepared for it |

The papers stay out of Git. The repository holds their list, checksums and a downloader, so every computer measures the same bytes. Downloaded papers are untrusted: compile one only in a sandbox.

### Add papers

Put new papers in their own collection. `papers-1000` stays fixed, or old and new results could no longer be compared.

```sh
python3 add_papers.py two-column 2401.01234v1 2402.05678v1 --note "IEEE class, wide tables"
node run.mjs --checkout ../../scient-desktop --label main --collection two-column
```

Commit the new `collections/two-column/cases.csv`. Others get the papers with `python3 add_papers.py two-column`.

### Add a small document

Write a `.tex` file with invented content in `collections/constructed/files/<topic>/`, then add its line to `collections/constructed/cases.csv` with its SHA-256 (`shasum -a 256 FILE`). Also update the count of 126 in `suite.test.mjs`. This is the best way to keep a bug from coming back: reduce the paper that failed to the few lines that matter.

Never add a private or unpublished document. To measure one, keep its collection outside Git.

## Add a measure or an engine

- **A measure:** return it from `measure()` in [`lib/measure.mjs`](lib/measure.mjs) and add it to `measures` in [`report.mjs`](report.mjs).
- **An engine:** add its entry file in [`lib/load.mjs`](lib/load.mjs) and an adapter in [`lib/engines.mjs`](lib/engines.mjs). Each adapter answers the same few questions, listed at the top of that file.
- **What is sampled:** [`lib/sample.mjs`](lib/sample.mjs) and [`lib/objects.mjs`](lib/objects.mjs). Changing them changes the targets, so measure both versions again afterwards.

Run the checks from the repository root before you commit:

```sh
node --test latex-visual/suite.test.mjs
python3 -B -m unittest discover -s latex-visual
python3 -B -m unittest discover -s latex-visual/collections/papers-1000/tests
```

Set `SCIENT_DESKTOP=/path/to/checkout` for the first one to include a real editor.

## Keep a result

Runs land in `runtime/`, which Git ignores. They hold positions, outcomes, checksums and standard LaTeX names, without document text or names the document defines. Error messages are reduced to where the editor failed. To keep a comparison, save the report and its numbers in [`results/`](results/):

```sh
node report.mjs A.jsonl B.jsonl --json results/2027-01-01-main-and-branch.json > results/2027-01-01-main-and-branch.md
```

Use full, unmodified commits for results you keep.
