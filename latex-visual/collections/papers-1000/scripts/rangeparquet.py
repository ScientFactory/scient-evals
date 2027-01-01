"""Ranged reads from the pinned Hugging Face dataset revision.

Each `content` column chunk in the `source` config is one zstd-compressed,
PLAIN-encoded Parquet data page. A zstd frame can be decompressed from its
start, so a paper near the start of a row group needs only a prefix of the page.
Nothing here runs or interprets downloaded content.
"""
import hashlib
import time
import urllib.error
import urllib.request

DATASET = "secemp9/arxiv-complete"
REVISION = "cee894837962fede5612cccf2a4c7cacf49b4c3a"
BASE = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}"
USER_AGENT = "latex-visual-benchmark-kit/1.0"
CHUNK = 1 << 16
SHARDS = 1586


class FetchError(RuntimeError):
    pass


def zstd_decompressor():
    try:
        from compression.zstd import ZstdDecompressor  # Python 3.14+
        return ZstdDecompressor()
    except ImportError:
        pass
    try:
        import zstandard
    except ImportError as exc:
        raise SystemExit("Python 3.14+ or `pip install zstandard` is required") from exc
    return zstandard.ZstdDecompressor().decompressobj()


def shard_path(shard):
    return f"source/train-{shard:05d}-of-{SHARDS:05d}.parquet"


def open_range(path, start, length, attempts=6):
    """Open one HTTP range. Honours Retry-After; never retries around a refusal."""
    request = urllib.request.Request(
        f"{BASE}/{path}",
        headers={"Range": f"bytes={start}-{start + length - 1}", "User-Agent": USER_AGENT},
    )
    for attempt in range(attempts):
        try:
            response = urllib.request.urlopen(request, timeout=90)
            if response.status != 206:
                response.close()
                raise FetchError(f"server ignored the range request ({response.status})")
            return response
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise FetchError(f"HTTP {exc.code} for {path}") from exc
            retry_after = exc.headers.get("Retry-After", "")
            delay = float(retry_after) if retry_after.isdigit() else 3 * 2**attempt
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            delay = 3 * 2**attempt
        time.sleep(min(delay, 600))
    raise FetchError(f"gave up on {path} after {attempts} attempts")


def read_range(path, start, length, attempts=4):
    for attempt in range(attempts):
        try:
            with open_range(path, start, length) as response:
                data = response.read()
            if len(data) == length:
                return data
        except (OSError, TimeoutError):
            pass
        time.sleep(2 * 2**attempt)
    raise FetchError(f"short read from {path}")


def read_page_prefix(path, start, limit, needed, attempts=4):
    """Return (page bytes, compressed bytes read), with at least `needed` page bytes.

    `start` is the first byte of the zstd frame and `limit` the most compressed
    bytes that may be read.
    """
    last = None
    for attempt in range(attempts):
        try:
            out, have, consumed = [], 0, 0
            decoder = zstd_decompressor()
            with open_range(path, start, limit) as response:
                while have < needed:
                    chunk = response.read(min(CHUNK, limit - consumed))
                    if not chunk:
                        break
                    consumed += len(chunk)
                    block = decoder.decompress(chunk)
                    have += len(block)
                    out.append(block)
            if have >= needed:
                return b"".join(out), consumed
            last = f"{have} of {needed} bytes"
        except (OSError, TimeoutError) as exc:
            last = repr(exc)
        time.sleep(2 * 2**attempt)
    raise FetchError(f"could not read page in {path}: {last}")


def slice_value(page, offset, size):
    """Read one PLAIN byte-array value whose 4-byte length starts at `offset`."""
    if int.from_bytes(page[offset:offset + 4], "little") != size:
        raise FetchError("length prefix does not match the manifest")
    value = page[offset + 4:offset + 4 + size]
    if len(value) != size:
        raise FetchError("truncated value")
    return value


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def tree_sha256(files):
    """Digest of a paper: sha256 over `<sha256>  <path>\\n`, sorted by path bytes."""
    lines = sorted((f["path"].encode(), f["sha256"]) for f in files)
    return sha256(b"".join(digest.encode() + b"  " + path + b"\n" for path, digest in lines))
