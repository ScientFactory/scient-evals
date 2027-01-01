// One "typist" per editor engine: it keeps a document open and makes the changes a person would make.
//   source()             the source as it stands now
//   attempt(op, judge)   make one change. `judge(after)` names the result of a changed source (see edits.mjs).
//                        Returns { r, ms }: the judge's answer, or "refused" (nothing changed), "stopped" (only some of
//                        the keys were taken), "closed" (this text is only shown as source), "unfound" (this suite could
//                        not reach the place, which says nothing about the editor) or "threw". `ms` is the time in the
//                        engine, from the change to the new source.
//   agrees()             does the page after all changes equal the page of the same source opened afresh?
//   undo(want)           go back to the source `want` through the editor's own history, if that runs without a browser
// An operation names its place by a word that occurs once in the document (`op.word`), and by the position `op.at`.

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const letters = new Intl.Segmenter(undefined, { granularity: "grapheme" });
const timed = (run) => { const began = performance.now(), value = run(); return { value, ms: performance.now() - began }; };

/** What a page shows, in a form that can be compared. The engine's own bookkeeping (`skip`) is left out. Spaces count as
 * one, and neighbouring pieces of text with the same style are one piece, however the engine divides them. */
export function visible(value, skip) {
  if (typeof value === "string") return value.replace(/\s+/g, " ");
  if (Array.isArray(value)) {
    const out = [];
    for (const item of value.map((x) => visible(x, skip)).filter((x) => x !== undefined)) {
      const last = out.at(-1), style = (x) => JSON.stringify({ ...x, text: 0 });
      if (typeof item?.text === "string" && typeof last?.text === "string" && style(item) === style(last)) last.text = (last.text + item.text).replace(/\s+/g, " ");
      else out.push(item);
    }
    return out;
  }
  if (!value || typeof value !== "object") return value ?? undefined;
  // A line break in the source is a piece of its own in one engine. On the page it is a space like any other.
  if (value.kind === "symbol" && typeof value.text === "string" && /^\s+$/.test(value.text)) value = { kind: "run", math: false, text: " " };
  const out = {};
  for (const k of Object.keys(value).sort()) { const x = skip.test(k) ? undefined : visible(value[k], skip); if (x !== undefined) out[k] = x; }
  return out;
}
/** Spaces at either end of a block do not print. */
export function trimmed(block) {
  const list = Array.isArray(block?.content) ? "content" : Array.isArray(block?.items) ? "items" : undefined;
  if (!list) return block?.tree ? { ...block, tree: trimmed(block.tree) } : block;
  let items = block[list].map(trimmed);
  const edge = (i, cut) => { if (typeof items.at(i)?.text === "string") { const text = cut(items.at(i).text), at = i < 0 ? items.length - 1 : i; items = text ? items.with(at, { ...items[at], text }) : items.toSpliced(at, 1); } };
  if (items.every((x) => typeof x.text === "string" || x.type !== "paragraph")) { edge(0, (t) => t.trimStart()); edge(-1, (t) => t.trimEnd()); }
  return { ...block, [list]: items };
}

function scientex(api, text) {
  const session = api.createScientexSession(text), paper = session.paper;
  let caret;
  paper.subscribe((p) => (caret = p));
  /** The field that holds the source position `at`. At a border, the later field. */
  function point(at) {
    const near = Array.from({ length: paper.length }, (_, i) => i).filter((i) => { const { from, to } = session.blockSource(i); return at >= from && at <= to; });
    for (const i of near.reverse()) {
      const fields = paper.block(i).fields;
      for (let k = fields.length - 1; k >= 0; k--) {
        const start = session.offsetOfPoint({ block: i, field: k, caret: 0 })?.from;
        if (start !== undefined && start >= 0 && at >= start && at <= start + fields[k].text.length) return { block: i, field: k, caret: at - start };
      }
    }
  }
  const field = (p) => paper.block(p.block).fields[p.field], offers = (p, action) => paper.actions?.(p).includes(action);
  /** What the page does when its input holds `value`: `commit()` in VisualInk.ts, in the same order. */
  function commit(p, value) {
    const f = field(p), { revision } = paper;
    if (value === f.text) return false;
    if ((f.math || f.cell || value.includes("\\")) && paper.typeMath) {
      const r = paper.typeMath(revision, p, value);
      if (r) return r === true;
    }
    if (value.includes("\n") && paper.replaceSelection) {
      const rest = value.slice(p.caret), own = f.text.endsWith(rest);
      if (paper.replaceSelection(revision, { ...p, caret: 0 }, { ...p, caret: own ? f.text.length - rest.length : f.text.length }, own ? value.slice(0, p.caret) : value)) return true;
    }
    return paper.replace(revision, p, value);
  }
  const put = (p, c) => { const { text } = field(p); return commit({ ...p, caret: p.caret + c.length }, text.slice(0, p.caret) + c + text.slice(p.caret)); };
  /** Text in a paragraph with formulas or styles that the browser edits as one (`proseField` in nativeProse.ts). There,
   * Enter asks for an empty line. Versions without `richParagraph` have no such paragraphs. */
  const formatted = (p) => { const b = paper.block(p.block), f = b.fields[p.field]; return !!b.richParagraph && !b.generatedInvocation && !b.placeholder && !f.math && !f.cell; };
  // The keys, as `onbeforeinput` and `onkeydown` in VisualInk.ts handle them.
  const keys = {
    type: (p, op) => paper.typeText?.(paper.revision, p, op.key, p.caret) || put(p, op.key),
    remove: (p, op) => { const { text } = field(p); return p.caret + op.length <= text.length && commit(p, text.slice(0, p.caret) + text.slice(p.caret + op.length)); },
    split: (p) => {
      if (offers(p, "split")) return paper.transform(paper.revision, p, p.caret, "split");
      return formatted(p) && paper.replaceSelection ? paper.replaceSelection(paper.revision, p, p, "\n\n") : put(p, "\n");
    },
    join: (p) => paper.eraseSymbol?.(paper.revision, p, true) || (offers(p, "joinPrevious") && paper.transform(paper.revision, p, p.caret, "joinPrevious")),
    bold: (p, op) => paper.transform(paper.revision, p, p.caret + op.length, "bold"),
  };
  keys.plain = keys.bold;
  return {
    source: () => session.source(),
    attempt(op, judge) {
      const before = session.source();
      let ms = 0, p = point(op.at);
      if (!p) return { r: "closed" };
      try {
        for (const key of op.kind === "type" ? op.text : [""]) {
          const t = timed(() => keys[op.kind](p, { ...op, key }) && (paper.block(Math.min(p.block, paper.length - 1)), true));
          ms += t.ms;
          // The page holds a refused key for the person to correct, and takes no more until then.
          if (!t.value) return { r: session.source() === before ? "refused" : "stopped" };
          p = caret;
        }
      } catch { return { r: "threw" }; }
      const t = timed(() => session.source());
      return t.value === before ? { r: "refused" } : { r: judge(t.value), ms: ms + t.ms };
    },
    agrees() {
      const skip = /^(?:from|to|id|key|fields|destination)$/, fresh = api.createScientexSession(session.source()).paper;
      const page = (x) => Array.from({ length: x.length }, (_, i) => trimmed(visible(x.block(i), skip)));
      return same(page(paper), page(fresh));
    },
    /** Each key is a step of its own here, so go back until this source returns. */
    undo(want) { for (let i = 0; i < 40 && session.source() !== want; i++) if (!paper.history(false)) return false; return session.source() === want; },
  };
}

function tiptap(api, text) {
  let source = text, projection = api.projectLatexVisualDocument(text);
  // These attributes repeat the source. Text in them is not text on the page.
  const mirrors = new Set(["raw", "sourceMeta", "lockedSource", "numberingSource", "sourceId", "source", "latexSource", "cellRanges"]);
  /** Every place that holds the word: running text first, then the fields of figures, titles and the like. */
  function places(word) {
    const running = [], fields = [];
    const walk = (value, path, inText) => {
      if (typeof value === "string") { if (value.includes(word)) (inText && path.at(-1) === "text" ? running : fields).push(path); }
      else if (Array.isArray(value)) value.forEach((x, i) => walk(x, [...path, i], inText));
      else if (value && typeof value === "object") for (const k in value) if (!mirrors.has(k)) walk(value[k], [...path, k], inText && k !== "attrs" && k !== "marks");
    };
    walk(projection.content.content, ["content"], true);
    return [...running, ...fields];
  }
  /** Is the word in a part that the page shows as a box of source, or as nothing at all (such as \\title without \\maketitle)? */
  const boxes = (word) => { const has = (n) => (n.type === "latexRawBlock" || n.attrs?.kind === "documentCommand" || n.attrs?.environment === "sourceColumns" ? String(n.attrs?.raw ?? "").includes(word) : false) || (n.content ?? []).some(has); return projection.content.content.some(has); };
  /** Does the page have a field for this text? Some captions and author lines are shown, but locked. */
  function open(path) {
    let x = projection.content;
    for (const k of path) { x = x[k]; if (x?.editable === false) return false; }
    const node = path.includes("attrs") && at(projection.content, path.slice(0, path.lastIndexOf("attrs"))), meta = node?.attrs?.sourceMeta;
    if (node?.attrs?.kind === "bibliography" && path.at(-3) === "items") return meta?.entries?.[path.at(-2)]?.editable === true;
    if (path.at(-3) === "rows" && meta?.lockedCells?.[path.at(-2)]?.[path.at(-1)]) return false;
    return !(path.at(-1) === "caption" && (meta?.captionLocked || (node.attrs.kind === "table" && !meta?.captionRange)));
  }
  const at = (root, path) => path.reduce((x, k) => x[k], root), isText = (path) => path.at(-1) === "text";
  /** A copy in which only what stands above `path` is new. The app keeps unchanged blocks as they are, and its writer
   * recognises them by that. */
  function copy(path) {
    const fresh = (x) => (Array.isArray(x) ? x.slice() : { ...x }), root = fresh(projection.content);
    path.slice(0, -1).reduce((x, k) => (x[k] = fresh(x[k])), root);
    return root;
  }
  const cut = (node, from, to) => (from < to ? [{ ...node, text: node.text.slice(from, to) }] : []);
  const merged = (nodes) => nodes.reduce((out, n) => {
    const last = out.at(-1);
    if (last?.type === "text" && n.type === "text" && same(last.marks ?? [], n.marks ?? [])) out[out.length - 1] = { ...last, text: last.text + n.text };
    else out.push(n);
    return out;
  }, []);

  // With each change, the app tells its writer which parts of a paragraph the person left alone, counted in characters
  // (latexEditTracker.ts). Without that, the writer has to guess, and it then refuses or respells more.
  const size = (nodes) => nodes.reduce((n, x) => n + (x.type === "text" ? [...letters.segment(x.text)].length : 1), 0);
  /** `block` with the note that it keeps the first `head` units of `old`, and the last ones from `tail` on. */
  function noted(block, old, head, tail, whole = size(old), now = size(block.content)) {
    if (!api.latexProseEditBase) return block;
    const kept = [[0, 0, head], [tail, now - (whole - tail), whole - tail]].filter(([, , n]) => n > 0);
    return { ...block, latexEdit: { kind: "prose", base: api.latexProseEditBase(old), same: kept } };
  }
  /** Change `length` characters at `i` in the text piece `j` of a paragraph to `text`. */
  function retype(block, j, i, length, text) {
    const old = block.content, own = old[j], next = own.text.slice(0, i) + text + own.text.slice(i + length), from = size(old.slice(0, j)) + size(cut(own, 0, i));
    return noted({ ...block, content: next ? old.with(j, { ...own, text: next }) : old.toSpliced(j, 1) }, old, from, from + size(cut(own, i, i + length)));
  }
  /** The same in a field of a figure, table, note or title. Returns false where the app's own field would not take it. */
  function refield(root, path, i, length, text) {
    const owner = at(root, path.slice(0, -1)), k = path.at(-1), depth = path.lastIndexOf("attrs"), node = depth > 0 && at(root, path.slice(0, depth)), field = path.slice(depth + 1), value = owner[k];
    const plain = () => {
      owner[k] = value.slice(0, i) + text + value.slice(i + length);
      // A piece of a title says what it keeps, in characters (LatexFieldPiecesView.tsx).
      if (path.at(-3) === "pieces") owner.edit = { base: value, same: [[0, 0, i], [i + length, i + text.length, value.length - i - length]].filter(([, , n]) => n > 0) };
    };
    const note = node?.attrs?.name === "footnote", rich = (field[0] === "caption" && node.attrs.sourceMeta?.captionRich) || (field[0] === "rows" && node.attrs.kind === "table") || (field[0] === "items" && node.attrs.kind === "bibliography") || (note && field[0] === "argument");
    const old = rich && api.patchLatexInlineSource ? api.latexInlineFieldContent(value) : null;
    if (!old) return plain(), true;
    // These fields show formatted text, and the app writes their LaTeX from the change in that text.
    const before = value.slice(0, i), anchor = /[A-Za-z]*$/.exec(before)[0], rest = /^[A-Za-z]*/.exec(value.slice(i))[0], find = anchor + rest, j = find ? old.findIndex((n) => n.type === "text" && n.text.includes(find)) : -1;
    if (j < 0) return false;
    const block = retype({ type: "paragraph", content: old }, j, old[j].text.indexOf(find) + anchor.length, length, text);
    const source = api.patchLatexInlineSource(value, block, api.latexInlineFieldEdges(value));
    if (source === null || source === undefined) return false;
    const change = { edit: block.latexEdit, content: block.content };
    if (note) { const raw = api.latexFootnoteSource(node.attrs.raw, source, change); if (raw === null) return false; node.attrs.raw = raw; }
    owner[k] = source;
    node.latexFieldEdits = { [JSON.stringify(field)]: change };
    return true;
  }
  /** Which block each block was before the change, as latexBlockOrigins.ts tells the writer. */
  function origins(before, after) {
    const place = [], now = new Set(after);
    let next = 0;
    for (const node of after) {
      const was = before.indexOf(node, next), old = was >= 0 ? was : before[next] && !now.has(before[next]) && before[next].type === node.type ? next : null;
      place.push(old);
      if (old !== null) next = old + 1;
    }
    const inner = after.map((n, i) => { const was = before[place[i]]; return was && was !== n && n.content && !["paragraph", "heading"].includes(n.type) ? origins(was.content ?? [], n.content) : null; });
    return { at: place.map((o, i) => (o !== null && before[o] === after[i] ? o : null)), place, inner };
  }

  /** The notes are for one change only. The app's document has no place for them, so they never reach the next one. */
  function forget(value) {
    if (Array.isArray(value)) value.forEach(forget);
    else if (value && typeof value === "object") {
      delete value.latexEdit; delete value.latexFieldEdits;
      if (value.edit?.same) delete value.edit;
      for (const k of ["content", "attrs", "frontMatter", "pieces"]) forget(value[k]);
    }
  }

  // Each returns false where this place cannot take the change.
  const edits = {
    type: (root, path, op) => change(root, path, op, 0, op.text),
    remove: (root, path, op) => change(root, path, op, op.length, ""),
    split(root, path, op) {
      const list = at(root, path.slice(0, -4)), block = path.at(-4), j = path.at(-2), node = list[block], own = node?.content?.[j];
      if (!isText(path) || node.type !== "paragraph") return false;
      const i = own.text.indexOf(op.word), old = node.content, head = [...old.slice(0, j), ...cut(own, 0, i)], tail = [...cut(own, i, own.text.length), ...old.slice(j + 1)], n = size(head);
      if (!head.length) return false;
      list.splice(block, 1, noted({ ...node, content: head }, old, n, size(old)), noted({ ...node, content: tail }, old, 0, n));
    },
    join(root, path, op) {
      const list = at(root, path.slice(0, -4)), block = path.at(-4), [a, b] = [list[block - 1], list[block]];
      // The paragraph on the page must begin where the paragraph in the source does.
      if (!isText(path) || a?.type !== "paragraph" || b?.type !== "paragraph" || !String(b.content[0]?.text ?? "").trimStart().startsWith(op.first)) return false;
      list.splice(block - 1, 2, { ...a, content: merged([...(a.content ?? []), ...b.content]) });
    },
    bold(root, path, op) {
      if (!isText(path)) return false;
      const list = at(root, path.slice(0, -4)), j = path.at(-2), block = list[path.at(-4)], old = block.content, own = old[j], i = own.text.indexOf(op.word), end = i + op.word.length, from = size(old.slice(0, j)) + size(cut(own, 0, i));
      list[path.at(-4)] = noted({ ...block, content: old.toSpliced(j, 1, ...cut(own, 0, i), { ...own, text: op.word, marks: [...(own.marks ?? []), { type: "bold" }] }, ...cut(own, end, own.text.length)) }, old, from, from + size(cut(own, i, end)));
    },
    plain(root, path) {
      const own = at(root, path.slice(0, -1)), list = at(root, path.slice(0, -4)), j = path.at(-2), block = list[path.at(-4)];
      if (!isText(path) || !own.marks?.some((m) => m.type === "bold")) return false;
      const { marks, ...rest } = own, others = marks.filter((m) => m.type !== "bold"), old = block.content, from = size(old.slice(0, j));
      list[path.at(-4)] = noted({ ...block, content: merged(old.with(j, others.length ? { ...rest, marks: others } : rest)) }, old, from, from + size([own]));
    },
  };
  function change(root, path, op, length, text) {
    const value = at(root, path), i = value.indexOf(op.word) + op.offset;
    if (i < 0 || i + length > value.length) return false;
    if (!isText(path) || path.includes("attrs")) return refield(root, path, i, length, text);
    const list = at(root, path.slice(0, -4)), k = path.at(-4);
    list[k] = retype(list[k], path.at(-2), i, length, text);
  }
  const page = (content) => visible(content, /^(?:sourceMeta|sourceId|lockedSource|numberingSource|source|latexSource|cellRanges|rowIds|columnIds|\w*SourceId|\w*Range)$/).content
    .map(function own(n) { if (n.type !== "latexRawBlock" && n.attrs?.raw !== undefined) { const { raw: _, ...attrs } = n.attrs; n = { ...n, attrs }; } return n.content ? { ...n, content: n.content.map(own) } : n; }).map(trimmed);
  return {
    source: () => source,
    attempt(op, judge) {
      const order = ["unfound", "closed", "refused", "threw", "altered", "rewrote", "done"], found = places(op.word).slice(0, 8);
      let best = { r: found.length ? "unfound" : boxes(op.word) ? "closed" : "unfound" };
      // The same text can be stored in several places, and only one of them is what a person would click. Keep the best.
      for (const path of found) {
        const content = copy(path);
        let got = { r: open(path) ? "refused" : "closed" };
        try {
          if (got.r === "closed") { if (best.r === "unfound") best = got; continue; }
          if (edits[op.kind](content, path, op) === false) continue;
          const was = projection.content.content, context = was.length === projection.blocks?.length ? { origins: origins(was, content.content) } : {};
          const t = timed(() => api.applyLatexVisualDocumentChange(source, projection, content, context));
          if (t.value && t.value.source !== source) got = { r: judge(t.value.source), ms: t.ms, change: t.value };
        } catch { got = { r: "threw" }; }
        if (order.indexOf(got.r) > order.indexOf(best.r)) best = got;
        if (best.r === "done") break;
      }
      if (best.change) { source = best.change.source; projection = best.change.projection ?? api.projectLatexVisualDocument(source); forget(projection.content); }
      return { r: best.r, ...(best.ms === undefined ? {} : { ms: best.ms }) };
    },
    agrees: () => same(page(projection.content), page(api.projectLatexVisualDocument(source).content)),
  };
}

export const typists = { scientex, tiptap };
