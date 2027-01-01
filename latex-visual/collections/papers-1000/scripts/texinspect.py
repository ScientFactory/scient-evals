"""Static, text-only inspection of a submission. Nothing is compiled or executed."""
import json
import posixpath
import re
import unicodedata

TEX_EXT = (".tex", ".ltx")
CLASS_RE = re.compile(r"\\document(?:class|style)\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
BEGIN_RE = re.compile(r"\\begin\s*\{document\}")
INCLUDE_RE = re.compile(
    r"\\(?:input|include|subfile|subfileinclude)\s*\{([^}]*)\}"
    r"|\\(?:sub)?import\*?\s*\{([^}]*)\}\s*\{([^}]*)\}"
    r"|\\input\s+([^\s{}\\%]+)"
)
TITLE_RE = re.compile(r"\\(?:title|icmltitle|Title|papertitle|shorttitle)\b")
NOT_PAPER_CLASSES = {"subfiles", "standalone", "letter", "beamer", "minimal"}
SIDE_DOCUMENT_RE = re.compile(r"suppl?(?:[^a-z]|$|lement|mat|info)|^si(?:[^a-z]|$)|appendix|response|rebuttal|cover.?letter|template|sample-|howto|diff", re.I)
MIN_BODY_CHARS = 3000

# Statements in uncommented source text that conflict with, or cast doubt on, a CC BY/CC0 record.
LICENCE_CONFLICTS = [
    ("all-rights-reserved", r"all\s+rights\s+reserved"),
    ("ieee-permission-notice", r"personal\s+use\s+of\s+this\s+material\s+is\s+permitted|permission\s+from\s+IEEE"),
    ("acm-permission-block", r"\\setcopyright\s*\{\s*(?:acmcopyright|acmlicensed|iw3c2w3|usgovmixed)"
                             r"|permission\s+to\s+make\s+digital\s+or\s+hard\s+copies"),
    ("publisher-copyright-line", r"(?:\\copyright|\\textcopyright|©|\(c\)|copyright)(?:\\|\{\}|[\s,~])*(?:\d{4})?[\s,~]*(?:by\s+)?(?:the\s+)?"
                                 r"(?:IEEE|ACM|Elsevier|Springer|AAAI|Association\s+for|Wiley|IOP|American\s+(?:Physical|Astronomical|Chemical|Mathematical))"),
    ("different-cc-licence", r"CC[\s~-]*BY[\s~-]*(?:NC|ND|SA)\b|creativecommons\.org/licenses/by-(?:nc|nd|sa)"
                             r"|(?:this\s+(?:work|article|paper|preprint)|licen[cs]ed\s+under)[^.]{0,120}(?:non-?commercial|no-?derivatives|share-?alike)"
                             r"|\\setcctype(?:\[[^\]]*\])?\s*\{\s*by-"),
    ("submitter-restriction", r"do\s+not\s+(?:distribute|redistribute)|not\s+for\s+(?:re)?distribution|confidential\s+(?:draft|manuscript)"),
]
LICENCE_CONFLICTS = [(name, re.compile(rx, re.I)) for name, rx in LICENCE_CONFLICTS]


def decode(data):
    for encoding in ("utf-8-sig" if data[:3] == b"\xef\xbb\xbf" else "utf-8", "latin-1"):
        try:
            return data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n"), encoding
        except UnicodeDecodeError:
            continue
    raise AssertionError("latin-1 decodes any bytes")


def strip_comments(text):
    return re.sub(r"(?<!\\)((?:\\\\)*)%[^\n]*", r"\1", text)


def balanced(text, start):
    """Return the {...} argument that opens at or after `start`, skipping one [...] option."""
    i = start
    while i < len(text) and text[i].isspace():
        i += 1
    if i < len(text) and text[i] == "[":
        i = text.find("]", i) + 1
        while 0 < i < len(text) and text[i].isspace():
            i += 1
    if i >= len(text) or text[i] != "{":
        return ""
    depth = 0
    for j in range(i, min(len(text), i + 2000)):
        depth += (text[j] == "{" and text[j - 1] != "\\") - (text[j] == "}" and text[j - 1] != "\\")
        if depth == 0:
            return text[i + 1:j]
    return ""


def words(text):
    text = re.sub(r"\\[A-Za-z]+|[${}\\^_~]", " ", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z0-9]{3,}", text))


def title_overlap(text, title):
    wanted = words(title)
    best = 0.0
    for match in list(TITLE_RE.finditer(text))[:6]:
        found = words(balanced(text, match.end()))
        if wanted and found:
            best = max(best, len(wanted & found) / len(wanted | found))
    return round(best, 2)


def declared_roots(files):
    """Roots named in arXiv's 00README, in any of its formats."""
    roots = []
    for path, data in files.items():
        if not posixpath.basename(path).lower().startswith("00readme"):
            continue
        text = decode(data)[0]
        if path.lower().endswith(".json"):
            try:
                for item in json.loads(text).get("sources", []):
                    if item.get("usage") == "toplevel" and item.get("filename"):
                        roots.append(item["filename"])
            except (ValueError, AttributeError, TypeError):
                pass
        else:
            roots += re.findall(r"^\s*(\S+)\s+toplevelfile\b", text, re.M)
            roots += re.findall(r"filename:\s*['\"]?([^'\"\n]+?)['\"]?\s*\n\s*usage:\s*toplevel", text)
            roots += re.findall(r"usage:\s*toplevel\s*\n\s*filename:\s*['\"]?([^'\"\n]+?)['\"]?\s*(?:\n|$)", text)
    return [r for r in dict.fromkeys(roots) if r in files]


def inspect(files, title):
    """`files` maps path to bytes. Returns roots and facts, or {'reject': reason}."""
    active, encodings = {}, {}
    for path, data in files.items():
        extension = posixpath.splitext(path)[1].lower()
        if extension in TEX_EXT or (not extension and b"\\document" in data):
            text, encodings[path] = decode(data)
            active[path] = strip_comments(text)

    def resolve(target, base, root_dir):
        target = target.strip().strip('"')
        for folder in dict.fromkeys((base, root_dir)):
            full = posixpath.normpath(posixpath.join(folder, target))
            for option in (full, full + ".tex", full + ".ltx"):
                if option in files:
                    return option
        return None

    def closure(root):
        root_dir = posixpath.dirname(root)
        order, missing, stack = [], set(), [(root, root_dir)]
        while stack:
            path, base = stack.pop()
            if path in order:
                continue
            order.append(path)
            for braced, folder, name, bare in INCLUDE_RE.findall(active.get(path, "")):
                target = braced or bare or posixpath.join(folder, name)
                if not target.strip() or re.search(r"[\\#]", target):
                    continue
                found = resolve(target, base, root_dir)
                if found is None:
                    missing.add(target.strip())
                elif found in active and found not in order:
                    stack.append((found, posixpath.normpath(posixpath.join(base, folder)) if folder else base))
        return order, sorted(missing)

    candidates = {}
    for path, text in active.items():
        match = CLASS_RE.search(text)
        if not match or path.split("/")[0].lower() == "anc":
            continue
        document_class = posixpath.basename(match.group(2).strip())
        if document_class in NOT_PAPER_CLASSES:
            continue
        order, missing = closure(path)
        joined = "\n".join(active[p] for p in order if p in active)
        begin = BEGIN_RE.search(joined)
        if not begin:
            continue
        root_text = active[path]
        own = BEGIN_RE.search(root_text)
        body = len(re.sub(r"\s+", " ", root_text[own.end():] if own else ""))
        body += sum(len(re.sub(r"\s+", " ", active[p])) for p in order[1:] if p in active)
        candidates[path] = {
            "path": path, "documentclass": document_class, "class_options": (match.group(1) or "").strip()[:200],
            "encoding": encodings[path], "body_chars": body, "included_files": order[1:], "missing_inputs": missing[:20],
            "title_overlap": title_overlap(joined, title), "_text": joined,
        }
    if not candidates:
        return {"reject": "no-latex-root"}

    included = {p for c in candidates.values() for p in c["included_files"]}
    declared = [r for r in declared_roots(files) if r in candidates]
    stems = {posixpath.splitext(p)[0] for p in files if p.lower().endswith(".bbl")}

    def rank(c):
        path = c["path"]
        side = bool(SIDE_DOCUMENT_RE.search(posixpath.splitext(posixpath.basename(path))[0]))
        return (path not in declared, path in included, c["title_overlap"] < 0.5, side, path.count("/"),
                posixpath.splitext(path)[0] not in stems, -c["body_chars"], path)

    ranked = sorted(candidates.values(), key=rank)
    primary = ranked[0]
    if primary["body_chars"] < MIN_BODY_CHARS:
        return {"reject": "root-body-too-short"}
    if re.search(r"\\includepdf", primary["_text"]) and primary["body_chars"] < 3 * MIN_BODY_CHARS:
        return {"reject": "pdf-wrapper"}
    if len(declared) == 1:
        method, confidence = "declared-in-00readme", "high"
    elif len(candidates) == 1:
        method, confidence = "only-candidate", "high"
    elif primary["title_overlap"] >= 0.5 and (len(ranked) == 1 or ranked[1]["title_overlap"] < 0.5 or ranked[1]["path"] in included):
        method, confidence = "title-match", "high"
    else:
        method, confidence = "ranked", "medium"

    everything = "\n".join(active.values())
    # A copyright notice may sit in any root; the whole package's TeX text is checked.
    conflicts = [name for name, rx in LICENCE_CONFLICTS if rx.search(everything)]
    flags = []
    if any(posixpath.basename(p).lower() in ("latexmkrc", ".latexmkrc", "makefile") for p in files):
        flags.append("build-script-in-package")
    if re.search(r"\\write18|\\immediate\s*\\write\s*18|\\ShellEscape|\\directlua|\\usepackage(?:\[[^\]]*\])?\{[^}]*\b(?:minted|pythontex|gnuplottex|svg|auto-pst-pdf)\b", everything):
        flags.append("may-request-shell-or-lua")
    if primary["missing_inputs"]:
        flags.append("missing-inputs")
    if primary["encoding"] == "latin-1":
        flags.append("non-utf8-root")
    for c in ranked:
        c.pop("_text")
    return {"roots": ranked, "primary_root": primary["path"], "root_method": method,
            "root_confidence": confidence, "licence_conflicts": conflicts, "flags": flags}


def role(path, roots):
    extension = posixpath.splitext(path)[1].lower()
    if path.split("/")[0].lower() == "anc":
        return "ancillary"
    if path in roots:
        return "root"
    if extension in TEX_EXT + (".tikz", ".pdf_tex", ".pstex_t", ".pgf"):
        return "tex"
    if extension in (".bib", ".bbl"):
        return "bibliography"
    if extension in (".sty", ".cls", ".bst", ".clo", ".cfg", ".def", ".fd", ".ldf", ".bbx", ".cbx", ".lbx", ".dtx", ".ins"):
        return "tex-support"
    if extension in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps", ".svg", ".gif", ".tif", ".tiff", ".bmp"):
        return "figure"
    return "other"
