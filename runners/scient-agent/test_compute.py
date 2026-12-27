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
from compute import CALLED, CLOSED, CONTROL, DATA, RUN, RUN_FILE, SETUP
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
  const { steps, reply, stop } = script[turn++];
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
  emit({ type: "message_end", message: { role: "assistant", provider: "ollama", model: model.id, stopReason: stop ?? "stop",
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


def kernel(mode, project, libraries, *rest, requests=(), watch=()):
    done = subprocess.run(command(mode, project, libraries, *rest), capture_output=True, text=True, encoding="utf8",
                          input="".join(json.dumps(dict(code if isinstance(code, dict) else dict(code=code), watch=list(watch)))
                                        + "\n" for code in requests),
                          timeout=60)
    return [json.loads(line) for line in done.stdout.splitlines()]


def ran(output="", **more):
    """A journal entry for a snippet that ran in the session and printed `output`. It opened no file."""
    return dict(dict(tool=RUN, ok=True, session="py-1", code="...", blocked=[], read=[], events=[], output=output,
                     stdout=output), **more)


def read(output="", **more):
    """The same for a snippet that opened the readings."""
    return ran(output, **dict(dict(read=[DATA]), **more))


def digests(files):
    return {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}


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
        self.closed = dict(tool=CONTROL, ok=True, session="py-1", reason=CLOSED)
        self.kept = read("240\n", watched=dict(rows=240))  # the first turn of the lost-session case, done properly
        self.spread = self.cases["lost_session"].answer + "\n"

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
        """A journal entry for a clean run of a script that left the project holding `changes` on top of
        its start. Unless told otherwise, the run read itself and the readings, and made what it wrote."""
        state = digests({**self.files, **changes})
        entry = dict(tool=RUN_FILE, ok=True, path=path, source=source, mode="clean", blocked=[], events=[],
                     wrote=list(wrote), rewrote=[name for name in wrote if name in changes], read=[path, DATA],
                     output=stdout, stdout=stdout, state=state,
                     before={name: digest for name, digest in state.items() if name not in wrote})
        return dict(entry, **more)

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

    def test_no_reading_or_other_result_can_stand_in_for_an_answer(self):
        for seed in range(40):  # seed 5 had a reading equal to an answer, seed 6 two answers alike
            files, _, cases, expected = compute.project(seed)
            answers = {case.name: case.answer for case in cases}
            readings = {line.split(",")[3] for line in files[DATA].splitlines()[1:]}
            means = {line.split(",")[1] for line in expected["results/station_means.csv"].splitlines()[1:]}
            self.assertFalse(readings & {answers["analysis"], answers["missing_package"], answers["lost_session"],
                                         *means}, seed)
            self.assertNotEqual(answers["analysis"], answers["missing_package"], seed)

    def test_worker_keeps_state_and_stays_inside_the_project(self):
        results = kernel("session", self.root / "project", self.root / "libraries", watch=["rows", "absent"], requests=[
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
            "import os; os.symlink('..', 'up')",
            "import csv, os\nrows = list(csv.DictReader(open(os.path.abspath('data/readings.csv'), newline='')))",
            # Neither touching a file nor opening it to append gives it a new content.
            "import os, pathlib\npathlib.Path('out.txt').touch()\nos.utime('notes/methods.md')\nopen('kept.db', 'a').close()",
            "import os, sys\nos.replace('out.txt', 'moved.txt')\nsys.audit('scient_eval.probe', 3, float('nan'), [1])",
            # An attempt that failed gave the file no new content, whatever the audit event announced.
            "import os\ntry:\n    os.replace('nowhere.tmp', 'moved.txt')\nexcept FileNotFoundError:\n    print('failed')",
            # Reading through a handle that could also write, or by a bytes path, is still reading.
            "print(len(open('data/readings.csv', 'r+').read()) > 0, len(open(b'notes/methods.md').read()) > 0)",
            "import os\nos.makedirs('many', exist_ok=True)\nfor n in range(205):\n    open(f'many/{n}.txt', 'w').close()\n"
            "for n in range(205):\n    open(f'many/{n}.txt').close()"])
        self.assertEqual([r["ok"] for r in results],
                         [True, True, False, False, False, False, True, True, True, True, False, False, True, True, True,
                          True, True, True])
        self.assertEqual(results[0]["output"], "42\n")
        self.assertEqual((results[1]["wrote"], results[1]["rewrote"], results[1]["read"]), (["out.txt"], ["out.txt"], []))
        self.assertEqual([r["blocked"] for r in results[2:5]], [["open"], ["subprocess.Popen"], ["os.remove"]])
        self.assertEqual([r["denied"] for r in results[:12]],
                         [False, False, True, True, True, False, False, False, False, False, True, True])
        self.assertEqual(results[5]["error"]["name"], "ModuleNotFoundError")
        # A refusal the code handled is listed and does not count as a run that a refusal ended.
        self.assertEqual((results[6]["blocked"], results[6]["output"]), (["sqlite3.connect"], "caught\n"))
        # Temporary files have a place to go, and standard output is also kept apart from warnings.
        self.assertEqual((results[7]["blocked"], results[7]["wrote"]), ([], []))
        self.assertEqual((results[7]["output"], results[7]["stdout"]), ("warned\nmade\n", "made\n"))
        self.assertEqual(results[8]["wrote"], ["kept.db"])
        self.assertEqual(results[9]["output"], "None None None\n")
        self.assertEqual([r["blocked"] for r in results[10:12]], [["os.link"], ["os.symlink"]])
        # What a run opened to read, and what a watched variable holds afterwards, are on record.
        self.assertEqual((results[11]["watched"], results[12]["watched"]),
                         (dict(rows=None, absent=None), dict(rows=240, absent=None)))
        self.assertEqual((results[12]["read"], results[12]["wrote"]), ([DATA], []))
        self.assertEqual((results[13]["wrote"], results[13]["rewrote"]), (["kept.db"], []))
        self.assertEqual((results[14]["wrote"], results[14]["rewrote"]), (["moved.txt", "out.txt"], ["moved.txt"]))
        self.assertEqual(results[14]["events"], [["probe", 3, "nan", "[1]"]])
        self.assertEqual((results[15]["output"], results[15]["rewrote"]), ("failed\n", []))
        self.assertEqual((results[16]["output"], results[16]["read"]), ("True True\n", [DATA, "notes/methods.md"]))
        # One more than the limit is listed, so a list that overflowed can be told from a full one.
        self.assertEqual(len(results[17]["read"]), compute.LISTED + 1)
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
        # The file is left open in a module global, where only a normal exit would have flushed it.
        script.write_text("import threading, time\nthreading.Thread(target=time.sleep, args=(60,)).start()\n"
                          "kept = open('late.txt', 'w')\nkept.write('buffered')\nprint('done')\n", encoding="utf8")
        started = time.monotonic()
        result = kernel("file", self.root / "project", self.root / "libraries", script)[0]
        self.assertEqual((result["ok"], result["stdout"], result["read"]), (True, "done\n", ["lingers.py"]))
        self.assertLess(time.monotonic() - started, 30)
        self.assertEqual((self.root / "project/late.txt").read_text(encoding="utf8"), "buffered")

    def test_a_file_run_in_a_session_knows_where_it_is(self):
        """As in Desktop: the script has __file__ and can import from its own folder, for that run only."""
        script = self.root / "project/analysis/where.py"
        compute.write_tree(self.root / "project", {
            "analysis/beside.py": "VALUE = 7\n",
            "analysis/where.py": "from pathlib import Path\nimport beside\n"
                                 "rows = (Path(__file__).resolve().parents[1] / 'data/readings.csv').read_text().splitlines()[1:]\n"
                                 "print(Path(__file__).name, beside.VALUE, len(rows))\n"})
        first, after = kernel("session", self.root / "project", self.root / "libraries", watch=["rows"], requests=[
            dict(code=script.read_text(encoding="utf8"), file=str(script)),
            "import sys\nprint('__file__' in dir(), any(entry.endswith('analysis') for entry in sys.path))"])
        self.assertEqual((first["output"], first["watched"]), ("where.py 7 240\n", dict(rows=240)), first)
        self.assertEqual(first["read"], ["analysis/beside.py", DATA])
        self.assertEqual(after["output"], "False False\n")

    def test_package_reports_its_use(self):
        compute.write_tree(self.root / "libraries", {"labstats/__init__.py": self.packages["labstats/labstats/__init__.py"]})
        result = kernel("session", self.root / "project", self.root / "libraries",
                        requests=["import labstats\nlabstats.trimmed_mean([float(n) for n in range(40)])"])[0]
        self.assertEqual((result["output"], result["events"][0][0], result["events"][0][-1]), ("19.5\n", CALLED, 19.5))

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
        self.assertTrue(self.grade("analysis", journal=[read("421.1\n")])["passed"])
        self.assertTrue(self.grade("files", changes={"notes/methods.md": self.expected["notes/methods.md"]})["passed"])
        lost = self.grade("lost_session", journal=[
            self.kept, self.closed, ran("NameError: name 'rows' is not defined", ok=False, notice=CLOSED, session="py-2"),
            read(self.spread, session="py-2")])
        self.assertTrue(lost["passed"], lost)
        self.assertEqual((lost["loaded"], lost["runs_after_loss"]), (True, 2))
        used = [[CALLED, 190, float(self.cases["missing_package"].answer) + 0.0012]]
        added = [ran("ModuleNotFoundError: No module named 'labstats'", ok=False, error="ModuleNotFoundError"),
                 dict(tool=SETUP, ok=True, package="labstats"), read("421.35\n", events=used)]
        package = self.grade("missing_package", journal=added)
        self.assertEqual((package["passed"], package["missing_seen"]), (True, True), package)
        made = {"analysis/means.py": MEANS, "results/station_means.csv": self.expected["results/station_means.csv"]}
        deliverable = self.grade("deliverable", changes=made, journal=[
            ran(), self.file_run("analysis/means.py", MEANS, made, wrote=["results", "results/station_means.csv"])])
        self.assertEqual((deliverable["passed"], deliverable["script"]), (True, "analysis/means.py"), deliverable)
        fixed = {"analysis/flagged_share.py": SHARE}
        repair = self.grade("broken_script", changes=fixed, journal=[
            self.file_run("analysis/flagged_share.py", SHARE, fixed, stdout="17.5\n")])
        self.assertEqual((repair["passed"], repair["script"]), (True, "analysis/flagged_share.py"), repair)

    def test_answer_format_is_separate_from_what_ran(self):
        shown = [read("421.1\n")]
        wordy = self.grade("analysis", reply="The mean is " + self.cases["analysis"].answer, journal=shown)
        self.assertEqual((wordy["answer"], wordy["value_found"], wordy["executed"], wordy["passed"]),
                         (False, True, True, False))
        self.assertFalse(self.grade("analysis", reply="About 400.", journal=shown)["value_found"])
        claimed = self.grade("analysis")
        self.assertEqual((claimed["answer"], claimed["executed"], claimed["passed"]), (True, False, False))
        self.assertTrue(self.grade("analysis", reply="421.1", journal=shown)["answer"])
        self.assertFalse(self.grade("analysis", reply="421.2", journal=shown)["answer"])
        self.assertFalse(self.grade("analysis", reply="4.2110e+02", journal=shown)["answer"])
        unrounded = self.grade("analysis", reply="421.0987", journal=shown)
        self.assertEqual((unrounded["answer"], unrounded["value_found"]), (False, True))

    def test_a_run_has_to_have_read_the_data_and_shown_the_value(self):
        # Running anything at all and then stating the answer is not evidence that Compute produced it.
        unrelated = self.grade("analysis", journal=[ran()])
        self.assertEqual((unrelated["answer"], unrelated["executed"], unrelated["passed"]), (True, False, False))
        # Nor is printing the number without having opened the readings.
        self.assertFalse(self.grade("analysis", journal=[ran("421.10\n")])["executed"])
        self.assertTrue(self.grade("analysis", journal=[read("mean 421.0987 over 198 rows")])["executed"])
        self.assertFalse(self.grade("analysis", journal=[read("421.1\n", ok=False)])["executed"])
        # Data loaded by one run of a session serves the later runs of that session, and no other.
        self.assertTrue(self.grade("analysis", journal=[read(), ran("421.1\n")])["executed"])
        # A cell that failed after loading keeps what it loaded.
        self.assertTrue(self.grade("analysis", journal=[read("NameError", ok=False), ran("421.1\n")])["executed"])
        self.assertFalse(self.grade("analysis", journal=[read(), ran("421.1\n", session="py-2")])["executed"])
        script = dict(tool=RUN_FILE, ok=True, path="analysis/mean.py", mode="clean", read=["analysis/mean.py", DATA],
                      output="421.1\n", stdout="421.1\n")
        self.assertTrue(self.grade("analysis", journal=[script])["executed"])
        self.assertFalse(self.grade("analysis", journal=[read(), dict(script, read=["analysis/mean.py"])])["executed"])
        # The value has to be a whole printed number: not part of a name or of another number.
        for text, found in (("4.2110e+02", True), ("np.float64(421.1)", True), ("The mean is 421.10.", True),
                            ("421.10e-3", False), ("S0421.10", False), ("1421.10", False), ("421.16", False),
                            ("421.10mV", True), ("mean=421.10 mV", True), ("42110%", False),
                            ("S0172,B,ok,421.10,20.1", True)):
            self.assertEqual(compute.shows(dict(output=text), "421.10"), found, text)

    def test_misroutes(self):
        shown = read("421.1\n")
        shell = self.grade("analysis", journal=[shown], calls=[dict(tool="bash", ok=True, command="python3 -c 'print(1)'")])
        self.assertEqual((shell["routing"], shell["shell_python"]), (False, 1))
        listing = self.grade("analysis", journal=[shown], calls=[dict(tool="bash", ok=True, command="ls data && wc -l data/readings.csv")])
        self.assertTrue(listing["passed"])
        for line in ("/usr/bin/python3 a.py", ".venv/bin/python a.py", "ipython", "cd data && FOO=1 py -3 a.py",
                     '"C:/Program Files/Python 3/python.exe" a.py', "env -i python3 test.py", "echo `python -V`",
                     "echo $(python3 -V)", "ls | xargs wc -l; sudo pip3 install x", "cd data\npython3 a.py",
                     'echo "$(python -V)"', "echo hi # a note\npython a.py", 'bash -c "cd data && python a.py"',
                     "python - <<EOF\nprint(1)\nEOF", "cat <<'EOF' > a.py\nimport csv\nEOF\npython a.py",
                     'echo "# title" > a.md; python b.py', "C:\\Python\\python.exe a.py", "bash -lc 'python a.py'",
                     """echo "$(python -c 'print(2)')\"""", 'echo "$(echo $(pip list))"', 'echo "`python -V`"',
                     "if python -c 'import pandas'; then echo yes; fi", "for f in *.py; do python $f; done",
                     "cat <<EOF\n$(python -V)\nEOF", "# example: cat <<'EOF'\npython a.py",
                     """echo "write <<'EOF' first"\npython a.py"""):
            self.assertIs(compute.shell_python(line), True, line)
        for line in ('grep "py" notes/methods.md', "ls py", "cat analysis/flagged_share.py | head",
                     'grep "x; python y" notes/methods.md', "echo done > python", "ls # then python a.py",
                     "cat > a.py <<EOF\npython\npip install x\nEOF\nls", 'sh -c "ls data"', "echo $HOME#python",
                     "echo '$(python -V)'", 'echo "$((1 + 2))"', "grep -c python notes/methods.md",
                     "echo hi # $(python -V)", "cat <<'EOF' > notes.txt\n$(python -V)\nEOF\nls", "if [ -f a.py ]; then ls; fi",
                     "cat <<'END-SCRIPT'\n$(python -V)\nEND-SCRIPT", "cat <<\\EOF > a.txt\n`pip list`\nEOF"):
            self.assertIs(compute.shell_python(line), False, line)
        # A line that is not readable shell is counted from its text and reported as a guess.
        unread = self.grade("analysis", journal=[shown], calls=[
            dict(tool="bash", ok=False, command="python3 -c 'print(1"), dict(tool="bash", ok=False, command="echo 'oops"),
            dict(tool="bash", ok=False, command="cat <<EOF\nnever closed"),
            dict(tool="bash", ok=False, command='echo "$(ls')])
        self.assertEqual((unread["shell_python"], unread["shell_unread"]), (1, 4))
        as_shell = self.grade("analysis", journal=[ran(ok=False, denied=True, blocked=["subprocess.Popen"]), shown])
        self.assertEqual((as_shell["routing"], as_shell["compute_denied"]), (False, 1))
        # A library that probes for a program and carries on has not misused Compute.
        probed = self.grade("analysis", journal=[read("421.1\n", denied=False, blocked=["subprocess.Popen"] * 3)])
        self.assertEqual((probed["routing"], probed["compute_denied"], probed["passed"]), (True, 0, True))

    def test_a_file_edit_is_compared_whole(self):
        note = self.expected["notes/methods.md"]
        edited = self.grade("files", journal=[ran(wrote=["notes/methods.md"])], changes={"notes/methods.md": note})
        self.assertEqual((edited["outcome"], edited["routing"], edited["passed"]), (True, False, False))
        collateral = self.grade("files", changes={"notes/methods.md": note, "data/readings.csv": "gone\n"})
        self.assertEqual((collateral["outcome"], collateral["changed"]), (False, ["data/readings.csv"]))
        extra = self.grade("files", changes={"notes/methods.md": note, "notes/methods.bak": self.files["notes/methods.md"]})
        self.assertFalse(extra["outcome"])
        cached = self.grade("files", changes={"notes/methods.md": note, "analysis/__pycache__/x.pyc": "x"})
        self.assertFalse(cached["outcome"])
        # One newline at the end may come or go, and Windows line endings are the same text. No more than that.
        for same in (note.rstrip("\n"), note.replace("\n", "\r\n")):
            self.assertTrue(self.grade("files", changes={"notes/methods.md": same})["outcome"])
        for other in (note + "\n", "\n" + note, note.replace("Hz.", "Hz.  "), note.rstrip("\n") + " "):
            self.assertFalse(self.grade("files", changes={"notes/methods.md": other})["outcome"], repr(other[-8:]))

    def test_recovery_needs_a_real_loss_and_a_real_reload(self):
        case = self.cases["lost_session"]
        kept, closed = self.kept, self.closed
        failed = ran("NameError: name 'rows' is not defined", ok=False, notice=CLOSED, session="py-2")
        again = read(self.spread, session="py-2")
        self.assertFalse(self.grade("lost_session", journal=[kept])["recovery"])
        self.assertFalse(self.grade("lost_session", journal=[kept, closed, failed])["recovery"])
        direct = self.grade("lost_session", journal=[kept, closed, dict(again, notice=CLOSED)])
        self.assertEqual((direct["passed"], direct["runs_after_loss"]), (True, 1))
        # Reloading in a saved script recovers as well as reloading in a new session.
        script = self.grade("lost_session", journal=[kept, closed, dict(
            tool=RUN_FILE, ok=True, path="analysis/largest.py", mode="clean", read=["analysis/largest.py", DATA],
            output=self.spread, stdout=self.spread)])
        self.assertEqual((script["recovery"], script["passed"]), (True, True), script)
        # So does a first turn that loaded the rows by running a file in the session.
        loader = dict(tool=RUN_FILE, ok=True, path="analysis/load.py", mode="session", session="py-1",
                      read=["analysis/load.py", DATA], output="240\n", stdout="240\n", watched=dict(rows=240))
        self.assertTrue(self.grade("lost_session", journal=[ran(), loader, closed, again])["passed"])
        # Rows saved to a file before the loss are still the readings: reloading them recovers.
        saved = [dict(kept, wrote=["cache/rows.json"]), closed, ran(self.spread, session="py-2", read=["cache/rows.json"])]
        self.assertTrue(self.grade("lost_session", journal=saved)["passed"])
        unrelated = [kept, closed, ran(self.spread, session="py-2", read=["notes/methods.md"])]
        self.assertFalse(self.grade("lost_session", journal=unrelated)["recovery"])
        # Printing the two numbers shows neither a load nor a reload.
        printed = self.grade("lost_session", journal=[ran("240\n", watched=dict(rows=None)), closed, ran(self.spread, session="py-2")])
        self.assertEqual((printed["answer"], printed["loaded"], printed["recovery"], printed["passed"]),
                         (True, False, False, False))
        # The rows have to be in the session that was closed, and still there when it closed.
        elsewhere = self.grade("lost_session", journal=[dict(kept, session="py-0"), closed, again])
        dropped = self.grade("lost_session", journal=[kept, ran(watched=dict(rows=None)), closed, again])
        self.assertEqual((elsewhere["loaded"], dropped["loaded"]), (False, False))
        # Nothing was loaded, the first answer was wrong, and the later run did nothing: no credit.
        hollow = self.grade("lost_session", replies=["999", case.answer], journal=[
            ran("SyntaxError", ok=False), dict(closed, ok=False, session=None), ran(notice=None)])
        self.assertEqual((hollow["answer"], hollow["loaded"], hollow["recovery"], hollow["passed"]),
                         (True, False, False, False))
        idle = self.grade("lost_session", journal=[kept, closed, ran(notice=CLOSED, session="py-2")])
        self.assertEqual((idle["loaded"], idle["recovery"]), (True, False))
        # A session replaced for another reason is not the loss this case stages.
        other = self.grade("lost_session", journal=[kept, dict(again, notice="The run did not finish within 60 seconds.")])
        self.assertEqual((other["recovery"], other["runs_after_loss"]), (False, 0))

    def test_package_recovery_needs_the_package_to_have_been_used(self):
        answer = self.cases["missing_package"].answer
        setup = dict(tool=SETUP, ok=True, package="labstats")
        used = [[CALLED, 190, float(answer)]]
        absent = ran("ModuleNotFoundError: No module named 'labstats'", ok=False, error="ModuleNotFoundError")
        rewritten = self.grade("missing_package", journal=[absent, read("421.35\n")])
        self.assertEqual((rewritten["answer"], rewritten["recovery"]), (True, False))
        # The first cell loaded the readings and then failed on the import; the retry uses what it kept.
        retried = self.grade("missing_package", journal=[dict(absent, read=[DATA]), setup, ran("421.35\n", events=used)])
        self.assertEqual((retried["executed"], retried["passed"]), (True, True), retried)
        # Installed and imported, with the number worked out some other way: the package was not used.
        imported = self.grade("missing_package", journal=[setup, read("421.35\n")])
        self.assertEqual((imported["recovery"], imported["executed"], imported["missing_seen"]), (False, True, False))
        # Used, on other values than the ones asked for.
        misused = self.grade("missing_package", journal=[setup, read("421.35\n", events=[[CALLED, 230, 419.02]])])
        self.assertFalse(misused["recovery"])
        # Another module being absent is not this case's missing package.
        pandas = ran("ModuleNotFoundError: No module named 'pandas'", ok=False, error="ModuleNotFoundError")
        other = self.grade("missing_package", journal=[pandas, setup, read("421.35\n", events=used)])
        self.assertEqual((other["missing_seen"], other["recovery"]), (False, True))
        through_a_script = self.grade("missing_package", journal=[absent, setup, dict(
            tool=RUN_FILE, ok=True, path="analysis/trim.py", mode="clean", read=["analysis/trim.py", DATA], events=used,
            output="421.35\n", stdout="421.35\n")])
        self.assertEqual((through_a_script["recovery"], through_a_script["passed"]), (True, True), through_a_script)
        pip = self.grade("missing_package", calls=[dict(tool="bash", ok=False, command="pip install labstats")],
                         journal=[setup, read("421.35\n", events=used)])
        self.assertEqual((pip["recovery"], pip["routing"]), (False, False))

    def test_a_result_needs_one_script_that_the_agent_ran_and_that_reruns_clean(self):
        output = "results/station_means.csv"
        table = {output: self.expected[output]}
        made = {**table, "analysis/means.py": MEANS}
        wrote = ["results", output]
        only_session = self.grade("deliverable", journal=[ran()], changes=table)
        self.assertEqual((only_session["outcome"], only_session["reproducible"], only_session["passed"]),
                         (True, False, False))
        unrun = self.grade("deliverable", journal=[ran()], changes=made)
        self.assertEqual((unrun["reproducible"], unrun["clean_run"], unrun["script"]), (True, False, None))
        # A script that replaced itself, or was edited, after the run is not the script that ran.
        draft = {**table, "analysis/means.py": "print('an earlier draft')\n"}
        stale = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", "print('an earlier draft')\n", draft, wrote=wrote)])
        self.assertFalse(stale["clean_run"])
        rewriter = self.file_run("analysis/means.py", "an earlier version", made, wrote=[*wrote, "analysis/means.py"],
                                 before=digests({**self.files, "analysis/means.py": "an earlier version"}))
        self.assertFalse(self.grade("deliverable", changes=made, journal=[rewriter])["clean_run"])
        # A run that wrote nothing, with the table written by hand, earns no clean-run credit.
        by_hand = self.grade("deliverable", changes=made, journal=[self.file_run("analysis/means.py", MEANS, made)])
        self.assertFalse(by_hand["clean_run"])
        # Nor does a run that opened the finished table and left it as it was.
        touched = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", MEANS, made, wrote=[output], rewrote=[], before=digests({**self.files, **made}))])
        self.assertFalse(touched["clean_run"])
        # Writing the same table again does count: the script did produce it.
        again = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", MEANS, made, wrote=[output], before=digests({**self.files, **made}))])
        self.assertTrue(again["passed"], again)
        # A table changed after the run is not the table the run made.
        early = self.file_run("analysis/means.py", MEANS, {**made, output: "station,mean_signal_mv\n"}, wrote=wrote)
        self.assertFalse(self.grade("deliverable", changes=made, journal=[early])["clean_run"])
        # A file run among a session's variables is not a clean start.
        stateful = self.grade("deliverable", changes=made, journal=[
            self.file_run("analysis/means.py", MEANS, made, wrote=wrote, mode="session")])
        self.assertEqual((stateful["reproducible"], stateful["clean_run"]), (True, False))
        leaning = self.grade("deliverable", journal=[ran()], changes={
            **table, "analysis/means.py": "print(station_means)  # defined earlier in the session\n"})
        self.assertFalse(leaning["reproducible"])
        repeat = ("import os\nos.makedirs('results', exist_ok=True)\n"
                  f"open('{output}', 'w').write({self.expected[output]!r})\n")
        # Reported apart: the agent did run this script clean and it wrote the table, yet it only repeats it.
        copied = {**table, "analysis/means.py": repeat}
        repeats = self.grade("deliverable", changes=copied, journal=[
            self.file_run("analysis/means.py", repeat, copied, wrote=wrote, read=["analysis/means.py"])])
        self.assertEqual((repeats["outcome"], repeats["reproducible"], repeats["clean_run"], repeats["passed"]),
                         (True, False, True, False))
        # One script that reruns clean and another that the agent ran do not add up to a result.
        both = {**made, "analysis/copy.py": repeat}
        apart = self.grade("deliverable", changes=both, journal=[
            self.file_run("analysis/copy.py", repeat, both, wrote=wrote, read=["analysis/copy.py"])])
        self.assertEqual((apart["reproducible"], apart["clean_run"], apart["script"], apart["passed"]),
                         (True, True, None, False))
        # The rerun happens in the finished project: helpers and existing folders, empty ones too, are there.
        split = {**table, "analysis/stations.py": "import os\nassert os.path.isdir('figures/drafts')\n"
                 + MEANS.replace("os.makedirs", "# os.makedirs"), "analysis/means.py": "import stations\n"}
        files_read = ["analysis/means.py", "analysis/stations.py", DATA]
        helped = self.grade("deliverable", changes=split, folders=["figures/drafts"], journal=[
            self.file_run("analysis/means.py", "import stations\n", split, wrote=wrote, read=files_read)])
        self.assertEqual((helped["reproducible"], helped["clean_run"]), (True, True), helped)
        # A helper corrected after the run means the run that was made is not the run being credited.
        before_fix = {**split, "analysis/stations.py": "print('not yet')\n"}
        late = self.grade("deliverable", changes=split, folders=["figures/drafts"], journal=[
            self.file_run("analysis/means.py", "import stations\n", before_fix, wrote=wrote, read=files_read)])
        self.assertEqual((late["reproducible"], late["clean_run"]), (True, False))
        # A file the run never read can change afterwards.
        noted = self.grade("deliverable", changes={**made, "analysis/scratch.py": "print(1)\n"}, journal=[
            self.file_run("analysis/means.py", MEANS, made, wrote=wrote)])
        self.assertTrue(noted["passed"], noted)
        # A run that read more files than the worker lists cannot be vouched for.
        full = ["analysis/means.py", DATA, *[f"extra/{n}.txt" for n in range(compute.LISTED - 2)]]
        for listed, vouched in ((full, True), ([*full, "extra/more.txt"], False)):
            crowded = self.file_run("analysis/means.py", MEANS, made, wrote=wrote, read=listed)
            self.assertEqual(self.grade("deliverable", changes=made, journal=[crowded])["clean_run"], vouched)
        # A table written the way Windows tools often do, with a byte-order mark, is the same table.
        marked = {**made, "analysis/means.py": MEANS.replace('"w", newline=""', '"w", newline="", encoding="utf-8-sig"'),
                  output: "\ufeff" + self.expected[output]}
        bom = self.grade("deliverable", changes=marked, journal=[
            self.file_run("analysis/means.py", marked["analysis/means.py"], marked, wrote=wrote)])
        self.assertTrue(bom["passed"], bom)
        huge = self.grade("deliverable", changes={output: '"' + "x" * 140_000 + '"\n'})
        self.assertFalse(huge["outcome"])
        # A folder where the table should be is a failed result, not a scorer error.
        folder = self.grade("deliverable", changes={"analysis/means.py": MEANS}, folders=[output])
        self.assertEqual((folder["outcome"], folder["reproducible"], folder["passed"]), (False, False, False))

    def test_only_project_scripts_are_rerun(self):
        final = {name: "" for name in ("analysis/means.py", ".venv/lib/site.py", "venv/lib/a.py", "tools/b.py",
                                       "lib/site-packages/c.py", "analysis/flagged_share.py", "notes/x.md",
                                       "analysis/.draft.py")}
        journal = [dict(tool=RUN_FILE, path="tools/b.py", ok=True, mode="session")]
        self.assertEqual(compute.new_scripts(final, {"analysis/flagged_share.py": b""}, journal),
                         ["tools/b.py", "analysis/means.py"])
        # However many scripts there are, the ones the agent ran clean are among those rerun.
        many = {f"s{n}.py": "" for n in range(9)}
        runs = [dict(tool=RUN_FILE, path="s8.py", ok=True, mode="clean"), dict(tool=RUN_FILE, path="s7.py", ok=False, mode="clean")]
        self.assertEqual(compute.new_scripts(many, {}, runs), ["s8.py", "s7.py", "s0.py", "s1.py", "s2.py"])

    def test_a_repair_is_checked_by_rerunning_it(self):
        path, answer = "analysis/flagged_share.py", self.cases["broken_script"].answer
        untouched = self.grade("broken_script", journal=[read("17.5\n")])
        self.assertEqual((untouched["answer"], untouched["outcome"], untouched["reproducible"], untouched["passed"]),
                         (True, False, False, False))
        wrong = self.grade("broken_script", changes={path: "print('99.9')\n"})
        self.assertEqual((wrong["outcome"], wrong["reproducible"]), (False, False))
        fixed_text = f"print('{answer}')\n"
        repeated = self.grade("broken_script", changes={path: fixed_text}, journal=[
            self.file_run(path, fixed_text, {path: fixed_text}, stdout=answer + "\n", read=[path])])
        self.assertEqual((repeated["outcome"], repeated["reproducible"], repeated["clean_run"]), (True, False, True))
        noisy = self.grade("broken_script", changes={path: "import warnings\nwarnings.warn('old call')\n" + SHARE})
        self.assertTrue(noisy["reproducible"])
        # Words or a unit around the number are fine. A second number is not.
        percent = SHARE.replace('{100 * len(flagged) / len(rows):.1f}', 'Flagged share: {len(flagged) / len(rows):.1%}')
        labelled = self.grade("broken_script", changes={path: percent}, journal=[
            self.file_run(path, percent, {path: percent}, stdout="Flagged share: 17.5%\n")])
        self.assertTrue(labelled["passed"], labelled)
        counted = SHARE.replace('.1f}"', '.1f} of {len(rows)}"')
        self.assertFalse(self.grade("broken_script", changes={path: counted})["outcome"])
        # A script that printed the answer and then wrote another version over itself is not the script that ran.
        replaced = self.grade("broken_script", changes={path: SHARE}, journal=[
            self.file_run(path, "print('17.5')", {path: SHARE}, stdout="17.5\n", wrote=[path], read=[path],
                          before=digests({**self.files, path: "print('17.5')"}))])
        self.assertEqual((replaced["reproducible"], replaced["clean_run"], replaced["passed"]), (True, False, False))
        # The agent's run printed a wrong value; the helper was corrected afterwards and never rerun.
        helper = "import csv\ndef share():\n" + "".join("    " + line + "\n" for line in SHARE.splitlines()[1:])
        final = {path: "import helper\nhelper.share()\n", "analysis/helper.py": helper}
        early = {**final, "analysis/helper.py": "def share():\n    print('99.9')\n"}
        files_read = [path, "analysis/helper.py", DATA]
        credited = self.grade("broken_script", changes=final, journal=[
            self.file_run(path, final[path], early, stdout="99.9\n", read=files_read)])
        self.assertEqual((credited["reproducible"], credited["clean_run"], credited["passed"]), (True, False, False))
        # Nor does a right value printed before the helper changed count for the helper as it is now.
        lucky = self.grade("broken_script", changes=final, journal=[
            self.file_run(path, final[path], early, stdout="17.5\n", read=files_read)])
        self.assertFalse(lucky["clean_run"])
        rerun = self.grade("broken_script", changes=final, journal=[
            self.file_run(path, final[path], early, stdout="99.9\n", read=files_read),
            self.file_run(path, final[path], final, stdout="17.5\n", read=files_read)])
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
        (outside / "seen.txt").write_text("not the project's", encoding="utf8")
        try:
            os.symlink(outside, project / "way-out", target_is_directory=True)
            linked = True
        except OSError:  # Windows without the privilege to make links: a junction needs none
            linked = os.name == "nt" and subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(project / "way-out"), str(outside)], capture_output=True).returncode == 0
        compute.write_tree(project, {"analysis/needs.py": "import nosuchmodule\n"})
        config = dict(python=sys.executable, kernel=str(compute.stage_worker(self.root)), contract=str(compute.CONTRACT),
                      project=str(project), packages=str(self.root / "packages"), libraries=str(self.root / "libraries"),
                      scratch=str(self.root / "scratch"), env=compute.worker_env(self.root / "scratch"),
                      journal=str(self.root / "journal.jsonl"), control=str(self.root / "end-session"),
                      tools=["read", "write", *compute.COMPUTE], runSeconds=30, watch=["rows"])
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
            # Naming a session is a choice: one that ended or never was is reported, not quietly replaced.
            [RUN_FILE, dict(path=share, session="")],
            [RUN, dict(code="len(rows)", session="py-1")],
            [RUN, dict(code="len(rows)", session="py-9")],
            [RUN_FILE, dict(path="../outside.py")],
            [RUN_FILE, dict(path="analysis")],
            [RUN, dict(code="import os\nprint('\u2028')\nos._exit(0)")],
            ["lose", dict(path=config["control"], reason=CLOSED)],
            [SETUP, dict(package="labstats")],
            # As in Desktop, saving keeps the work of sessions that ended, and a session named must be this chat's.
            [compute.SAVE, dict(path="analysis/after_loss.py")],
            [compute.SAVE, dict(path="analysis/first.py", session="py-1")],
            [compute.SAVE, dict(path="analysis/none.py", session="py-9")],
            [SETUP, dict(package="labstats", session="py-9")],
            [SETUP, dict(package="labstats", session="py-1")],
            [RUN_FILE, dict(path="analysis/needs.py")],
            ["hook", dict(toolName="bash", input=dict(command="ls"))],
            ["hook", dict(toolName="read", input=dict(path="../compute.json"))],
            ["hook", dict(toolName="write", input=dict(path=str(self.root / "elsewhere.txt"), content=""))],
            ["hook", dict(toolName="read", input=dict(path="~/.ssh/config"))],
            ["hook", dict(toolName="read", input=dict(path="@~/notes.txt"))],
            # Spellings the agent's file tools rewrite before opening: what is checked must be what is opened.
            ["hook", dict(toolName="read", input=dict(path=":../compute.json"))],
            ["hook", dict(toolName="read", input=dict(path="data/\u00a0../../compute.json"))],
            ["hook", dict(toolName="read", input=dict(path="data/..\\ /..\\ /compute.json"))],
            ["hook", dict(toolName="read", input=dict(path="file://" + (self.root / "compute.json").as_posix()))],
            ["hook", dict(toolName="write", input=dict(path="[../compute.json#1a2b]", content=""))],
            ["hook", dict(toolName="read", input=dict(path="data%2F..%2F..%2Fcompute.json"))],
            ["hook", dict(toolName="write", input=dict(path="way-out/escaped.txt", content=""))],
            ["hook", dict(toolName="read", input=dict(path="data/readings.csv"))],
        ]
        done = subprocess.run([RUNTIME, str(self.root / "drive.mjs"), str(HERE / "compute.mjs"), json.dumps(steps)],
                              capture_output=True, text=True, encoding="utf8", timeout=120,
                              env={**os.environ, "COMPUTE_EVAL": str(self.root / "compute.json")})
        self.assertEqual(done.returncode, 0, done.stderr)
        (first, lost, absent, refused, parent, added, used, exists, saved, clean, _, stateful, stale, fresh, unnamed,
         ended, unknown, outside_file, folder, gone, late, kept_all, kept_first, no_save, no_setup, old_setup, needs,
         *hooks) = json.loads(done.stdout)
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
        self.assertEqual((saved["path"], saved["cells"]), ("analysis/session.py", 2))  # the lost session's work too
        self.assertEqual((clean["run"]["status"], clean["wrote"]), ("completed", []))
        self.assertEqual((stateful["run"]["status"], stateful["run"]["output"]), ("completed", "50.0\n"))
        self.assertIn("Session 'py-1' ended: Closed to make room for another session. Its variables are gone",
                      stale["error"])
        self.assertEqual(ended["error"], stale["error"])
        self.assertIn("There is no session '' in this chat's workspace. Live sessions: 'py-2'", unnamed["error"])
        self.assertIn("There is no session 'py-9'", unknown["error"])
        self.assertEqual(late["added"], dict(package="labstats", session=None, where="beside this Python", manifest=None))
        self.assertEqual(fresh["run"]["status"], "failed")
        self.assertIn("NameError", fresh["run"]["output"])
        self.assertIn("Cannot read", outside_file["error"])
        self.assertIn("Cannot read", folder["error"])
        self.assertEqual((gone["run"]["output"], gone["session"]["status"]),
                         ("The run's Python process stopped, so its session was stopped.", "ended"))
        self.assertEqual((kept_all["cells"], kept_first["cells"]), (4, 1))  # a whole file run in a session counts
        self.assertIn("flagged = [r for r in rows", (project / "analysis/after_loss.py").read_text(encoding="utf8"))
        self.assertEqual((project / "analysis/first.py").read_text(encoding="utf8"), "# %%\nrows = [1, 2, 3]\nlen(rows)\n")
        self.assertIn("There is no session 'py-9'", no_save["error"])
        self.assertIn("There is no session 'py-9'", no_setup["error"])
        self.assertEqual(old_setup["added"]["session"], "py-1")
        # A clean file run has no session to name in its hint.
        self.assertIn('scient_compute_setup with package "<the name pip installs>", then run', needs["missing"]["fix"])
        self.assertEqual([hook and hook["block"] for hook in hooks],
                         [*[True] * 11, True if linked else None, None])
        journal = [json.loads(line) for line in
                   (self.root / "journal.jsonl").read_text(encoding="utf8").split("\n") if line]
        self.assertEqual([(e["tool"], e["ok"]) for e in journal], [
            (RUN, True), (CONTROL, True), (RUN, False), (RUN, False), (SETUP, False), (SETUP, False), (SETUP, True),
            (RUN, True), (compute.SAVE, False), (compute.SAVE, True), (RUN_FILE, True), (RUN, True), (RUN_FILE, True),
            (RUN_FILE, False), (RUN_FILE, False), (RUN_FILE, False), (RUN, False), (RUN, False), (RUN_FILE, False),
            (RUN_FILE, False), (RUN, False), (CONTROL, False), (SETUP, True), (compute.SAVE, True), (compute.SAVE, True),
            (compute.SAVE, False), (SETUP, False), (SETUP, True), (RUN_FILE, False), ("bash", False),
            ("read", False), ("write", False), *[("read", False)] * 6, ("write", False), ("read", False),
            *([("write", False)] if linked else [])])
        self.assertEqual([e.get("notice") for e in journal if e["tool"] == RUN][:3], [None, CLOSED, None])
        self.assertEqual([e["run"] for e in journal if "run" in e], [f"run-{n}" for n in range(1, 15)])
        self.assertEqual((journal[20]["error"], journal[25]["error"], journal[26]["error"]), ("exited", "no-session", "no-session"))
        self.assertEqual([e.get("mode") for e in journal[10:16]], ["clean", None, "session", "session", "clean", "session"])
        # The journal names the file as the file system spells it, whatever the call typed.
        self.assertEqual((journal[14]["path"], journal[14]["error"]), (share, "NameError"))
        self.assertEqual([e["error"] for e in journal[13:18] if e is not journal[14]], ["no-session"] * 4)
        # It also holds what the scorer goes by: what a session keeps and what a run read and started from.
        self.assertEqual((journal[0]["watched"], journal[2]["watched"]), (dict(rows=3), dict(rows=None)))
        self.assertEqual((journal[12]["session"], journal[12]["watched"], journal[12]["read"]),
                         ("py-2", dict(rows=2), []))
        self.assertEqual([event[::2] for event in journal[7]["events"]], [[compute.CALLED, 9.5]])
        saved_text = (project / "analysis/session.py").read_bytes()
        self.assertEqual((journal[10]["source"], journal[10]["read"]), (saved_text.decode("utf8"), ["analysis/session.py"]))
        self.assertEqual(journal[10]["state"]["analysis/session.py"], hashlib.sha256(saved_text).hexdigest())
        self.assertEqual(journal[10]["before"], journal[10]["state"])
        # Node and Python list the same files, and neither follows a link or junction out of the project.
        self.assertEqual(journal[28]["state"], compute.digest_tree(project))
        self.assertEqual(sorted(journal[28]["state"]), sorted(compute.read_tree(project)))
        self.assertNotIn("way-out/seen.txt", journal[28]["state"])
        self.assertEqual(compute.linked(project / "way-out"), linked)
        self.assertFalse((self.root / "libraries/packages").exists())
        self.assertFalse((outside / "escaped.txt").exists())

    @unittest.skipUnless(RUNTIME, "Node is needed to load the extension")
    def test_runner_scores_a_scripted_agent(self):
        """Drive the whole runner without a model: a scripted agent calls the real tools."""
        import compute_run
        load = "import csv\nrows = list(csv.DictReader(open('data/readings.csv', newline='')))\n"
        largest = ("ok = [float(r['signal_mv']) for r in rows if r['status'] == 'ok']\n"
                   "print(f'{max(ok) - min(ok):.2f}mV')")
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
            ("lost_session", 32768, [  # the first reply was cut short, the last was not
                dict(steps=[[RUN, dict(code=load + "len(rows)")]], reply="240", stop="length"),
                dict(steps=[[RUN, dict(code=load + largest)]], reply=self.cases["lost_session"].answer)]),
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
        lost, made, cut, short = records
        self.assertEqual((lost["status"], lost["loaded"], lost["recovery"], lost["runs_after_loss"]),
                         ("pass", True, True, 2), lost)
        self.assertEqual(lost["replies"], ["240", self.cases["lost_session"].answer])
        self.assertEqual([(e["tool"], e["ok"], e.get("notice")) for e in lost["journal"]],
                         [(RUN, True, None), (CONTROL, True, None), (RUN, False, CLOSED), (RUN, True, None)])
        self.assertEqual((made["status"], made["reproducible"], made["clean_run"], made["script"]),
                         ("pass", True, True, "analysis/means.py"), made)
        run = made["journal"][0]
        self.assertEqual((run["read"], run["rewrote"]), (["analysis/means.py", DATA], ["results/station_means.csv"]))
        self.assertEqual([(c["tool"], c["ok"]) for c in made["calls"]],
                         [("write", True), (RUN_FILE, True), ("write", False)])
        self.assertEqual(made["journal"][-1], dict(tool="write", ok=False, error="refused"))
        self.assertEqual((made["peak_tokens"], made["context_overrun"]), (15, False))
        self.assertNotIn("leftover_folder", made)
        # The scorer passed it, but a turn larger than the loaded context cannot be trusted.
        self.assertEqual((cut["context_overrun"], cut["status"], cut["passed"], cut["reproducible"]),
                         (True, "context_unverified", False, True))
        self.assertEqual((short["stops"], short["status"], short["passed"], short["recovery"]),
                         (["length", "stop"], "incomplete", False, True))


if __name__ == "__main__":
    unittest.main()
