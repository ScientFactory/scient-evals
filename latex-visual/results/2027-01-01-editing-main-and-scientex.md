# Editing in LaTeX Visual: main and scientex on papers-1000

- **main:** tiptap, commit `8cbe24cbe44`, 2027-01-01, 0 failed
- **scientex:** scientex, commit `ae5608fa051`, 2027-01-01, 0 failed
- **Documents measured:** 1000 of 1000

## In short

Each percentage is the share of attempts that worked exactly. Higher is better. Percentages under 100% mean "could not be done in Visual" far more often than "damaged the file".

- **`main` edits well wherever it shows text.** Typing, deleting, bold, Enter and joining all work in about 87% of attempts. Nearly all the rest is text that is only shown as source. In captions that share is 63%.
- **Scientex types as well as `main`, but it cannot yet write a paper.** Enter starts a new paragraph in 10% of attempts, and joining works in 5%: both need a paragraph without commands, citations or line breaks. `^`, `{` and `~` are refused in text, and titles cannot be edited.
- **After a change, neither page shows something else than its source,** except in 29 papers in Scientex. In the 25 of them that were examined, only the space below a paragraph differs.
- **Scientex does much less work for each letter.** In invented papers of 10, 100 and 300 pages, a letter took 3, 8 and 24 ms on `main`, and under 1 ms at every length in Scientex (the best of three runs). On `main` the letter appears before this work starts.

### What to fix first

On `main`:

1. **Enter can block later changes.** After an Enter that worked, `main` refused a later change in 143 of 698 papers, and 15.2% of all later changes, against 1.4% before the first Enter. One cause is confirmed in the app: a two-column paper with a part that is only shown as source. Press Enter before "beta", then type after "delta":

   ```latex
   \documentclass[twocolumn]{article}
   \begin{document}
   First alpha beta gamma.

   \unknowncommand{a}{b}

   Second delta here.
   \end{document}
   ```

2. **Spaces pile up after Enter in a quote, theorem or similar block.** Each later change there adds one more space before the new empty line. It prints the same. Most of "also rewrote" in the sitting comes after an Enter.
3. **Captions, lists, proofs and tables** are the parts most often shown only as source. The [causes](2027-01-01-causes-main.md) say why.
4. **Some titles are not shown at all,** in papers whose class prints the title without `\maketitle`.

In Scientex:

1. **Enter and joining** in paragraphs with commands, citations or line breaks.
2. **A space next to another space** in a caption or a table cell is refused, and the word after it is held back. Typing the word first and then the space works. This is most of "refused" in those two rows.
3. **`^`, `{` and `~`** in text.
4. **Titles.**

The times below come from a busy computer. Use them only to compare the two columns.

## Does the change do what it should?

Share of attempts after which the source holds exactly the intended change and nothing else.

| Change | Attempts | main | scientex | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| type a word | 1952 | 87.1% | 91.6% | 198 | 112 |
| type one letter, eight times | 972 | 87.4% | 92.7% | 95 | 44 |
| type a word after a formula or command | 510 | 85.7% | 85.9% | 50 | 49 |
| delete a word | 1951 | 87.1% | 91.6% | 192 | 106 |
| type `50% & a_b #1 $5` | 1950 | 87.4% | 86.4% | 127 | 147 |
| type `x^2 {y} ~z` | 970 | 87.5% | 0.0% | 0 | 849 |
| make a word bold | 1946 | 87.1% | 88.1% | 136 | 118 |
| press Enter inside a paragraph | 1948 | 87.2% | 10.0% | 0 | 1504 |
| join two paragraphs | 1684 | 87.2% | 4.6% | 1 | 1393 |
| type a word in a heading | 934 | 89.5% | 96.0% | 73 | 13 |
| type a word in a caption | 775 | 36.3% | 20.4% | 121 | 244 |
| type a word in an abstract | 758 | 86.7% | 86.3% | 77 | 80 |
| type a word in bold or italic text | 549 | 68.9% | 64.5% | 49 | 73 |
| type a word in a title | 465 | 84.7% | 0.2% | 1 | 394 |
| type a word in a list item | 395 | 74.4% | 67.6% | 25 | 52 |
| type a word in a footnote | 332 | 71.7% | 69.0% | 26 | 36 |
| type a word in a table cell | 240 | 67.1% | 27.5% | 29 | 124 |
| type a word in a theorem | 176 | 74.4% | 54.0% | 14 | 50 |
| type a word in a proof | 170 | 67.1% | 50.0% | 28 | 57 |

### Enter and joining, by what the paragraph holds

A paragraph counts under the hardest thing in it. For joining, both paragraphs count.

| Paragraph | Enter: attempts | main | scientex | Join: attempts | main | scientex |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| words only | 149 | 95.3% | 89.3% | 61 | 90.2% | 77.0% |
| with formulas | 105 | 91.4% | 52.4% | 55 | 94.5% | 49.1% |
| with line breaks | 189 | 94.2% | 0.0% | 91 | 84.6% | 0.0% |
| with commands | 1505 | 85.2% | 0.5% | 1477 | 87.0% | 0.2% |

## When it does not

- **Also rewrote:** the change is right, but other source got another spelling that prints the same, such as `--` turned into `–`.
- **Shown as source:** the editor shows this part as a box of source, or offers no text there.
- **Refused:** the text is editable, but the editor does not make this change.
- **Stopped:** it accepted only some of the keys.
- **Something else:** the source changed, but not as asked.
- **Error:** the editor's code failed.
- **Not reached:** the suite could not find the place. This says nothing about the editor, and does not count as gained or lost.

| main | Also rewrote | Shown as source | Refused | Stopped | Something else | Error | Not reached |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| type a word | 0.0% | 12.7% | 0.2% | 0.0% | 0.0% | 0.0% | 0.1% |
| type one letter, eight times | 0.0% | 12.1% | 0.4% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word after a formula or command | 0.0% | 14.1% | 0.2% | 0.0% | 0.0% | 0.0% | 0.0% |
| delete a word | 0.1% | 12.3% | 0.3% | 0.0% | 0.1% | 0.0% | 0.2% |
| type `50% & a_b #1 $5` | 0.1% | 12.3% | 0.2% | 0.0% | 0.0% | 0.0% | 0.0% |
| type `x^2 {y} ~z` | 0.0% | 12.2% | 0.3% | 0.0% | 0.0% | 0.0% | 0.0% |
| make a word bold | 0.0% | 12.7% | 0.2% | 0.0% | 0.0% | 0.0% | 0.1% |
| press Enter inside a paragraph | 0.0% | 12.0% | 0.7% | 0.0% | 0.1% | 0.0% | 0.0% |
| join two paragraphs | 0.0% | 9.9% | 0.3% | 0.0% | 0.0% | 0.0% | 2.6% |
| type a word in a heading | 0.0% | 10.2% | 0.2% | 0.0% | 0.0% | 0.0% | 0.1% |
| type a word in a caption | 0.0% | 63.4% | 0.3% | 0.0% | 0.0% | 0.0% | 0.1% |
| type a word in an abstract | 0.0% | 13.3% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in bold or italic text | 0.0% | 29.9% | 1.1% | 0.0% | 0.0% | 0.0% | 0.2% |
| type a word in a title | 0.0% | 11.6% | 1.1% | 0.0% | 0.0% | 0.0% | 2.6% |
| type a word in a list item | 0.0% | 25.1% | 0.5% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a footnote | 0.3% | 26.5% | 0.9% | 0.0% | 0.0% | 0.0% | 0.6% |
| type a word in a table cell | 0.0% | 32.9% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a theorem | 0.0% | 25.0% | 0.6% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a proof | 0.0% | 32.9% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

| scientex | Also rewrote | Shown as source | Refused | Stopped | Something else | Error | Not reached |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| type a word | 0.0% | 8.3% | 0.1% | 0.0% | 0.0% | 0.0% | 0.0% |
| type one letter, eight times | 0.0% | 7.3% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word after a formula or command | 0.0% | 14.1% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| delete a word | 0.0% | 8.4% | 0.1% | 0.0% | 0.0% | 0.0% | 0.0% |
| type `50% & a_b #1 $5` | 0.0% | 8.3% | 0.1% | 5.2% | 0.0% | 0.0% | 0.0% |
| type `x^2 {y} ~z` | 0.0% | 8.2% | 0.1% | 91.6% | 0.0% | 0.0% | 0.0% |
| make a word bold | 0.0% | 8.4% | 3.5% | 0.0% | 0.0% | 0.0% | 0.0% |
| press Enter inside a paragraph | 0.0% | 7.8% | 0.4% | 0.0% | 81.8% | 0.0% | 0.0% |
| join two paragraphs | 0.0% | 7.2% | 88.2% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a heading | 0.0% | 4.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a caption | 0.0% | 63.9% | 15.7% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in an abstract | 0.0% | 13.7% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in bold or italic text | 0.0% | 34.6% | 0.9% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a title | 0.0% | 99.8% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a list item | 0.0% | 32.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a footnote | 0.0% | 31.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a table cell | 0.0% | 10.8% | 61.7% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a theorem | 0.0% | 46.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type a word in a proof | 0.0% | 50.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Can it be taken back?

After an exact change, the opposite change is made by hand: delete the typed word, join what was split, make the word plain again. The source must then be the original (after Enter, one space or line break may stand between the two words). Undo must give the original, byte for byte.

|  | main | scientex |
| --- | ---: | ---: |
| A typed word, deleted | 100.0% of 5185 | 100.0% of 4594 |
| Enter, joined again | 99.5% of 1699 | 96.4% of 195 |
| Bold, made plain | 99.8% of 1695 | 100.0% of 1714 |
| Any change, with undo | needs a browser | 100.0% of 10490 |

## A sitting

Up to 12 changes, one after the other in the same open document. Every planned change counts, also when an earlier one went wrong. At the end, what the page shows must equal the same source opened afresh.

|  | main | scientex |
| --- | ---: | ---: |
| Exactly right | 77.7% of 11569 | 79.4% of 11569 |
| Right, but also rewrote other source | 2.5% | 0.0% |
| Shown as source | 12.2% | 7.9% |
| Refused, or stopped half-way | 7.4% | 1.6% |
| Refused before the first Enter that worked | 1.4% of 5728 | 0.8% of 10724 |
| Refused after it | 15.2% of 5126 | 0.1% of 731 |
| Documents with a refusal after it | 20.5% of 698 | 0.9% of 108 |
| Did something else | 0.1% | 11.2% |
| Place lost after an earlier change | 0.0% | 0.0% |
| Documents with every change right | 55.2% of 969 | 14.8% of 969 |
| First change that was not right, most often | type a word (152), type `50% & a_b #1 $5` (81) | press Enter inside a paragraph (625), type a word (64) |
| Page right at the end | 100.0% of 909 changed documents | 97.0% of 962 changed documents |

## How long it takes

Milliseconds in the editor's own code: the median and, in brackets, the slowest 5%. Changes are timed from the changed text to the new source, and only where every version made exactly the right change. Drawing on the screen, the browser's own work and the app's other checks are not included, so this is not the delay a person sees.

| Characters in the document | Documents | Open: main | Open: scientex | One letter: main | One letter: scientex |
| --- | ---: | ---: | ---: | ---: | ---: |
| under 30,000 | 191 | 23 (76) | 32 (111) | 4.2 (100) | 0.7 (1.9) |
| 30,000 to 60,000 | 352 | 45 (135) | 61 (214) | 7.4 (190) | 0.8 (2.2) |
| 60,000 to 120,000 | 315 | 103 (288) | 118 (351) | 13 (436) | 1.0 (3.1) |
| 120,000 or more | 142 | 238 (1133) | 239 (959) | 27 (651) | 1.2 (5.1) |

| Characters in the document | Enter: main | Enter: scientex | Join: main | Join: scientex | Bold: main | Bold: scientex |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| under 30,000 | 4.4 (136) | 1.5 (12) | 5.6 (90) | 1.3 (15) | 4.2 (126) | 0.9 (5.0) |
| 30,000 to 60,000 | 9.8 (234) | 2.8 (9.1) | 5.3 (190) | 2.8 (56) | 6.5 (220) | 1.1 (3.5) |
| 60,000 to 120,000 | 13 (387) | 3.5 (34) | 11 (505) | 3.4 (14) | 10 (419) | 1.3 (4.3) |
| 120,000 or more | 15 (383) | 6.4 (31) | 27 (512) | 15 (50) | 18 (674) | 1.6 (8.9) |
