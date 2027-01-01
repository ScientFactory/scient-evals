// For one document: which single change to the source makes each boxed part drawn?
//   1. Try changes on the part alone, after the same preamble and definitions. This is quick.
//   2. Repeat what worked in the whole document. Only that counts.
import { apply, changes, closing, definitions, form, host, moved, showsWords, statements } from "./causes.mjs";
import { hasTitle, objects } from "./objects.mjs";
import { bounds, mask } from "./sample.mjs";

const drawn = (state) => state === "shown" || state === "partial";
const maxUnits = 30, maxTriggers = 4, maxSearches = 10, maxCombined = 10;
const titleCommand = /^(?:title|author|date|thanks|affil\w*|address|email|institute|keywords|pacs|preprint|collaboration|ead|cortext|fntext|altaffiliation|homepage|orcid\w*|subtitle|titlerunning|authorrunning|correspondingauthor|curraddr|subjclass|dedicatory|institution|IEEE\w+)$/;

export function diagnose(open, source, isKnown) {
  const s = mask(source), b = bounds(s), defs = definitions(s).filter((d) => d.from < b.to), all = objects(source), before = open(source);
  let opens = 1;
  const states = all.map((o) => before.object(o));
  // A name that this document defines is its own, even when other documents use it too.
  const mine = new Set(defs.map((d) => (d.env ? `{${d.name}}` : d.name)));
  const known = (name) => !mine.has(name) && isKnown(name);
  const label = (name) => (known(name) ? "\\" + name : "an uncommon command");
  const named = (x) => (x.def ? form(x.def) : x.className ? (known("class " + x.className) ? `class ${x.className}` : "an uncommon class") : x.package ? (known("package " + x.package) ? `package ${x.package}` : "an uncommon package") : label(x.name));
  const earlier = statements(s, b.begin, b.to).map((x) => ({ ...x, feature: named(x) }));

  const anyForm = (o) => { const env = /^\\begin\s*\{([^{}]+)\}/.exec(s.slice(o.at, o.at + 120))?.[1]; return `${!env ? "a plain " + o.kind : known("{" + env + "}") ? `{${env}}` : mine.has(`{${env}}`) ? "author's environment" : "an uncommon environment"}, in any form`; };

  // A boxed block is one problem, however many objects it hides.
  const units = new Map();
  all.forEach((o, i) => {
    if (states[i] !== "boxed") return;
    const block = before.blocks.find((x) => o.at >= x.from && o.at < x.to), whole = block?.state === "boxed";
    const key = whole ? block.from : o.at;
    const u = units.get(key) ?? units.set(key, { at: o.at, kind: o.kind, target: o, items: 0, ranges: [whole ? [block.from, block.to] : [o.at, o.end ?? block.to]] }).get(key);
    u.items++;
  });
  let title = null;
  if (hasTitle(source)) {
    const m = /\\maketitle|\\begin\s*\{frontmatter\}/.exec(s.slice(b.from, b.to)), at = b.from + m.index;
    const end = m[0] === "\\maketitle" ? at + 10 : Math.max(at + m[0].length, s.indexOf("\\end{frontmatter}", at) + 17);
    const parts = [];
    for (const t of s.slice(0, end).matchAll(/\\([A-Za-z]+)\*?/g)) {
      if (!titleCommand.test(t[1]) || (t.index > at && m[0] === "\\maketitle") || (parts.length && t.index < parts.at(-1)[1])) continue;
      let to = t.index + t[0].length;
      for (let k = 0, a = to; k < 3; k++) { while (/\s/.test(s[a])) a++; if (s[a] !== "{" && s[a] !== "[") break; const e = closing(s, a); if (e < 0) break; to = a = e; }
      parts.push([t.index, to, t[1]]);
    }
    title = { at, kind: "title block", title: true, items: 1, ranges: [[at, end]], parts };
    if (before.title !== "shown") units.set("title", title);
  }
  const list = [...units.values()], others = list.filter((u) => !u.title), room = maxUnits - (list.length - others.length), step = Math.max(1, others.length / room);
  const chosen = [...others.filter((_, i) => Math.floor(i / step) !== Math.floor((i - 1) / step)), ...list.filter((u) => u.title)];
  /** The state of an object after an edit, found again in the new source. "gone" if the edit removed or changed the object itself. */
  const again = (editor, text, o, at, found = objects(text)) => {
    const same = found.find((x) => x.kind === o.kind && Math.abs(x.at - at) <= 2) ?? (o.kind === "prose paragraph" ? found.find((x) => x.kind === o.kind && (x.end ?? x.at + 60) > at && x.at < at + 200) : undefined);
    return same ? editor.object(same) : "gone";
  };

  // The part alone: preamble, definitions made so far, and the part itself.
  function alone(u, edits) {
    const pieces = [[0, b.from], ...earlier.filter((x) => x.from > b.from && x.to <= u.ranges[0][0]).map((x) => [x.from, x.to]), ...(u.parts ?? []).filter(([x]) => x >= b.from && !(x >= u.ranges[0][0] && x < u.ranges[0][1])).map(([x, y]) => [x, y]), ...u.ranges].sort((x, y) => x[0] - y[0]);
    let text = "", at = 0;
    for (const [from, to] of pieces) {
      const mine = edits.filter((e) => e[0] >= from && e[1] <= to).map(([x, y, t]) => [x - from, y - from, t]);
      if (u.at >= from && u.at < to) at = text.length + moved(u.at - from, mine);
      text += apply(source.slice(from, to), mine) + "\n";
    }
    opens++;
    text += "\\end{document}\n";
    try { const editor = open(text); return u.title ? (editor.title === "shown" ? "shown" : "boxed") : again(editor, text, u.target, at); } catch { return "failed"; }
  }
  const whole = new Map();
  /** The whole document after some edits: the new state of every object and of the title. */
  function inFull(key, edits) {
    if (whole.has(key)) return whole.get(key);
    opens++;
    let result = null;
    try {
      const text = apply(source, edits), editor = open(text), there = objects(text);
      const now = all.map((o) => again(editor, text, o, moved(o.at, edits), there));
      result = { now, title: editor.title, opened: now.filter((x, i) => drawn(x) && states[i] === "boxed").length, closed: now.filter((x, i) => x === "boxed" && drawn(states[i])).length };
    } catch { /* the edit made a document that the editor cannot open */ }
    whole.set(key, result);
    return result;
  }
  const after = (result, u) => (!result ? "failed" : u.title ? (result.title === "shown" ? "shown" : "boxed") : result.now[all.indexOf(u.target)]);

  /** Statements that the part does not need: removing a definition that it uses would be no fair test. */
  function removable(u) {
    const used = new Set(), text = [...u.ranges, ...(u.parts ?? [])].map(([x, y]) => s.slice(x, y)).join(" ");
    const visit = (t) => { for (const m of t.matchAll(/\\begin\s*\{([^{}]+)\}|\\([A-Za-z@]+|[^A-Za-z@])/g)) { const name = m[1] ?? m[2]; if (used.has(name)) continue; used.add(name); for (const d of defs) if (d.name === name && d.body) visit(d.body); } };
    visit(text);
    return earlier.filter((x) => x.to <= u.ranges[0][0] && !(x.def && used.has(x.def.name)) && !titleCommand.test(x.name ?? ""));
  }
  const gone = (xs) => xs.map((x) => [x.from, x.to, x.text ?? ""]);
  /** The fewest kinds of statement whose removal is enough, if any is. Each step finds the last one still needed. */
  function triggers(xs, test, extra = []) {
    let need = [], steps = 0;
    if (!xs.length || !drawn(test([...gone(xs), ...extra]))) return null;
    while (!drawn(test([...gone(need), ...extra]))) {
      if (steps++ === maxTriggers) return null;
      let low = 0, high = xs.length; // removing the first `high` is enough, the first `low` is not
      while (high - low > 1) {
        const mid = (low + high) >> 1;
        if (drawn(test([...gone([...new Set([...need, ...xs.slice(0, mid)])]), ...extra]))) high = mid; else low = mid;
      }
      // Ten definitions of one kind are one cause, so take them together.
      need = [...new Set([...need, ...xs.filter((x) => x.feature === xs[high - 1].feature)])];
    }
    return need;
  }

  const found = chosen.map((u) => {
    const own = [...u.ranges, ...(u.parts ?? [])].flatMap(([x, y]) => changes(s, x, y, defs, known, u.kind));
    for (const [x, y, name] of u.parts ?? []) if (name !== "title") own.push({ feature: `${label(name)} in the title block`, edits: [[x, y, ""]], keeps: false });
    for (const [x, y, name] of u.parts ?? []) for (const m of s.slice(x, y).matchAll(/\$[^$]*\$/g)) own.push({ feature: `mathematics in ${label(name)}`, edits: [[x + m.index, x + m.index + m[0].length, ""]], keeps: false });
    for (const [x, y] of (u.parts ?? []).filter((p) => p[2] === "author").slice(1)) own.push({ feature: "more than one \\author", edits: [[x, y, ""]], keeps: false });
    const merged = new Map();
    for (const c of own) { const m = merged.get(c.feature); if (m) { m.edits.push(...c.edits); m.keeps &&= c.keeps; } else merged.set(c.feature, { ...c, edits: c.edits.slice() }); }
    const same = !drawn(alone(u, []));
    if (!same && !u.title) {
      // It is drawn by itself, so something around it is at fault. Look in the rest of its paragraph.
      const before = s.slice(0, u.at).search(/\n\s*\n(?:(?!\n\s*\n)[^])*$/), next = s.slice(u.ranges[0][1]).search(/\n\s*\n/);
      u.around = [before < b.from ? b.from : before, next < 0 ? b.to : u.ranges[0][1] + next];
      merged.clear();
      // Its own delimiters stay, or the edit would remove the very thing that should be drawn.
      const [x, y] = u.ranges[0], inner = /^\\begin\s*\{[^{}]+\}/.exec(s.slice(u.at, u.at + 120))?.[0].length ?? 0, close = inner ? y - (/\\end\s*\{[^{}]+\}\s*$/.exec(s.slice(x, y))?.[0].length ?? 0) : y;
      const kept = ([p, q]) => (q <= u.at || p >= u.at + inner) && (q <= close || p >= y);
      for (const c of changes(s, ...u.around, defs, known, u.kind)) if (c.edits.every(kept)) merged.set(c.feature, { ...c, probes: undefined });
    }
    return { u, own: [...merged.values()], same, fixes: [], several: null };
  });
  // Does a simple object of the same kind work at this point of this document? If so, which piece of the original breaks it?
  const plainStart = "\\documentclass{article}\n\\usepackage{amsmath,amsthm,graphicx}\n\\begin{document}\n";
  const tested = new Map();
  const simple = (u, piece, edits = [], start) => {
    const text = host(s, u.kind, u.at)(piece), key = [start ? "plain" : u.section, edits.map((e) => e[0]), u.kind, text].join("|");
    if (!tested.has(key)) {
      opens++;
      const prefix = start ?? apply(source.slice(0, b.from), edits.filter((e) => e[1] <= b.from)) + "\n" + earlier.filter((x) => x.from > b.from && x.to <= u.ranges[0][0]).filter((x) => !edits.some((e) => e[0] === x.from)).map((x) => source.slice(x.from, x.to)).join("\n") + "\n";
      let state = "failed";
      try { state = open(prefix + text + "\n\n\\end{document}\n").object({ kind: u.kind, at: prefix.length, end: prefix.length + text.length }); } catch { /* counts as not drawn */ }
      tested.set(key, drawn(state));
    }
    return tested.get(key);
  };
  /** The same test for a title block: a plain title and author in this document, with one of its own parts put back. */
  function titleBlockers(u) {
    const parts = u.parts ?? [], [at, end] = u.ranges[0], front = s.startsWith("\\begin", at);
    const shows = (extra, edits = []) => {
      const has = (n) => extra.some((x) => x.startsWith("\\" + n));
      const block = [has("title") ? "" : "\\title{A short title}", has("author") ? "" : "\\author{Some Name}", ...extra].join("\n");
      const head = apply(source.slice(0, b.from), [...parts.filter((p) => p[1] <= b.from).map(([x, y]) => [x, y, ""]), ...edits.filter((e) => e[1] <= b.from)]);
      const text = front ? `${head}\n\\begin{frontmatter}\n${block}\n\\end{frontmatter}\n` : parts.length && parts[0][0] >= b.from ? `${head}\n${block}\n\\maketitle\n` : `${head.replace(/\\begin\s*\{document\}\s*$/, "")}${block}\n\\begin{document}\n\\maketitle\n`;
      opens++;
      try { return open(text + "Some plain text here.\n\\end{document}\n").title === "shown"; } catch { return false; }
    };
    if (!shows([])) {
      const need = triggers(earlier.filter((x) => x.to <= b.from && !parts.some((p) => x.from < p[1] && x.to > p[0])), (e) => (shows([], e) ? "shown" : "boxed"));
      return need?.length ? [...new Set(need.map((x) => x.feature + " (earlier)"))] : ["\0any form"];
    }
    const bad = new Set(), authors = parts.filter((p) => p[2] === "author");
    for (const [x, y, name] of parts.slice(0, 12)) {
      if (shows([source.slice(x, y)])) continue;
      let inner = 0;
      const fails = (feature, text) => { if (!shows([`\\${name}{Some words ${text}}`])) { bad.add(feature); inner++; } };
      if (shows([`\\${name}{Some words}`])) {
        const math = /\$[^$]*\$/.exec(s.slice(x, y));
        if (math) fails(`mathematics in ${label(name)}`, math[0]);
        for (const c of changes(s, x + name.length + 1, y, defs, known)) { const p = c.probes?.find((q) => q.text); if (p) fails(`${c.feature} in ${label(name)}`, p.text); }
      }
      if (!inner) bad.add(`${label(name)} in the title block${shows([`\\${name}{Some words}`]) ? ", with what it holds" : ""}`);
    }
    if (authors.length > 1 && !shows(["\\author{Some Name}", "\\author{Other Name}"])) bad.add("more than one \\author");
    return [...bad];
  }
  const hostTriggers = new Map();
  for (const f of found) {
    const { u } = f;
    if (!f.same) continue;
    if (u.title) { f.blockers = titleBlockers(u); continue; }
    if (!host(s, u.kind, u.at)) continue;
    u.section = earlier.filter((x) => x.from > b.from && x.to <= u.ranges[0][0]).length;
    f.blockers = [];
    if (simple(u, {})) {
      const within = [];
      for (const c of f.own) {
        if (!c.probes?.length) continue;
        const bad = c.probes.find((p) => !simple(u, p));
        if (!bad) continue;
        // Words beside an image or a table may be the fault by themselves, whatever command they come in.
        if (/^(?:figure|table)$/.test(u.kind) && bad.text && showsWords(bad.text) && !simple(u, { text: " words " })) { if (!f.blockers.includes(`text beside the ${u.kind}`)) f.blockers.push(`text beside the ${u.kind}`); continue; }
        // If the command works with plain arguments, the fault is in what they hold. Blame that when it is found.
        (bad.plain && simple(u, bad.plain) ? within : f.blockers).push(c.feature);
      }
      if (!f.blockers.length) f.blockers = within.map((x) => x + ", with what it holds");
    } else if (!simple(u, {}, [], plainStart)) f.blockers.push("\0any form");
    else {
      const key = u.section + u.kind + host(s, u.kind, u.at)({});
      if (!hostTriggers.has(key)) hostTriggers.set(key, hostTriggers.size < 6 ? triggers(earlier.filter((x) => x.to <= u.ranges[0][0]), (e) => (simple(u, {}, e) ? "shown" : "boxed")) : null);
      const need = hostTriggers.get(key);
      f.blockers.push(...(need?.length ? [...new Set(need.map((x) => x.feature + " (earlier)"))] : ["something earlier in the document"]));
    }
  }
  const candidates = new Map(); // feature → the edits for every part where it may be the cause
  const propose = (f, level, feature, edits, keeps = true) => {
    const key = level + "|" + feature, c = candidates.get(key) ?? candidates.set(key, { level, feature, edits: [], for: [], keeps: true }).get(key);
    for (const e of edits) if (!c.edits.some((x) => x[0] === e[0] && x[1] === e[1])) c.edits.push(e);
    c.for.push(f); c.keeps &&= keeps;
  };
  const enough = []; // sets of earlier statements that were enough for another part of this document
  let searches = 0;
  for (const f of found) {
    const { u } = f, test = f.same ? (e) => alone(u, e) : null;
    const allowed = new Set(removable(u));
    const ask = (e) => (f.same ? alone(u, e) : after(inFull("s" + e.map((x) => x[0]).join(), e), u));
    let need = enough.find((n) => n.every((x) => allowed.has(x)) && drawn(ask(gone(n))));
    if (!need) {
      if (test || searches++ < maxSearches) need = triggers(removable(u), ask); else f.limited = true;
      if (need?.length) enough.push(need);
    }
    // What was enough for another part may hold more than this one needs.
    for (const feature of new Set(need?.map((x) => x.feature))) { const fewer = need.filter((x) => x.feature !== feature); if (fewer.length && fewer.length < need.length && drawn(ask(gone(fewer)))) need = fewer; }
    const features = [...new Set(need?.map((x) => x.feature))].sort();
    if (features.length === 1) propose(f, "earlier", features[0], gone(need));
    else if (features.length && drawn(after(inFull("set" + need.map((x) => x.from).join(), gone(need)), u))) f.several = features.map((x) => x + " (earlier)");
    if (test) { for (const c of f.own) if (drawn(test(c.edits))) propose(f, "inside", c.feature, c.edits, c.keeps); }
    else for (const c of f.own.slice(0, 16)) propose(f, "nearby", c.feature, c.edits, c.keeps);
    if (!test && f.own.length > 16) f.limited = true;
  }
  const gains = {};
  const confirm = (c) => {
    const r = inFull(c.level + c.feature + c.edits.length + ":" + c.edits[0]?.[0], c.edits);
    let any = false;
    for (const f of c.for) { const to = after(r, f.u); if (drawn(to)) { any = true; f.fixes.push({ level: c.level, feature: c.feature, to, keeps: c.keeps, edits: c.edits.length }); } }
    if (any) { const g = (gains[c.level + "|" + c.feature] ??= { opened: 0, closed: 0 }); g.opened = Math.max(g.opened, r.opened + (c.for.some((f) => f.u.title) ? 1 : 0)); g.closed = Math.max(g.closed, r.closed); }
  };
  for (const c of candidates.values()) confirm(c);
  // Taking a whole part of the title away says little when something in it is known to be the cause.
  for (const f of found) if (f.u.title) { const vague = (x) => / in the title block/.test(x), finer = f.fixes.filter((x) => !vague(x.feature)); if (finer.length) f.fixes = finer; if (f.blockers?.some((x) => !vague(x))) f.blockers = f.blockers.filter((x) => !vague(x)); }

  // Nothing worked alone. Would several changes together?
  let combined = 0;
  for (const f of found) {
    if (f.fixes.length || f.several || !f.same) continue;
    if (combined >= maxCombined) { f.limited = true; continue; }
    const { u } = f, early = gone(removable(u)), test = (keep, e) => drawn(alone(u, [...keep.flatMap((c) => c.edits), ...e]));
    let keep = f.own.filter((c) => c.keeps), late = early;
    if (!keep.length || !test(keep, early)) continue;
    if (test(keep, [])) late = [];
    for (const c of keep.slice()) { const fewer = keep.filter((x) => x !== c); if (test(fewer, late)) keep = fewer; }
    const need = late.length ? triggers(removable(u), (e) => alone(u, e), keep.flatMap((c) => c.edits)) : [];
    if (need === null) continue;
    combined++;
    const edits = [...keep.flatMap((c) => c.edits), ...gone(need)];
    if (drawn(after(inFull("many" + u.at, edits), u))) f.several = [...new Set([...keep.map((c) => c.feature), ...need.map((x) => x.feature + " (earlier)")])].sort();
  }

  // Which features does the document use at all, drawn or not?
  const uses = new Set(earlier.map((x) => x.feature + " (earlier)"));
  const perObject = /inside another object$|^several images/;
  for (const c of changes(s, b.from, b.to, defs, known)) if (!perObject.test(c.feature)) uses.add(c.feature);
  for (const o of all) {
    for (const c of changes(s, o.at, o.end ?? o.at + 60, defs, known, o.kind)) if (perObject.test(c.feature)) uses.add(c.feature);
    uses.add(anyForm(o));
  }
  for (const [x, y, name] of title?.parts ?? []) {
    uses.add(`${label(name)} in the title block`);
    if (/\$/.test(s.slice(x, y))) uses.add(`mathematics in ${label(name)}`);
    for (const c of changes(s, x + name.length + 1, y, defs, known)) { uses.add(`${c.feature} in ${label(name)}`); uses.add(c.feature); }
  }
  if (title?.parts.filter((p) => p[2] === "author").length > 1) uses.add("more than one \\author");
  return {
    objects: all.length, boxed: states.filter((x) => x === "boxed").length, parts: list.length, opens, gains, uses: [...uses].sort(),
    causes: found.map(({ u, own, same, fixes, several, blockers, limited }) => {
      const env = /^\\begin\s*\{([^{}]+)\}/.exec(s.slice(u.at, u.at + 80))?.[1];
      return {
        at: u.at, kind: u.kind, items: u.items, chars: u.ranges.reduce((n, [x, y]) => n + y - x, 0), reason: u.title ? "title" : before.reason(u.at), alone: same,
        ...(env && known("{" + env + "}") ? { env } : {}), tried: own.length, fixes, ...(several ? { several } : {}), ...(blockers ? { blockers: blockers.map((x) => (x === "\0any form" ? (u.title ? "a plain title block, in any form" : anyForm(u)) : x)) } : {}),
        ...(limited ? { limited } : {}),
      };
    }),
  };
}
