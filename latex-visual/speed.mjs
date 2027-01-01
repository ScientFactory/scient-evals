#!/usr/bin/env node
// How do opening, typing and memory grow with the length of a document?
//   node speed.mjs --checkout ../../scient-desktop --label main [--pages 10,100,300] [--keys 30]
// Run it on a quiet computer, and compare only numbers from the same computer.
import { execFileSync } from "node:child_process";
import { cpus } from "node:os";
import { resolve } from "node:path";
import { parseArgs } from "node:util";
import { spread } from "./lib/editing.mjs";
import { loadEngine } from "./lib/load.mjs";
import { longPaper } from "./lib/long.mjs";
import { typists } from "./lib/typists.mjs";

const { values: o } = parseArgs({ options: { checkout: { type: "string" }, label: { type: "string" }, pages: { type: "string", default: "10,100,300" }, keys: { type: "string", default: "30" }, one: { type: "string" } } });
if (!o.checkout || !o.label) { console.error("Usage: node speed.mjs --checkout PATH --label NAME [--pages 10,100,300] [--keys 30]"); process.exit(2); }

if (o.one) {
  // One length in its own process, so that the first opening is cold and memory is this document's own.
  const engine = await loadEngine(o.checkout), pages = +o.one, source = longPaper(pages), open = (s) => typists[engine.name](engine.api, s);
  const heap = () => { globalThis.gc(); globalThis.gc(); return process.memoryUsage().heapUsed / 2 ** 20; };
  const time = (f) => { const t = performance.now(); f(); return performance.now() - t; };
  const before = heap();
  let typist;
  const cold = time(() => (typist = open(source))), again = spread(Array.from({ length: 5 }, () => time(() => (typist = open(source))))).median, memory = heap() - before;
  const keys = [], wrong = [];
  for (let i = 0; i < +o.keys + 5; i++) {
    // At the start, in the middle and at the end, in turn. The first five warm up the code and are not counted.
    const page = [1, Math.ceil(pages / 2), pages][i % 3], word = `Marker${page}x`, now = typist.source(), at = now.indexOf(word) + word.length;
    const got = typist.attempt({ kind: "type", word, at, offset: word.length, text: "k" }, (s) => (s === now.slice(0, at) + "k" + now.slice(at) ? "done" : "altered"));
    if (got.r !== "done") wrong.push(got.r); else if (i >= 5) keys.push(got.ms);
  }
  process.stdout.write(JSON.stringify({ pages, chars: source.length, cold, again, memory, keys: spread(keys), wrong: wrong.length }));
} else {
  const rows = o.pages.split(",").map((pages) => JSON.parse(execFileSync(process.execPath, ["--no-warnings", "--expose-gc", import.meta.filename, "--checkout", resolve(o.checkout), "--label", o.label, "--keys", o.keys, "--one", pages], { encoding: "utf8", maxBuffer: 2 ** 24 })));
  const ms = (x) => (x === undefined ? "" : x < 10 ? x.toFixed(1) : String(Math.round(x)));
  console.log(`**${o.label}**, ${cpus()[0].model}, Node ${process.version}. Times in milliseconds, in the editor's own code.\n\n| Pages | Characters | First opening | Opening again | One key: median | Slowest 5% | Slowest | Memory (MB) | Wrong |\n| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |`);
  for (const r of rows) console.log(`| ${[r.pages, r.chars.toLocaleString("en-US"), ms(r.cold), ms(r.again), ms(r.keys?.median), ms(r.keys?.p95), ms(r.keys?.worst), Math.round(r.memory), r.wrong].join(" | ")} |`);
}
