"""Download the benchmark sources listed in manifest/ and verify every byte.

    python scripts/download.py --dest corpus            # all 1,000 papers
    python scripts/download.py --dest corpus --limit 50 # first 50 in benchmark order
    python scripts/download.py --dest text --text-only  # keep only what the editor reads, about 90 MB

Needs Python 3.10+. Before Python 3.14 it also needs `pip install zstandard`.
Safe to stop and run again: finished papers are checked and skipped.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import tempfile
import sys

import rangeparquet as rp
from safepaths import package_problem

MAX_PAPER_BYTES = 15_000_000
MAX_PAPER_FILES = 400
MAX_COMPRESSED_BYTES = 25_000_000   # per segment
TEXT = {".tex", ".ltx", ".tikz", ".pgf", ".bbl"}   # the files that assemble() in lib/sample.mjs reads
KIT = pathlib.Path(__file__).resolve().parent.parent


def load_manifest(folder):
    with open(folder / "papers.jsonl", encoding="utf-8") as handle:
        papers = [json.loads(line) for line in handle]
    files = {p["id"]: [] for p in papers}
    with open(folder / "files.jsonl", encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            files[item["id"]].append(item)
    for paper in papers:
        listing = files[paper["id"]]
        problem = package_problem([f["path"] for f in listing])
        if problem or package_problem([paper["source_dir"]]) or "/" in paper["source_dir"]:
            raise SystemExit(f"unsafe manifest entry {paper['id']}: {problem}")
        if len(listing) != paper["n_files"] or len(listing) > MAX_PAPER_FILES or paper["bytes"] > MAX_PAPER_BYTES \
                or sum(f["size"] for f in listing) != paper["bytes"] or rp.tree_sha256(listing) != paper["tree_sha256"]:
            raise SystemExit(f"inconsistent manifest entry {paper['id']}")
    return papers, files


def folder_problems(folder, listing):
    """Compare a paper folder with the manifest. Symlinks and extra files count as problems."""
    if folder.is_symlink() or not folder.is_dir():
        return ["missing folder"]
    expected = {f["path"]: f for f in listing}
    found, problems = set(), []
    for base, directories, names in os.walk(folder, followlinks=False):
        for name in directories + names:
            full = pathlib.Path(base, name)
            relative = full.relative_to(folder).as_posix()
            if full.is_symlink():
                problems.append(f"symlink: {relative}")
            elif name in names:
                item = expected.get(relative)
                if item is None:
                    problems.append(f"extra file: {relative}")
                    continue
                found.add(relative)
                if full.stat().st_size != item["size"] or rp.sha256(full.read_bytes()) != item["sha256"]:
                    problems.append(f"changed file: {relative}")
    return problems + [f"missing file: {p}" for p in sorted(set(expected) - found)]


def download(paper, listing, dest):
    target = dest / paper["source_dir"]
    if target.exists() or target.is_symlink():
        problems = folder_problems(target, listing)
        if problems:
            return f"exists but differs ({problems[0]}); move it away and run again"
        return "ok"
    # Stage this attempt in its own directory. Never remove a pre-existing partial download.
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        partial = pathlib.Path(scratch) / "paper"
        partial.mkdir()
        return write_package(paper, listing, partial, target)


def write_package(paper, listing, partial, target):
    for number, segment in enumerate(paper["segments"]):
        rows = [f for f in listing if f["segment"] == number]
        if not rows:
            continue
        if segment["compressed_bytes"] > MAX_COMPRESSED_BYTES:
            return "segment is over the size cap"
        needed = max(f["page_offset"] + 4 + f["size"] for f in rows)
        page, _ = rp.read_page_prefix(segment["file"], segment["frame_offset"], segment["compressed_bytes"], needed)
        for item in rows:
            data = rp.slice_value(page, item["page_offset"], item["size"])
            if rp.sha256(data) != item["sha256"]:
                return f"digest mismatch: {item['path']}"
            path = partial.joinpath(*item["path"].split("/"))
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "xb") as handle:
                handle.write(data)
    if problems := folder_problems(partial, listing):
        return problems[0]
    partial.rename(target)
    return "ok"


def text_only(listing):
    return [f for f in listing if pathlib.PurePosixPath(f["path"]).suffix.lower() in TEXT]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dest", type=pathlib.Path, default=KIT / "corpus")
    parser.add_argument("--manifest", type=pathlib.Path, default=KIT / "manifest")
    parser.add_argument("--limit", type=int, help="only the first N papers in benchmark order")
    parser.add_argument("--id", action="append", help="only this paper id; repeatable")
    parser.add_argument("--text-only", action="store_true", help="keep only the LaTeX text; verify.py needs the whole papers")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    papers, files = load_manifest(args.manifest)
    if args.limit is not None and not 1 <= args.limit <= len(papers):
        parser.error("limit must be between 1 and the number of papers")
    if args.id:
        if set(args.id) - {p["id"] for p in papers}:
            parser.error("unknown paper ID")
        papers = [p for p in papers if p["id"] in args.id]
    papers = papers[:args.limit]
    if args.text_only:
        files = {p["id"]: text_only(files[p["id"]]) for p in papers}
    args.dest.mkdir(parents=True, exist_ok=True)
    size = sum(s["compressed_bytes"] for p in papers for s in p["segments"])
    print(f"{len(papers)} papers, at most {size / 1e9:.2f} GB to download", flush=True)
    failures = 0

    def attempt(paper):
        try:
            return download(paper, files[paper["id"]], args.dest)
        except (rp.FetchError, OSError) as exc:
            return f"{type(exc).__name__}: {exc}"

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for done, (paper, status) in enumerate(zip(papers, pool.map(attempt, papers)), 1):
            if status != "ok":
                failures += 1
                print(f"FAILED {paper['id']}: {status}", file=sys.stderr, flush=True)
            if done % 50 == 0 or done == len(papers):
                print(f"{done}/{len(papers)} checked, {failures} failed", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
