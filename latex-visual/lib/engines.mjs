// One adapter per editor engine. Each opens a source and answers the same questions:
//   blocks               how each block is drawn: "shown", "partial" or "boxed"
//   word(w), math(m)     try one insertion there; what happened to the source?
//   object(o)            "shown", "partial" (some of it is only source), "boxed" (all of it is), "missing", or
//                        "unknown" if the engine cannot say
//   reason(at)           the engine's own account of why the block at a position is boxed, as one of `reasons`
//   title                "shown", "boxed" or "none"
//   unchanged()          does writing back an untouched document keep the source?
// To support a new engine, add its entry file to ENGINES in load.mjs and an adapter here.

const insert = (s, at, text) => s.slice(0, at) + text + s.slice(at);

/** Compare an edited source with the one intended change. */
export function judge(source, got, at, text) {
  if (got === insert(source, at, text)) return "exact";
  const slack = 4, from = Math.max(0, at - slack), to = Math.min(source.length, at + slack);
  if (got.length < source.length + text.length || !got.startsWith(source.slice(0, from)) || !got.endsWith(source.slice(to))) return "altered";
  // Nearby, the editor may add grouping braces or spaces. Everything else must be the intended text, in order.
  const want = insert(source.slice(from, to), at - from, text), have = got.slice(from, got.length - (source.length - to));
  let i = 0, braces = 0;
  for (const c of have) {
    if (c === want[i]) i++;
    else if (c === "{") braces++;
    else if (c === "}") braces--;
    else if (!/\s/.test(c)) return "altered";
  }
  return i === want.length && !braces ? "local" : "altered";
}
/** An editor may hold the same text in several places. An exact edit of another copy is "elsewhere": no harm, and no answer.
 * A copy is the same source around the place: `before` characters to its left and `after` to its right. */
export function judgeCopy(source, got, at, text, before, after) {
  const r = judge(source, got, at, text);
  if (r !== "altered" || got.length !== source.length + text.length) return r;
  let i = 0;
  while (i < source.length && source[i] === got[i]) i++;
  const around = (k) => source.slice(Math.max(0, k - before), k + after);
  for (let k = Math.max(0, i - text.length); k <= i; k++) if (insert(source, k, text) === got && around(k) === around(at)) return "elsewhere";
  return r;
}
const landed = (r) => r === "exact" || r === "local" || r === "altered";

/** The engines explain a boxed block in a sentence. Keep its meaning, which outlives the wording. */
const reasons = [
  [/change TeX syntax or definitions/, "reading: an earlier command changes TeX"],
  [/^The definition of/, "reading: the environment's definition"],
  [/does not yet support this/, "reading: the environment or something in it"],
  [/cannot safely render/, "reading: a command or option"],
];
function nativeReason(block) {
  if (!block) return "none given";
  if (block.node.type !== "latexRawBlock") return "drawing: read, but not drawn";
  const given = block.node.attrs?.reason, text = typeof given === "string" ? given : String(given?.message ?? given?.id ?? "");
  return reasons.find(([r]) => r.test(text))?.[1] ?? "reading: none given";
}

function texts(value, skip, out = []) {
  if (typeof value === "string") out.push(value);
  else if (Array.isArray(value)) for (const x of value) texts(x, skip, out);
  else if (value && typeof value === "object") for (const k in value) if (!skip.has(k)) texts(value[k], skip, out);
  return out;
}

function scientex(api, source) {
  let session = api.createScientexSession(source), dirty = false, compiled;
  const views = Array.from({ length: session.paper.length }, (_, i) => session.paper.block(i));
  const blocks = views.map((view, i) => {
    const { from, to } = session.blockSource(i);
    const json = JSON.stringify(view);
    const boxed = !view.pageBreak && (view.protectedBlock || !view.tree);
    return {
      from, to,
      state: boxed ? "boxed" : json.includes("\u2b1a") || json.includes('"protectedBlock"') ? "partial" : "shown",
      fields: view.fields.map((_, k) => session.offsetOfPoint({ block: i, field: k, caret: 0 })?.from ?? -1),
    };
  });
  const find = (at) => blocks.findIndex((b) => at >= b.from && at < b.to);
  function type(at, length, text) {
    const i = find(at);
    if (i < 0) return "noblock";
    if (dirty) { session = api.createScientexSession(source); dirty = false; }
    for (const [k, field] of views[i].fields.entries()) {
      const start = blocks[i].fields[k];
      if (start < 0 || at < start || at + length > start + field.text.length) continue;
      if (source.slice(start, start + field.text.length) !== field.text) continue;
      const caret = at - start + length;
      dirty = session.paper.replace(session.paper.revision, { block: i, field: k, caret: caret + text.length }, insert(field.text, caret, text));
      return dirty ? judge(source, session.source(), at + length, text) : "refused";
    }
    return "nofield";
  }
  const none = new Set();
  /** Leaves of the drawn page between two positions of its text. A chip stands in for source that is not drawn. */
  function leaves(node, from, to, out = []) {
    if (Array.isArray(node)) for (const x of node) leaves(x, from, to, out);
    else if (node && typeof node === "object") {
      if (typeof node.text === "string" && typeof node.from === "number") { if (node.from >= from && node.to <= to) out.push(node); }
      else for (const k in node) leaves(node[k], from, to, out);
    }
    return out;
  }
  /** Is the source at `at` drawn? It lies between two text fields, so look at what the page has between them. */
  function seen(at) {
    const i = find(at);
    if (i < 0) return "missing";
    if (blocks[i].state !== "partial") return blocks[i].state;
    let before = { source: -1, page: 0 }, after = { source: Infinity, page: Infinity };
    for (const [k, field] of views[i].fields.entries()) {
      const start = blocks[i].fields[k], end = start + field.text.length;
      if (start < 0) continue;
      if (source.slice(start, end) === field.text && at >= start && at < end) return "shown";
      if (start <= at && start > before.source) before = { source: start, page: field.from + field.text.length };
      if (start > at && start < after.source) after = { source: start, page: field.from };
    }
    const between = before.page <= after.page ? leaves(views[i].tree, before.page, after.page) : [];
    const chips = between.filter((x) => x.chip || x.text === "\u2b1a").length;
    return !between.length || (chips && chips < between.length) ? "unknown" : chips ? "boxed" : "shown";
  }
  return {
    blocks,
    title: views.some((v) => v.title) ? "shown" : views.some((v, i) => blocks[i].state === "boxed" && /title/i.test(v.protectedBlock?.label ?? "")) ? "boxed" : "none",
    unchanged: () => api.createScientexSession(source).source() === source,
    word(w) {
      const r = type(w.at, w.word.length, "q");
      if (landed(r)) return { r };
      return { r, seen: views.some((v) => texts(v.tree, none).some((t) => t.includes(w.word))) ? "shown" : seen(w.at).replace("shown", "missing") };
    },
    math(m) {
      const r = type(m.at, 1, "7");
      return landed(r) ? { r } : { r, seen: seen(m.at) };
    },
    object(o) {
      const i = find(o.at), b = blocks[i];
      if (!b) return "missing";
      if (b.state !== "partial") return b.state;
      // The block has gaps. Are any of them inside this object?
      const end = o.end ?? o.at + 60, inside = b.fields.flatMap((x, k) => (x >= o.at && x < end ? [views[i].fields[k]] : []));
      if (!inside.length) return seen(o.at);
      const all = views[i].fields, first = all.indexOf(inside[0]), last = all.indexOf(inside.at(-1));
      const from = first ? all[first - 1].from + all[first - 1].text.length : 0, to = all[last + 1]?.from ?? Infinity;
      return leaves(views[i].tree, from, to).some((x) => x.chip || x.text === "\u2b1a") ? "partial" : "shown";
    },
    reason: (at) => nativeReason((compiled ??= api.compileScientex?.(source))?.blocks.find((b) => at >= b.from && at < b.to)),
  };
}

function tiptap(api, source) {
  const projection = api.projectLatexVisualDocument(source);
  const nodes = projection.content.content;
  const raws = (n) => (n.type === "latexRawBlock" ? [String(n.attrs?.raw ?? "")] : (n.content ?? []).flatMap(raws));
  const blocks = projection.blocks.map((b) => {
    const raw = raws(b.node);
    return { from: b.from, to: b.to, raw, state: b.node.type === "latexRawBlock" ? "boxed" : raw.length ? "partial" : "shown" };
  });
  const find = (at) => blocks.findIndex((b) => at >= b.from && at < b.to);
  // These attributes repeat the source. Text in them is not text on the page.
  const mirrors = new Set(["raw", "sourceMeta", "lockedSource", "numberingSource", "sourceId", "source"]);
  function paths(value, needle, path = [], out = []) {
    if (typeof value === "string") { if (value.includes(needle)) out.push(path); }
    else if (Array.isArray(value)) value.forEach((x, i) => paths(x, needle, [...path, i], out));
    else if (value && typeof value === "object") for (const k in value) if (!mirrors.has(k)) paths(value[k], needle, [...path, k], out);
    return out;
  }
  function write(content, at, text, before, after) {
    try {
      const got = api.applyLatexVisualDocumentChange(source, projection, content)?.source;
      return got === undefined || got === source ? "refused" : judgeCopy(source, got, at, text, before, after);
    } catch { return "threw"; }
  }
  /** Of several attempts, keep the one that says most about the target. */
  const order = ["nofield", "refused", "threw", "elsewhere", "altered", "local", "exact"];
  const better = (a, b) => (order.indexOf(b) > order.indexOf(a) ? b : a);
  /** The same text may be stored more than once in a node, so try each copy, then all together. */
  function type(i, needle, offset, text, at) {
    const found = paths(nodes[i], needle).slice(0, 8);
    let best = found.length ? "refused" : "nofield";
    for (const set of [...found.map((p) => [p]), ...(found.length > 1 ? [found] : [])]) {
      const content = structuredClone(projection.content);
      for (const path of set) {
        let owner = content.content[i];
        for (const k of path.slice(0, -1)) owner = owner[k];
        const k = path.at(-1);
        owner[k] = insert(owner[k], owner[k].indexOf(needle) + offset, text);
      }
      const r = write(content, at, text, offset, needle.length - offset);
      if (r === "exact") return r;
      // Changing every copy at once can spoil a copy that is text of its own. That says nothing about the editor.
      if (set.length === 1 || r === "local") best = better(best, r);
    }
    return best;
  }
  /** A formula too short for a unique window of source: match its whole body instead. */
  function typeInShortFormula(i, m) {
    const open = source.slice(0, m.at).lastIndexOf("$"), close = source.indexOf("$", m.at);
    if (m.kind !== "inline" || open < blocks[i].from || close < 0 || close - open >= 60) return "nofield";
    const body = source.slice(open + 1, close).trim(), offset = m.at - source.indexOf(body, open);
    const formulas = [];
    const walk = (n, path) => {
      if (/math/i.test(n.type) && [n.attrs?.tex, n.attrs?.latex].includes(body)) formulas.push(path);
      (n.content ?? []).forEach((c, j) => walk(c, [...path, j]));
    };
    walk(nodes[i], []);
    // The same formula may occur often, so start with the copy that has the same place in the order.
    const same = [...source.slice(blocks[i].from, blocks[i].to).matchAll(/\$([^$]+)\$/g)].filter((x) => x[1].trim() === body), nth = same.findIndex((x) => blocks[i].from + x.index === open);
    if (same.length === formulas.length && nth > 0) formulas.unshift(...formulas.splice(nth, 1));
    let r = "nofield";
    for (const path of formulas.slice(0, 6)) {
      const content = structuredClone(projection.content);
      let node = content.content[i];
      for (const j of path) node = node.content[j];
      for (const k of ["tex", "latex"]) if (node.attrs[k] === body) node.attrs[k] = insert(body, offset + 1, "7");
      r = better(r, write(content, m.at + 1, "7", m.at + 1 - open, close - m.at));
      if (r === "exact") break;
    }
    return r;
  }
  const title = projection.blocks.some((b) => b.node.attrs?.kind === "title") ? "shown"
    : projection.blocks.some((b) => b.node.type === "latexRawBlock" && /\\maketitle|\\title/.test(b.source)) ? "boxed" : "none";
  return {
    blocks, title,
    unchanged: () => (api.applyLatexVisualDocumentChange(source, projection, structuredClone(projection.content))?.source ?? source) === source,
    word(w) {
      const own = find(w.at), holds = (n) => paths(n, w.word).length > 0;
      const order = own >= 0 ? [own] : nodes.map((_, k) => k).filter((k) => holds(nodes[k])).slice(0, 2);
      let r = order.length ? "nofield" : "noblock";
      for (const k of order) {
        r = type(k, w.word, w.word.length, "q", w.at + w.word.length);
        if (r === "exact") break;
      }
      if (landed(r)) return { r };
      return { r, seen: nodes.some(holds) ? "shown" : own >= 0 && texts(nodes[own], new Set()).some((t) => t.includes(w.word)) ? "boxed" : "missing" };
    },
    math(m) {
      const i = find(m.at);
      if (i < 0) return { r: "noblock", seen: "missing" };
      const block = source.slice(blocks[i].from, blocks[i].to);
      let r = "nofield";
      for (const k of [16, 12, 9, 7, 5, 4, 3]) {
        const from = Math.max(blocks[i].from, m.at - k), needle = source.slice(from, Math.min(blocks[i].to, m.at + k + 1));
        if (block.split(needle).length > 2) break;
        r = type(i, needle, m.at - from + 1, "7", m.at + 1);
        if (r !== "nofield") break;
      }
      if (r === "nofield" || r === "elsewhere") r = better(r, typeInShortFormula(i, m));
      if (landed(r)) return { r };
      const near = source.slice(Math.max(blocks[i].from, m.at - 8), Math.min(blocks[i].to, m.at + 9));
      return { r, seen: blocks[i].state === "boxed" || blocks[i].raw.some((x) => x.includes(near)) ? "boxed" : "shown" };
    },
    object(o) {
      const b = blocks[find(o.at)];
      if (!b) return "missing";
      if (b.state === "boxed") return "boxed";
      const text = source.slice(o.at, o.end ?? o.at + 60), head = text.slice(0, 50).trim();
      if (b.raw.some((r) => r.includes(head))) return "boxed";
      return b.raw.some((r) => r.trim() && text.includes(r.trim())) ? "partial" : "shown";
    },
    reason(at) {
      const block = projection.blocks[find(at)];
      if (!block || block.node.type === "latexRawBlock") return nativeReason(block);
      const head = source.slice(at, at + 50).trim();
      const inner = (n) => (n.type === "latexRawBlock" ? (String(n.attrs?.raw ?? "").includes(head) ? n : undefined) : (n.content ?? []).map(inner).find(Boolean));
      return nativeReason({ node: inner(block.node) ?? block.node });
    },
  };
}

export const adapters = { scientex, tiptap };
