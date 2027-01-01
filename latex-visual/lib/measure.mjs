// Worker: measure one document at a time for run.mjs. Output holds positions and outcomes, never document text.
import { adapters } from "./engines.mjs";
import { loadEngine } from "./load.mjs";
import { objects } from "./objects.mjs";
import { assemble, pick } from "./sample.mjs";

export function measure(open, id, source, words, formulas) {
  const targets = pick(source, id, words, formulas);
  const began = performance.now();
  const editor = open(source);
  const openMs = Math.round(performance.now() - began);
  const chars = { shown: 0, partial: 0, boxed: 0 }, blocks = { shown: 0, partial: 0, boxed: 0 };
  for (const b of editor.blocks) { chars[b.state] += b.to - b.from; blocks[b.state]++; }
  const env = (t) => t.env.at(-1) ?? "";
  return {
    id, chars: source.length, openMs, blocks, blockChars: chars, title: editor.title, unchanged: editor.unchanged(),
    words: targets.words.map((w) => ({ at: w.at, env: env(w), cmd: w.cmd, ...editor.word(w) })),
    formulas: targets.maths.map((m) => ({ at: m.at, env: env(m), kind: m.kind, ...editor.math(m) })),
    objects: objects(source).map((o) => ({ at: o.at, kind: o.kind, state: editor.object(o) })),
  };
}

if (process.send) {
  const [, , checkout, words, formulas] = process.argv;
  const engine = await loadEngine(checkout);
  const open = (source) => adapters[engine.name](engine.api, source);
  process.on("message", ({ id, path }) => {
    try { process.send(measure(open, id, assemble(path), +words, +formulas)); }
    catch (error) { process.send({ id, error: String(error?.stack ?? error).split("\n")[0].slice(0, 300) }); }
  });
  process.send({ ready: engine.name });
}
