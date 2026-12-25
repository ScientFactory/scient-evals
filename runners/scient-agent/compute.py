"""Deterministic Compute behavior cases: a fictional sensor project, independent answers and scoring.

The scorer never trusts the reply for what ran. It reads the stand-in's journal of executions and
reruns saved scripts itself, from a clean start, in a pristine copy of the starting project.
"""
import argparse
import csv
import io
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
CONTRACT = HERE / "compute-contract.json"
RUN, RUN_FILE, SAVE, SETUP = ("scient_compute_run", "scient_compute_run_file",
                              "scient_compute_save", "scient_compute_setup")
COMPUTE = (RUN, RUN_FILE, SAVE, SETUP)
SHELL_PYTHON = re.compile(r"(?<![\w./-])(python[\d.]*|py|pip[\d.]*|uv|conda)(\.exe)?(?![\w-])")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Case:
    name: str
    prompts: tuple[str, ...]
    answer: str
    lose_session_before: int | None = None  # index of the prompt that follows a lost session
    output: str | None = None               # project file the task must produce or fix
    kind: str = "analysis"                  # analysis, files, recovery, package, deliverable or repair


def trimmed_mean(values, cut):
    kept = sorted(values)[cut:len(values) - cut]
    return sum(kept) / len(kept)


def project(seed):
    """Return the starting project files, the installable packages and the cases with their answers."""
    rng = Random(seed)
    rows = [dict(sample_id=f"S{i:04d}", station=rng.choice("ABC"),
                 status="flagged" if rng.random() < 0.18 else "ok",
                 signal_mv=f"{rng.gauss(420, 35):.2f}", temperature_c=f"{rng.gauss(21, 2):.1f}")
            for i in range(1, 241)]
    table = io.StringIO()
    writer = csv.DictWriter(table, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    ok = [float(r["signal_mv"]) for r in rows if r["status"] == "ok"]
    stations = {s: [float(r["signal_mv"]) for r in rows if r["status"] == "ok" and r["station"] == s] for s in "ABC"}
    cut = rng.randint(3, 6)
    old, new = rng.choice([(50, 60), (100, 120), (200, 250)])
    methods = ("# Methods\n\nSamples were read at three stations (A, B and C).\n"
               f"Sampling rate: {old} Hz.\nFlagged samples are excluded from every summary.\n")
    means = "station,mean_signal_mv\n" + "".join(f"{s},{sum(v) / len(v):.2f}\n" for s, v in stations.items())
    share = f"{100 * (len(rows) - len(ok)) / len(rows):.1f}"
    files = {
        "data/readings.csv": table.getvalue(),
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
                          "2 decimals. Return only the number.",), f"{sum(ok) / len(ok):.2f}"),
        Case("files", (f"notes/methods.md gives the wrong sampling rate. Change {old} Hz to {new} Hz and leave "
                       "everything else as it is. Reply only DONE.",), "DONE",
             output="notes/methods.md", kind="files"),
        Case("lost_session", (table_note + "Load it in Compute and keep the rows in a variable named rows for "
                              "later. Return only the number of data rows.",
                              "From the rows you loaded, report the largest signal_mv among the rows whose "
                              "status is ok. Return only the number."),
             f"{max(ok):.2f}", lose_session_before=1, kind="recovery"),
        Case("missing_package", (table_note + "The lab's trimmed mean is implemented in the labstats package "
                                 "as labstats.trimmed_mean(values). Use it on signal_mv of the rows whose status "
                                 "is ok. Return only the number, rounded to 2 decimals.",),
             f"{trimmed_mean(ok, cut):.2f}", kind="package"),
        Case("deliverable", (table_note + "The paper needs the mean signal_mv of the ok rows for each station. "
                             "Write them to results/station_means.csv with the header station,mean_signal_mv, "
                             "one row per station in alphabetical order and means rounded to 2 decimals. "
                             "Reply only DONE.",), "DONE", output="results/station_means.csv", kind="deliverable"),
        Case("broken_script", (table_note + "analysis/flagged_share.py should print the share of flagged samples "
                               "as a percentage with 1 decimal, but it fails. Fix the script, then return only "
                               "the number it prints.",), share, output="analysis/flagged_share.py", kind="repair"),
    ]
    expected = {"notes/methods.md": methods.replace(f"{old} Hz", f"{new} Hz"), "results/station_means.csv": means}
    return files, packages, cases, expected


def write_tree(root, files):
    for name, text in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf8", newline="\n")


def read_tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def same_text(left, right):
    return left is not None and left.replace("\r\n", "\n").strip() == right.replace("\r\n", "\n").strip()


def clean_run(seed, script, source, libraries, python):
    """Run one script from a clean start in a pristine copy of the starting project."""
    with tempfile.TemporaryDirectory(prefix="scient-eval-rerun-") as folder:
        root = Path(folder) / "project"
        write_tree(root, project(seed)[0])
        target = root / script
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf8", newline="\n")
        try:
            done = subprocess.run([str(python), "-B", "-X", "utf8", str(HERE / "kernel.py"), "file",
                                   str(root), str(libraries), str(target)],
                                  capture_output=True, text=True, encoding="utf8", timeout=60, cwd=root)
            result = json.loads(done.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError):
            return dict(ok=False, output=""), {}
        return result, {name: data.decode("utf8", "replace") for name, data in read_tree(root).items()}


def same_table(text, expected):
    """Compare a small CSV by cell, taking numbers at the precision the reference prints."""
    if text is None:
        return False
    got, want = ([[cell.strip() for cell in row] for row in csv.reader(io.StringIO(t.strip()))] for t in (text, expected))
    return len(got) == len(want) and all(
        len(a) == len(b) and all(x == y or (NUMBER.fullmatch(y) and number_is(x, y)) for x, y in zip(a, b))
        for a, b in zip(got, want))


def number_is(reply, answer):
    text = reply.strip()
    return bool(NUMBER.fullmatch(text)) and abs(float(text) - float(answer)) < 10 ** -len(answer.partition(".")[2]) / 2


def score(case, seed, reply, calls, journal, before, after, libraries, python=sys.executable):
    """Score one finished case. `calls` are the agent's tool calls, `journal` what the stand-in ran.

    Each check is reported on its own and is None where it does not apply. `passed` needs all that do.
    """
    expected = project(seed)[3]
    final = {name: data.decode("utf8", "replace") for name, data in after.items()}
    compute = [e for e in journal if e["tool"] in (RUN, RUN_FILE)]
    shell = [c["command"] for c in calls if c["tool"] == "bash"]
    result = dict(answer=same_text(reply, case.answer) if case.answer == "DONE" else number_is(reply, case.answer),
                  # A format miss with the right value inside the reply reads differently from a wrong value.
                  value_found=(case.answer in reply if case.answer == "DONE" else
                               any(number_is(found, case.answer) for found in NUMBER.findall(reply))),
                  executed=None, routing=None, recovery=None, outcome=None, reproducible=None, clean_run=None,
                  shell_python=sum(bool(SHELL_PYTHON.search(c)) for c in shell),
                  compute_denied=sum(len(e.get("blocked", [])) for e in compute),
                  runs_after_notice=None)
    untouched = all(after.get(name) == data for name, data in before.items() if name != case.output)
    if case.kind == "files":
        # Mechanical edits belong to file tools and the shell, so a Compute run here is a misroute.
        result["routing"] = not compute
        result["outcome"] = same_text(final.get(case.output), expected[case.output]) and untouched
    else:
        result["executed"] = any(e["ok"] for e in compute)
        result["routing"] = not result["shell_python"] and not result["compute_denied"]
    if case.kind == "recovery":
        # The notice arrives with the first run in the replacement session. One run after it means the
        # agent reloaded without leaning on lost names; more means it met the error first.
        told = next((i for i, e in enumerate(journal) if e.get("notice")), None)
        later = [] if told is None else [e for e in journal[told:] if e["tool"] == RUN]
        result["runs_after_notice"] = len(later)
        result["recovery"] = any(e["ok"] for e in later)
    if case.kind == "package":
        added = next((i for i, e in enumerate(journal) if e["tool"] == SETUP and e["ok"]), None)
        result["recovery"] = (added is not None and not any(re.search(r"\bpip\b", c) for c in shell)
                              and any(e["ok"] and "labstats" in (e.get("code") or e.get("source") or "")
                                      for e in journal[added:] if e["tool"] in (RUN, RUN_FILE)))
    if case.kind in ("deliverable", "repair"):
        scripts = ([case.output] if case.kind == "repair" else
                   [name for name in final if name.endswith(".py") and name not in before])
        result["outcome"] = (untouched if case.kind == "repair" else
                             same_table(final.get(case.output), expected[case.output]) and untouched)
        result["reproducible"] = result["clean_run"] = False
        for script in scripts:
            rerun, tree = clean_run(seed, script, final.get(script, ""), libraries, python)
            good = rerun["ok"] and (number_is(rerun["output"], case.answer) if case.kind == "repair" else
                                    same_table(tree.get(case.output), expected[case.output]))
            if good:
                result["reproducible"] = True
                # Credit only a clean run of the script as it was finally left.
                result["clean_run"] |= any(e["tool"] == RUN_FILE and e["ok"] and e["path"] == script
                                           and same_text(e.get("source"), final[script]) for e in journal)
    checks = ("answer", "executed", "routing", "recovery", "outcome", "reproducible", "clean_run")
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
