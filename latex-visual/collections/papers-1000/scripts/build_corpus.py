"""Step 2 (maintainers): fetch candidates in draw order, check them, write the manifest.

    python build_corpus.py --work WORK_DIR --corpus CORPUS_DIR --manifest MANIFEST_DIR

A paper is rejected only by the rules in `check`, all of which are independent
of any editor. Every rejection is written to manifest/exclusions.csv.
"""
import argparse
import concurrent.futures
import csv
import hashlib
import io
import json
import os
import re
import shutil

import pyarrow as pa
import pyarrow.parquet as pq

import rangeparquet as rp
import texinspect
from select_candidates import LICENCES, SEED, TARGET, footer

LICENCE_URLS = {"CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/", "CC-BY-3.0": "https://creativecommons.org/licenses/by/3.0/",
                "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/"}
SNAPSHOT_DATE = "2026-08-30"


class Window(io.RawIOBase):
    """Read-only view of one fetched byte range at its original file offset."""
    def __init__(self, start, data):
        self.start, self.data, self.position = start, data, 0
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.position
    def seek(self, offset, whence=0):
        self.position = offset if whence == 0 else self.position + offset if whence == 1 else (1 << 40) + offset
        return self.position
    def read(self, size=-1):
        low = self.position - self.start
        if low < 0 or low + size > len(self.data):
            raise rp.FetchError("read outside the fetched window")
        self.position += size
        return self.data[low:low + size]


def compressed_page_size(header):
    """Third i32 of a Thrift-compact Parquet PageHeader (type, uncompressed size, compressed size)."""
    position, value = 0, 0
    for _ in range(3):
        if header[position] != 0x15:
            raise rp.FetchError("unexpected page header")
        position, value, shift = position + 1, 0, 0
        while True:
            byte = header[position]
            value |= (byte & 0x7F) << shift
            position, shift = position + 1, shift + 7
            if byte < 0x80:
                break
    return value >> 1


def directory_name(paper_id):
    return "arxiv-" + paper_id.replace("/", "_") + "v1"


def fetch(work, candidate):
    """Fetch one package into WORK/staging and cache its file and segment records."""
    name = directory_name(candidate["paper_id"])
    record_path, folder = f"{work}/fetched/{name}.json", f"{work}/staging/{name}"
    if os.path.exists(record_path):
        with open(record_path) as handle:
            return json.load(handle)
    shutil.rmtree(folder, ignore_errors=True)
    files, segments = [], []
    for number, plan in enumerate(candidate["segments"]):
        path = rp.shard_path(plan["shard"])
        head = rp.read_range(path, plan["group_byte"], plan["page_byte"] + 512 - plan["group_byte"])
        table = pq.ParquetFile(pa.PythonFile(Window(plan["group_byte"], head), "r"), metadata=footer(work, plan["shard"])) \
            .read_row_group(plan["row_group"], columns=["paper_id", "path", "size", "sha256"], use_threads=False).to_pylist()
        # The chunk is one page, so its header is whatever precedes the compressed payload.
        frame = plan["page_byte"] + plan["page_len"] - compressed_page_size(head[plan["page_byte"] - plan["group_byte"]:])
        limit = plan["page_byte"] + plan["page_len"] - frame
        last = plan["rows"][-1]
        needed = 64 + sum(row["size"] + 4 for row in table[:last + 1])
        total = 64 + sum(row["size"] + 4 for row in table)
        page, consumed = rp.read_page_prefix(path, frame, limit, needed if needed < total else total - 64)
        levels = int.from_bytes(page[:4], "little")
        offset = 4 + levels
        segments.append({"file": path, "row_group": plan["row_group"], "frame_offset": frame, "compressed_bytes": consumed})
        for index, row in enumerate(table[:last + 1]):
            if index >= plan["rows"][0]:
                if row["paper_id"] != candidate["paper_id"]:
                    raise rp.FetchError("row order differs from the index")
                data = rp.slice_value(page, offset, row["size"])
                if rp.sha256(data) != row["sha256"]:
                    raise rp.FetchError(f"digest mismatch in {name}: {row['path']}")
                files.append({"path": row["path"], "size": row["size"], "sha256": row["sha256"], "segment": number, "page_offset": offset})
                target = os.path.join(folder, *row["path"].split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "xb") as handle:
                    handle.write(data)
            offset += 4 + row["size"]
    if len(files) != candidate["n"] or sum(f["size"] for f in files) != candidate["bytes"]:
        raise rp.FetchError(f"incomplete package {name}")
    record = {"files": files, "segments": segments}
    os.makedirs(f"{work}/fetched", exist_ok=True)
    with open(record_path + ".part", "w") as handle:
        json.dump(record, handle)
    os.rename(record_path + ".part", record_path)
    return record


def check(work, candidate):
    """Return (reason or None, fetch record, inspection)."""
    if candidate["path_problem"]:
        return f"path:{candidate['path_problem']}", None, None
    record = fetch(work, candidate)
    folder = f"{work}/staging/{directory_name(candidate['paper_id'])}"
    contents = {}
    for item in record["files"]:
        with open(os.path.join(folder, *item["path"].split("/")), "rb") as handle:
            contents[item["path"]] = handle.read()
    result = texinspect.inspect(contents, candidate["title"])
    if "reject" in result:
        return result["reject"], record, result
    if result["licence_conflicts"]:
        return "licence-text:" + "+".join(result["licence_conflicts"]), record, result
    return None, record, result


def title_key(title):
    return re.sub(r"[^a-z0-9]+", "", title.lower())


def main():
    parser = argparse.ArgumentParser()
    for option in ("work", "corpus", "manifest"):
        parser.add_argument(f"--{option}", required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    with open(f"{args.work}/selection.json") as handle:
        selection = json.load(handle)
    with open(f"{args.work}/candidates.jsonl") as handle:
        candidates = [json.loads(line) for line in handle]
    queues = {}
    for candidate in candidates:
        queues.setdefault((candidate["field"], candidate["era"]), []).append(candidate)
    strata = {(s["field"], s["era"]): s for s in selection["strata"]}
    accepted, rejected, titles, roots = {k: [] for k in strata}, [], set(), set()
    position, want = {k: 0 for k in strata}, {k: s["quota"] for k, s in strata.items()}

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        while True:
            batch = []
            for key in sorted(strata):
                short = want[key] - len(accepted[key])
                take = queues.get(key, [])[position[key]:position[key] + short] if short > 0 else []
                position[key] += len(take)
                batch += [(key, c) for c in take]
                if short > len(take):           # pool exhausted: move the rest within the field
                    others = [k for k in sorted(strata) if k[0] == key[0] and k != key and position[k] < len(queues.get(k, []))]
                    if not others:
                        raise SystemExit(f"no candidates left for {key}")
                    want[key] -= short - len(take)
                    want[max(others, key=lambda k: (strata[k]["draw_pool"], k))] += short - len(take)
            if not batch:
                if all(want[k] == len(accepted[k]) for k in strata):
                    break
                continue
            outcomes = pool.map(lambda pair: check(args.work, pair[1]), batch)
            for (key, candidate), (reason, record, result) in zip(batch, outcomes):
                if reason is None:
                    root_hash = next(f["sha256"] for f in record["files"] if f["path"] == result["primary_root"])
                    if title_key(candidate["title"]) in titles or root_hash in roots:
                        reason = "duplicate"
                    else:
                        titles.add(title_key(candidate["title"]))
                        roots.add(root_hash)
                if reason is None:
                    accepted[key].append((candidate, record, result))
                else:
                    rejected.append((candidate, reason))
            print(sum(map(len, accepted.values())), "accepted,", len(rejected), "rejected", flush=True)

    papers, file_rows = [], []
    for key in sorted(accepted):
        stratum = strata[key]
        for candidate, record, result in accepted[key]:
            name = directory_name(candidate["paper_id"])
            spdx = LICENCES[candidate["license"]]
            root_paths = {r["path"] for r in result["roots"]}
            papers.append({
                "id": name, "arxiv_id": candidate["paper_id"], "version": 1, "source_dir": name,
                "title": re.sub(r"\s+", " ", candidate["title"]).strip(), "authors": re.sub(r"\s+", " ", candidate["authors"]).strip(),
                "first_version_date": candidate["first_version_date"][:10], "primary_category": candidate["primary_category"],
                "categories": candidate["categories"].split(), "doi": candidate["doi"], "journal_ref": candidate["journal_ref"],
                "abs_url": f"https://arxiv.org/abs/{candidate['paper_id']}v1",
                "license": {"spdx": spdx, "url": LICENCE_URLS[spdx], "recorded_value": candidate["license"],
                            "source": "arXiv OAI-PMH arXivRaw via dataset metadata.license", "harvested": SNAPSHOT_DATE,
                            "record_datestamp": candidate["oai_datestamp"][:10]},
                "stratum": {"field": key[0], "era": key[1], "eligible_population": stratum["eligible_population"],
                            "accepted": len(accepted[key]), "weight": round(stratum["eligible_population"] / len(accepted[key]), 4), "draw": candidate["draw"]},
                "primary_root": result["primary_root"], "root_method": result["root_method"], "root_confidence": result["root_confidence"],
                "roots": result["roots"], "flags": result["flags"],
                "n_files": len(record["files"]), "bytes": candidate["bytes"], "tree_sha256": rp.tree_sha256(record["files"]),
                "segments": record["segments"],
            })
            file_rows += [{"id": name, **f, "role": texinspect.role(f["path"], root_paths)} for f in record["files"]]
    if len(papers) != TARGET or len({p["id"] for p in papers}) != TARGET:
        raise SystemExit(f"expected {TARGET} unique papers, got {len(papers)}")
    # `order` is a seeded shuffle: the first N papers are a random subset of the sample.
    for order, paper in enumerate(sorted(papers, key=lambda p: hashlib.sha256(f"{SEED}:order:{p['arxiv_id']}".encode()).hexdigest()), 1):
        paper["order"] = order
    papers.sort(key=lambda p: p["order"])
    rank = {p["id"]: p["order"] for p in papers}
    file_rows.sort(key=lambda f: (rank[f["id"]], f["segment"], f["page_offset"]))

    os.makedirs(args.manifest, exist_ok=True)
    with open(f"{args.manifest}/papers.jsonl", "w", encoding="utf-8") as out:
        out.writelines(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n" for p in papers)
    with open(f"{args.manifest}/files.jsonl", "w", encoding="utf-8") as out:
        out.writelines(json.dumps(f, ensure_ascii=False, sort_keys=True) + "\n" for f in file_rows)
    with open(f"{args.manifest}/exclusions.csv", "w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["arxiv_id", "field", "era", "draw", "reason"])
        writer.writerows(sorted((c["paper_id"], c["field"], c["era"], c["draw"], reason) for c, reason in rejected))
    for key, stratum in strata.items():
        stratum["accepted"] = len(accepted[key])
        stratum["rejected_after_download"] = sum((c["field"], c["era"]) == key for c, _ in rejected)
    reasons = {}
    for _, reason in rejected:
        reasons[reason] = reasons.get(reason, 0) + 1
    selection.update(dataset=rp.DATASET, revision=rp.REVISION, metadata_harvested=SNAPSHOT_DATE, accepted=len(papers), rejected=len(rejected),
                     rejection_reasons=dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))), files=len(file_rows), bytes=sum(p["bytes"] for p in papers),
                     download_bytes=sum(s["compressed_bytes"] for p in papers for s in p["segments"]))
    with open(f"{args.manifest}/attribution.csv", "w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "title", "authors", "arxiv_url", "license", "license_url", "doi", "changes"])
        writer.writerows([p["id"], p["title"], p["authors"], p["abs_url"], p["license"]["spdx"], p["license"]["url"], p["doi"] or "", "none"]
                         for p in sorted(papers, key=lambda p: p["id"]))
    with open(f"{args.manifest}/selection.json", "w") as out:
        json.dump(selection, out, indent=1, ensure_ascii=False)
        out.write("\n")
    names = ["attribution.csv", "exclusions.csv", "files.jsonl", "papers.jsonl", "selection.json"]
    with open(f"{args.manifest}/SHA256SUMS", "w") as out:
        for name in names:
            with open(f"{args.manifest}/{name}", "rb") as handle:
                out.write(f"{rp.sha256(handle.read())}  {name}\n")
    os.makedirs(args.corpus, exist_ok=True)
    for paper in papers:
        source, target = f"{args.work}/staging/{paper['id']}", f"{args.corpus}/{paper['id']}"
        if not os.path.exists(target):
            shutil.copytree(source, target)
    print("papers", len(papers), "files", len(file_rows), "bytes", selection["bytes"], "download", selection["download_bytes"])


if __name__ == "__main__":
    main()
