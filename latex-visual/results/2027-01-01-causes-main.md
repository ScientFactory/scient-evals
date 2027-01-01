# Why parts are boxed: main on papers-1000

What to take from it:

- **Figures are the largest group.** More than one image, spacing commands, `\includegraphics[scale=…]`, text beside the image and `minipage` or `\subfloat` layouts each box the whole figure. The first four fail even in a figure with nothing else in it.
- **Author's own commands** are next, and a definition early in a paper can box much of what follows.
- **A few small cases box ordinary objects:** `\label` beside an `align` inside `subequations`, a citation in a theorem's optional title, `\noindent` in some places, `\centerline`.

- **Version:** tiptap, commit `8cbe24cbe44`, 2027-01-01
- **Documents:** 1000
- **Boxed parts:** 14480, hiding 15726 objects. 8993 were examined, at most 30 in one document, spread evenly.
- **Confirmed cause:** 48.8%. Changing one thing in the whole document drew the part.
- **Confirmed, several causes together:** 6.6%
- **Suspected cause:** 32.4%. Something in the part is boxed even in a simple object, but no change tried was enough.
- **Unexplained:** 12.2%, of which 119 parts were given up early to keep the run short

## Causes, by number of documents

| Cause | Documents | Confirmed in | Confirmed with others | Suspected in | Documents using it | Mostly in | Drawn after the change | Boxed by the change | Shortest example |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |
| several images in one figure † | 301 | 71 |  | 261 | 366 | figure | 199 |  | arxiv-1406.6749v1@17164 |
| an uncommon command | 134 | 73 | 26 | 61 | 520 | prose paragraph, figure, heading | 223 |  | arxiv-2605.15058v1@52204 |
| `\vspace` | 120 | 43 | 34 | 75 | 369 | figure, table, code | 123 |  | arxiv-2208.13775v1@21144 |
| `\includegraphics[scale]` | 114 | 73 | 25 | 60 | 130 | figure, list | 302 |  | arxiv-1707.01768v1@20238 |
| text beside the figure | 104 |  |  | 104 | not counted | figure |  |  | arxiv-1305.3017v1@105879 |
| `\label` | 88 | 72 | 15 | 3 | 958 | prose paragraph, figure, table | 199 |  | arxiv-2105.10701v1@24194 |
| author's command made with `\newcommand`, no arguments | 80 | 41 | 8 | 45 | 396 | prose paragraph, theorem-like, heading | 196 |  | arxiv-0811.2508v1@12756 |
| `\hspace` | 74 | 7 | 8 | 65 | 223 | figure, table, list | 20 |  | arxiv-2510.05663v1@11900 |
| `\hfill` | 73 | 1 | 2 | 71 | 135 | figure | 4 |  | arxiv-2508.18498v1@8449 |
| `{minipage}` inside another object | 51 | 4 | 6 | 44 | 107 | figure, table, abstract | 8 |  | arxiv-2208.06918v1@31175 |
| author's command made with `\newcommand`, arguments | 50 | 26 | 8 | 23 | 254 | prose paragraph, heading, proof | 146 |  | arxiv-2410.16143v1@32463 |
| `{tikzpicture}` inside another object † | 50 | 6 |  | 47 | 80 | figure, display math | 16 |  | arxiv-2202.02718v1@71284 |
| a plain title block, in any form | 42 |  |  | 42 | not counted | title block |  |  | arxiv-1202.5138v1@5780 |
| author's command made with `\newcommand`, no arguments (earlier) | 40 | 26 | 11 | 7 | 662 | display math, prose paragraph, heading | 1443 | 1 | arxiv-2409.02051v1@6949 |
| `\noindent` | 40 | 19 | 8 | 17 | 329 | prose paragraph, abstract, figure | 41 |  | arxiv-2410.08416v1@13705 |
| `\centerline` | 39 | 23 | 13 | 19 | 69 | figure, prose paragraph, table | 72 |  | arxiv-1508.01856v1@6555 |
| `\subfloat` | 33 |  |  | 33 | 38 | figure |  |  | arxiv-2105.14475v1@39369 |
| `\centering` | 32 | 22 | 5 | 7 | 654 | figure, heading, list | 73 |  | arxiv-2107.03520v1@30180 |
| author's command made with `\def`, no arguments | 32 | 13 | 4 | 21 | 141 | prose paragraph, figure, theorem-like | 136 |  | arxiv-2408.02311v1@106171 |
| `\bf` | 31 | 12 | 5 | 18 | 356 | heading, prose paragraph, list | 49 |  | arxiv-2502.14077v1@52283 |
| an uncommon environment, in any form | 31 |  |  | 31 | 105 | other environment |  |  | arxiv-2212.14003v1@43678 |
| `\subfloat[…]` (its option) | 31 |  |  | 31 | 35 | figure |  |  | arxiv-2208.13775v1@75178 |
| `\cite` | 30 | 20 | 3 | 8 | 901 | theorem-like, prose paragraph, figure | 56 |  | arxiv-2507.18499v1@78292 |
| something earlier in the document | 29 |  |  | 29 | not counted | prose paragraph, display math, heading |  |  | arxiv-2208.14248v1@89603 |
| `\acknowledgments` | 28 | 24 | 1 | 3 | 41 | prose paragraph, other environment | 25 |  | arxiv-2105.04277v1@62554 |
| `\subfigure` | 27 | 1 | 1 | 26 | 31 | figure, list, other environment | 3 |  | arxiv-2306.02033v1@20338 |
| author's command made with `\newcommand`, arguments (earlier) | 25 | 12 | 11 | 13 | 491 | display math, prose paragraph, heading | 656 |  | arxiv-2201.12908v1@2269 |
| `{minipage}` […] (its option) | 24 | 1 |  | 23 | 49 | figure, minipage | 2 |  | arxiv-1510.00182v1@2039 |
| `\subfigure[…]` (its option) | 24 |  |  | 24 | 28 | figure, list, other environment |  |  | arxiv-2503.22045v1@31722 |
| `\vskip` | 23 | 13 | 9 | 13 | 69 | figure, prose paragraph, table | 39 |  | arxiv-2503.02722v1@75160 |
| `\ref` | 23 | 9 | 4 | 11 | 878 | prose paragraph, figure, list | 15 |  | arxiv-2203.05969v1@13710 |
| `\label` inside `{aligned}` | 21 | 21 |  | 2 | 26 | display math, theorem-like, list | 109 |  | arxiv-2501.10743v1@24845 |
| `\it` | 21 | 2 | 3 | 16 | 250 | prose paragraph, heading, abstract | 7 |  | arxiv-2303.16422v1@17650 |
| author's theorem […] (its option) | 20 | 19 |  | 3 | 108 | theorem-like | 65 |  | arxiv-2508.19440v1@37317 |
| `\label` inside `{split}` | 19 | 17 | 1 | 1 | 23 | display math, theorem-like, list | 93 |  | arxiv-1801.02460v1@42413 |
| `\includegraphics[width]` | 19 | 14 | 4 | 7 | 636 | figure | 47 |  | arxiv-2107.03520v1@30180 |
| `{figure}` […] (its option) | 19 | 13 | 2 | 4 | 608 | figure, heading, list | 33 |  | arxiv-2107.03520v1@30180 |
| `\text` | 19 | 11 | 2 | 6 | 503 | prose paragraph, list, theorem-like | 16 |  | arxiv-2501.14879v1@6826 |
| an uncommon command (earlier) | 19 | 9 | 6 | 9 | 289 | other environment, prose paragraph, display math | 118 | 12 | arxiv-2211.05698v1@2179 |
| author's theorem (earlier) | 19 |  | 2 | 17 | 311 | theorem-like, prose paragraph |  |  | arxiv-2604.12252v1@42650 |
| `\abstract` | 17 | 15 | 2 |  | 61 | prose paragraph | 15 |  | arxiv-2211.10680v1@939 |
| `\setlength` | 17 | 5 | 4 | 11 | 110 | figure, list, heading | 11 |  | arxiv-1110.5212v1@22141 |
| author's environment (earlier) | 17 |  | 2 | 16 | 49 | proof, display math, other environment |  |  | arxiv-2312.16094v1@138343 |
| `\citep` | 16 | 10 | 3 | 4 | 165 | prose paragraph, list, theorem-like | 23 |  | arxiv-2110.11985v1@46261 |
| author's command made with `\def`, no arguments (earlier) | 16 | 8 | 6 | 7 | 298 | prose paragraph, heading, display math | 213 | 1 | arxiv-2505.15611v1@3484 |
| `\small` | 15 | 7 | 5 | 7 | 229 | figure, bibliography (manual), list | 37 |  | arxiv-1701.05961v1@3158 |
| `\rm` | 15 | 6 | 1 | 9 | 300 | prose paragraph, theorem-like, list | 9 |  | arxiv-1110.5212v1@33155 |
| `\setminus` (earlier) | 15 |  | 10 | 6 | 104 | prose paragraph |  |  | arxiv-1610.05552v1@274942 |
| `\input` (earlier) | 14 | 14 | 6 | 6 | 17 | prose paragraph, display math, heading | 746 |  | arxiv-1311.1382v1@996 |
| `\color` | 14 | 10 | 1 | 5 | 40 | prose paragraph, figure, list | 31 |  | arxiv-2503.14217v1@55007 |
| `\;` | 14 | 8 | 2 | 4 | 258 | prose paragraph, theorem-like, algorithm | 32 |  | arxiv-2505.20738v1@73137 |
| an uncommon environment inside another object | 14 | 5 | 3 | 6 | 77 | table, theorem-like, proof | 7 |  | arxiv-2602.23487v1@33628 |
| `{center}` inside another object | 13 | 8 | 5 |  | 229 | figure, table | 91 |  | arxiv-1406.7689v1@101158 |
| `\center` | 13 | 6 | 6 | 5 | 18 | figure, table, heading | 19 |  | arxiv-2205.06730v1@88628 |
| `{array}`, in any form | 13 |  |  | 13 | 15 | other environment |  |  | arxiv-2206.14825v1@35632 |
| `\IEEEPARstart` | 12 | 11 |  | 1 | 14 | prose paragraph | 11 |  | arxiv-2511.18724v1@3528 |
| `{proof}` […] (its option) | 12 | 10 |  | 3 | 60 | proof | 72 |  | arxiv-2606.10185v1@196232 |
| `\pacs` | 12 | 2 |  | 10 | 58 | prose paragraph, abstract, other environment | 2 |  | arxiv-2201.07214v1@4417 |
| `\quad` | 12 |  | 1 | 11 | 391 | figure, display math |  |  | arxiv-1010.4131v1@37587 |
| `\indent` | 11 | 10 | 2 | 2 | 17 | prose paragraph, heading, figure | 17 |  | arxiv-2307.14033v1@4114 |

A document counts in each column where it has such a part, so the columns can add up to more than the first.

† The change also removed content, so it shows where the problem is and not what a fix would gain.

## Causes that must be fixed together

|  | Parts |
| --- | ---: |
| author's command made with `\def`, arguments (earlier) + author's command made with `\def`, no arguments (earlier) | 61 |
| `\centerline` + `\includegraphics[scale]` | 38 |
| author's command made with `\let` (earlier) + author's command made with `\newcommand`, arguments (earlier) + author's command made with `\newcommand`, no arguments (earlier) | 38 |
| author's command made with `\def`, no arguments (earlier) + author's command made with `\newcommand`, no arguments (earlier) | 18 |
| author's command made with `\newcommand`, no arguments (earlier) + author's environment (earlier) | 17 |
| an uncommon command (earlier) + author's command made with `\newcommand`, arguments (earlier) | 16 |
| `\setminus` (earlier) + author's command made with `\newcommand`, arguments (earlier) | 13 |
| author's command made with `\newcommand`, arguments (earlier) + author's command made with `\newcommand`, no arguments (earlier) | 13 |
| `\includegraphics[scale]` + `\vspace` | 12 |
| `\setlength` + `\vspace` | 11 |

## What the editor says

|  | Parts |
| --- | ---: |
| reading: the environment or something in it | 4384 |
| reading: an earlier command changes TeX | 2243 |
| reading: a command or option | 1915 |
| reading: the environment's definition | 286 |
| title | 87 |
| drawing: read, but not drawn | 78 |

## Still unexplained

|  | Parts |
| --- | ---: |
| prose paragraph: reading: a command or option | 225 |
| prose paragraph: reading: a command or option (drawn when alone) | 107 |
| table: reading: the environment or something in it | 102 |
| display math: reading: a command or option | 82 |
| figure: reading: the environment or something in it | 80 |
| display math: reading: the environment or something in it | 52 |
| prose paragraph: reading: an earlier command changes TeX (drawn when alone) | 52 |
| display math: reading: a command or option (drawn when alone) | 50 |
| bibliography (manual): reading: the environment or something in it | 39 |
| prose paragraph: reading: an earlier command changes TeX | 27 |
| algorithm: reading: the environment or something in it | 22 |
| bibliography (manual): reading: an earlier command changes TeX | 21 |
