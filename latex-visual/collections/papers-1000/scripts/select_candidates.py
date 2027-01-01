"""Step 1 (maintainers): draw an ordered candidate list from the pinned index.

Reads index columns and shard footers only, never paper content. The result
depends on the dataset revision, the constants below and nothing else.

    python select_candidates.py --work WORK_DIR
"""
import argparse
import concurrent.futures
import hashlib
import io
import json
import math
import os
import struct

import duckdb
import pyarrow.parquet as pq

import rangeparquet as rp
from safepaths import package_problem

SEED = "latex-visual-benchmark-1000/v1"
TARGET = 1000
FLOOR = 25                        # smallest quota per field
MAX_BYTES = 15_000_000            # raw bytes per paper
MAX_FILES = 400
START_WINDOW = 3_000_000          # raw bytes of a row group that may precede a paper
RESERVE = 3                       # candidates kept per required paper
ERAS = (("up-to-2017", "0000", "2018", 0.25), ("2018-2022", "2018", "2023", 0.25), ("2023-2026", "2023", "9999", 0.50))
LICENCES = {
    "http://creativecommons.org/licenses/by/4.0/": "CC-BY-4.0",
    "http://creativecommons.org/licenses/by/3.0/": "CC-BY-3.0",
    "http://creativecommons.org/publicdomain/zero/1.0/": "CC0-1.0",
}


def draw_key(paper_id):
    return hashlib.sha256(f"{SEED}:{paper_id}".encode()).hexdigest()


def footer(work, shard):
    target = f"{work}/footers/{shard:05d}.bin"
    if not os.path.exists(target):
        request = rp.urllib.request.Request(
            f"{rp.BASE}/{rp.shard_path(shard)}", headers={"Range": "bytes=-262144", "User-Agent": rp.USER_AGENT})
        for attempt in range(6):
            try:
                with rp.urllib.request.urlopen(request, timeout=90) as response:
                    data = response.read()
                break
            except OSError:
                rp.time.sleep(3 * 2**attempt)
        else:
            raise rp.FetchError(f"no footer for shard {shard}")
        size = struct.unpack("<I", data[-8:-4])[0] + 8
        if data[-4:] != b"PAR1" or size > len(data):
            raise rp.FetchError(f"unexpected footer in shard {shard}")
        with open(target + ".part", "wb") as handle:
            handle.write(data[-size:])
        os.rename(target + ".part", target)
    with open(target, "rb") as handle:
        return pq.read_metadata(io.BytesIO(b"PAR1" + handle.read()))


def build_index(db, work):
    existing = {row[0] for row in db.execute("show tables").fetchall()}
    if "src" not in existing:
        db.execute("install httpfs; load httpfs; set http_retries=6; set http_retry_wait_ms=2000")
        os.makedirs(f"{work}/index", exist_ok=True)
        if not os.path.exists(f"{work}/index/metadata.parquet"):
            db.execute(f"""copy (select paper_id,title,authors,categories,primary_category,license,doi,journal_ref,comments,n_versions,
              first_version_date,latest_version_date,oai_datestamp,arxiv_abs_url from '{rp.BASE}/metadata/train-00000-of-00001.parquet')
              to '{work}/index/metadata.parquet' (format parquet, compression zstd)""")
        if not os.path.exists(f"{work}/index/versions1.parquet"):
            db.execute(f"""copy (select paper_id,version,reported_size_kb,is_metadata_only,source_version_proven
              from '{rp.BASE}/versions/train-00000-of-00001.parquet' where version=1) to '{work}/index/versions1.parquet' (format parquet)""")
        for i in range(6):
            if not os.path.exists(f"{work}/index/files{i}.parquet"):
                db.execute(f"""copy (select paper_id,path,size,path_encoding,file_row_number rn from
                  read_parquet('{rp.BASE}/files/train-{i:05d}-of-00006.parquet',file_row_number=true) where kind='source')
                  to '{work}/index/files{i}.parquet' (format parquet, compression zstd)""")
        # `files` (kind=source) and the `source` shards share one global (paper_id, path) order.
        db.execute(f"""create table src as select row_number() over (order by fi,rn)-1 as g, paper_id, path, size, path_encoding from (
          select *, cast(regexp_extract(filename,'files(\\d)',1) as int) fi from read_parquet('{work}/index/files*.parquet',filename=true))""")
    if "rg" not in existing:
        os.makedirs(f"{work}/footers", exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            footers = list(pool.map(lambda s: footer(work, s), range(rp.SHARDS)))
        rows, start = [], 0
        for shard, meta in enumerate(footers):
            names = [meta.schema.column(i).name for i in range(meta.num_columns)]
            content = names.index("content")
            for number in range(meta.num_row_groups):
                group = meta.row_group(number)
                column = group.column(content)
                first = min(group.column(i).dictionary_page_offset or group.column(i).data_page_offset for i in range(meta.num_columns))
                rows.append((shard, number, start, group.num_rows, first, column.data_page_offset,
                             column.total_compressed_size, column.total_uncompressed_size))
                start += group.num_rows
        db.execute("create table rg(shard int, rg int, g0 bigint, n int, first_byte bigint, page_byte bigint, page_len bigint, page_raw bigint)")
        db.executemany("insert into rg values (?,?,?,?,?,?,?,?)", rows)
    total, expected = db.execute("select (select count(*) from src), (select sum(n) from rg)").fetchone()
    if total != expected:
        raise SystemExit(f"index mismatch: {total} file rows, {expected} source rows")


def funnel(db, work):
    licences = ",".join(f"'{u}'" for u in LICENCES)
    db.execute("""create or replace table pap as select paper_id, min(g) g0, max(g) g1, count(*) n, sum(size) bytes,
      count(*) filter (where regexp_matches(lower(path),'\\.(tex|ltx)$')) ntex, bool_or(path_encoding<>'utf8') odd from src group by 1""")
    db.execute(f"""create or replace table cand as
      select m.*, v.is_metadata_only, p.g0, p.g1, p.n, p.bytes, p.ntex, p.odd, r.shard, r.rg, r.g0 rg0
      from '{work}/index/metadata.parquet' m left join '{work}/index/versions1.parquet' v using (paper_id)
      left join pap p using (paper_id) asof left join rg r on p.g0 >= r.g0""")
    steps = [
        ("papers in the snapshot", "true"),
        ("licence recorded as CC BY 4.0, CC BY 3.0 or CC0 1.0", f"license in ({licences})"),
        ("exactly one arXiv version", "n_versions = 1"),
        ("not metadata-only and not described as withdrawn",
         "not coalesce(is_metadata_only,true) and not regexp_matches(lower(coalesce(comments,'')),'withdrawn|retracted')"),
        ("source package contains a .tex or .ltx file", "coalesce(ntex,0) > 0"),
        (f"package is at most {MAX_BYTES:,} bytes", f"bytes <= {MAX_BYTES}"),
        (f"package has at most {MAX_FILES} files", f"n <= {MAX_FILES}"),
        ("paths are stored as UTF-8", "not odd"),
    ]
    where, counts = [], []
    for label, condition in steps:
        where.append(f"({condition})")
        counts.append({"rule": label, "papers_left": db.execute(f"select count(*) from cand where {' and '.join(where)}").fetchone()[0]})
    db.execute(f"create or replace table elig as select * from cand where {' and '.join(where)}")
    db.execute("""create or replace table elig2 as select e.*, coalesce(b.before,0) before from elig e left join (
      select e.paper_id, sum(s.size+4) before from elig e join src s on s.g >= e.rg0 and s.g < e.g0 group by 1) b using (paper_id)""")
    db.execute(f"create or replace table pool as select * from elig2 where before <= {START_WINDOW}")
    return counts


def allocate(total, weights, caps):
    """Split `total` by weight, never above a cap. Largest remainders, ties by key."""
    result = {k: 0 for k in weights}
    left = min(total, sum(caps.values()))
    while left:
        open_keys = [k for k in weights if result[k] < caps[k]]
        scale = sum(weights[k] for k in open_keys)
        share = {k: left * weights[k] / scale for k in open_keys}
        step = {k: min(int(share[k]), caps[k] - result[k]) for k in open_keys}
        if not any(step.values()):
            for k in sorted(open_keys, key=lambda k: (-(share[k] - int(share[k])), k))[:left]:
                step[k] = 1
        for k, v in step.items():
            result[k] += v
        left -= sum(step.values())
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    work = parser.parse_args().work
    os.makedirs(f"{work}/index", exist_ok=True)
    db = duckdb.connect(f"{work}/index/select.duckdb")
    build_index(db, work)
    counts = funnel(db, work)

    def era_of(date):
        return next(name for name, low, high, _ in ERAS if low <= date[:4] < high)

    def grouped(table):
        groups = {}
        for paper_id, category, date in db.execute(f"select paper_id, primary_category, cast(first_version_date as varchar) from {table}").fetchall():
            groups.setdefault(category.split(".")[0], {}).setdefault(era_of(date), []).append(paper_id)
        return groups

    population, pool = grouped("elig"), grouped("pool")
    counts.append({"rule": f"first file starts within {START_WINDOW:,} raw bytes of its row group (download limit, unrelated to content)",
                   "papers_left": sum(len(v) for g in pool.values() for v in g.values())})
    fields = sorted(population)
    extra = allocate(TARGET - FLOOR * len(fields), {f: math.sqrt(sum(map(len, population[f].values()))) for f in fields},
                     {f: TARGET for f in fields})
    strata, chosen = [], []
    for field in fields:
        available = {name: len(pool.get(field, {}).get(name, [])) for name, *_ in ERAS}
        # Hold back a fifth of each small pool so that rejected papers can be replaced.
        quota = allocate(FLOOR + extra[field], {name: w for name, _, _, w in ERAS}, {k: int(v * 0.8) for k, v in available.items()})
        for name, *_ in ERAS:
            ids = sorted(pool.get(field, {}).get(name, []), key=draw_key)
            strata.append({"field": field, "era": name, "eligible_population": len(population[field].get(name, [])),
                           "draw_pool": len(ids), "quota": quota[name]})
            chosen += [(p, field, name, i) for i, p in enumerate(ids[:max(quota[name] * RESERVE, quota[name] + 10) if quota[name] else 10])]
    db.execute("create or replace table chosen(paper_id varchar, field varchar, era varchar, draw int)")
    db.executemany("insert into chosen values (?,?,?,?)", chosen)

    files = {}
    for paper_id, g, path, size in db.execute("select paper_id,g,path,size from src join chosen using(paper_id) order by g").fetchall():
        files.setdefault(paper_id, []).append((g, path, size))
    groups = db.execute("select shard,rg,g0,n,first_byte,page_byte,page_len,page_raw from rg order by g0").fetchall()
    starts = [g[2] for g in groups]
    import bisect
    cursor = db.execute("select c.field,c.era,c.draw,e.* from chosen c join elig2 e using (paper_id) order by c.field,c.era,c.draw")
    names = [d[0] for d in cursor.description]
    with open(f"{work}/candidates.jsonl", "w") as out:
        for row in cursor.fetchall():
            item = dict(zip(names, row))
            listing = files[item["paper_id"]]
            segments = []
            for g, path, size in listing:
                group = groups[bisect.bisect_right(starts, g) - 1]
                if not segments or segments[-1]["first_row_of_group"] != group[2]:
                    segments.append({"shard": group[0], "row_group": group[1], "first_row_of_group": group[2], "group_rows": group[3],
                                     "group_byte": group[4], "page_byte": group[5], "page_len": group[6], "rows": []})
                segments[-1]["rows"].append(g - group[2])
            record = {k: (str(v) if k.endswith("_date") else v) for k, v in item.items()
                      if k in ("field", "era", "draw", "paper_id", "title", "authors", "categories", "primary_category", "license", "doi",
                               "journal_ref", "first_version_date", "oai_datestamp", "arxiv_abs_url", "bytes", "n")}
            record["path_problem"] = package_problem([p for _, p, _ in listing])
            record["segments"] = segments
            out.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    licences = dict(db.execute("select coalesce(license,'none recorded'), count(*) from cand group by 1 order by 2 desc").fetchall())
    with open(f"{work}/selection.json", "w") as out:
        json.dump({"seed": SEED, "target": TARGET, "funnel": counts, "strata": strata, "licences_in_snapshot": licences}, out, indent=1)
    print(json.dumps(counts, indent=1), len(chosen), "candidates")


if __name__ == "__main__":
    main()
