// Worker: measure one document at a time for run.mjs. Output holds positions, outcomes and standard LaTeX names.
// It never holds document text or names that the document defines.
import { createHash } from "node:crypto";
import { adapters } from "./engines.mjs";
import { loadEngine } from "./load.mjs";
import { family, objects } from "./objects.mjs";
import { assemble, pick } from "./sample.mjs";

const knownCommand = /^(?:part|chapter|(?:sub)*section|(?:sub)?paragraph|title|author|thanks|abstract|caption|footnote|emph|underline|text(?:bf|it|sc|sf|sl|tt|rm|up|normal)?|mbox|hbox|frac|[dt]frac|sqrt|hat|bar|tilde|vec|overline|math(?:bf|bb|cal|frak|sf|it|scr)|boldsymbol|item|left|right|sum|int|prod)$/;
const knownEnvironment = /^(?:center|theorem|lemma|proposition|corollary|definition|remark|example|quote|quotation|cases|split|aligned|gathered|array|[pbvBV]?matrix|acknowledg(?:e)?ments?)$/;
const name = (value, known) => (!value ? "" : known(value) ? value : "other");
const digest = (source) => createHash("sha256").update(source).digest("hex");
/** Say where an editor failed without repeating its message, which can quote the document. */
const failure = (error) => `${error?.name ?? "Error"} in ${/([^/\\\s(]+:\d+):\d+\)?$/m.exec(String(error?.stack ?? ""))?.[1] ?? "the editor"}`;

export function measure(open, id, source, words, formulas) {
  const targets = pick(source, id, words, formulas);
  const began = performance.now();
  const editor = open(source);
  const openMs = Math.round(performance.now() - began);
  const chars = { shown: 0, partial: 0, boxed: 0 }, blocks = { shown: 0, partial: 0, boxed: 0 };
  for (const b of editor.blocks) { chars[b.state] += b.to - b.from; blocks[b.state]++; }
  const env = (t) => name(t.env.at(-1), (x) => x in family || knownEnvironment.test(x));
  const cmd = (t) => name(t.cmd, (x) => knownCommand.test(x));
  return {
    id, source: digest(source), chars: source.length, openMs, blocks, blockChars: chars, title: editor.title, unchanged: editor.unchanged(),
    words: targets.words.map((w) => ({ at: w.at, env: env(w), cmd: cmd(w), ...editor.word(w) })),
    formulas: targets.maths.map((m) => ({ at: m.at, env: env(m), kind: m.kind, ...editor.math(m) })),
    objects: objects(source).map((o) => ({ at: o.at, kind: o.kind, state: editor.object(o) })),
  };
}

if (process.send) {
  const [, , checkout, words, formulas] = process.argv;
  const engine = await loadEngine(checkout);
  const open = (source) => adapters[engine.name](engine.api, source);
  process.on("message", ({ id, path }) => {
    let source;
    try { process.send(measure(open, id, (source = assemble(path)), +words, +formulas)); }
    catch (error) { process.send({ id, source: source === undefined ? undefined : digest(source), error: failure(error) }); }
  });
  process.send({ ready: engine.name });
}
