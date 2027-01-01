"""Path rules. Files are data from strangers: names must be safe on macOS, Windows and Linux."""
import re
import unicodedata

RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
MAX_PATH = 180
MAX_PART = 120


def path_problem(path):
    """Return a short reason when a path is unsafe or not portable, else None."""
    if not path or path.startswith("/") or "\\" in path:
        return "absolute-or-backslash"
    if len(path.encode()) > MAX_PATH:
        return "path-too-long"
    for part in path.split("/"):
        if part in ("", ".", ".."):
            return "traversal"
        if len(part.encode()) > MAX_PART:
            return "path-too-long"
        if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") for c in part) or re.search(r'[<>:"|?*]', part):
            return "non-portable-character"
        if part[-1] in " .":
            return "trailing-dot-or-space"
        if part.split(".")[0].strip().lower() in RESERVED:
            return "windows-reserved-name"
        if part.lower() == ".git":
            return "embedded-git-directory"
    return None


def package_problem(paths):
    """Check a whole package, including names that collide on case-insensitive disks."""
    seen, parents = {}, set()
    for path in paths:
        problem = path_problem(path)
        if problem:
            return problem
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            key = unicodedata.normalize("NFC", prefix).casefold()
            if seen.setdefault(key, prefix) != prefix:
                return "case-or-unicode-collision"
            if i < len(parts):
                parents.add(key)
    if any(unicodedata.normalize("NFC", p).casefold() in parents for p in paths):
        return "file-directory-collision"
    return None
