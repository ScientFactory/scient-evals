// Turn one or two runs of edit.mjs into numbers and a report.
import { readFileSync } from "node:fs";

export function readRun(path) {
  const [head, ...docs] = readFileSync(path, "utf8").trim().split("\n").map((line) => JSON.parse(line));
  return { meta: head.meta, docs: new Map(docs.map((d) => [d.id, d])) };
}
export const labels = {
  type: "type a word", key: "type one letter, eight times", beside: "type a word after a formula or command", remove: "delete a word", symbols: "type `50% & a_b #1 $5`", rare: "type `x^2 {y} ~z`", bold: "make a word bold",
  split: "press Enter inside a paragraph", join: "join two paragraphs",
};
const label = (name) => labels[name] ?? name.replace(/^in: /, "type a word in a ").replace(/ a abstract/, " an abstract").replace(/a bold or italic text/, "bold or italic text");
const groups = ["words only", "with formulas", "with line breaks", "with commands"];
// What one timed change is. They are never mixed, because a word is several keys and a letter is one.
const timed = { key: "One letter", split: "Enter", join: "Join", bold: "Bold" };
const at = (sorted, q) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * q))];
export function spread(values) {
  const v = values.toSorted((a, b) => a - b);
  return v.length ? { n: v.length, median: at(v, 0.5), p95: at(v, 0.95), worst: v.at(-1) } : undefined;
}

export function summarize(runs) {
  if (runs.length > 2) throw new Error("Give one run or two");
  const [a, b] = runs, docs = [...a.docs.keys()];
  if (b) {
    for (const k of ["collection", "documents"]) if (a.meta[k] !== b.meta[k]) throw new Error(`The runs differ in ${k}, so they cannot be compared`);
    if (a.docs.size !== b.docs.size) throw new Error("The runs measured different documents, so they cannot be compared");
    for (const id of docs) {
      const [x, y] = [a.docs.get(id), b.docs.get(id)];
      if (!y) throw new Error(`Only one of the runs measured ${id}, so they cannot be compared`);
      if (!x.error && !y.error && (x.source !== y.source || x.plan !== y.plan)) throw new Error(`${id}: the runs measured different documents or targets`);
    }
  }
  const whole = docs.filter((id) => runs.every((r) => !r.docs.get(id).error)), ids = whole.filter((id) => !a.docs.get(id).skipped), of = (id) => runs.map((r) => r.docs.get(id));
  const ops = {}, enter = {}, times = [];
  const fresh = () => ({ n: 0, outcomes: runs.map(() => ({})), back: runs.map(() => [0, 0]), undo: runs.map(() => [0, 0]), gained: 0, lost: 0 });
  const count = (g, got) => {
    g.n++;
    got.forEach((o, k) => {
      g.outcomes[k][o.r] = (g.outcomes[k][o.r] ?? 0) + 1;
      if (o.back) { g.back[k][1]++; g.back[k][0] += o.back === "done"; }
      if (o.undo !== undefined) { g.undo[k][1]++; g.undo[k][0] += o.undo; }
    });
    // "unfound" is a limit of this suite, so it is no gain or loss of an editor.
    if (b && got.every((o) => o.r !== "unfound")) { g.gained += got[1].r === "done" && got[0].r !== "done"; g.lost += got[0].r === "done" && got[1].r !== "done"; }
  };
  for (const id of ids) {
    const d = of(id);
    d[0].ops.forEach(({ name, group }, i) => {
      const got = d.map((x) => x.ops[i]);
      count((ops[name] ??= fresh()), got);
      if (group) count(((enter[name] ??= {})[group] ??= fresh()), got);
      // Times are compared only where every version made exactly the right change, so a refusal never looks fast.
      if (timed[name] && got.every((o) => o.r === "done")) times.push({ chars: d[0].chars, name, ms: got.map((o) => o.ms) });
    });
  }
  const sitting = runs.map((_, k) => {
    const all = ids.map((id) => of(id)[k]).filter((d) => d.sitting.length), steps = all.flatMap((d) => d.sitting), checked = all.filter((d) => d.agrees !== undefined), outcomes = {}, first = {};
    for (const s of steps) outcomes[s.r] = (outcomes[s.r] ?? 0) + 1;
    for (const d of all) { const s = d.sitting.find((x) => x.r !== "done"); if (s) first[s.name] = (first[s.name] ?? 0) + 1; }
    // Refusals before and after the first Enter that worked: a change to the blocks can upset an editor for the rest of the sitting.
    const enter = { before: [0, 0], after: [0, 0], documents: [0, 0] };
    for (const d of all) {
      const i = d.sitting.findIndex((s) => s.name === "split" && (s.r === "done" || s.r === "rewrote")), refused = (list) => list.filter((s) => s.r === "refused").length, later = i < 0 ? [] : d.sitting.slice(i + 1), sooner = i < 0 ? d.sitting : d.sitting.slice(0, i);
      enter.before[0] += refused(sooner); enter.before[1] += sooner.length; enter.after[0] += refused(later); enter.after[1] += later.length;
      if (later.length) { enter.documents[1]++; enter.documents[0] += refused(later) > 0; }
    }
    return { enter, documents: all.length, steps: steps.length, outcomes, right: all.filter((d) => d.sitting.every((s) => s.r === "done")).length, first, checked: checked.length, agrees: checked.filter((d) => d.agrees).length };
  });
  const bands = [[0, 30e3, "under 30,000"], [30e3, 60e3, "30,000 to 60,000"], [60e3, 120e3, "60,000 to 120,000"], [120e3, Infinity, "120,000 or more"]];
  const speed = bands.map(([from, to, name]) => {
    const inside = (x) => x.chars >= from && x.chars < to, here = ids.filter((id) => inside(of(id)[0]));
    return { name, documents: here.length, open: runs.map((r) => spread(here.map((id) => r.docs.get(id).openMs))), changes: Object.fromEntries(Object.keys(timed).map((n) => [n, runs.map((_, k) => spread(times.filter((t) => t.name === n && inside(t)).map((t) => t.ms[k])))])) };
  });
  return { runs: runs.map((r) => r.meta), compared: ids.length, skipped: whole.length - ids.length, failed: runs.map((r) => [...r.docs.values()].filter((d) => d.error).map((d) => ({ id: d.id, error: d.error }))), ops, enter, sitting, speed };
}

export function format(s) {
  const two = s.runs.length === 2, lines = [], row = (cells) => lines.push("| " + cells.join(" | ") + " |"), names = s.runs.map((r) => r.label);
  const pct = (x, n) => (n ? (100 * (x ?? 0) / n).toFixed(1) + "%" : ""), ms = (x) => (x === undefined ? "" : x < 10 ? x.toFixed(1) : String(Math.round(x)));
  const table = (first, heads) => { row([first, ...heads]); row(["---", ...heads.map(() => "---:")]); };
  const changes = [...Object.keys(labels), ...Object.keys(s.ops).filter((n) => !labels[n]).sort((x, y) => s.ops[y].n - s.ops[x].n)].filter((n) => s.ops[n]);
  lines.push(`# Editing in LaTeX Visual: ${names.join(" and ")} on ${s.runs[0].collection}`, "");
  for (const [k, r] of s.runs.entries()) lines.push(`- **${r.label}:** ${r.engine}, commit \`${r.commit.slice(0, 11)}\`${r.modified ? " with local changes" : ""}, ${r.date}, ${s.failed[k].length} failed${s.failed[k].length ? ` (${s.failed[k].slice(0, 5).map((f) => `${f.id}: ${f.error}`).join("; ")}${s.failed[k].length > 5 ? "; …" : ""})` : ""}`);
  lines.push(`- **Documents measured:** ${s.compared} of ${s.runs[0].documents}${s.skipped ? `. ${s.skipped} skipped, because every word the suite types is already in them` : ""}`);
  lines.push("", "## Does the change do what it should?", "", "Share of attempts after which the source holds exactly the intended change and nothing else.", "");
  table("Change", ["Attempts", ...names, ...(two ? ["Gained", "Lost"] : [])]);
  for (const n of changes) { const g = s.ops[n]; row([label(n), g.n, ...g.outcomes.map((o) => pct(o.done, g.n)), ...(two ? [g.gained, g.lost] : [])]); }
  lines.push("", "### Enter and joining, by what the paragraph holds", "", "A paragraph counts under the hardest thing in it. For joining, both paragraphs count.", "");
  table("Paragraph", ["split", "join"].flatMap((n) => [n === "split" ? "Enter: attempts" : "Join: attempts", ...names]));
  for (const g of groups) row([g, ...["split", "join"].flatMap((n) => { const x = s.enter[n]?.[g]; return x ? [x.n, ...x.outcomes.map((o) => pct(o.done, x.n))] : ["", ...names.map(() => "")]; })]);
  lines.push("", "## When it does not", "", "- **Also rewrote:** the change is right, but other source got another spelling that prints the same, such as `--` turned into `–`.", "- **Shown as source:** the editor shows this part as a box of source, or offers no text there.", "- **Refused:** the text is editable, but the editor does not make this change.", "- **Stopped:** it accepted only some of the keys.", "- **Something else:** the source changed, but not as asked.", "- **Error:** the editor's code failed.", "- **Not reached:** the suite could not find the place. This says nothing about the editor, and does not count as gained or lost.", "");
  for (const [k, r] of s.runs.entries()) {
    table(r.label, ["Also rewrote", "Shown as source", "Refused", "Stopped", "Something else", "Error", "Not reached"]);
    for (const n of changes) { const g = s.ops[n], o = g.outcomes[k]; row([label(n), ...["rewrote", "closed", "refused", "stopped", "altered", "threw", "unfound"].map((x) => pct(o[x], g.n))]); }
    lines.push("");
  }
  lines.push("## Can it be taken back?", "", "After an exact change, the opposite change is made by hand: delete the typed word, join what was split, make the word plain again. The source must then be the original (after Enter, one space or line break may stand between the two words). Undo must give the original, byte for byte.", "");
  table("", names);
  const share = ([x, n]) => (n ? `${pct(x, n)} of ${n}` : "");
  const sum = (list, f, k) => list.filter((n) => s.ops[n]).reduce((t, n) => [t[0] + s.ops[n][f][k][0], t[1] + s.ops[n][f][k][1]], [0, 0]);
  for (const [title, list] of [["A typed word, deleted", changes.filter((n) => n === "type" || n.startsWith("in: "))], ["Enter, joined again", ["split"]], ["Bold, made plain", ["bold"]]]) row([title, ...names.map((_, k) => share(sum(list, "back", k)))]);
  row(["Any change, with undo", ...names.map((_, k) => share(sum(changes, "undo", k)) || "needs a browser")]);
  lines.push("", "## A sitting", "", "Up to 12 changes, one after the other in the same open document. Every planned change counts, also when an earlier one went wrong. At the end, what the page shows must equal the same source opened afresh.", "");
  table("", names);
  const o = (k) => (x) => pct(x.outcomes[k], x.steps), firsts = (x) => Object.entries(x.first).sort((p, q) => q[1] - p[1]).slice(0, 2).map(([n, c]) => `${label(n)} (${c})`).join(", ");
  for (const [title, f] of [["Exactly right", (x) => `${pct(x.outcomes.done, x.steps)} of ${x.steps}`], ["Right, but also rewrote other source", o("rewrote")], ["Shown as source", o("closed")], ["Refused, or stopped half-way", (x) => pct((x.outcomes.refused ?? 0) + (x.outcomes.stopped ?? 0), x.steps)], ["Refused before the first Enter that worked", (x) => share(x.enter.before)], ["Refused after it", (x) => share(x.enter.after)], ["Documents with a refusal after it", (x) => share(x.enter.documents)], ["Did something else", o("altered")], ["Place lost after an earlier change", o("lost")], ["Documents with every change right", (x) => `${pct(x.right, x.documents)} of ${x.documents}`], ["First change that was not right, most often", firsts], ["Page right at the end", (x) => `${pct(x.agrees, x.checked)} of ${x.checked} changed documents`]]) row([title, ...s.sitting.map(f)]);
  lines.push("", "## How long it takes", "", "Milliseconds in the editor's own code: the median and, in brackets, the slowest 5%. Changes are timed from the changed text to the new source, and only where every version made exactly the right change. Drawing on the screen, the browser's own work and the app's other checks are not included, so this is not the delay a person sees.", "");
  const cell = (x) => (x ? `${ms(x.median)} (${ms(x.p95)})` : "");
  table("Characters in the document", ["Documents", ...names.map((n) => `Open: ${n}`), ...names.map((n) => `One letter: ${n}`)]);
  for (const b of s.speed) row([b.name, b.documents, ...b.open.map(cell), ...b.changes.key.map(cell)]);
  lines.push("");
  table("Characters in the document", ["split", "join", "bold"].flatMap((n) => names.map((r) => `${timed[n]}: ${r}`)));
  for (const b of s.speed) row([b.name, ...["split", "join", "bold"].flatMap((n) => b.changes[n].map(cell))]);
  return lines.join("\n") + "\n";
}
