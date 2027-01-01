// Turn the diagnoses of many documents into a ranked list of causes.

/** For each cause: in how many documents is there evidence, of which kind, and out of how many that use it? */
export function summarizeCauses(docs) {
  const ok = docs.filter((d) => !d.error), causes = new Map(), totals = { parts: 0, items: 0, examined: 0, confirmed: 0, together: 0, suspected: 0, unexplained: 0, limited: 0 };
  const left = new Map(), reasons = new Map(), together = new Map(), kinds = new Map();
  const add = (map, key, n = 1) => map.set(key, (map.get(key) ?? 0) + n);
  const of = (feature) => causes.get(feature) ?? causes.set(feature, { feature, proved: new Set(), joint: new Set(), suspected: new Set(), using: new Set(), kinds: new Map(), items: 0, opened: 0, closed: 0, removes: true, example: null }).get(feature);
  for (const d of ok) {
    totals.parts += d.parts; totals.items += d.boxed;
    const seen = new Map(); // the cause → the most objects it hides in this document
    for (const c of d.causes) {
      totals.examined++;
      add(reasons, c.reason);
      const kind = kinds.get(c.kind) ?? kinds.set(c.kind, { parts: 0, explained: 0 }).get(c.kind);
      kind.parts++;
      const fixed = new Set(c.fixes.map((f) => (f.level === "earlier" ? f.feature + " (earlier)" : f.feature)));
      const how = fixed.size ? "confirmed" : c.several ? "together" : c.blockers?.length ? "suspected" : "unexplained";
      totals[how]++;
      if (how === "unexplained") add(left, `${c.kind}: ${c.reason}${c.alone ? "" : " (drawn when alone)"}`); else kind.explained++;
      if (how === "together") add(together, c.several.join(" + "));
      if (how === "unexplained" && c.limited) totals.limited++;
      for (const f of c.fixes) {
        const name = f.level === "earlier" ? f.feature + " (earlier)" : f.feature, x = of(name);
        x.proved.add(d.id); if (f.keeps) x.removes = false;
        const gain = d.gains[f.level + "|" + f.feature];
        seen.set(name, gain);
      }
      // A part that one change draws is settled. What else fails in a simple object is then another matter.
      const joint = new Set(fixed.size ? [] : c.several);
      for (const b of new Set([...fixed, ...joint, ...(fixed.size ? [] : (c.blockers ?? []))])) {
        const x = of(b);
        if (joint.has(b)) x.joint.add(d.id); else if (!fixed.has(b)) x.suspected.add(d.id);
        add(x.kinds, c.kind); x.items += c.items;
        // The shortest part makes the best example, and a confirmed one comes before a suspected one.
        const better = { at: `${d.id}@${c.at}`, chars: c.chars, sure: fixed.has(b) };
        if (!x.example || better.sure > x.example.sure || (better.sure === x.example.sure && better.chars < x.example.chars)) x.example = better;
      }
    }
    for (const [name, gain] of seen) { const x = of(name); x.opened += gain?.opened ?? 0; x.closed += gain?.closed ?? 0; }
    for (const feature of d.uses) of(feature).using.add(d.id);
  }
  const list = [...causes.values()].map((x) => {
    const papers = new Set([...x.proved, ...x.joint, ...x.suspected]);
    return { feature: x.feature, documents: papers.size, confirmed: x.proved.size, joint: x.joint.size, suspected: x.suspected.size, using: x.using.size >= papers.size ? x.using.size : null, parts: [...x.kinds.values()].reduce((a, b) => a + b, 0), items: x.items, opened: x.opened, closed: x.closed, removes: x.proved.size > 0 && x.removes, kinds: sorted(x.kinds).slice(0, 3).map(([k]) => k), example: x.example?.at };
  }).filter((x) => x.documents).sort((a, b) => b.documents - a.documents || b.confirmed - a.confirmed || b.items - a.items || (a.feature < b.feature ? -1 : 1));
  return { documents: ok.length, failed: docs.filter((d) => d.error).map((d) => d.id), totals, causes: list, reasons: sorted(reasons), together: sorted(together), unexplained: sorted(left), kinds: Object.fromEntries(kinds) };
}
const sorted = (map) => [...map].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));

export function formatCauses(meta, s, top = 40) {
  const t = s.totals, pct = (x, n) => (n ? (100 * x / n).toFixed(1) + "%" : ""), row = (...cells) => "| " + cells.map((x) => String(x ?? "").replaceAll("|", "\\|")).join(" | ") + " |";
  const code = (x) => x.replace(/\\(?:[A-Za-z]+|[^\sA-Za-z])(?:\[[^\]]*\])?|\{[A-Za-z]+\*?\}/g, (m) => "`" + m + "`").replaceAll("``", "");
  const lines = [
    `# Why parts are boxed: ${meta.label} on ${meta.collection}`, "",
    `- **Version:** ${meta.engine}, commit \`${meta.commit.slice(0, 11)}\`${meta.modified ? " with local changes" : ""}, ${meta.date}`,
    `- **Documents:** ${s.documents}${s.failed.length ? `, and ${s.failed.length} that could not be examined` : ""}`,
    `- **Boxed parts:** ${t.parts}, hiding ${t.items} objects. ${t.examined} were examined, at most 30 in one document, spread evenly.`,
    `- **Confirmed cause:** ${pct(t.confirmed, t.examined)}. Changing one thing in the whole document drew the part.`,
    `- **Confirmed, several causes together:** ${pct(t.together, t.examined)}`,
    `- **Suspected cause:** ${pct(t.suspected, t.examined)}. Something in the part is boxed even in a simple object, but no change tried was enough.`,
    `- **Unexplained:** ${pct(t.unexplained, t.examined)}${t.limited ? `, of which ${t.limited} parts were given up early to keep the run short` : ""}`, "",
    "## Causes, by number of documents", "",
    row("Cause", "Documents", "Confirmed in", "Confirmed with others", "Suspected in", "Documents using it", "Mostly in", "Drawn after the change", "Boxed by the change", "Shortest example"),
    row("---", "---:", "---:", "---:", "---:", "---:", "---", "---:", "---:", "---"),
    ...s.causes.slice(0, top).map((c) => row(code(c.feature) + (c.removes ? " †" : ""), c.documents, c.confirmed || "", c.joint || "", c.suspected || "", c.using ?? "not counted", c.kinds.join(", "), c.opened || "", c.closed || "", c.example)),
    "", "A document counts in each column where it has such a part, so the columns can add up to more than the first.", "", "† The change also removed content, so it shows where the problem is and not what a fix would gain.", "",
  ];
  const list = (title, rows, n) => { if (rows.length) lines.push("## " + title, "", row("", "Parts"), row("---", "---:"), ...rows.slice(0, n).map(([k, v]) => row(code(k), v)), ""); };
  list("Causes that must be fixed together", s.together, 10);
  list("What the editor says", s.reasons, 10);
  list("Still unexplained", s.unexplained, 12);
  return lines.join("\n");
}
