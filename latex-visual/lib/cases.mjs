import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Small CSV reader: quoted fields, no line breaks inside a field. */
export function parseCsv(text) {
  const [head, ...rows] = text.replace(/^\ufeff/, "").split(/\r?\n/).filter(Boolean)
    .map((line) => [...line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)].map((m) => m[1]?.replaceAll('""', '"') ?? m[2]));
  return rows.map((row) => Object.fromEntries(head.map((name, i) => [name, row[i] ?? ""])));
}

/** `root` is relative to the collection. Downloaded documents sit under corpus/, which --corpus can replace. */
export function readCases(folder, corpus) {
  return parseCsv(readFileSync(join(folder, "cases.csv"), "utf8")).map((c) => ({
    id: c.case_id, sha256: c.root_sha256,
    path: corpus && c.root.startsWith("corpus/") ? join(corpus, c.root.slice(7)) : join(folder, c.root),
  }));
}
