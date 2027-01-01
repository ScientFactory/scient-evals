# Why parts are boxed: scientex on papers-1000

What to take from it:

- **Title blocks** fail on more than one `\author`, and on mathematics or accents in the title and the names.
- **`~` in mathematics** boxes an equation by itself, in 165 papers with no other change needed. It looks like a small fix with a large gain.
- **Author's own commands** without arguments are the largest cause in equations.
- **Captions** box their figure when they hold a citation, a reference or `~`. Several images and spacing commands box it too, as on `main`.
- **Most boxes are not reading problems.** Of the boxed parts that were examined, the engine reads 57% and has no way to draw them yet.

- **Version:** scientex, commit `ae5608fa051`, 2027-01-01
- **Documents:** 1000
- **Boxed parts:** 20975, hiding 22113 objects. 13867 were examined, at most 30 in one document, spread evenly.
- **Confirmed cause:** 40.7%. Changing one thing in the whole document drew the part.
- **Confirmed, several causes together:** 8.6%
- **Suspected cause:** 41.8%. Something in the part is boxed even in a simple object, but no change tried was enough.
- **Unexplained:** 8.9%, of which 23 parts were given up early to keep the run short

## Causes, by number of documents

| Cause | Documents | Confirmed in | Confirmed with others | Suspected in | Documents using it | Mostly in | Drawn after the change | Boxed by the change | Shortest example |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |
| more than one `\author` † | 271 | 98 |  | 173 | 349 | title block | 98 |  | arxiv-2505.07223v1@6319 |
| author's command made with `\newcommand`, no arguments | 236 | 170 | 96 | 155 | 396 | display math, prose paragraph, theorem-like | 1296 |  | arxiv-2112.07861v1@1210 |
| several images in one figure † | 231 | 29 |  | 220 | 366 | figure | 63 |  | arxiv-1406.6749v1@17164 |
| ~ in mathematics | 209 | 165 | 62 | 73 | 266 | display math, prose paragraph, figure | 694 |  | arxiv-2506.11173v1@24667 |
| `\cite` | 178 | 64 | 51 | 97 | 901 | figure, theorem-like, prose paragraph | 125 |  | arxiv-1012.4507v1@2748 |
| an uncommon command | 163 | 80 | 57 | 73 | 520 | display math, figure, prose paragraph | 276 |  | arxiv-2208.13775v1@4692 |
| `\ref` | 159 | 17 | 43 | 114 | 878 | figure, proof, display math | 25 |  | arxiv-2102.06898v1@64252 |
| ~ | 145 | 4 | 19 | 128 | 749 | figure | 6 |  | arxiv-2412.02358v1@63044 |
| `\author` in the title block † | 134 | 134 |  |  | 840 | title block | 135 |  | arxiv-2410.18783v1@3947 |
| author's command made with `\newcommand`, arguments | 129 | 80 | 46 | 90 | 254 | display math, prose paragraph, theorem-like | 333 |  | arxiv-2411.06604v1@27751 |
| `\vspace` | 116 | 25 | 44 | 79 | 369 | figure, display math, title block | 45 |  | arxiv-2402.16320v1@18750 |
| `\rm` | 109 | 17 | 6 | 92 | 300 | figure, display math, theorem-like | 32 |  | arxiv-2201.01976v1@6104 |
| `\bf` | 103 | 16 | 20 | 80 | 356 | display math, bibliography (manual), figure | 26 |  | arxiv-2511.23320v1@1383 |
| mathematics in `\author` † | 92 | 24 |  | 68 | 154 | title block | 24 |  | arxiv-2512.17689v1@1912 |
| an uncommon environment, in any form | 85 |  |  | 85 | 105 | other environment, display math |  |  | arxiv-0908.3933v1@16318 |
| mathematics in `\title` † | 80 | 5 |  | 75 | 85 | title block | 5 |  | arxiv-2510.09334v1@4734 |
| author's command made with `\def`, no arguments | 73 | 48 | 19 | 56 | 141 | display math, prose paragraph, theorem-like | 450 |  | arxiv-2408.02311v1@2690 |
| text beside the figure | 70 |  |  | 70 | not counted | figure |  |  | arxiv-1305.3017v1@105879 |
| an accent such as `\'`e | 63 | 21 | 19 | 25 | 507 | figure, title block, bibliography (manual) | 24 |  | arxiv-2606.10664v1@3496 |
| `\hfill` | 62 | 6 | 3 | 55 | 135 | figure, display math, other environment | 9 |  | arxiv-0903.2854v1@4882 |
| an accent such as `\'`e in `\author` | 62 |  |  | 62 | 122 | title block |  |  | arxiv-2502.00325v1@2767 |
| `\small` | 61 | 29 | 15 | 30 | 229 | figure, display math, title block | 91 |  | arxiv-1708.03004v1@2220 |
| `{acknowledgments}`, in any form | 58 |  |  | 58 | 66 | other environment |  |  | arxiv-2603.00703v1@63548 |
| `\label` | 57 | 40 | 19 | 2 | 958 | prose paragraph, figure, display math | 135 |  | arxiv-2303.00338v1@36867 |
| `\hspace` | 57 | 5 | 7 | 52 | 223 | figure, display math | 8 |  | arxiv-1302.3356v1@4865 |
| `\it` | 56 | 7 | 7 | 47 | 250 | figure, bibliography (manual), other environment | 9 |  | arxiv-2103.08679v1@1108 |
| `\%` | 51 | 7 | 6 | 41 | 496 | figure | 8 |  | arxiv-2503.22045v1@42144 |
| a plain title block, in any form | 49 |  |  | 49 | not counted | title block |  |  | arxiv-2410.02773v1@6612 |
| `\em` | 48 |  | 17 | 33 | 133 | bibliography (manual), figure, list |  |  | arxiv-0805.3222v1@30483 |
| class revtex4-2 (earlier) | 47 | 3 | 26 | 41 | 96 | figure, display math, bibliography (manual) | 66 |  | arxiv-2607.10989v1@5603 |
| `\abstract` | 45 | 43 | 2 |  | 61 | prose paragraph, other environment | 49 |  | arxiv-1612.00329v1@10529 |
| `\eqref` | 45 | 8 | 20 | 24 | 300 | figure, display math, algorithm | 12 |  | arxiv-2312.15381v1@7129 |
| `{minipage}` inside another object | 42 | 2 | 5 | 37 | 107 | figure, other environment, table | 5 |  | arxiv-1506.07391v1@1760 |
| `\newblock` | 41 | 4 | 19 | 18 | 54 | bibliography (manual) | 4 |  | arxiv-2607.27246v1@9422 |
| `\bibitem[…]` (its option) | 41 | 3 | 16 | 22 | 52 | bibliography (manual) | 3 |  | arxiv-2412.01760v1@25745 |
| `{frontmatter}`, in any form | 40 |  |  | 40 | 40 | other environment |  |  | arxiv-1307.4415v1@2680 |
| class IEEEtran (earlier) | 39 | 3 | 26 | 34 | 44 | figure, display math, theorem-like | 3 |  | arxiv-1710.00782v1@40533 |
| author's command made with `\newcommand`, no arguments (earlier) | 37 | 14 | 26 | 4 | 662 | display math, prose paragraph, figure | 272 | 22 | arxiv-2203.09484v1@43079 |
| `\bf` in `\title` | 35 |  |  | 35 | 37 | title block |  |  | arxiv-1512.08329v1@875 |
| `\centerline` | 34 | 12 | 20 | 19 | 69 | figure, other environment | 28 |  | arxiv-1508.01856v1@6555 |
| class revtex4-1 (earlier) | 34 | 1 | 14 | 32 | 68 | figure, display math, bibliography (manual) | 1 |  | arxiv-2207.14786v1@2865 |
| `{IEEEkeywords}`, in any form | 32 |  |  | 32 | 35 | other environment |  |  | arxiv-2105.14475v1@6422 |
| `\over` | 30 | 19 | 9 | 11 | 43 | display math, other environment | 85 |  | arxiv-2307.08134v1@27332 |
| class revtex4 (earlier) | 30 | 2 | 8 | 26 | 66 | figure, bibliography (manual), prose paragraph | 2 |  | arxiv-2201.07214v1@4610 |
| author's environment, in any form | 30 |  |  | 30 | 238 | theorem-like, other environment |  |  | arxiv-2507.18499v1@238514 |
| author's theorem […] (its option) | 29 | 19 |  | 14 | 108 | theorem-like | 40 |  | arxiv-2601.22117v1@40630 |
| author's command made with `\DeclareMathOperator` | 29 | 9 | 3 | 22 | 74 | display math, theorem-like, proof | 10 |  | arxiv-0901.0537v1@82447 |
| `\footnotesize` | 29 | 2 | 4 | 23 | 132 | figure, display math, bibliography (manual) | 2 |  | arxiv-2604.09250v1@28150 |
| `\mathrm` | 28 | 24 | 7 |  | 328 | prose paragraph, display math, abstract | 80 |  | arxiv-2607.11642v1@40723 |
| `\left` … `\right` | 28 | 19 | 12 |  | 699 | display math, prose paragraph, list | 31 |  | arxiv-2601.08934v1@62918 |
| `\i` | 28 | 1 | 8 | 19 | 59 | bibliography (manual), other environment | 1 |  | arxiv-2511.07462v1@13970 |
| `\noindent` | 27 | 20 | 3 | 6 | 329 | prose paragraph, figure, display math | 46 |  | arxiv-2208.13775v1@22027 |
| `{widetext}`, in any form | 27 |  |  | 27 | 31 | other environment |  |  | arxiv-2106.00533v1@2610 |
| `{titlepage}`, in any form | 27 |  |  | 27 | 29 | other environment |  |  | arxiv-1906.02891v1@1639 |
| `\dag` | 26 | 23 | 5 | 4 | 52 | display math | 53 |  | arxiv-1303.3861v1@8285 |
| `\ket` | 25 | 12 | 15 | 14 | 33 | display math, figure | 36 |  | arxiv-2410.15565v1@12792 |
| author's command made with `\newcommand`, arguments (earlier) | 25 | 11 | 15 | 14 | 491 | display math, figure, prose paragraph | 88 | 22 | arxiv-2012.15381v1@86201 |
| `\footnote` | 25 | 11 | 11 | 3 | 402 | title block, display math, prose paragraph | 11 |  | arxiv-2509.18887v1@2114 |
| `\citep` | 25 | 10 | 4 | 15 | 165 | figure, algorithm, list | 17 |  | arxiv-1311.3186v1@7652 |
| `\␣` (a space) | 25 |  |  | 25 | 463 | figure |  |  | arxiv-0805.3222v1@30483 |

A document counts in each column where it has such a part, so the columns can add up to more than the first.

† The change also removed content, so it shows where the problem is and not what a fix would gain.

## Causes that must be fixed together

|  | Parts |
| --- | ---: |
| author's command made with `\newcommand`, arguments + author's command made with `\newcommand`, no arguments | 42 |
| author's command made with `\newcommand`, no arguments + author's command made with `\newcommand`, no arguments (earlier) | 29 |
| author's command made with `\newcommand`, no arguments + ~ in mathematics | 27 |
| `\makeatletter` (earlier) + class revtex4-2 (earlier) | 18 |
| `\makeatletter` (earlier) + author's command made with `\let` (earlier) + author's command made with `\newcommand`, arguments (earlier) + author's command made with `\newcommand`, no arguments (earlier) | 16 |
| author's command made with `\newcommand`, arguments + author's command made with `\newcommand`, no arguments (earlier) | 15 |
| author's command made with `\newcommand`, no arguments + class revtex4-2 (earlier) | 13 |
| `\setlength` (earlier) + author's command made with `\newcommand`, no arguments | 12 |
| `\vspace` + class IEEEtran (earlier) | 12 |
| an uncommon command + author's command made with `\newcommand`, no arguments | 12 |

## What the editor says

|  | Parts |
| --- | ---: |
| drawing: read, but not drawn | 7918 |
| reading: the environment or something in it | 2920 |
| reading: an earlier command changes TeX | 1500 |
| title | 765 |
| reading: a command or option | 601 |
| reading: the environment's definition | 163 |

## Still unexplained

|  | Parts |
| --- | ---: |
| figure: drawing: read, but not drawn | 285 |
| prose paragraph: reading: a command or option | 211 |
| display math: drawing: read, but not drawn | 160 |
| prose paragraph: drawing: read, but not drawn | 151 |
| prose paragraph: reading: an earlier command changes TeX | 38 |
| theorem-like: drawing: read, but not drawn | 34 |
| figure: reading: the environment or something in it | 32 |
| algorithm: drawing: read, but not drawn | 27 |
| table: reading: the environment or something in it | 24 |
| algorithm: reading: the environment or something in it | 20 |
| proof: drawing: read, but not drawn | 17 |
| other environment: drawing: read, but not drawn | 15 |
