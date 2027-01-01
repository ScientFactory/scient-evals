"""Check the manifest and, if given, a downloaded corpus. Works offline, standard library only.

    python scripts/verify.py
    python scripts/verify.py --corpus corpus [--limit N]
"""
import argparse
import collections
import pathlib
import sys

import rangeparquet as rp
from download import KIT, folder_problems, load_manifest

OPEN_LICENCES = {"CC-BY-4.0", "CC-BY-3.0", "CC0-1.0"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus", type=pathlib.Path)
    parser.add_argument("--manifest", type=pathlib.Path, default=KIT / "manifest")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    papers, files = load_manifest(args.manifest)
    if args.limit is not None and not 1 <= args.limit <= len(papers):
        parser.error("limit must be between 1 and the number of papers")
    problems = []
    for line in (args.manifest / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        if rp.sha256((args.manifest / name).read_bytes()) != digest:
            problems.append(f"manifest file changed: {name}")
    if len(papers) != 1000 or len({p["arxiv_id"] for p in papers}) != 1000:
        problems.append("manifest does not list 1,000 unique papers")
    if [p["order"] for p in papers] != list(range(1, len(papers) + 1)):
        problems.append("benchmark order is not 1..N")
    for paper in papers:
        paths = {f["path"] for f in files[paper["id"]]}
        if paper["license"]["spdx"] not in OPEN_LICENCES:
            problems.append(f"{paper['id']}: licence")
        if paper["primary_root"] not in paths or paper["primary_root"] != paper["roots"][0]["path"]:
            problems.append(f"{paper['id']}: primary root")
    print(f"manifest: {len(papers)} papers, {sum(map(len, files.values()))} files,",
          dict(collections.Counter(p["license"]["spdx"] for p in papers)))
    if args.corpus:
        selected = papers[:args.limit]
        for paper in selected:
            problems += [f"{paper['id']}: {p}" for p in folder_problems(args.corpus / paper["source_dir"], files[paper["id"]])]
        print(f"corpus: checked {len(selected)} papers")
    for problem in problems[:50]:
        print("PROBLEM", problem, file=sys.stderr)
    print("OK" if not problems else f"{len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
