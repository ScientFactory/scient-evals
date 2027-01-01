#!/usr/bin/env python3
"""Add arXiv papers to a collection, or download the papers a collection already lists.

    python3 add_papers.py two-column 2401.01234v1 2402.05678v2   # add and download
    python3 add_papers.py two-column                             # download what it lists

Give the version (v1, v2...): a paper can change, and a case must not. cases.csv is committed; the
papers stay in collections/NAME/corpus/, which Git ignores. Standard library only, Python 3.10+.
The papers are untrusted files. This script only reads and writes bytes.
"""
import argparse
import csv
import gzip
import io
import pathlib
import re
import sys
import tarfile
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "collections/papers-1000/scripts"))
from rangeparquet import sha256, tree_sha256  # noqa: E402
from safepaths import package_problem  # noqa: E402
from texinspect import inspect  # noqa: E402

COLUMNS = ["case_id", "family", "root", "root_sha256", "arxiv_id", "tree_sha256", "license", "title", "note"]
LIMIT = 50_000_000
PAUSE = 3  # seconds between requests, as arXiv asks
ID = re.compile(r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})v[1-9]\d*")


def fetch(url):
    time.sleep(PAUSE)
    request = urllib.request.Request(url, headers={"User-Agent": "scient-evals-latex-visual"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("package is over 50 MB")
    return data


def unpack(data):
    """Return {path: bytes} from an arXiv source package: a tar archive or one gzipped TeX file."""
    if data[:4] == b"%PDF":
        raise ValueError("arXiv has only a PDF for this paper")
    files, total = {}, 0
    try:
        archive = tarfile.open(fileobj=io.BytesIO(data))
    except tarfile.ReadError:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as single:
            files["main.tex"] = single.read(LIMIT + 1)
        total = len(files["main.tex"])
    else:
        with archive:
            for member in archive:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError(f"package holds a link or device: {member.name}")
                total += member.size
                if total > LIMIT or len(files) >= 2000:
                    raise ValueError("package is too large when unpacked")
                files[re.sub(r"^(\./)+", "", member.name)] = archive.extractfile(member).read()
    if total > LIMIT:
        raise ValueError("package is too large when unpacked")
    if problem := package_problem(list(files)):
        raise ValueError(f"unsafe file names: {problem}")
    return files


def digest(files):
    return tree_sha256([{"path": p, "sha256": sha256(d)} for p, d in files.items()])


def metadata(arxiv_id):
    plain = re.sub(r"v\d+$", "", arxiv_id)
    root = ET.fromstring(fetch(f"https://export.arxiv.org/oai2?verb=GetRecord&identifier=oai:arXiv.org:{plain}&metadataPrefix=arXiv"))
    text = lambda tag: " ".join((root.findtext(f".//{{http://arxiv.org/OAI/arXiv/}}{tag}") or "").split())
    return text("title"), text("license")


def save(files, target):
    """Write the whole package or nothing."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        staged = pathlib.Path(scratch) / "paper"
        for path, data in files.items():
            full = staged.joinpath(*path.split("/"))
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_bytes(data)
        staged.rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("collection")
    parser.add_argument("ids", nargs="*", metavar="ID", help="arXiv ID with its version, such as 2401.01234v1")
    parser.add_argument("--root", help="main file, when adding one paper and the automatic choice is wrong")
    parser.add_argument("--family", default="arxiv", help="a short group name, such as two-column")
    parser.add_argument("--note", default="", help="why this paper is useful")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", args.collection) or args.collection in ("papers-1000", "constructed"):
        parser.error("choose a new lowercase collection name; papers-1000 is a fixed sample and constructed is not from arXiv")
    if bad := [i for i in args.ids if not ID.fullmatch(i)]:
        parser.error(f"not an arXiv ID with a version: {bad[0]}")
    if args.root and len(args.ids) != 1:
        parser.error("--root needs exactly one ID")
    folder = HERE / "collections" / args.collection
    table = folder / "cases.csv"
    rows = []
    if table.exists():
        with open(table, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
    elif not args.ids:
        parser.error(f"{table} does not exist yet; give the papers to add")
    failures = 0
    for row in rows:
        target = folder / "corpus" / row["case_id"]
        if target.exists():
            continue
        try:
            files = unpack(fetch(f"https://arxiv.org/e-print/{row['arxiv_id']}"))
            if digest(files) != row["tree_sha256"]:
                raise ValueError("arXiv's package differs from the one in cases.csv")
            save(files, target)
            print(f"{row['case_id']}: downloaded")
        except (OSError, ValueError, tarfile.TarError) as error:
            failures += 1
            print(f"{row['case_id']}: {error}", file=sys.stderr)
    for arxiv_id in args.ids:
        case = "arxiv-" + arxiv_id.replace("/", "-")
        if any(r["case_id"] == case for r in rows):
            print(f"{case}: already listed")
            continue
        try:
            files = unpack(fetch(f"https://arxiv.org/e-print/{arxiv_id}"))
            title, licence = metadata(arxiv_id)
            found = inspect(files, title)
            root = args.root or found.get("primary_root")
            if not root or root not in files:
                raise ValueError(f"no main file ({found.get('reject', 'not in the package')}); name it with --root")
            if (folder / "corpus" / case).exists():
                raise ValueError("its folder already exists but cases.csv does not list it; move it away first")
            save(files, folder / "corpus" / case)
        except (OSError, ValueError, tarfile.TarError, ET.ParseError) as error:
            failures += 1
            print(f"{case}: {error}", file=sys.stderr)
            continue
        rows.append({"case_id": case, "family": args.family, "root": f"corpus/{case}/{root}", "root_sha256": sha256(files[root]),
                     "arxiv_id": arxiv_id, "tree_sha256": digest(files), "license": licence, "title": title, "note": args.note})
        with open(table, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows({**row, **{k: " ".join(row[k].split()) for k in ("family", "title", "note")}} for row in rows)
        print(f"{case}: added, main file {root}, licence {licence or 'unknown'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
