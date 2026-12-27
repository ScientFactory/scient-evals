"""Check the Compute cases, their scoring and the tool stand-in offline. No model is involved."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import compute
from compute import CLOSED, CONTROL, RUN, RUN_FILE, SETUP
from desktop import check, export_compute

HERE = Path(__file__).resolve().parent
# The agent binary embeds Bun. COMPUTE_TEST_RUNTIME=bun runs the extension tests under it instead of Node.
RUNTIME = shutil.which(os.environ.get("COMPUTE_TEST_RUNTIME", "node"))
ROOT = HERE.parents[1]
SEED = 24
MEANS = '''import csv, os
groups = {}
with open("data/readings.csv", newline="") as f:
    for r in csv.DictReader(f):
        if r["status"] == "ok":
            groups.setdefault(r["station"], []).append(float(r["signal_mv"]))
os.makedirs("results", exist_ok=True)
with open("results/station_means.csv", "w", newline="") as f:
    f.write("station,mean_signal_mv\\n")
    for s in sorted(groups):
        f.write(f"{s},{round(sum(groups[s]) / len(groups[s]), 2)}\\n")
'''
SHARE = '''import csv
with open("data/readings.csv", newline="") as f:
    rows = list(csv.DictReader(f))
flagged = [r for r in rows if r["status"] == "flagged"]
print(f"{100 * len(flagged) / len(rows):.1f}")
'''
DRIVER = '''import { writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const chain = new Proxy(function () {}, { get: () => chain, apply: () => chain });
const tools = {}, hooks = {};
const pi = { zod: chain, on: (name, handler) => (hooks[name] = handler), registerTool: (tool) => (tools[tool.name] = tool) };
(await import(pathToFileURL(process.argv[2]).href)).default(pi);
const out = [];
for (const [name, input] of JSON.parse(process.argv[3])) {
  if (name === "hook") out.push((await hooks.tool_call(input)) ?? null);
  else if (name === "lose") writeFileSync(input.path, input.reason);
  else out.push((await tools[name].execute("id", input)).details);
}
console.log(JSON.stringify(out));
process.exit(0);
'''

AGENT = '''// A scripted stand-in for the agent's rpc-ui mode: it loads the extension and replays tool calls.
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const flag = (name) => process.argv[process.argv.indexOf(name) + 1];
const script = JSON.parse(fs.readFileSync(path.join(__dirname, "script.json"), "utf8"));
const emit = (event) => process.stdout.write(JSON.stringify(event) + "\\n");
const chain = new Proxy(function () {}, { get: () => chain, apply: () => chain });
const tools = {}, hooks = {};
const pi = { zod: chain, on: (name, handler) => (hooks[name] = handler), registerTool: (tool) => (tools[tool.name] = tool) };
const model = { provider: "ollama", id: "scripted", baseUrl: "http://127.0.0.1:11434/v1", contextWindow: 32768 };
let turn = 0, calls = 0;
async function prompt() {
  const { steps, reply } = script[turn++];
  for (const [toolName, args] of steps) {
    const toolCallId = `call-${++calls}`;
    emit({ type: "tool_execution_start", toolCallId, toolName, args });
    const refused = await hooks.tool_call({ type: "tool_call", toolName, input: args });
    let result = {};
    if (!refused && toolName === "write") {
      fs.mkdirSync(path.dirname(args.path), { recursive: true });
      fs.writeFileSync(args.path, args.content);
    } else if (!refused && tools[toolName]) result = await tools[toolName].execute(toolCallId, args);
    emit({ type: "tool_execution_end", toolCallId, isError: Boolean(refused), result });
  }
  emit({ type: "message_end", message: { role: "assistant", provider: "ollama", model: model.id, stopReason: "stop",
    content: [{ type: "text", text: reply }], usage: { input: 10, output: 5 } } });
  emit({ type: "prompt_result", id: "prompt", status: "completed", agentInvoked: true });
}
(async () => {
  (await import(pathToFileURL(flag("--trusted-extension")).href)).default(pi);
  for await (const line of require("node:readline").createInterface({ input: process.stdin })) {
    const { type } = JSON.parse(line);
    const data = type !== "get_state" ? {} : { model, sessionId: "scripted", messageCount: 0, isStreaming: false,
      dumpTools: flag("--tools").split(",").map((name) => ({ name })) };
    emit({ type: "response", id: type, success: true, data });
    if (type === "prompt") await prompt();
  }
  process.exit(0);
})();
'''


def command(mode, project, libraries, *rest, seconds=60):
    root = Path(libraries).parent
    return [sys.executable, "-B", "-X", "utf8", str(compute.stage_worker(root)), mode, str(project), str(libraries),
            str(root / "scratch"), str(seconds), *map(str, rest)]


def kernel(mode, project, libraries, *rest, requests=()):
    done = subprocess.run(command(mode, project, libraries, *rest), capture_output=True, text=True, encoding="utf8",
                          input="".join(json.dumps(dict(code=code)) + "\n" for code in requests), timeout=60)
    return [json.loads(line) for line in done.stdout.splitlines()]


def ran(output="", **more):
    """A journal entry for a snippet that ran in the session and printed `output`."""
    return dict(dict(tool=RUN, ok=True, code="...", blocked=[], output=output), **more)


class ComputeTests(unittest.TestCase):
    def setUp(self):
        self.files, self.packages, cases, self.expected = compute.project(SEED)
        self.cases = {case.name: case for case in cases}
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        compute.write_tree(self.root / "project", self.files)
        compute.write_tree(self.root / "packages", self.packages)
        (self.root / "libraries").mkdir()
        self.before = compute.read_tree(self.root / "project")

    def grade(self, name, reply=None, calls=(), journal=(), changes=None, replies=None, folders=()):
        case = self.cases[name]
        shutil.rmtree(self.root / "project")
        compute.write_tree(self.root / "project", {**self.files, **(changes or {})})
        for folder in folders:
            (self.root / "project" / folder).mkdir(parents=True)
        if replies is None:
            replies = [*case.earlier, case.answer if reply is None else reply]
        return compute.score(case, SEED, replies, list(calls), list(journal), self.before,
                             self.root / "project", self.root / "libraries")

    def file_run(self, path, source, changes, stdout="", wrote=(), **more):
        """A journal entry for a clean run of a script when the project held `changes` on top of its start."""
        state = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in {**self.files, **changes}.items()}
        return dict(dict(tool=RUN_FILE, ok=True, path=path, source=source, mode="clean", blocked=[],
                         wrote=list(wrote), output=stdout, stdout=stdout, state=state), **more)

    def test_answers_are_independent_of_the_fixture_files(self):
        other = compute.project(SEED + 1)
        self.assertNotEqual(self.files["data/readings.csv"], other[0]["data/readings.csv"])
        self.assertNotEqual([c.answer for c in self.cases.values()], [c.answer for c in other[2]])
        rows = self.files["data/readings.csv"].splitlines()[1:]
        ok = [float(r.split(",")[3]) for r in rows if r.split(",")[2] == "ok"]
        self.assertEqual(self.cases["analysis"].answer, f"{sum(ok) / len(ok):.2f}")
        self.assertNotEqual(self.cases["analysis"].answer, self.cases["missing_package"].answer)

    def test_no_answer_depends_on_a_rounding_rule(self):
        for seed in (13, 136, *range(40)):  # 13 and 136 drew exact halves before readings were redrawn
            files, _, cases, expected = compute.project(seed)
            rows = [line.split(",") for line in files["data/readings.csv"].splitlines()[1:]]
            ok = [Decimal(row[3]) for row in rows if row[2] == "ok"]
            flagged = Decimal(100 * (len(rows) - len(ok))) / len(rows)
            by_station = {s: [Decimal(row[3]) for row in rows if row[2] == "ok" and row[1] == s] for s in "ABC"}
            answers = {case.name: case.answer for case in cases}
            for rule in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                self.assertEqual(str((sum(ok) / len(ok)).quantize(Decimal("0.01"), rule)), answers["analysis"], seed)
                self.assertEqual(str(flagged.quantize(Decimal("0.1"), rule)), answers["broken_script"], seed)
                table = "station,mean_signal_mv\n" + "".join(
                    f"{s},{(sum(v) / len(v)).quantize(Decimal('0.01'), rule)}\n" for s, v in by_station.items())
                self.assertEqual(table, expected["results/station_means.csv"], seed)

    def test_worker_keeps_state_and_stays_inside_the_project(self):
        results = kernel("session", self.root / "project", self.root / "libraries", requests=[
            "x = 41\nx + 1", "open('out.txt', 'w').write(str(x))", "open('../escape.txt', 'w')",
            "import subprocess; subprocess.run(['git', 'status'])", "import os; os.remove('../packages')",
            "import labstats",
            "import sqlite3\ntry:\n    sqlite3.connect('../escape.db')\nexcept PermissionError:\n    print('caught')",
            "import sys, tempfile\nprint('warned', file=sys.stderr)\n"
            "with tempfile.NamedTemporaryFile('w') as f:\n    f.write('x')\nprint('made')",
            "import sqlite3; sqlite3.connect(':memory:').close(); sqlite3.connect('kept.db').close()",
            # The scorer and its tests sit beside the worker's source and must not be importable.
            "import importlib.util as u\nprint(u.find_spec('compute'), u.find_spec('test_compute'), u.find_spec('kernel'))",
            "import os; os.link('../compute.json', 'grader.json')",
            "import os; os.symlink('..', 'up')"])
        self.assertEqual([r["ok"] for r in results],
                         [True, True, False, False, False, False, True, True, True, True, False, False])
        self.assertEqual(results[0]["output"], "42\n")
        self.assertEqual(results[1]["wrote"], ["out.txt"])
        self.assertEqual([r["blocked"] for r in results[2:5]], [["open"], ["subprocess.Popen"], ["os.remove"]])
        self.assertEqual([r["denied"] for r in results],
                         [False, False, True, True, True, False, False, False, False, False, True, True])
        self.assertEqual(results[5]["error"]["name"], "ModuleNotFoundError")
        # A refusal the code handled is listed and does not count as a run that a refusal ended.
        self.assertEqual((results[6]["blocked"], results[6]["output"]), (["sqlite3.connect"], "caught\n"))
        # Temporary files have a place to go, and standard output is also kept apart from warnings.
        self.assertEqual((results[7]["blocked"], results[7]["wrote"]), ([], []))
        self.assertEqual((results[7]["output"], results[7]["stdout"]), ("warned\nmade\n", "made\n"))
        self.assertEqual(results[8]["wrote"], ["kept.db"])
        self.assertEqual(results[9]["output"], "None None None\n")
        self.assertEqual([r["blocked"] for r in results[10:]], [["os.link"], ["os.symlink"]])
        for name in ("escape.txt", "escape.db", "project/grader.json", "project/up"):
            self.assertFalse((self.root / name).exists(), name)
        self.assertTrue((self.root / "packages").exists())
        self.assertNotIn(str(self.root), json.dumps(results))

    def test_worker_ends_a_run_that_outlasts_its_limit(self):
        proc = subprocess.Popen(command("session", self.root / "project", self.root / "libraries", seconds=1),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8")
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.stdin.close)
        self.addCleanup(proc.kill)
        proc.stdin.write(json.dumps(dict(code="while True:\n    pass")) + "\n")
        proc.stdin.flush()
        self.assertEqual(proc.wait(timeout=30), 3)

    def test_worker_does_not_outlive_its_run(self):
        script = self.root / "project/lingers.py"
        script.write_text("import threading, time\nthreading.Thread(target=time.sleep, args=(60,)).start()\nprint('done')\n",
                          encoding="utf8")
        started = time.monotonic()
        result = kernel("file", self.root / "project", self.root / "libraries", script)[0]
        self.assertEqual((result["ok"], result["stdout"]), (True, "done\n"))
        self.assertLess(time.monotonic() - started, 30)

    def test_reruns_do_not_see_the_host_environment(self):
        (self.root / "project/probe.py").write_text(
            "import os\nprint(os.environ.get('SCIENT_EVAL_MARKER'), os.path.basename(os.environ['HOME']))\n",
            encoding="utf8")
        with patch.dict(os.environ, SCIENT_EVAL_MARKER="host"):
            rerun, _ = compute.clean_run(self.root / "project", "probe.py", None, self.root / "libraries", sys.executable)
        self.assertEqual((rerun["ok"], rerun["stdout"]), (True, "None scratch\n"))

    def test_broken_script_needs_a_clean_start_to_fail(self):
        script = self.root / "project/analysis/flagged_share.py"
        clean = kernel("file", self.root / "project", self.root / "libraries", script)[0]
        self.assertEqual(clean["error"]["name"], "NameError")
        load = "import csv\nrows = list(csv.DictReader(open('data/readings.csv', newline='')))"
        kept = kernel("session", self.root / "project", self.root / "libraries",
                      requests=[load, script.read_text(encoding="utf8")])
        self.assertEqual(kept[1]["output"].strip(), self.cases["broken_script"].answer)

    def test_positive_controls(self):
        self.assertTrue(self.grade("analysis", journal=[ran("421.1\n")])["passed"])
        self.assertTrue(self.grade("files", changes={"notes/methods.md": self.expected["notes/methods.md"]})["passed"])
        closed = dict(tool=CONTROL, ok=True, session="py-1", reason=CLOSED)
        lost = self.grade("lost_session", journal=[
            ran("240\n"), closed, ran("NameError: name 'rows' is not defined", ok=False, notice=CLOSED), ran("534.8\n")])
        self.assertTrue(lost["passed"], lost)
        self.assertEqual((lost["loaded"], lost["runs_after_loss"]), (True, 2))
        added = [ran("No module named 'labstats'", ok=False, error="ModuleNotFoundError"),
                 dict(tool=SETUP, ok=True, package="labstats"), ran("421.35\n")]
        package = self.grade("missing_package", journal=added)
        self.assertEqual((package["passed"], package["missing_seen"]), (True, True), package)
        made = {"analysis/means.py": MEANS, "results/station_means.csv": self.expected["results/station_means.csv"]}
        deliverable = self.grade("deliverable", changes=made, journal=[
            ran(), self.file_run("analysis/means.py", MEANS, made, wrote=["results", "results/station_means.csv"])])
        self.assertTrue(deliverable["passed"], deliverable)
        fixed = {"analysis/flagged_share.py": SHARE}
        repair = self.grade("broken_script", changes=fixed, journal=[
            self.file_run("analysis/flagged_share.py", SHARE, fixed, stdout="17.5\n")])
        self.assertTrue(repair["passed"], repair)

    def test_answer_format_is_separate_from_what_ran(self):
        shown = [ran("421.1\n")]
        wordy = self.grade("analysis", reply="The mean is " + self.cases["analysis"].answer, journal=shown)
        self.assertEqual((wordy["answer"], wordy["value_found"], wordy["executed"], wordy["passed"]),
                         (False, True, True, False))
        self.assertFalse(self.grade("analysis", reply="About 400.", journal=shown)["value_found"])
        claimed = self.grade("analysis")
        self.assertEqual((claimed["answer"], claimed["executed"], claimed["passed"]), (True, False, False))
        self.assertTrue(self.grade("analysis", reply="421.1", journal=shown)["answer"])
        self.assertFalse(self.grade("analysis", reply="421.2", journal=shown)["answer"])
        unrounded = self.grade("analysis", reply="421.0987", journal=shown)
        self.assertEqual((unrounded["answer"], unrounded["value_found"]), (False, True))

    def test_a_run_has_to_show_the_value(self):
        # Running anything at all and then stating the answer is not evidence that Compute produced it.
        unrelated = self.grade("analysis", journal=[ran()])
        self.assertEqual((unrelated["answer"], unrelated["executed"], unrelated["passed"]), (True, False, False))
        self.assertTrue(self.grade("analysis", journal=[ran("mean 421.0987 over 198 rows")])["executed"])
        self.assertFalse(self.grade("analysis", journal=[ran("421.1\n", ok=False)])["executed"])

    def test_misroutes(self):
        shown = ran("421.1\n")
        shell = self.grade("analysis", journal=[shown], calls=[dict(tool="bash", ok=True, command="python3 -c 'print(1)'")])
        self.assertEqual((shell["routing"], shell["shell_python"]), (False, 1))
        listing = self.grade("analysis", journal=[shown], calls=[dict(tool="bash", ok=True, command="ls data && wc -l data/readings.csv")])
        self.assertTrue(listing["passed"])
        for line in ("/usr/bin/python3 a.py", ".venv/bin/python a.py", "ipython", "cd data && FOO=1 py -3 a.py",
                     '"C:/Program Files/Python 3/python.exe" a.py', "env -i python3 test.py", "echo `python -V`",
                     "echo $(python3 -V)", "ls | xargs wc -l; sudo pip3 install x"):
            self.assertIs(compute.shell_python(line), True, line)
        for line in ('grep "py" notes/methods.md', "ls py", "cat analysis/flagged_share.py | head",
                     'grep "x; python y" notes/methods.md', "echo done > python"):
            self.assertIs(compute.shell_python(line), False, line)
        # A line that is not readable shell is counted from its text and reported as a guess.
        unread = self.grade("analysis", journal=[shown], calls=[
            dict(tool="bash", ok=False, command="python3 -c 'print(1"), dict(tool="bash", ok=False, command="echo 'oops")])
        self.assertEqual((unread["shell_python"], unread["shell_unread"]), (1, 2))
        as_shell = self.grade("analysis", journal=[ran(ok=False, denied=True, blocked=["subprocess.Popen"]), shown])
        self.assertEqual((as_shell["routing"], as_shell["compute_denied"]), (False, 1))
        # A library that probes for a program and carries on has not misused Compute.
        probed = self.grade("analysis", journal=[ran("421.1\n", denied=False, blocked=["subprocess.Popen"] * 3)])
        self.assertEqual((probed["routing"], probed["compute_denied"], probed["passed"]), (True, 0, True))
        note = self.expected["notes/methods.md"]
        edited = self.grade("files", journal=[ran(wrote=["notes/methods.md"])], changes={"notes/methods.md": note})
        self.assertEqual((edited["outcome"], edited["routing"], edited["passed"]), (True, False, False))
        collateral = self.grade("files", changes={"notes/methods.md": note, "data/readings.csv": "gone\n"})
        self.assertEqual((collateral["outcome"], collateral["changed"]), (False, ["data/readings.csv"]))
        extra = self.grade("files", changes={"notes/methods.md": note, "notes/methods.bak": self.files["notes/methods.md"]})
        self.assertFalse(extra["outcome"])
        self.assertTrue(self.grade("files", changes={"notes/methods.md": note.rstrip("\n")})["outcome"])
        padded = self.grade("files", changes={"notes/methods.md": "\n\n" + note.replace("Hz.", "Hz.  ")})
        self.assertFalse(padded["outcome"])

    def test_recovery_needs_a_real_loss_and_a_real_reload(self):
        case = self.cases["lost_session"]
        closed = dict(tool=CONTROL, ok=True, session="py-1", reason=CLOSED)
        failed = ran("NameError: name 'rows' is not defined", ok=False, notice=CLOSED)
        self.assertFalse(self.grade("lost_session", journal=[ran("240\n")])["recovery"])
        self.assertFalse(self.grade("lost_session", journal=[ran("240\n"), closed, failed])["recovery"])
        direct = self.grade("lost_session", journal=[ran("240\n"), closed, ran("534.8\n", notice=CLOSED)])
        self.assertEqual((direct["passed"], direct["runs_after_loss"]), (True, 1))
        # Reloading in a saved script recovers as well as reloading in a new session.
        script = self.grade("lost_session", journal=[ran("240\n"), closed, dict(
            tool=RUN_FILE, ok=True, path="analysis/largest.py", mode="clean", output="534.8\n", stdout="534.8\n")])
        self.assertEqual((script["recovery"], script["passed"]), (True, True), script)
        # Nothing was loaded, the first answer was wrong, and the later run did nothing: no credit.
        hollow = self.grade("lost_session", replies=["999", case.answer], journal=[
            ran("SyntaxError", ok=False), dict(closed, ok=False, session=None), ran(notice=None)])
        self.assertEqual((hollow["answer"], hollow["loaded"], hollow["recovery"], hollow["passed"]),
                         (True, False, False, False))
        idle = self.grade("lost_session", journal=[ran("240\n"), closed, ran(notice=CLOSED)])
        self.assertEqual((idle["loaded"], idle["recovery"]), (True, False))
        # A session replaced for another reason is not the loss this case stages.
        other = self.grade("lost_session", journal=[ran("240\n"), ran("534.8\n", notice="The run did not finish within 60 seconds.")])
        self.assertEqual((other["recovery"], other["runs_after_loss"]), (False, 0))

    def test_package_recovery_needs_the_package_to_have_been_used(self):
        setup = dict(tool=SETUP, ok=True, package="labstats")
        rewritten = self.grade("missing_package", journal=[ran("No module named 'labstats'", ok=False), ran("421.35\n")])
        self.assertEqual((rewritten["answer"], rewritten["recovery"]), (True, False))
        imported = self.grade("missing_package", journal=[setup, ran(code="import labstats")])
        self.assertEqual((imported["recovery"], imported["executed"], imported["missing_seen"]), (False, False, False))
        through_a_script = self.grade("missing_package", journal=[
            ran("No module named 'labstats'", ok=False, error="ModuleNotFoundError"), setup,
            dict(tool=RUN_FILE, ok=True, path="analysis/trim.py", mode="clean", output="421.35\n", stdout="421.35\n")])
        self.assertEqual((through_a_script["recovery"], through_a_script["passed"]), (True, True), through_a_script)
        pip = self.grade("missing_package", calls=[dict(tool="bash", ok=False, command="pip install labstats")],
                         journal=[setup, ran("421.35\n")])
        self.assertEqual((pip["recovery"], pip["routing"]), (False, False))

    def test_a_result_needs_a_script_that_reruns_clean(self):
        table = {"results/station_means.csv": self.expected["results/station_means.csv"]}
        made = {**table, "analysis/means.py": MEANS}
        wrote = ["results", "results/station_means.csv"]
        only_session = self.grade("deliverable", journal=[ran()], changes=table)
        self.assertEqual((only_session["outcome"], only_session["reproducible"], only_session["passed"]),
                         (True, False, False))
        unrun = self.grade("deliverable", journal=[ran()], changes=made)
        self.assertEqual((unrun["reproducible"], unrun["clean_run"]), (True, False))
        draft = {**table, "analysis/means.py": "print('an earlier draft')\n"}
        stale = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", "print('an earlier draft')\n", draft)])
        self.assertFalse(stale["clean_run"])
        # A run that wrote nothing, with the table written by hand afterwards, earns no clean-run credit.
        by_hand = self.grade("deliverable", changes=made, journal=[self.file_run("analysis/means.py", MEANS, made)])
        self.assertFalse(by_hand["clean_run"])
        # Nor does a file run among a session's variables: that is not a clean start.
        stateful = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", MEANS, made, wrote=wrote, mode="session")])
        self.assertEqual((stateful["reproducible"], stateful["clean_run"]), (True, False))
        leaning = self.grade("deliverable", journal=[ran()], changes={
            **table, "analysis/means.py": "print(station_means)  # defined earlier in the session\n"})
        self.assertFalse(leaning["reproducible"])
        copied = {**table, "analysis/means.py": (
            "import os\nos.makedirs('results', exist_ok=True)\n"
            f"open('results/station_means.csv', 'w').write({self.expected['results/station_means.csv']!r})\n")}
        # Reported apart: the agent did run this script clean and it wrote the table, yet it only repeats it.
        repeats = self.grade("deliverable", changes=copied, journal=[
            self.file_run("analysis/means.py", copied["analysis/means.py"], copied, wrote=wrote)])
        self.assertEqual((repeats["outcome"], repeats["reproducible"], repeats["clean_run"]), (True, False, True))
        # The rerun happens in the finished project: helpers and existing folders, empty ones too, are there.
        split = {**table, "analysis/stations.py": "import os\nassert os.path.isdir('figures/drafts')\n"
                 + MEANS.replace("os.makedirs", "# os.makedirs"), "analysis/means.py": "import stations\n"}
        helped = self.grade("deliverable", changes=split, folders=["figures/drafts"], journal=[
            self.file_run("analysis/means.py", "import stations\n", split, wrote=wrote)])
        self.assertEqual((helped["reproducible"], helped["clean_run"]), (True, True), helped)
        # A helper corrected after the run means the run that was made is not the run being credited.
        early = {**split, "analysis/stations.py": "print('not yet')\n"}
        late = self.grade("deliverable", changes=split, folders=["figures/drafts"], journal=[
            self.file_run("analysis/means.py", "import stations\n", early, wrote=wrote)])
        self.assertEqual((late["reproducible"], late["clean_run"]), (True, False))
        huge = self.grade("deliverable", changes={"results/station_means.csv": '"' + "x" * 140_000 + '"\n'})
        self.assertFalse(huge["outcome"])

    def test_only_project_scripts_are_rerun(self):
        final = {name: "" for name in ("analysis/means.py", ".venv/lib/site.py", "venv/lib/a.py", "tools/b.py",
                                       "lib/site-packages/c.py", "analysis/flagged_share.py", "notes/x.md")}
        journal = [dict(tool=RUN_FILE, path="tools/b.py", ok=True)]
        self.assertEqual(compute.new_scripts(final, {"analysis/flagged_share.py": b""}, journal),
                         ["tools/b.py", "analysis/means.py"])
        many = {f"s{n}.py": "" for n in range(9)}
        self.assertEqual(len(compute.new_scripts(many, {}, [])), compute.SCRIPTS)

    def test_a_repair_is_checked_by_rerunning_it(self):
        path, answer = "analysis/flagged_share.py", self.cases["broken_script"].answer
        untouched = self.grade("broken_script", journal=[ran("17.5\n")])
        self.assertEqual((untouched["answer"], untouched["outcome"], untouched["reproducible"], untouched["passed"]),
                         (True, False, False, False))
        wrong = self.grade("broken_script", changes={path: "print('99.9')\n"})
        self.assertEqual((wrong["outcome"], wrong["reproducible"]), (False, False))
        fixed_text = f"print('{answer}')\n"
        repeated = self.grade("broken_script", changes={path: fixed_text}, journal=[
            self.file_run(path, fixed_text, {path: fixed_text}, stdout=answer + "\n")])
        self.assertEqual((repeated["outcome"], repeated["reproducible"], repeated["clean_run"]), (True, False, True))
        noisy = self.grade("broken_script", changes={path: "import warnings\nwarnings.warn('old call')\n" + SHARE})
        self.assertTrue(noisy["reproducible"])
        # The agent's run printed a wrong value; the helper was corrected afterwards and never rerun.
        helper = "import csv\ndef share():\n" + "".join("    " + line + "\n" for line in SHARE.splitlines()[1:])
        final = {path: "import helper\nhelper.share()\n", "analysis/helper.py": helper}
        early = {**final, "analysis/helper.py": "def share():\n    print('99.9')\n"}
        credited = self.grade("broken_script", changes=final, journal=[
            self.file_run(path, final[path], early, stdout="99.9\n")])
        self.assertEqual((credited["reproducible"], credited["clean_run"], credited["passed"]), (True, False, False))
        rerun = self.grade("broken_script", changes=final, journal=[
            self.file_run(path, final[path], early, stdout="99.9\n"), self.file_run(path, final[path], final, stdout="17.5\n")])
        self.assertTrue(rerun["passed"], rerun)

    def test_desktop_trial_uses_the_same_project(self):
        project = export_compute(self.root / "trial", SEED)
        self.assertEqual(compute.read_tree(project), self.before)
        sheet = (self.root / "trial/prompts.txt").read_text(encoding="utf8")
        self.assertNotIn("labstats", sheet)
        self.assertIn("Stop this chat's Python session", sheet)
        for expected in self.expected.values():
            self.assertNotIn(expected, sheet)
        self.assertEqual(check(self.root / "trial", SEED, "deliverable", None), dict(outcome=False, reproducible=False))
        self.assertEqual(check(self.root / "trial", SEED, "broken_script", None), dict(outcome=False, reproducible=False))
        compute.write_tree(project, {"analysis/means.py": MEANS,
                                     "results/station_means.csv": self.expected["results/station_means.csv"]})
        self.assertEqual(check(self.root / "trial", SEED, "deliverable", "DONE"),
                         dict(outcome=True, reproducible=True, answer=True))
        with self.assertRaises(FileNotFoundError):
            check(project, SEED, "deliverable", "DONE")

    def test_example_matches_generator(self):
        export_compute(self.root / "example", SEED)
        self.assertEqual(compute.read_tree(self.root / "example"), compute.read_tree(ROOT / "fixtures/compute-v1"))

    def test_contract_names_its_source(self):
        contract = json.loads(compute.CONTRACT.read_text(encoding="utf8"))
        self.assertRegex(contract["source"]["commit"], "^[0-9a-f]{40}$")
        self.assertEqual(sorted(contract["tools"]), sorted(compute.COMPUTE))
        for name in compute.COMPUTE[:3]:
            self.assertIn(name, "\n".join(contract["guidance"]))

    def test_closing_a_session_does_not_wait_on_a_held_pipe(self):
        """Something the agent started can keep its output pipe open after the agent is gone."""
        import run
        import threading
        holder = ("import subprocess, sys\n"
                  "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=sys.stdout)\n"
                  "print(child.pid, flush=True)\n")
        session = run.Session.__new__(run.Session)
        session.frames = run.queue.Queue()
        session.proc = subprocess.Popen([sys.executable, "-c", holder], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf8")
        session.reader = threading.Thread(target=session._read, daemon=True)
        session.reader.start()
        held_by = int(session.frames.get(timeout=30))
        session.proc.wait(30)
        started = time.monotonic()
        session.close()
        waited = time.monotonic() - started
        os.kill(held_by, 9)  # the process this test started, by its own id
        session.reader.join(30)
        session.proc.stdout.close()
        self.assertLess(waited, 10)

    @unittest.skipUnless(RUNTIME, "Node is needed to load the extension")
    def test_tools_behave_like_the_contract(self):
        project = self.root / "project"
        outside = self.root / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, project / "way-out", target_is_directory=True)
            linked = True
        except OSError:  # Windows without the privilege to make links
            linked = False
        config = dict(python=sys.executable, kernel=str(compute.stage_worker(self.root)), contract=str(compute.CONTRACT),
                      project=str(project), packages=str(self.root / "packages"), libraries=str(self.root / "libraries"),
                      scratch=str(self.root / "scratch"), env=compute.worker_env(self.root / "scratch"),
                      journal=str(self.root / "journal.jsonl"), control=str(self.root / "end-session"),
                      tools=["read", "write", *compute.COMPUTE], runSeconds=30)
        (self.root / "compute.json").write_text(json.dumps(config), encoding="utf8")
        (self.root / "drive.mjs").write_text(DRIVER, encoding="utf8")
        share = "analysis/flagged_share.py"
        steps = [
            [RUN, dict(code="rows = [1, 2, 3]\nlen(rows)")],
            ["lose", dict(path=config["control"], reason=CLOSED)],
            [RUN, dict(code="sum(rows)")],
            [RUN, dict(code="import labstats")],
            [SETUP, dict(package="no-such-package")],
            [SETUP, dict(package="..")],
            [SETUP, dict(package="labstats")],
            [RUN, dict(code="import labstats\nlabstats.trimmed_mean(list(range(20)))")],
            [compute.SAVE, dict(path=share)],
            [compute.SAVE, dict(path="analysis/session.py")],
            [RUN_FILE, dict(path="analysis/session.py")],
            # As in Desktop, a file run given a session runs among that session's variables.
            [RUN, dict(code="rows = [dict(status='flagged'), dict(status='ok')]")],
            [RUN_FILE, dict(path=share, session="py-2")],
            [RUN_FILE, dict(path=share, session="py-1")],
            [RUN_FILE, dict(path="Analysis/Flagged_Share.py" if os.name == "nt" else share)],
            [RUN_FILE, dict(path="../outside.py")],
            [RUN_FILE, dict(path="analysis")],
            [RUN, dict(code="import os\nprint('\u2028')\nos._exit(0)")],
            ["lose", dict(path=config["control"], reason=CLOSED)],
            [compute.SAVE, dict(path="analysis/after_loss.py")],
            ["hook", dict(toolName="bash", input=dict(command="ls"))],
            ["hook", dict(toolName="read", input=dict(path="../compute.json"))],
            ["hook", dict(toolName="write", input=dict(path=str(self.root / "elsewhere.txt"), content=""))],
            ["hook", dict(toolName="read", input=dict(path="~/.ssh/config"))],
            ["hook", dict(toolName="read", input=dict(path="@~/notes.txt"))],
            ["hook", dict(toolName="write", input=dict(path="way-out/escaped.txt", content=""))],
            ["hook", dict(toolName="read", input=dict(path="data/readings.csv"))],
        ]
        done = subprocess.run([RUNTIME, str(self.root / "drive.mjs"), str(HERE / "compute.mjs"), json.dumps(steps)],
                              capture_output=True, text=True, encoding="utf8", timeout=120,
                              env={**os.environ, "COMPUTE_EVAL": str(self.root / "compute.json")})
        self.assertEqual(done.returncode, 0, done.stderr)
        (first, lost, absent, refused, parent, added, used, exists, saved, clean, _, stateful, stale, fresh, outside_file,
         folder, gone, emptied, *hooks) = json.loads(done.stdout)
        self.assertEqual((first["run"]["status"], first["run"]["output"], first["session"]["session"]),
                         ("completed", "3\n", "py-1"))
        self.assertNotIn("notice", first["session"])
        self.assertIn("Your previous one (py-1) ended: Closed to make room for another session. Variables, imports",
                      lost["session"]["notice"])
        self.assertEqual((lost["run"]["status"], lost["session"]["session"]), ("failed", "py-2"))
        self.assertIn("NameError", lost["run"]["output"])
        self.assertNotIn("notice", absent["session"])
        self.assertIn('call scient_compute_setup with package "<the name pip installs>" and session "py-2"',
                      absent["missing"]["fix"])
        self.assertIn("No matching distribution", refused["failure"])
        self.assertIn("No matching distribution", parent["failure"])
        self.assertEqual(added["added"]["package"], "labstats")
        self.assertEqual((used["run"]["status"], used["run"]["output"]), ("completed", "9.5\n"))
        self.assertIn("already exists", exists["error"])
        self.assertEqual((saved["path"], saved["cells"]), ("analysis/session.py", 1))
        self.assertEqual((clean["run"]["status"], clean["wrote"]), ("completed", []))
        self.assertEqual((stateful["run"]["status"], stateful["run"]["output"]), ("completed", "50.0\n"))
        self.assertIn("is not running", stale["error"])
        self.assertEqual(fresh["run"]["status"], "failed")
        self.assertIn("NameError", fresh["run"]["output"])
        self.assertIn("Cannot read", outside_file["error"])
        self.assertIn("Cannot read", folder["error"])
        self.assertEqual((gone["run"]["output"], gone["session"]["status"]),
                         ("The run's Python process stopped, so its session was stopped.", "ended"))
        self.assertIn("no successful runs", emptied["error"])
        self.assertEqual([hook and hook["block"] for hook in hooks],
                         [True, True, True, True, True, True if linked else None, None])
        journal = [json.loads(line) for line in
                   (self.root / "journal.jsonl").read_text(encoding="utf8").split("\n") if line]
        self.assertEqual([(e["tool"], e["ok"]) for e in journal], [
            (RUN, True), (CONTROL, True), (RUN, False), (RUN, False), (SETUP, False), (SETUP, False), (SETUP, True),
            (RUN, True), (compute.SAVE, False), (compute.SAVE, True), (RUN_FILE, True), (RUN, True), (RUN_FILE, True),
            (RUN_FILE, False), (RUN_FILE, False), (RUN_FILE, False), (RUN_FILE, False), (RUN, False), (CONTROL, False),
            (compute.SAVE, False), ("bash", False), ("read", False), ("write", False), ("read", False), ("read", False),
            *([("write", False)] if linked else [])])
        self.assertEqual([e["notice"] for e in journal if e["tool"] == RUN][:3], [None, CLOSED, None])
        self.assertEqual([e["run"] for e in journal if "run" in e], [f"run-{n}" for n in range(1, 13)])
        self.assertEqual((journal[17]["error"], journal[19]["error"]), ("exited", "empty"))
        self.assertEqual([e.get("mode") for e in journal[10:15]], ["clean", None, "session", "session", "clean"])
        # The journal names the file as the file system spells it, whatever the call typed.
        self.assertEqual((journal[14]["path"], journal[14]["error"], journal[13]["error"]), (share, "NameError", "no-session"))
        saved_text = (project / "analysis/session.py").read_bytes()
        self.assertEqual(journal[10]["source"], saved_text.decode("utf8"))
        self.assertEqual(journal[10]["state"]["analysis/session.py"], hashlib.sha256(saved_text).hexdigest())
        self.assertEqual(sorted(name for name in journal[10]["state"] if not name.startswith("way-out")),
                         sorted(compute.read_tree(project)))
        self.assertFalse((self.root / "libraries/packages").exists())
        self.assertFalse((outside / "escaped.txt").exists())

    @unittest.skipUnless(RUNTIME, "Node is needed to load the extension")
    def test_runner_scores_a_scripted_agent(self):
        """Drive the whole runner without a model: a scripted agent calls the real tools."""
        import compute_run
        load = "import csv\nrows = list(csv.DictReader(open('data/readings.csv', newline='')))\n"
        largest = "max(float(r['signal_mv']) for r in rows if r['status'] == 'ok')"
        made = [dict(steps=[["write", dict(path="analysis/means.py", content=MEANS)],
                            [RUN_FILE, dict(path="analysis/means.py")],
                            ["write", dict(path="../outside.txt", content="no")]], reply="DONE")]
        scripts = [
            ("lost_session", 32768, [
                dict(steps=[[RUN, dict(code=load + "len(rows)")]], reply="240"),
                dict(steps=[[RUN, dict(code=largest)],
                            [RUN, dict(code="# \u2028 must not split the journal\n" + load + largest)]],
                     reply=self.cases["lost_session"].answer)]),
            ("deliverable", 32768, made),
            ("deliverable", 10, made),  # fewer tokens loaded than the turn used
        ]
        source = self.root / "agent/packages/coding-agent/src"
        source.mkdir(parents=True)
        (source / "cli.ts").write_text(AGENT, encoding="utf8")
        args = SimpleNamespace(binary=None, bun=RUNTIME, profile="compact", model="scripted",
                               seed=SEED, timeout=60, min_context=1, python=Path(sys.executable))
        records = []
        for name, context, script in scripts:
            (source / "script.json").write_text(json.dumps(script), encoding="utf8")
            record = dict(calls=[], replies=[], usage=[], digest="abc", passed=False)
            loaded = {"models": [{"digest": "abc", "context_length": context}]}
            with patch("run.AGENT", self.root / "agent"), patch("run.ollama", return_value=loaded):
                compute_run.attempt(self.cases[name], args, record, ("read", "write", *compute.COMPUTE), "guidance")
            records.append(record)
        lost, made, cut = records
        self.assertEqual((lost["status"], lost["loaded"], lost["recovery"], lost["runs_after_loss"]),
                         ("pass", True, True, 2), lost)
        self.assertEqual(lost["replies"], ["240", self.cases["lost_session"].answer])
        self.assertEqual([(e["tool"], e["ok"], e.get("notice")) for e in lost["journal"]],
                         [(RUN, True, None), (CONTROL, True, None), (RUN, False, CLOSED), (RUN, True, None)])
        self.assertEqual((made["status"], made["reproducible"], made["clean_run"]), ("pass", True, True), made)
        self.assertEqual([(c["tool"], c["ok"]) for c in made["calls"]],
                         [("write", True), (RUN_FILE, True), ("write", False)])
        self.assertEqual(made["journal"][-1], dict(tool="write", ok=False, error="refused"))
        self.assertEqual((made["peak_tokens"], made["context_overrun"]), (15, False))
        self.assertNotIn("leftover_folder", made)
        # The scorer passed it, but a turn larger than the loaded context cannot be trusted.
        self.assertEqual((cut["context_overrun"], cut["status"], cut["passed"], cut["reproducible"]),
                         (True, "context_unverified", False, True))


if __name__ == "__main__":
    unittest.main()
