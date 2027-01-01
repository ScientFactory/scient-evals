// Load one Scient Desktop checkout's TypeScript in plain Node, without a build: Node strips the types,
// and the translation library is replaced by a pass-through. Other packages come from the checkout's own install.
import { existsSync, readFileSync, statSync } from "node:fs";
import { registerHooks } from "node:module";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const stubs = {
  "gt-react": `
    const f = (a, ...v) => Array.isArray(a) ? a.reduce((o, x, i) => o + (i ? v[i - 1] : "") + x, "") : typeof a === "string" ? a : f;
    export { f as msg, f as mSource, f as gt, f as derive };
    export const T = () => null, Var = T, useGT = () => f, useMessages = () => f;`,
};
const file = (path) =>
  [path, path + ".ts", path + ".tsx", path + ".json", join(path, "index.ts")].find(
    (p) => existsSync(p) && statSync(p).isFile(),
  );

export const ENGINES = {
  // Source-first session: every field on the page owns a range of the source.
  scientex: "packages/scientex/src/index.ts",
  // Tiptap document that is compared with the source to produce a change.
  tiptap: "apps/web/src/scient/latex/latexVisualDocument.ts",
};

export function detectEngine(checkout) {
  const found = Object.keys(ENGINES).find((name) => existsSync(join(checkout, ENGINES[name])));
  if (!found) throw new Error(`No LaTeX Visual engine found in ${checkout}. Is this a Scient Desktop checkout?`);
  return found;
}

/** Install the resolver for one checkout and import its engine. Call once per process. */
export async function loadEngine(checkout, name = detectEngine(checkout)) {
  const root = resolve(checkout);
  registerHooks({
    resolve(specifier, context, next) {
      if (stubs[specifier]) return { url: "stub:" + specifier, shortCircuit: true };
      const parent = context.parentURL?.startsWith("file:") ? fileURLToPath(context.parentURL) : "";
      let hit;
      if (parent.startsWith(root + sep)) {
        if (specifier.startsWith(".")) hit = file(join(dirname(parent), specifier.replace(/\?.*$/, "")));
        else if (specifier.startsWith("~/")) hit = file(join(root, "apps/web/src", specifier.slice(2)));
        else if (/^@(scientfactory|t3tools)\//.test(specifier)) {
          const [, pkg, ...sub] = specifier.split("/");
          const folder = join(root, "packages", pkg);
          const entry = JSON.parse(readFileSync(join(folder, "package.json"), "utf8")).exports?.[sub.length ? "./" + sub.join("/") : "."];
          const target = typeof entry === "string" ? entry : (entry?.import ?? entry?.types);
          hit = target ? join(folder, target) : file(join(folder, "src", sub.join("/")));
        }
      }
      return hit ? { url: pathToFileURL(hit).href, shortCircuit: true } : next(specifier, context);
    },
    load(url, context, next) {
      if (url.startsWith("stub:")) return { format: "module", source: stubs[url.slice(5)], shortCircuit: true };
      if (url.endsWith(".json"))
        return { format: "module", source: "export default " + readFileSync(fileURLToPath(url), "utf8"), shortCircuit: true };
      return next(url, context);
    },
  });
  return { name, api: await import(pathToFileURL(join(root, ENGINES[name])).href) };
}
