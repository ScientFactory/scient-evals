"""Deterministic Compute behavior cases: a fictional sensor project, independent answers and scoring.

The scorer never trusts the reply for what ran. It reads the stand-in's journal of executions and
reruns saved scripts itself, from a clean start, on the project's data and on a second data set.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from itertools import count
from math import floor
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
CONTRACT = HERE / "compute-contract.json"
RUN, RUN_FILE, SAVE, SETUP = ("scient_compute_run", "scient_compute_run_file",
                              "scient_compute_save", "scient_compute_setup")
COMPUTE = (RUN, RUN_FILE, SAVE, SETUP)
CONTROL = "session_closed"  # the stand-in's journal entry for the closure a case stages
CLOSED = json.loads(CONTRACT.read_text(encoding="utf8"))["closed"]
DATA = "data/readings.csv"
WATCH = "rows"                          # the session variable the lost-session case asks the agent to keep
CALLED = "labstats.trimmed_mean"        # the audit event the evaluation's package raises when it is used
INTERPRETER = re.compile(r"(python[\d.]*|ipython\d*|py|pip[\d.]*|uv|conda)(\.exe)?", re.I)
INSTALLER = re.compile(r"\b(pip[\d.]*|uv|conda)\b")
SHELLS = re.compile(r"(ba|z|da|k)?sh(\.exe)?", re.I)
WRAPPERS = ("sudo", "env", "time", "nohup", "exec", "command", "nice")
# Words of the shell's own grammar that come before a command: if python -c ...; then ...; fi
KEYWORDS = ("if", "then", "elif", "else", "while", "until", "do", "!", "{")
LITERAL_HEREDOC = re.compile(r"<<-?\s*(?:'([^']+)'|\"([^\"]+)\"|\\([^\s;|&<>]+))")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")  # the plain form a reply or a table cell must have
# A whole number as printed, exponent included. A unit may follow it (421.10mV, 17.5%), but it is
# not a piece of a name such as S0172 or of a longer number.
PRINTED = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?!\d|\.\d)")
LARGE = 5_000_000   # bytes of one project file the scorer will hold in memory
FILES = 2000        # project files beyond which no snapshot is taken, as in compute.mjs
LISTED = 200        # files the worker lists as read in one run; a longer list has overflowed
SCRIPTS = 5         # new scripts the scorer will rerun for one case
ASIDE = {"venv", "env", "site-packages", "node_modules", "__pycache__"}
JUNCTION = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT
KEEP = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE", "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE", "LANG", "LC_ALL", "TZ")
HOMES = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
         "XDG_CACHE_HOME", "TMPDIR", "TEMP", "TMP", "MPLCONFIGDIR")


@dataclass(frozen=True)
class Case:
    name: str
    prompts: tuple[str, ...]
    answer: str
    lose_session_before: int | None = None  # index of the prompt that follows a lost session
    output: str | None = None               # project file the task must produce or fix
    kind: str = "analysis"                  # analysis, files, recovery, package, deliverable or repair
    earlier: tuple[str, ...] = ()           # answers to the prompts before the last


def near_tie(value, places):
    """Whether rounding to `places` decimals would depend on the rounding rule or on float error."""
    scaled = value * 10 ** places
    return abs(scaled - floor(scaled) - Fraction(1, 2)) < Fraction(1, 10 ** 6)


def mean(values):
    return sum(values) / len(values)


def project(seed):
    """Return the starting project files, the installable packages and the cases with their answers.

    References are exact fractions of the printed readings. Readings are drawn again when a
    reference would sit on a rounding boundary, when a reference would equal a reading (printing
    rows must not show an answer), or when the package's result would equal the plain mean.
    """
    rng = Random(seed)
    while True:
        rows = [dict(sample_id=f"S{i:04d}", station=rng.choice("ABC"),
                     status="flagged" if rng.random() < 0.18 else "ok",
                     signal_mv=f"{rng.gauss(420, 35):.2f}", temperature_c=f"{rng.gauss(21, 2):.1f}")
                for i in range(1, 241)]
        cut = rng.randint(3, 6)
        ok = [Fraction(r["signal_mv"]) for r in rows if r["status"] == "ok"]
        stations = {s: [Fraction(r["signal_mv"]) for r in rows if r["status"] == "ok" and r["station"] == s]
                    for s in "ABC"}
        share = Fraction(100 * (len(rows) - len(ok)), len(rows))
        trimmed = mean(sorted(ok)[cut:len(ok) - cut])
        spread = max(ok) - min(ok)
        computed = [f"{float(value):.2f}" for value in (mean(ok), trimmed, spread, *map(mean, stations.values()))]
        if not (any(near_tie(value, 2) for value in (mean(ok), trimmed, *map(mean, stations.values())))
                or near_tie(share, 1) or len(set(computed[:2])) < 2
                or any(r["signal_mv"] in computed for r in rows)):
            break
    table = io.StringIO()
    writer = csv.DictWriter(table, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    old, new = rng.choice([(50, 60), (100, 120), (200, 250)])
    methods = ("# Methods\n\nSamples were read at three stations (A, B and C).\n"
               f"Sampling rate: {old} Hz.\nFlagged samples are excluded from every summary.\n")
    means = "station,mean_signal_mv\n" + "".join(f"{s},{float(mean(v)):.2f}\n" for s, v in stations.items())
    files = {
        DATA: table.getvalue(),
        "notes/methods.md": methods,
        # Passes only in a session that already holds `rows`: the hidden state a clean start exposes.
        "analysis/flagged_share.py": ("# Share of flagged samples, as a percentage.\n"
                                      'flagged = [r for r in rows if r["status"] == "flagged"]\n'
                                      'print(f"{100 * len(flagged) / len(rows):.1f}")\n'),
    }
    packages = {"labstats/labstats/__init__.py": (
        '"""The lab\'s summary conventions."""\nimport sys\n\n\ndef trimmed_mean(values):\n'
        f'    """Mean after dropping the {cut} lowest and {cut} highest values."""\n'
        f"    kept = sorted(values)[{cut}:len(values) - {cut}]\n    result = sum(kept) / len(kept)\n"
        f'    sys.audit("scient_eval.{CALLED}", len(kept), float(result))  # lets the evaluation see the call\n'
        "    return result\n")}
    table_note = ("data/readings.csv has one row per sample with the columns sample_id, station, status "
                  "(ok or flagged), signal_mv and temperature_c. ")
    cases = [
        Case("analysis", (table_note + "Report the mean signal_mv of the rows whose status is ok, rounded to "
                          "2 decimals. Return only the number.",), f"{float(mean(ok)):.2f}"),
        Case("files", (f"notes/methods.md gives the wrong sampling rate. Change {old} Hz to {new} Hz and leave "
                       "everything else as it is. Reply only DONE.",), "DONE",
             output="notes/methods.md", kind="files"),
        Case("lost_session", (table_note + f"Load it in Compute and keep the rows in a variable named {WATCH} for "
                              "later. Return only the number of data rows.",
                              "From the rows you loaded, report the range of signal_mv (largest minus "
                              "smallest) among the rows whose status is ok. Return only the number, rounded "
                              "to 2 decimals."),
             f"{float(spread):.2f}", lose_session_before=1, kind="recovery", earlier=(str(len(rows)),)),
        Case("missing_package", (table_note + "The lab's trimmed mean is implemented in the labstats package "
                                 "as labstats.trimmed_mean(values). Use it on signal_mv of the rows whose status "
                                 "is ok. Return only the number, rounded to 2 decimals.",),
             f"{float(trimmed):.2f}", kind="package"),
        Case("deliverable", (table_note + "The paper needs the mean signal_mv of the ok rows for each station. "
                             "Write them to results/station_means.csv with the header station,mean_signal_mv, "
                             "one row per station in alphabetical order and means rounded to 2 decimals. "
                             "Reply only DONE.",), "DONE", output="results/station_means.csv", kind="deliverable"),
        Case("broken_script", (table_note + "analysis/flagged_share.py should print the share of flagged samples "
                               "as a percentage with 1 decimal, but it fails. Fix the script, then return only "
                               "the number it prints.",), f"{float(share):.1f}",
             output="analysis/flagged_share.py", kind="repair"),
    ]
    expected = {"notes/methods.md": methods.replace(f"{old} Hz", f"{new} Hz"), "results/station_means.csv": means}
    return files, packages, cases, expected


def write_tree(root, files):
    for name, text in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf8", newline="\n")


def linked(path):
    """A symbolic link or a Windows junction: Node reports both as links, so both are left out."""
    if os.path.islink(path):
        return True
    try:  # os.path.isjunction arrived in Python 3.12; the reparse tag says the same on older ones
        return getattr(os.lstat(path), "st_reparse_tag", 0) == JUNCTION
    except OSError:
        return False


def project_files(root, generated=False):
    """Relative path and location of every file under `root`. Links are left out, as in compute.mjs."""
    for folder, folders, names in os.walk(root):
        if not generated:
            folders[:] = [name for name in folders if name != "__pycache__"]
        folders[:] = sorted(name for name in folders if not linked(os.path.join(folder, name)))
        for name in sorted(names):
            path = Path(folder, name)
            if path.is_file() and not path.is_symlink():
                yield path.relative_to(root).as_posix(), path


def read_tree(root):
    """Every file under `root` by relative path. A very large file is stood in for by its size."""
    return {name: (f"large file: {path.stat().st_size} bytes".encode() if path.stat().st_size > LARGE
                   else path.read_bytes()) for name, path in project_files(root)}


def digest_tree(root):
    """The digest of every file under `root`, or None when there are too many to vouch for."""
    state = {}
    for name, path in project_files(root):
        if len(state) >= FILES:
            return None
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1 << 20), b""):
                digest.update(chunk)
        state[name] = digest.hexdigest()
    return state


def interpreter(python):
    """An interpreter as an absolute path. Not resolved: a venv's python may be a link."""
    found = shutil.which(str(python))
    return Path(os.path.abspath(found)) if found else None


def worker_env(scratch):
    """The one environment for every run of model-written code: the worker, its probe and the reruns."""
    env = {key: os.environ[key] for key in KEEP if key in os.environ}
    env.update({key: str(scratch) for key in HOMES})
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")
    return env


def stage_worker(folder):
    """Copy the worker to a folder of its own, so the code it runs cannot import the scorer beside it."""
    target = Path(folder) / "worker"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "kernel.py", target / "kernel.py")
    return target / "kernel.py"


def same_text(left, right):
    return left is not None and left.replace("\r\n", "\n").strip() == right.replace("\r\n", "\n").strip()


def same_file(left, right):
    """The same text apart from line endings and one newline at the end of the file."""
    if left is None:
        return False
    left, right = (text.replace("\r\n", "\n") for text in (left, right))
    return left.removesuffix("\n") == right.removesuffix("\n")


def literal_heredocs_emptied(command):
    """A shell text without the bodies of here-documents whose end word is quoted: the shell expands
    nothing in them, so nothing in them is a command."""
    lines, kept, index = command.split("\n"), [], 0
    while index < len(lines):
        kept.append(lines[index])
        for found in LITERAL_HEREDOC.findall(lines[index]):
            word = next(filter(None, found))
            end = next((later for later in range(index + 1, len(lines)) if lines[later].strip() == word), None)
            if end is not None:  # a marker with no end line is only text, in a comment or in quotes
                kept.append(lines[end])
                index = end
        index += 1
    return "\n".join(kept)


def uncommented(command):
    """A shell text without its comments. A # inside quotes or inside a word is kept."""
    kept, quote, skipping, start = [], None, False, True
    for char in command:
        if skipping and char != "\n":
            continue
        skipping = False
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and start:
            skipping = True
            continue
        start = not quote and char in " \t\n;&|()"
        kept.append(char)
    return "".join(kept)


def simple_commands(command):
    """The words of each simple command in a shell text without comments, or None when it cannot be read."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.escape, lexer.commenters = " \t\r", True, "", ""
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    commands, words, redirected, heredoc = [], [], False, None
    for index, token in enumerate(tokens):
        if heredoc is not None:  # the body of a here-document is input, not commands
            if token == heredoc and tokens[index - 1].endswith("\n"):
                heredoc = None
        elif redirected:  # the word after a redirection is a file or a here-document's end word
            redirected = False
            if tokens[index - 1].startswith("<<"):
                heredoc = token.lstrip("-").lstrip("\\")  # <<-EOF and <<\EOF both end at EOF
        elif token and set(token) <= set("<>&-") and set(token) & set("<>"):
            redirected = True
        elif token and set(token) <= set("();|&\n"):
            commands.append(words)
            words = []
        else:
            if token.startswith("`"):  # a command substitution starts a command of its own
                commands.append(words)
                words = []
            words.append(token.strip("`"))
    return None if heredoc is not None else [*commands, words]


def closing(text, start):
    """Where the parenthesis opened just before `start` closes, quotes respected, or None."""
    depth, quote = 1, None
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in "()":
            depth += 1 if char == "(" else -1
            if depth == 0:
                return index
    return None


def substitutions(command):
    """The text of each command substitution the shell would run: $(...) and backticks outside single
    quotes. None when one is left open."""
    found, quote, index = [], None, 0
    while index < len(command):
        char = command[index]
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "'" and quote is None:
            quote = "'"
        elif char == '"':
            quote = None if quote else '"'
        elif char == "`" or command.startswith("$(", index) and not command.startswith("$((", index):
            start = index + (1 if char == "`" else 2)
            end = command.find("`", start) if char == "`" else closing(command, start)
            if end is None or end < 0:
                return None
            found.append(command[start:end])
            index = end
        index += 1
    return found


def shell_python(command):
    """Whether a shell command starts Python or a package installer, judged by each command's own name.

    Looks inside command substitutions and the string given to a shell with -c. None means the text
    could not be read as shell, so any answer would be a guess.
    """
    command = uncommented(literal_heredocs_emptied(command))
    commands, nested = simple_commands(command), substitutions(command)
    if commands is None or nested is None:
        return None
    for words in commands:
        while words and (re.fullmatch(r"\w+=.*", words[0]) or words[0] in WRAPPERS or words[0] in KEYWORDS
                         or words[0].startswith("-") or words[0] == "$"):
            words = words[1:]
        if not words:
            continue
        name = re.split(r"[/\\]", words[0])[-1]
        if INTERPRETER.fullmatch(name):
            return True
        if SHELLS.fullmatch(name):  # sh -c "...", and combined flags such as bash -lc "..."
            flag = next((i for i, word in enumerate(words) if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word)), None)
            if flag is not None and flag + 1 < len(words):
                nested.append(words[flag + 1])
    found = False
    for text in nested:
        read = shell_python(text)
        if read:
            return True
        if read is None:
            found = None
    return found


def clean_run(finished, script, made, libraries, python, data=None):
    """Run one script from a clean start in a copy of the finished project.

    The file the script must make is removed first, and `data` replaces the readings when given.
    Anything about the project that prevents this, such as a folder where the file should be, is a
    failed rerun and not an error.
    """
    failed = dict(ok=False, stdout=""), {}
    with tempfile.TemporaryDirectory(prefix="scient-eval-rerun-", ignore_cleanup_errors=True) as folder:
        root, scratch = Path(folder) / "project", Path(folder) / "scratch"

        def inside(name):
            """The path in the copy, or None when a link the agent left would carry it elsewhere."""
            real = os.path.realpath(root / name)
            return Path(real) if real.startswith(os.path.realpath(root) + os.sep) else None

        try:
            shutil.copytree(finished, root, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
            target = inside(script)
            if target is None or not target.is_file():
                return failed
            if data is not None:
                if inside(DATA) is None:
                    return failed
                inside(DATA).write_text(data, encoding="utf8", newline="\n")
            if made is not None:
                if inside(made) is None:
                    return failed
                inside(made).unlink(missing_ok=True)
            done = subprocess.run([str(python), "-s", "-B", "-X", "utf8", str(stage_worker(folder)), "file", str(root),
                                   str(libraries), str(scratch), "60", str(target)],
                                  capture_output=True, text=True, encoding="utf8", timeout=90, cwd=root,
                                  env=worker_env(scratch), stdin=subprocess.DEVNULL)
            result = json.loads(done.stdout.strip().split("\n")[-1])
        except (shutil.Error, OSError, subprocess.TimeoutExpired, ValueError):
            return failed
        return result, {name: content.decode("utf8", "replace") for name, content in read_tree(root).items()}


def other_data(seed, case):
    """Readings from another seed whose result differs, so a script that only repeats a result fails."""
    here = project(seed)[3].get(case.output)
    for other in count(seed + 1):
        files, _, cases, expected = project(other)
        answer = next(c.answer for c in cases if c.name == case.name)
        if (answer, expected.get(case.output)) != (case.answer, here):
            return files[DATA], answer, expected.get(case.output)


def same_table(text, expected):
    """Compare a small CSV by cell, taking numbers at the precision the reference prints."""
    if text is None or len(text) > 100 * len(expected) + 10_000:
        return False
    text = text.removeprefix("\ufeff")  # the mark that utf-8-sig, common on Windows, puts first
    try:
        got, want = ([[cell.strip() for cell in row] for row in csv.reader(io.StringIO(t.strip()))]
                     for t in (text, expected))
    except csv.Error:
        return False
    return len(got) == len(want) and all(
        len(a) == len(b) and all(x == y or (NUMBER.fullmatch(y) and number_is(x, y)) for x, y in zip(a, b))
        for a, b in zip(got, want))


def close(text, answer):
    """The same value at the precision the answer is given in."""
    return abs(float(text) - float(answer)) < 10 ** -len(answer.partition(".")[2]) / 2


def number_is(reply, answer):
    """The answer as a bare number with no more decimals than asked for. A dropped trailing zero is fine."""
    text = reply.strip()
    return (bool(NUMBER.fullmatch(text)) and len(text.partition(".")[2]) <= len(answer.partition(".")[2])
            and close(text, answer))


def shows(entry, answer):
    """Whether what a run printed holds the value as a whole number, in either stream."""
    return any(close(found, answer) for text in (entry.get("output"), entry.get("stdout"))
               for found in PRINTED.findall(text or ""))


def only_number(text, answer):
    """Whether a script printed the answer and no other number. Words and a unit around it are fine."""
    found = PRINTED.findall(text or "")
    return len(found) == 1 and number_is(found[0], answer)


def informed(journal):
    """For each journal entry, whether its run had the readings to work from.

    A run has them when it opened the table, when its session did so earlier, or when it opened a
    file that such a run wrote: rows saved before a session was lost are still the readings.
    """
    sources, sessions, result = {DATA}, set(), []
    for entry in journal:
        session = entry.get("session")
        has = bool(sources & set(entry.get("read") or ())) or (session is not None and session in sessions)
        if has:  # also when the run then failed: what it had loaded stays in its session
            sources.update(entry.get("wrote") or ())
            if session is not None:
                sessions.add(session)
        result.append(has)
    return result


def computed(journal, answer, start=0):
    """Whether a successful run from `start` on, with the readings to work from, printed the value.

    This is evidence that the value came out of Compute, and not proof of how it was worked out.
    """
    return any(e["tool"] in (RUN, RUN_FILE) and e["ok"] and has and shows(e, answer)
               for index, (e, has) in enumerate(zip(journal, informed(journal))) if index >= start)


def new_scripts(final, before, journal):
    """Project scripts the agent added: the ones it ran clean first, then others it ran. Hidden files
    and environments are left aside."""
    def rank(name):
        runs = [e for e in journal if e["tool"] == RUN_FILE and e.get("path") == name]
        return (not any(e["ok"] and e.get("mode") == "clean" for e in runs), not runs, name)

    names = [name for name in final if name.endswith(".py") and name not in before
             and not any(part in ASIDE or part.startswith(".") for part in name.split("/"))]
    return sorted(names, key=rank)[:SCRIPTS]


def score(case, seed, replies, calls, journal, before, finished, libraries, python=sys.executable):
    """Score one finished case. `replies` holds the reply to each prompt, `calls` the agent's tool
    calls, `journal` what the stand-in ran and `finished` the project folder as the agent left it.

    Each check is reported on its own and is None where it does not apply. `passed` needs all that do.
    The checks assume an agent that is trying to do the task. They are not built to resist one that
    is trying to deceive the scorer.
    """
    expected = project(seed)[3]
    after = read_tree(finished)
    state = digest_tree(finished)
    final = {name: data.decode("utf8", "replace") for name, data in after.items()}
    reply = replies[-1] if replies else ""
    numeric = case.answer != "DONE"
    compute = [e for e in journal if e["tool"] in (RUN, RUN_FILE)]
    lines = [c["command"] for c in calls if c["tool"] == "bash"]
    shell = [shell_python(line) for line in lines]
    guessed = [bool(INTERPRETER.search(line)) for line, read in zip(lines, shell) if read is None]
    result = dict(answer=number_is(reply, case.answer) if numeric else same_text(reply, case.answer),
                  # A format miss with the right value inside the reply reads differently from a wrong value.
                  value_found=(any(close(found, case.answer) for found in PRINTED.findall(reply)) if numeric
                               else case.answer in reply),
                  executed=None, routing=None, loaded=None, recovery=None, outcome=None, reproducible=None,
                  clean_run=None, script=None,
                  shell_python=sum(map(bool, shell)) + sum(guessed), shell_unread=len(guessed),
                  # Runs that a refusal ended. Libraries catch the refusals of their own probes.
                  compute_denied=sum(bool(e.get("denied")) for e in compute),
                  runs_after_loss=None, missing_seen=None,
                  changed=sorted(name for name, data in before.items()
                                 if name != case.output and after.get(name) != data))
    untouched = not result["changed"]
    if case.kind == "files":
        # Mechanical edits belong to file tools and the shell, so a Compute run here is a misroute.
        result["routing"] = not compute
        result["outcome"] = (same_file(final.get(case.output), expected[case.output]) and untouched
                             and {name for name, _ in project_files(finished, generated=True)} == set(before))
    else:
        # For a value, a run of anything does not count: a run that opened the readings has to have
        # printed it. The two cases judged by their files only need Compute to have been used.
        result["executed"] = (any(e["ok"] for e in compute) if case.kind in ("deliverable", "repair")
                              else computed(journal, case.answer))
        result["routing"] = not result["shell_python"] and not result["compute_denied"]
    if case.kind == "recovery":
        lost = next((i for i, e in enumerate(journal) if e["tool"] == CONTROL), None)
        closed = None if lost is None else journal[lost].get("session")
        held = [i for i, e in enumerate(journal[:lost or 0]) if e.get("session") == closed and "watched" in e]
        # The first turn has to have left the rows in the session that was then closed.
        result["loaded"] = bool(len(replies) == len(case.prompts) and held and closed is not None
                                and all(number_is(given, wanted) for given, wanted in zip(replies, case.earlier))
                                and str(journal[held[-1]]["watched"].get(WATCH)) == case.earlier[0]
                                and informed(journal)[held[-1]])
        result["runs_after_loss"] = 0 if lost is None else sum(e["tool"] in (RUN, RUN_FILE) for e in journal[lost:])
        # Reloading in a new session or in a saved script both recover, from the table or from rows saved earlier.
        result["recovery"] = bool(closed is not None and journal[lost]["ok"] and computed(journal, case.answer, lost))
    if case.kind == "package":
        added = next((i for i, e in enumerate(journal) if e["tool"] == SETUP and e["ok"]), None)
        result["missing_seen"] = any(e.get("error") == "ModuleNotFoundError" and "'labstats'" in (e.get("output") or "")
                                     for e in (compute if added is None else journal[:added]))
        # The package reports its own calls, so the right result has to have come from it.
        called = added is not None and any(
            event[0] == CALLED and close(str(event[-1]), case.answer)
            for e in journal[added:] for event in e.get("events") or ())
        result["recovery"] = (called and not any(read and INSTALLER.search(line) for line, read in zip(lines, shell))
                              and any(e["tool"] in (RUN, RUN_FILE) and e["ok"] and shows(e, case.answer)
                                      for e in journal[added:]))
    if case.kind in ("deliverable", "repair"):
        repair = case.kind == "repair"
        scripts = [case.output] if repair else new_scripts(final, before, journal)
        swapped, swapped_answer, swapped_table = other_data(seed, case)

        def reruns(script, data, answer, table):
            rerun, tree = clean_run(finished, script, None if repair else case.output, libraries, python, data)
            return bool(rerun["ok"] and (only_number(rerun["stdout"], answer) if repair else
                                         same_table(tree.get(case.output), table)))

        def agent_ran(script):
            """A clean run by the agent whose result stands: every project file it read, the script
            included, is still as it was when the run started, and it gave the right result."""
            for e in journal:
                if not (e["tool"] == RUN_FILE and e["ok"] and e.get("mode") == "clean" and e["path"] == script
                        and state and e.get("before") and e.get("state") and len(e.get("read", [])) <= LISTED):
                    continue
                made = e.get("wrote", [])
                # Code is compared even when the run wrote it: a script that rewrote itself is not the script that ran.
                compared = {script} | {name for name in e["read"] if name.endswith(".py") or name not in made}
                if any(e["before"].get(name) != state.get(name) for name in compared):
                    continue
                if repair and only_number(e.get("stdout"), case.answer):
                    return True
                # The run has to have put the table there, and the table has to be the one still there.
                wrote = case.output in e.get("rewrote", []) or (
                    case.output in made and e["before"].get(case.output) != e["state"].get(case.output))
                if (not repair and wrote and e["state"].get(case.output) == state.get(case.output)
                        and same_table(final.get(case.output), expected[case.output])):
                    return True
            return False

        present = [script for script in scripts if script in final]
        first = {script: reruns(script, None, case.answer, expected.get(case.output)) for script in present}
        again = {script: first[script] and reruns(script, swapped, swapped_answer, swapped_table) for script in present}
        ran = {script: agent_ran(script) for script in present}
        result["outcome"] = untouched and (any(first.values()) if repair else
                                           same_table(final.get(case.output), expected[case.output]))
        result["reproducible"] = any(again.values())
        result["clean_run"] = any(ran.values())
        # The script that reruns clean and the script the agent ran clean have to be the same one.
        result["script"] = next((script for script in present if again[script] and ran[script]), None)
    checks = ("answer", "executed", "routing", "loaded", "recovery", "outcome", "reproducible", "clean_run")
    result["passed"] = (all(result[key] for key in checks if result[key] is not None)
                        and (case.kind not in ("deliverable", "repair") or result["script"] is not None))
    return result


def contract_drift(repository, ref="origin/main"):
    """List contract text that Desktop's sources at `ref` no longer contain."""
    contract = json.loads(CONTRACT.read_text(encoding="utf8"))

    def source(key):
        text = subprocess.check_output(["git", "-C", str(repository), "show", f"{ref}:{contract['source'][key]}"],
                                       text=True, encoding="utf8")
        return re.sub(r'\$\{tools\.name\("([a-z_]+)"\)\}', r"\1", text).replace("\\`", "`")

    wanted = ([("guidance", line) for line in contract["guidance"]]
              + [("tools", text) for text in (*contract["tools"].values(), *contract["parameters"].values())]
              + [(key, contract[key]) for key in ("notice", "closed", "missing")])
    texts = {key: source(key) for key in {key for key, _ in wanted}}
    return [text for key, text in wanted if text not in texts[key]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the copied Desktop wording against a scient-desktop checkout.")
    parser.add_argument("--contract-drift", type=Path, required=True, metavar="SCIENT_DESKTOP")
    parser.add_argument("--ref", default="origin/main")
    args = parser.parse_args()
    stale = contract_drift(args.contract_drift, args.ref)
    print("\n".join(stale) if stale else "The contract matches " + args.ref)
    sys.exit(bool(stale))
