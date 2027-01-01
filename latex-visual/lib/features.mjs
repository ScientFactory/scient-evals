// Facts about a document that the report groups results by. They come from the source alone.
import { apply, definitions, form } from "./causes.mjs";
import { bounds, mask } from "./sample.mjs";

export function features(source) {
  const s = mask(source), { from, to } = bounds(s), head = s.slice(0, from), defs = definitions(s).filter((d) => d.from < to);
  // A definition in the text is not a use of what it defines.
  const body = apply(s.slice(from, to), defs.filter((d) => d.from >= from).map((d) => [d.from - from, d.to - from, ""]));
  // A definition counts only if the text uses it. Styles and templates define much that a paper never uses.
  const words = new Set(body.match(/\\[A-Za-z@]+|\\(?:begin|end)\s*\{[^{}]+\}/g));
  for (const m of body.matchAll(/\\begin\s*\{([^{}]+)\}/g)) words.add(`{${m[1]}}`);
  const used = defs.filter((d) => words.has(d.env ? `{${d.name}}` : "\\" + d.name));
  const commands = used.filter((d) => !d.env);
  return {
    length: body.replace(/\s+/g, " ").length,
    commands: new Set(commands.map((d) => d.name)).size,
    withArguments: commands.some((d) => d.args > 0),
    environments: used.some((d) => d.env && !/theorem/.test(form(d))),
    columns: /\\documentclass\s*\[[^\]]*(?:twocolumn|reprint|conference|journal|sigconf|sigplan|sigchi)|\\twocolumn(?![A-Za-z])|\\documentclass\s*(?:\[[^\]]*\])?\s*\{(?:IEEEtran|ieeeconf|aa|mnras|svjour3)\}/.test(head + body) && !/\\documentclass\s*\[[^\]]*(?:onecolumn|preprint)/.test(head) ? 2 : 1,
    unresolved: /\\(?:input|include)\s*\{[^{}\\]+\}/.test(body),
  };
}
