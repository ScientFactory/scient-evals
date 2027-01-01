# LaTeX Visual: main and scientex on papers-1000

Scient Desktop's `main` against the Scientex branch of [scient-desktop #1788](https://github.com/ScientFactory/scient-desktop/pull/1788), on all 1,000 papers.

- **Drawing:** `main` draws more. In the average paper it draws 81% of the objects and Scientex 70%. The gap is in title blocks, display equations, theorems, proofs and figures. Scientex is ahead on tables and headings.
- **Editing:** close. Words are about equal. Scientex may edit slightly more formulas, but the suite understates formulas on `main` ([limits](../README.md#what-it-does-not-measure)).
- **Safety:** both opened every paper and kept every untouched source unchanged. No edit damaged another part on Scientex. On `main`, 0.2% of word edits and 0.1% of formula edits also changed something else. The word cases that were checked by hand changed only spaces and line breaks.
- **What makes a paper hard:** length, and the author's own commands. The reasons are in the cause reports for [`main`](2027-01-01-causes-main.md) and [Scientex](2027-01-01-causes-scientex.md).

Corrections to the first version of this report, which was published on the same day:

- It said that 3.1% of formula edits on `main` altered other source. That was an error in the suite: a paper often has the same formula several times, and the suite edited one copy and checked another.
- It counted prose drawn with a gap as drawn, which put Scientex ahead on prose. Gaps now have their own number.
- It counted text after the end of the document, and titles that the paper never prints.

- **main:** tiptap, commit `8cbe24cbe44`, 2027-01-01
- **scientex:** scientex, commit `ae5608fa051`, 2027-01-01
- **Documents measured:** 1000 of 1000
- **main:** 0 failed to open, 0 changed without an edit, 72 fully drawn
- **scientex:** 0 failed to open, 0 changed without an edit, 4 fully drawn

## Can it be edited in place?

| Sampled target | Count | main | scientex | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| words | 3968 | 78.3% | 76.9% | 349 | 401 |
| formulas | 3895 | 67.8% | 71.6% | 554 | 458 |
| words: altered |  | 0.2% | 0.0% |  |  |
| words: boxed |  | 17.3% | 21.4% |  |  |
| words: missing |  | 0.3% | 1.5% |  |  |
| words: shown, not editable |  | 3.9% | 0.1% |  |  |
| words: unknown |  | 0.0% | 0.1% |  |  |
| formulas: altered |  | 0.1% | 0.0% |  |  |
| formulas: boxed |  | 20.1% | 27.0% |  |  |
| formulas: editable, with braces or spaces added |  | 0.0% | 20.5% |  |  |
| formulas: shown, not editable |  | 9.4% | 1.1% |  |  |
| formulas: unknown |  | 2.6% | 0.3% |  |  |

## Is it drawn?

Share drawn in full, and in brackets the further share that is drawn with a gap.

| Object | Count | main | scientex | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| prose paragraph | 34135 | 86.1% (+0.3%) | 77.6% (+12.3%) | 3375 | 4742 |
| display math | 24854 | 87.4% (+0.5%) | 64.4% (+0.5%) | 661 | 6331 |
| heading | 15792 | 90.6% (+0.1%) | 95.3% (+1.7%) | 1236 | 321 |
| figure | 5400 | 41.6% (+1.5%) | 27.5% (+0.5%) | 433 | 1244 |
| theorem-like | 4808 | 79.8% | 41.8% (+10.0%) | 329 | 2037 |
| proof | 2047 | 72.6% | 48.3% (+14.4%) | 281 | 628 |
| other environment | 1786 | 44.1% (+9.0%) | 15.7% (+3.0%) | 57 | 670 |
| table | 1687 | 66.2% (+2.7%) | 75.6% (+15.2%) | 458 | 192 |
| list | 1684 | 84.9% (+0.2%) | 70.3% (+4.0%) | 81 | 324 |
| abstract | 736 | 87.1% (+0.3%) | 81.3% (+11.4%) | 83 | 79 |
| bibliography (.bib) | 583 | 89.5% (+0.2%) | 84.4% | 2 | 24 |
| bibliography (manual) | 386 | 68.9% | 27.2% (+0.5%) | 2 | 160 |
| algorithm | 162 | 29.0% (+28.4%) | 23.5% (+0.6%) | 9 | 62 |
| code | 118 | 67.8% | 68.6% | 12 | 11 |
| minipage | 35 | 57.1% (+14.3%) | 22.9% (+2.9%) | 0 | 3 |
| color box | 13 | 15.4% | 38.5% | 3 | 0 |
| columns | 7 | 100.0% | 85.7% | 0 | 1 |
| tikz | 5 | 80.0% | 80.0% | 0 | 0 |
| title block | 861 | 89.9% | 11.1% | 0 | 678 |

## Results by kind of document

Each document counts once, whatever its length: these are averages of each document's own share, over the targets that every run could answer. In brackets is where the average falls in 95% of 2,000 random redraws of these documents. It shows how much the result depends on which of them were sampled. It is not a test of significance, and the JSON summary has the range of every average.

| All | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all documents | 1000 | 78.3 (76.3 to 80.1) | 77.0 (75.2 to 78.8) | -1.3 (-3.3 to 0.7) | 69.9 (67.8 to 72.0) | 72.2 (70.2 to 74.2) | 2.3 (-0.1 to 4.6) | 81.2 (79.6 to 82.8) | 70.4 (69.1 to 71.8) | -10.8 (-12.2 to -9.3) |

| Field | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| astro-ph | 68 | 76.5 | 77.6 | 1.1 (-6.0 to 7.5) | 70.1 | 73.8 | 3.6 (-6.3 to 13.6) | 78.8 | 66.3 | -12.5 (-16.6 to -8.1) |
| cond-mat | 62 | 86.7 | 81.0 | -5.6 (-12.9 to 1.6) | 78.4 | 74.6 | -3.8 (-13.3 to 5.6) | 87.3 | 68.8 | -18.4 (-23.3 to -14.2) |
| cs | 121 | 79.5 | 80.4 | 0.8 (-4.1 to 6.2) | 67.7 | 74.6 | 7.0 (-0.5 to 14.6) | 83.4 | 74.7 | -8.7 (-12.9 to -4.5) |
| econ | 36 | 75.7 | 84.0 | 8.3 (-1.4 to 19.4) | 61.1 | 76.4 | 15.3 (-0.7 to 31.3) | 77.0 | 78.5 | 1.5 (-8.6 to 12.6) |
| eess | 53 | 81.1 | 78.3 | -2.8 (-12.3 to 6.1) | 71.7 | 73.0 | 1.3 (-9.4 to 12.1) | 81.0 | 69.4 | -11.6 (-16.9 to -7.0) |
| gr-qc | 43 | 73.8 | 76.7 | 2.9 (-5.2 to 11.6) | 69.8 | 76.7 | 7.0 (0.4 to 14.7) | 79.4 | 70.5 | -8.9 (-16.5 to -2.1) |
| hep-ex | 36 | 64.6 | 67.4 | 2.8 (-7.6 to 14.6) | 52.9 | 58.8 | 5.9 (-4.4 to 16.2) | 69.5 | 61.3 | -8.1 (-17.3 to 2.1) |
| hep-lat | 33 | 75.8 | 72.7 | -3.0 (-13.6 to 7.6) | 77.5 | 71.0 | -6.6 (-18.7 to 5.6) | 84.0 | 69.0 | -15.0 (-22.3 to -7.1) |
| hep-ph | 47 | 80.3 | 73.4 | -6.9 (-14.4 to 1.1) | 70.7 | 69.7 | -1.1 (-12.8 to 10.1) | 80.9 | 66.5 | -14.5 (-21.0 to -8.2) |
| hep-th | 42 | 76.8 | 73.8 | -3.0 (-12.2 to 7.3) | 74.2 | 78.0 | 3.8 (-3.6 to 11.7) | 81.4 | 71.8 | -9.6 (-14.6 to -4.9) |
| math | 86 | 76.8 | 68.8 | -8.0 (-15.8 to 0.0) | 71.4 | 67.6 | -3.8 (-11.6 to 4.4) | 83.1 | 67.7 | -15.4 (-21.8 to -8.8) |
| math-ph | 35 | 71.3 | 62.5 | -8.8 (-20.6 to 4.4) | 71.8 | 68.4 | -3.4 (-16.9 to 10.5) | 80.2 | 64.7 | -15.6 (-23.6 to -8.1) |
| nlin | 34 | 85.3 | 73.5 | -11.8 (-20.6 to -2.9) | 69.1 | 70.1 | 1.0 (-10.3 to 11.8) | 82.4 | 67.4 | -15.0 (-22.2 to -8.8) |
| nucl-ex | 32 | 64.1 | 69.5 | 5.5 (-3.9 to 15.6) | 59.9 | 70.1 | 10.2 (0.0 to 20.3) | 69.8 | 61.7 | -8.1 (-15.1 to 0.7) |
| nucl-th | 36 | 83.1 | 80.1 | -2.9 (-10.3 to 5.1) | 80.6 | 74.3 | -6.4 (-16.9 to 3.7) | 82.3 | 69.2 | -13.2 (-18.4 to -8.3) |
| physics | 61 | 82.8 | 86.2 | 3.4 (-2.9 to 10.2) | 76.2 | 78.6 | 2.3 (-5.7 to 10.7) | 87.0 | 76.1 | -11.0 (-15.4 to -6.8) |
| q-bio | 39 | 83.3 | 81.4 | -1.9 (-7.7 to 3.8) | 71.6 | 75.0 | 3.4 (-6.8 to 12.8) | 90.1 | 84.1 | -5.9 (-9.7 to -2.3) |
| q-fin | 34 | 83.8 | 87.5 | 3.7 (-7.4 to 14.7) | 64.0 | 78.7 | 14.7 (3.7 to 26.5) | 84.2 | 82.7 | -1.5 (-9.3 to 7.1) |
| quant-ph | 54 | 75.9 | 74.5 | -1.4 (-10.8 to 8.5) | 65.7 | 65.4 | -0.3 (-12.2 to 11.4) | 75.8 | 65.2 | -10.6 (-18.7 to -2.4) |
| stat | 48 | 78.6 | 82.3 | 3.6 (-7.8 to 15.1) | 66.0 | 66.7 | 0.7 (-11.8 to 12.8) | 76.4 | 69.9 | -6.5 (-15.0 to 1.7) |

| First version | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1. up to 2017 | 209 | 75.9 | 73.8 | -2.1 (-6.3 to 2.6) | 71.2 | 71.7 | 0.6 (-4.4 to 5.7) | 78.7 | 66.5 | -12.1 (-15.3 to -8.9) |
| 2. 2018 to 2022 | 255 | 76.0 | 75.2 | -0.8 (-4.4 to 3.1) | 67.7 | 67.2 | -0.5 (-4.8 to 3.9) | 78.3 | 67.7 | -10.6 (-13.4 to -7.6) |
| 3. 2023 and later | 536 | 80.3 | 79.1 | -1.2 (-4.0 to 1.3) | 70.5 | 74.8 | 4.3 (0.9 to 7.5) | 83.6 | 73.2 | -10.4 (-12.4 to -8.4) |

| Document class | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ACM | 5 | 80.0 * | 95.0 * | 15.0 (0.0 to 45.0) * | 62.5 * | 68.8 * | 6.3 (0.0 to 18.8) * | 83.2 * | 76.4 * | -6.8 (-17.7 to 0.6) * |
| AMS | 58 | 78.0 | 73.7 | -4.3 (-13.4 to 5.6) | 73.3 | 72.8 | -0.4 (-10.8 to 9.9) | 84.7 | 69.6 | -15.1 (-23.4 to -6.3) |
| Elsevier | 42 | 85.7 | 86.9 | 1.2 (-4.8 to 7.7) | 70.5 | 76.6 | 6.1 (-3.0 to 16.5) | 87.0 | 75.3 | -11.7 (-17.1 to -6.4) |
| IEEE | 52 | 81.7 | 77.9 | -3.8 (-10.6 to 1.9) | 70.4 | 72.7 | 2.3 (-8.2 to 12.6) | 81.5 | 68.3 | -13.2 (-19.5 to -6.6) |
| REVTeX | 230 | 82.9 | 79.4 | -3.5 (-8.0 to 1.0) | 71.7 | 70.5 | -1.2 (-5.9 to 3.6) | 80.9 | 70.0 | -10.9 (-13.6 to -8.1) |
| another class | 225 | 74.4 | 75.8 | 1.4 (-2.5 to 5.2) | 68.1 | 71.3 | 3.2 (-1.3 to 7.6) | 79.8 | 67.8 | -12.0 (-14.5 to -9.3) |
| article | 388 | 76.6 | 75.3 | -1.2 (-4.4 to 1.9) | 69.3 | 73.2 | 3.9 (-0.3 to 7.9) | 81.1 | 72.0 | -9.1 (-11.5 to -6.6) |

| Characters of text | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1. under 29k | 250 | 79.5 | 80.7 | 1.2 (-2.8 to 5.3) | 74.9 | 77.3 | 2.4 (-2.0 to 6.9) | 82.5 | 74.2 | -8.3 (-11.0 to -5.6) |
| 2. 29k to 47k | 250 | 80.1 | 80.3 | 0.2 (-3.4 to 3.9) | 72.2 | 75.2 | 3.0 (-1.9 to 8.0) | 82.1 | 71.5 | -10.6 (-13.6 to -7.6) |
| 3. 47k to 78k | 250 | 79.4 | 74.7 | -4.6 (-8.3 to -1.0) | 71.2 | 74.0 | 2.8 (-1.5 to 7.3) | 82.6 | 71.3 | -11.3 (-13.8 to -8.9) |
| 4. 78k or more | 250 | 74.3 | 72.3 | -2.0 (-6.1 to 2.3) | 61.5 | 62.7 | 1.1 (-3.7 to 6.0) | 77.6 | 64.7 | -13.0 (-16.4 to -9.5) |

| Author's own commands | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| none used | 442 | 83.8 | 83.2 | -0.7 (-3.0 to 1.7) | 75.2 | 82.3 | 7.1 (4.2 to 10.0) | 85.8 | 78.7 | -7.1 (-8.7 to -5.3) |
| used, none with arguments | 266 | 76.5 | 75.8 | -0.8 (-4.6 to 2.9) | 68.2 | 67.5 | -0.7 (-5.1 to 3.7) | 79.3 | 65.8 | -13.5 (-16.2 to -10.8) |
| used, some with arguments | 292 | 71.6 | 68.8 | -2.7 (-7.2 to 1.7) | 63.7 | 61.7 | -1.9 (-7.0 to 3.5) | 76.1 | 62.1 | -14.0 (-17.5 to -10.3) |

| Columns | Documents | Words: main | Words: scientex | Difference | Formulas: main | Formulas: scientex | Difference | Objects drawn: main | Objects drawn: scientex | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| one, or not stated | 728 | 77.7 | 76.1 | -1.6 (-3.8 to 0.7) | 69.2 | 72.2 | 2.9 (0.1 to 5.7) | 81.4 | 70.9 | -10.6 (-12.3 to -8.8) |
| two | 272 | 80.0 | 79.5 | -0.6 (-4.3 to 3.3) | 71.8 | 72.5 | 0.7 (-4.1 to 5.3) | 80.7 | 69.2 | -11.5 (-14.1 to -8.7) |

\* Fewer than 30 documents had something to measure: too few to compare with other rows.
