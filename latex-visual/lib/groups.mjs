// Results by kind of document, with each document counting once.
import { rng } from "./sample.mjs";

const edited = (t) => (t.r === "exact" || t.r === "local" ? 1 : t.r === "elsewhere" || t.seen === "unknown" ? null : 0);
const drawn = (o) => (o.state === "shown" ? 1 : o.state === "unknown" ? null : 0);
/** One document's own shares in each run, in percent. Only targets with an answer in every run count, so that all runs are judged on the same ones. */
export function averages(docs) {
  const share = (lists) => {
    const asked = lists[0].map((_, i) => i).filter((i) => lists.every((l) => l[i] !== null));
    return lists.map((l) => (asked.length ? (100 * asked.reduce((n, i) => n + l[i], 0)) / asked.length : null));
  };
  const words = share(docs.map((d) => d.words.map(edited))), formulas = share(docs.map((d) => d.formulas.map(edited))), objects = share(docs.map((d) => d.objects.map(drawn)));
  return docs.map((_, k) => ({ words: words[k], formulas: formulas[k], objects: objects[k] }));
}

const named = { revtex: "REVTeX", article: "article", ams: "AMS", IEEE: "IEEE", elsarticle: "Elsevier", acmart: "ACM", other: "another class" };
const classOf = (c) => named[/^revtex/.test(c) ? "revtex" : /^ams/.test(c) ? "ams" : /^IEEE|^ieee/.test(c) ? "IEEE" : c in named ? c : "other"];
const period = (date) => (!date ? null : +date.slice(0, 4) <= 2017 ? "1. up to 2017" : +date.slice(0, 4) <= 2022 ? "2. 2018 to 2022" : "3. 2023 and later");
const commands = (f) => (!f.commands ? "none used" : f.withArguments ? "used, some with arguments" : "used, none with arguments");

/** Each grouping gives a document's group, or null to leave it out. */
function groupings(ids, run, cases) {
  const f = (id) => run.docs.get(id).features, c = (id) => cases[id] ?? {};
  const lengths = ids.filter(f).map((id) => f(id).length).sort((a, b) => a - b), cut = (q) => lengths[Math.floor(q * lengths.length)];
  const k = (n) => Math.round(n / 1000) + "k";
  const quarter = (id) => { const n = f(id)?.length; return n === undefined ? null : n < cut(0.25) ? `1. under ${k(cut(0.25))}` : n < cut(0.5) ? `2. ${k(cut(0.25))} to ${k(cut(0.5))}` : n < cut(0.75) ? `3. ${k(cut(0.5))} to ${k(cut(0.75))}` : `4. ${k(cut(0.75))} or more`; };
  return {
    "All": () => "all documents",
    "Field": (id) => c(id).family || null,
    "First version": (id) => period(c(id).first_version_date),
    "Document class": (id) => (c(id).documentclass ? classOf(c(id).documentclass) : null),
    "Characters of text": quarter,
    "Author's own commands": (id) => (f(id) ? commands(f(id)) : null),
    "Columns": (id) => (f(id) ? (f(id).columns === 2 ? "two" : "one, or not stated") : null),
  };
}

const mean = (l) => l.reduce((a, b) => a + b, 0) / l.length;
/** The average and the range of averages when the documents are drawn again at random. */
export function resample(values, seed, times = 2000) {
  const list = values.filter((x) => x !== null);
  if (!list.length) return null;
  rng.k = 0;
  const r = rng("resample:" + seed), means = [];
  for (let t = 0; t < times; t++) { let sum = 0; for (let i = 0; i < list.length; i++) sum += list[Math.floor(r() * list.length)]; means.push(sum / list.length); }
  means.sort((a, b) => a - b);
  return { mean: mean(list), low: means[Math.floor(0.025 * times)], high: means[Math.ceil(0.975 * times) - 1], documents: list.length };
}

export function categories(ids, scores, run, cases) {
  const out = {};
  for (const [name, of] of Object.entries(groupings(ids, run, cases))) {
    const groups = new Map();
    for (const id of ids) { const g = of(id); if (g !== null) (groups.get(g) ?? groups.set(g, []).get(g)).push(id); }
    if (!groups.size || (groups.size === 1 && name !== "All")) continue;
    out[name] = [...groups].sort((a, b) => (a[0] < b[0] ? -1 : 1)).map(([g, members]) => ({
      name: g, documents: members.length,
      ...Object.fromEntries(["words", "formulas", "objects"].map((m) => {
        const runs = scores[members[0]].map((_, k) => resample(members.map((id) => scores[id][k][m]), m + g));
        // The same documents in both runs, so the range is that of the difference within each document.
        const both = scores[members[0]].length === 2 ? resample(members.map((id) => { const [x, y] = scores[id].map((s) => s[m]); return x === null || y === null ? null : y - x; }), m + g) : undefined;
        return [m, { runs, ...(both !== undefined ? { difference: both } : {}) }];
      })),
    }));
  }
  return out;
}
