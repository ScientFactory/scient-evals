"""Optional: cross-check every licence against a second metadata harvest.

    python scripts/check_licences.py --out licence-crosscheck.csv

Reads only the id, license and versions columns of scholarweave/arxiv-latex at
a pinned revision (its metadata comes from arXiv's own public snapshot).
Needs `pip install duckdb`.
"""
import argparse
import collections
import csv
import pathlib
import sys

import duckdb

from download import KIT, load_manifest

REVISION = "ec84d740ee21a502ebaa330dc450d777d5b027a8"
PARTS = [f"https://huggingface.co/datasets/scholarweave/arxiv-latex/resolve/{REVISION}/arxiv_part_{i:04d}.parquet" for i in range(1, 51)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=pathlib.Path, default=KIT / "manifest")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    papers = sorted(load_manifest(args.manifest)[0], key=lambda p: p["id"])
    db = duckdb.connect()
    db.execute("install httpfs; load httpfs; set threads=4; set http_retries=6; set http_retry_wait_ms=2000")
    db.execute("create table wanted(id varchar)")
    db.executemany("insert into wanted values (?)", [(p["arxiv_id"],) for p in papers])
    rows = db.execute(f"select id, license, len(versions), update_date from read_parquet({PARTS!r}) where id in (select id from wanted)").fetchall()
    second = {}
    for paper_id, licence, versions, updated in rows:
        second.setdefault(paper_id, (licence, versions, updated))
    counts = collections.Counter()
    with open(args.out, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "manifest_value", "second_value", "second_versions", "second_update_date", "status"])
        for paper in papers:
            licence, versions, updated = second.get(paper["arxiv_id"], (None, None, None))
            if paper["arxiv_id"] not in second:
                status = "not-in-second-source"
            elif licence != paper["license"]["recorded_value"]:
                status = "licence-differs"
            else:
                status = "match" if versions == 1 else "match-newer-version-exists"
            counts[status] += 1
            writer.writerow([paper["id"], paper["license"]["recorded_value"], licence, versions, updated, status])
    print(dict(counts))
    sys.exit(1 if counts["licence-differs"] else 0)


if __name__ == "__main__":
    main()
