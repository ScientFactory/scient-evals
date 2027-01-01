# LaTeX Visual: main and scientex on papers-1000

Scient Desktop's `main` against the Scientex branch of [scient-desktop #1788](https://github.com/ScientFactory/scient-desktop/pull/1788), on all 1,000 papers.

- **Editing:** close. Scientex edits more formulas, but the suite understates formulas on `main` ([limits](../README.md#what-it-does-not-measure)). Words are about equal, with `main` slightly ahead.
- **Drawing:** Scientex draws more prose, headings and tables. `main` draws far more title blocks, display equations, theorems and figures.
- **Safety:** both opened every paper and kept every untouched source unchanged. On `main`, 3.1% of formula edits and 0.2% of word edits also changed other source ("altered"); none did on Scientex. These cases have not been checked by hand.

- **main:** tiptap, commit `8cbe24cbe44`, 2027-01-01
- **scientex:** scientex, commit `ae5608fa051`, 2027-01-01
- **Documents measured:** 1000 of 1000
- **main:** 0 failed to open, 0 changed without an edit, 72 fully drawn
- **scientex:** 0 failed to open, 0 changed without an edit, 4 fully drawn

## Can it be edited in place?

| Sampled target | Count | main | scientex | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| words | 3968 | 78.0% | 76.7% | 352 | 403 |
| formulas | 3895 | 67.1% | 71.5% | 625 | 453 |
| words: altered |  | 0.2% | 0.0% |  |  |
| words: boxed |  | 17.3% | 21.4% |  |  |
| words: missing |  | 0.5% | 1.7% |  |  |
| words: shown, not editable |  | 4.0% | 0.1% |  |  |
| words: unknown |  | 0.0% | 0.1% |  |  |
| formulas: altered |  | 3.1% | 0.0% |  |  |
| formulas: boxed |  | 20.1% | 26.9% |  |  |
| formulas: missing |  | 0.1% | 0.1% |  |  |
| formulas: shown, not editable |  | 9.6% | 1.1% |  |  |
| formulas: unknown |  | 0.0% | 0.3% |  |  |

## Is it drawn?

| Object | Count | main | scientex | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| prose paragraph | 34171 | 86.0% | 89.5% | 3328 | 2123 |
| display math | 24860 | 86.4% | 64.1% | 581 | 6113 |
| heading | 15808 | 90.9% | 96.6% | 1132 | 234 |
| figure | 5412 | 42.9% | 27.9% | 432 | 1239 |
| theorem-like | 4809 | 78.0% | 50.4% | 329 | 1654 |
| proof | 2047 | 72.6% | 62.6% | 281 | 485 |
| other environment | 1787 | 52.8% | 18.7% | 39 | 642 |
| table | 1696 | 68.4% | 90.3% | 431 | 60 |
| list | 1687 | 84.8% | 74.0% | 78 | 260 |
| abstract | 736 | 87.4% | 92.7% | 81 | 42 |
| bibliography (.bib) | 583 | 90.9% | 84.4% | 1 | 30 |
| bibliography (manual) | 389 | 68.1% | 27.5% | 2 | 159 |
| algorithm | 162 | 57.4% | 24.1% | 8 | 62 |
| code | 125 | 64.0% | 64.8% | 12 | 11 |
| minipage | 35 | 71.4% | 25.7% | 0 | 2 |
| color box | 13 | 15.4% | 38.5% | 3 | 0 |
| columns | 7 | 100.0% | 85.7% | 0 | 1 |
| tikz | 5 | 80.0% | 80.0% | 0 | 0 |
| title block | 850 | 774 | 96 | 0 | 678 |
