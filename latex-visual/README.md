# LaTeX Visual evaluation

How much of a real LaTeX document can Scient's Visual editor draw, and how much can you edit in place without disturbing the rest of the source? This suite answers that for any Scient Desktop version and shows what a change gained and lost.

Use it before merging a change to the LaTeX reader or editor, when comparing two designs, and when adding support for a package.

## Quick start

You need Node 24 or later and Python 3.10 or later. Nothing here needs an install. Run these from `latex-visual/`.

```sh
# 1. A few seconds: 150 small documents that are already in this repository
node run.mjs --checkout ../../scient-desktop --label main --collection constructed

# 2. Real papers: download the first 50 (or leave out --limit for all 1,000, about 2.2 GB)
python3 collections/papers-1000/scripts/download.py --limit 50
node run.mjs --checkout ../../scient-desktop --label main --limit 50

# 3. Measure another version the same way, then compare
node run.mjs --checkout ../../my-branch --label my-branch --limit 50
node report.mjs ../runtime/latex-visual/papers-1000/main.jsonl ../runtime/latex-visual/papers-1000/my-branch.jsonl
```

To find out **why** parts are not drawn, and what to fix first:

```sh
node why.mjs --checkout ../../scient-desktop --label main --limit 50
node why.mjs --report ../runtime/latex-visual/papers-1000/why-main.jsonl
```

`--checkout` is the folder of a Scient Desktop checkout, such as a worktree on the branch you want to measure. Run `pnpm install` there first. The editor does not need to be built or started.

Python 3.13 and earlier also need `pip install -r collections/papers-1000/requirements.txt` for the download.

## What it measures

| Question | How |
| --- | --- |
| Can it be edited in place? | For each document, up to 4 words and 4 formula characters are picked at random positions. One letter or digit is inserted at each through the editor's own code. It counts as editable when the source gains that insertion and nothing else changes except grouping braces or spaces within 4 characters. The report also shows how often that happened. It is not a fault: `x_1` with a 7 added has to become `x_{17}`. |
| Is it drawn? | Every outermost equation, figure, theorem, list, heading and prose paragraph is located in the source. Each is drawn in full, drawn with a gap, or boxed, meaning shown only as source. |
| Is the title drawn? | One answer per document that prints a title. |
| On which documents does it do well? | The same results by field, period, document class, length, columns and use of author's commands. Each document counts once here, so a long one does not dominate. |
| Is an untouched document left alone? | The document is opened and written back with no edit. |

Positions are chosen from the source alone, before any editor sees it. Comments, literal code and `\iffalse` branches are skipped. Every version gets the same targets, and repeat runs give the same answers. The report refuses to compare runs whose documents or targets differ. **Gained** and **lost** compare the same target in both versions, so read **lost** even when the percentage went up. "Unknown" means that neither the engine nor the suite could say, and it counts as neither.

Results by kind of document come with a range: where the average falls in 95% of 2,000 random redraws of the documents. It shows how much the result depends on which documents were sampled. Groups under 30 documents are marked, because their averages move too much to compare. The groups also overlap: mathematics papers use AMS classes, so a low score for one may belong to the other.

Words sampled from Hebrew, Persian, accented and CJK text need `--unicode`. Use it in both runs or neither.

## Why is it not drawn?

[`why.mjs`](why.mjs) takes each boxed part, changes the source in small ways, and asks the same editor again. Its report ranks the causes by the number of documents they affect. There are three strengths of evidence:

| In the report | What was seen | What it tells you |
| --- | --- | --- |
| **Confirmed** | Changing this one thing in the whole, otherwise unchanged document drew the same part, which is still there. | This is what stopped it. |
| **Suspected** | A simple object of the same kind is drawn at that place, and adding this one thing to it boxes it. But no single change was enough in the document. | This needs fixing, and so does something else in the part. |
| **Unexplained** | Nothing that was tried made a difference. | Look at it by hand. |

A part can also have **several causes together**: no single change draws it, but a small set does. The report counts these separately.

"(earlier)" marks a cause that stands before the part, such as a definition or a package that makes the editor distrust what follows. "In any form" means that even the simplest object of this kind is boxed.

Use it like this: take a cause near the top, open the example (`document@position`, counted in characters of the joined source), reduce it to a small document in `collections/constructed/files/causes/`, fix the editor, then measure again. Most leading causes already have such a document.

What to keep in mind:

- **Being a cause is not being at fault for everything.** Two boxed parts can share a command and have different problems. Open the example before you start.
- **Only a fix proves a gain.** A change to the source shows where the editor stops, not how many parts a fix would draw. "Drawn after the change" counts what the change drew, and a dagger marks changes that also removed content.
- **Causes overlap.** One part can have several, so the rows do not add up to 100%.
- **A box counts once** here, however many objects it hides. At most 30 parts of one document are examined, spread evenly.
- **No text and no private names are stored.** [`lib/known.json`](lib/known.json) lists the commands, environments, packages and classes that at least five of the 1,000 papers use without defining them. Everything else, and every name that the document defines itself, appears as "an uncommon command" or "author's command made with `\newcommand`".

## What it does not measure

- **How the page looks.** "Drawn" means the editor has a structured view of the object. The formula or figure can still look wrong, so compare important cases with the PDF.
- **The running app.** It calls the editor's document code. Typing speed, the caret, selection, keyboard shortcuts, input methods, saving and conflicts need their own tests.
- **All of LaTeX.** The 1,000 papers are a fixed sample of openly licensed arXiv papers. See [how they were chosen](collections/papers-1000/README.md#how-the-papers-were-chosen).
- **Conditions a document sets itself.** With `\newif\ifdraft`, both branches are measured.
- **Multi-file editing.** Included files are joined before the document is opened.

The Tiptap engine has no source position for its fields, so the suite finds them by their text. It misses some formulas that can be edited, so treat a small formula difference between the two engines as a tie.

## Collections

| Collection | Documents | Use it for |
| --- | ---: | --- |
| [`constructed`](collections/constructed/cases.csv) | 150 small invented documents, one topic each | A fast check of one feature, and finding what broke |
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

Write a `.tex` file with invented content in `collections/constructed/files/<topic>/`, then add its line to `collections/constructed/cases.csv` with its SHA-256 (`shasum -a 256 FILE`). Also update the count of 150 in `suite.test.mjs`. This is the best way to keep a bug from coming back: reduce the paper that failed to the few lines that matter.

Never add a private or unpublished document. To measure one, keep its collection outside Git.

## Add a measure or an engine

- **A measure:** return it from `measure()` in [`lib/measure.mjs`](lib/measure.mjs) and add it to `measures` in [`report.mjs`](report.mjs).
- **An engine:** add its entry file in [`lib/load.mjs`](lib/load.mjs) and an adapter in [`lib/engines.mjs`](lib/engines.mjs). Each adapter answers the same few questions, listed at the top of that file.
- **A cause:** add the change to `changes()` in [`lib/causes.mjs`](lib/causes.mjs), with a case in `causes.test.mjs`. What stays unexplained in a report shows which are missing.
- **A kind of document:** add it to `groupings()` in [`lib/groups.mjs`](lib/groups.mjs), from `cases.csv` or [`lib/features.mjs`](lib/features.mjs).
- **What is sampled:** [`lib/sample.mjs`](lib/sample.mjs) and [`lib/objects.mjs`](lib/objects.mjs). Changing them changes the targets, so measure both versions again afterwards.

Run the checks from the repository root before you commit:

```sh
node --test latex-visual/suite.test.mjs latex-visual/causes.test.mjs
python3 -B -m unittest discover -s latex-visual
python3 -B -m unittest discover -s latex-visual/collections/papers-1000/tests
```

Set `SCIENT_DESKTOP=/path/to/checkout` for the first one to include a real editor.

## Keep a result

Runs land in `runtime/`, which Git ignores. They hold positions, outcomes, checksums and public LaTeX names, without document text. Kinds such as `theorem` and `lemma` come from a fixed list. Error messages are reduced to where the editor failed. To keep a comparison, save the report and its numbers in [`results/`](results/):

```sh
node report.mjs A.jsonl B.jsonl --json results/2027-01-01-main-and-branch.json > results/2027-01-01-main-and-branch.md
```

Use full, unmodified commits for results you keep.
