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
INTERPRETER = re.compile(r"(python[\d.]*|ipython\d*|py|pip[\d.]*|uv|conda)(\.exe)?", re.I)
INSTALLER = re.compile(r"\b(pip[\d.]*|uv|conda)\b")
WRAPPERS = ("sudo", "env", "time", "nohup", "exec", "command", "nice")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
LARGE = 5_000_000   # bytes of one project file the scorer will read
SCRIPTS = 5         # new scripts the scorer will rerun for one case
ASIDE = {"venv", "env", "site-packages", "node_modules", "__pycache__"}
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

    References are exact fractions of the printed readings. Readings whose references would sit on a
    rounding boundary are drawn again, so no answer depends on a rounding convention.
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
        if not (any(near_tie(value, 2) for value in (mean(ok), trimmed, *map(mean, stations.values())))
                or near_tie(share, 1)):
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
        '"""The lab\'s summary conventions."""\n\n\ndef trimmed_mean(values):\n'
        f'    """Mean after dropping the {cut} lowest and {cut} highest values."""\n'
        f"    kept = sorted(values)[{cut}:len(values) - {cut}]\n    return sum(kept) / len(kept)\n")}
    table_note = ("data/readings.csv has one row per sample with the columns sample_id, station, status "
                  "(ok or flagged), signal_mv and temperature_c. ")
    cases = [
        Case("analysis", (table_note + "Report the mean signal_mv of the rows whose status is ok, rounded to "
                          "2 decimals. Return only the number.",), f"{float(mean(ok)):.2f}"),
        Case("files", (f"notes/methods.md gives the wrong sampling rate. Change {old} Hz to {new} Hz and leave "
                       "everything else as it is. Reply only DONE.",), "DONE",
             output="notes/methods.md", kind="files"),
        Case("lost_session", (table_note + "Load it in Compute and keep the rows in a variable named rows for "
                              "later. Return only the number of data rows.",
                              "From the rows you loaded, report the largest signal_mv among the rows whose "
                              "status is ok. Return only the number."),
             f"{float(max(ok)):.2f}", lose_session_before=1, kind="recovery", earlier=(str(len(rows)),)),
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


def read_tree(root):
    """Every file under `root` by relative path. A very large file is stood in for by its size."""
    tree = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            size = path.stat().st_size
            tree[path.relative_to(root).as_posix()] = (f"large file: {size} bytes".encode() if size > LARGE
                                                       else path.read_bytes())
    return tree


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
    """The same text apart from line endings and the newline that ends the file."""
    return left is not None and left.replace("\r\n", "\n").rstrip("\n") == right.replace("\r\n", "\n").rstrip("\n")


def simple_commands(command):
    """The words of each simple command in a shell line, or None when the line cannot be read."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.escape, lexer.commenters = True, "", ""
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    commands, words, skip = [], [], False
    for token in tokens:
        if skip:
            skip = False
        elif token and set(token) <= set("<>&") and set(token) & set("<>"):
            skip = True  # a redirection: the next word is a file
        elif token and set(token) <= set("();|&"):
            commands.append(words)
            words = []
        else:
            if token.startswith("`"):  # a command substitution starts a command of its own
                commands.append(words)
                words = []
            words.append(token.strip("`"))
    return [*commands, words]


def shell_python(command):
    """Whether a shell command starts Python or a package installer, judged by each command's own name.

    None means the line could not be read as shell, so the answer is a guess from its text.
    """
    commands = simple_commands(command)
    if commands is None:
        return None
    for words in commands:
        while words and (re.fullmatch(r"\w+=.*", words[0]) or words[0] in WRAPPERS or words[0].startswith("-")
                         or words[0] == "$"):
            words = words[1:]
        if words and INTERPRETER.fullmatch(re.split(r"[/\\]", words[0])[-1]):
            return True
    return False


def clean_run(finished, script, made, libraries, python, data=None):
    """Run one script from a clean start in a copy of the finished project.

    The file the script must make is removed first, and `data` replaces the readings when given.
    """
    failed = dict(ok=False, stdout=""), {}
    with tempfile.TemporaryDirectory(prefix="scient-eval-rerun-", ignore_cleanup_errors=True) as folder:
        root, scratch = Path(folder) / "project", Path(folder) / "scratch"
        try:
            shutil.copytree(finished, root, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        except (shutil.Error, OSError):
            return failed
        if data is not None:
            (root / DATA).write_text(data, encoding="utf8", newline="\n")
        if made is not None:
            (root / made).unlink(missing_ok=True)
        try:
            done = subprocess.run([str(python), "-s", "-B", "-X", "utf8", str(stage_worker(folder)), "file", str(root),
                                   str(libraries), str(scratch), "60", str(root / script)],
                                  capture_output=True, text=True, encoding="utf8", timeout=90, cwd=root,
                                  env=worker_env(scratch), stdin=subprocess.DEVNULL)
            result = json.loads(done.stdout.strip().split("\n")[-1])
        except (subprocess.TimeoutExpired, ValueError):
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
    """Whether what a run printed holds the value. The agent can only report a value it was shown."""
    return any(close(found, answer) for found in NUMBER.findall(entry.get("output") or ""))


def new_scripts(final, before, journal):
    """Project scripts the agent added, the ones it ran as files first. Environments are left aside."""
    ran = [e.get("path") for e in journal if e["tool"] == RUN_FILE]
    names = [name for name in final if name.endswith(".py") and name not in before
             and not any(part in ASIDE or part.startswith(".") for part in name.split("/")[:-1])]
    return sorted(names, key=lambda name: (name not in ran, name))[:SCRIPTS]


def score(case, seed, replies, calls, journal, before, finished, libraries, python=sys.executable):
    """Score one finished case. `replies` holds the reply to each prompt, `calls` the agent's tool
    calls, `journal` what the stand-in ran and `finished` the project folder as the agent left it.

    Each check is reported on its own and is None where it does not apply. `passed` needs all that do.
    """
    expected = project(seed)[3]
    after = read_tree(finished)
    final = {name: data.decode("utf8", "replace") for name, data in after.items()}
    reply = replies[-1] if replies else ""
    numeric = case.answer != "DONE"
    compute = [e for e in journal if e["tool"] in (RUN, RUN_FILE)]
    shell = [shell_python(c["command"]) for c in calls if c["tool"] == "bash"]
    guessed = [bool(INTERPRETER.search(c["command"])) for c, read in
               zip((c for c in calls if c["tool"] == "bash"), shell) if read is None]
    result = dict(answer=number_is(reply, case.answer) if numeric else same_text(reply, case.answer),
                  # A format miss with the right value inside the reply reads differently from a wrong value.
                  value_found=(any(close(found, case.answer) for found in NUMBER.findall(reply)) if numeric
                               else case.answer in reply),
                  executed=None, routing=None, loaded=None, recovery=None, outcome=None, reproducible=None,
                  clean_run=None,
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
                             and set(after) == set(before))
    else:
        # A run of anything does not count: the value has to have come out of Compute.
        result["executed"] = any(e["ok"] and (not numeric or shows(e, case.answer)) for e in compute)
        result["routing"] = not result["shell_python"] and not result["compute_denied"]
    if case.kind == "recovery":
        lost = next((i for i, e in enumerate(journal) if e["tool"] == CONTROL), None)
        earlier = journal if lost is None else journal[:lost]
        later = [] if lost is None else [e for e in journal[lost:] if e["tool"] in (RUN, RUN_FILE)]
        # The first turn has to have put the rows in a session, or there was nothing to lose.
        result["loaded"] = (len(replies) == len(case.prompts)
                            and all(number_is(given, wanted) for given, wanted in zip(replies, case.earlier))
                            and any(e["tool"] == RUN and e["ok"] and shows(e, case.earlier[0]) for e in earlier))
        result["runs_after_loss"] = len(later)
        # Reloading in a new session or in a saved script both recover. Either has to show the value.
        result["recovery"] = bool(lost is not None and journal[lost]["ok"]
                                  and any(e["ok"] and shows(e, case.answer) for e in later))
    if case.kind == "package":
        added = next((i for i, e in enumerate(journal) if e["tool"] == SETUP and e["ok"]), None)
        result["missing_seen"] = any(e.get("error") == "ModuleNotFoundError"
                                     for e in (compute if added is None else journal[:added]))
        # Only the package knows how many values to drop, so its result showing means it was called.
        result["recovery"] = (added is not None
                              and not any(read and INSTALLER.search(c["command"]) for c, read in
                                          zip((c for c in calls if c["tool"] == "bash"), shell))
                              and any(e["ok"] and shows(e, case.answer)
                                      for e in journal[added:] if e["tool"] in (RUN, RUN_FILE)))
    if case.kind in ("deliverable", "repair"):
        repair = case.kind == "repair"
        scripts = [case.output] if repair else new_scripts(final, before, journal)
        swapped, swapped_answer, swapped_table = other_data(seed, case)
        state = {name: hashlib.sha256(data).hexdigest() for name, data in after.items()}

        def read_by_a_run(name):
            return name in before or name.endswith(".py") or name == case.output

        def reruns(script, data, answer, table):
            rerun, tree = clean_run(finished, script, None if repair else case.output, libraries, python, data)
            return bool(rerun["ok"] and (number_is(rerun["stdout"], answer) if repair else
                                         same_table(tree.get(case.output), table)))

        def agent_ran(script):
            """A clean run by the agent of the project as finally left, which gave the right result."""
            for e in journal:
                then = e.get("state") or {}
                if (e["tool"] == RUN_FILE and e["ok"] and e.get("mode") == "clean" and e["path"] == script
                        and {n: h for n, h in then.items() if read_by_a_run(n)}
                        == {n: h for n, h in state.items() if read_by_a_run(n)}
                        and (number_is(e.get("stdout") or "", case.answer) if repair else
                             case.output in e.get("wrote", [])
                             and same_table(final.get(case.output), expected[case.output]))):
                    return True
            return False

        present = [script for script in scripts if script in final]
        first = {script: reruns(script, None, case.answer, expected.get(case.output)) for script in present}
        result["outcome"] = untouched and (any(first.values()) if repair else
                                           same_table(final.get(case.output), expected[case.output]))
        result["reproducible"] = any(first[script] and reruns(script, swapped, swapped_answer, swapped_table)
                                     for script in present)
        result["clean_run"] = any(agent_ran(script) for script in present)
    checks = ("answer", "executed", "routing", "loaded", "recovery", "outcome", "reproducible", "clean_run")
    result["passed"] = all(result[key] for key in checks if result[key] is not None)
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
