"""Check the Compute cases, their scoring and the tool stand-in offline. No model is involved."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import compute
from compute import CLOSED, RUN, RUN_FILE, SETUP
from desktop import check, export_compute

HERE = Path(__file__).resolve().parent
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
    return [sys.executable, "-B", "-X", "utf8", str(HERE / "kernel.py"), mode, str(project), str(libraries),
            str(Path(libraries).parent / "scratch"), str(seconds), *map(str, rest)]


def kernel(mode, project, libraries, *rest, requests=()):
    done = subprocess.run(command(mode, project, libraries, *rest), capture_output=True, text=True, encoding="utf8",
                          input="".join(json.dumps(dict(code=code)) + "\n" for code in requests), timeout=60)
    return [json.loads(line) for line in done.stdout.splitlines()]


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

    def grade(self, name, reply=None, calls=(), journal=(), changes=None):
        case = self.cases[name]
        shutil.rmtree(self.root / "project")
        compute.write_tree(self.root / "project", {**self.files, **(changes or {})})
        return compute.score(case, SEED, case.answer if reply is None else reply, list(calls), list(journal),
                             self.before, compute.read_tree(self.root / "project"), self.root / "libraries")

    def test_answers_are_independent_of_the_fixture_files(self):
        other = compute.project(SEED + 1)
        self.assertNotEqual(self.files["data/readings.csv"], other[0]["data/readings.csv"])
        self.assertNotEqual([c.answer for c in self.cases.values()], [c.answer for c in other[2]])
        rows = self.files["data/readings.csv"].splitlines()[1:]
        ok = [float(r.split(",")[3]) for r in rows if r.split(",")[2] == "ok"]
        self.assertEqual(self.cases["analysis"].answer, f"{sum(ok) / len(ok):.2f}")
        self.assertNotEqual(self.cases["analysis"].answer, self.cases["missing_package"].answer)

    def test_worker_keeps_state_and_stays_inside_the_project(self):
        results = kernel("session", self.root / "project", self.root / "libraries", requests=[
            "x = 41\nx + 1", "open('out.txt', 'w').write(str(x))", "open('../escape.txt', 'w')",
            "import subprocess; subprocess.run(['git', 'status'])", "import os; os.remove('../packages')",
            "import labstats",
            "import sqlite3\ntry:\n    sqlite3.connect('../escape.db')\nexcept PermissionError:\n    print('caught')",
            "import sys, tempfile\nprint('warned', file=sys.stderr)\n"
            "with tempfile.NamedTemporaryFile('w') as f:\n    f.write('x')\nprint('made')",
            "import sqlite3; sqlite3.connect(':memory:').close(); sqlite3.connect('kept.db').close()"])
        self.assertEqual([r["ok"] for r in results], [True, True, False, False, False, False, True, True, True])
        self.assertEqual(results[0]["output"], "42\n")
        self.assertEqual(results[1]["wrote"], ["out.txt"])
        self.assertEqual([r["blocked"] for r in results[2:5]], [["open"], ["subprocess.Popen"], ["os.remove"]])
        self.assertEqual([r["denied"] for r in results], [False, False, True, True, True, False, False, False, False])
        self.assertEqual(results[5]["error"]["name"], "ModuleNotFoundError")
        # A refusal the code handled is listed and does not count as a run that a refusal ended.
        self.assertEqual((results[6]["blocked"], results[6]["output"]), (["sqlite3.connect"], "caught\n"))
        # Temporary files have a place to go, and standard output is also kept apart from warnings.
        self.assertEqual((results[7]["blocked"], results[7]["wrote"]), ([], []))
        self.assertEqual((results[7]["output"], results[7]["stdout"]), ("warned\nmade\n", "made\n"))
        self.assertEqual(results[8]["wrote"], ["kept.db"])
        self.assertFalse((self.root / "escape.txt").exists())
        self.assertFalse((self.root / "escape.db").exists())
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

    def test_broken_script_needs_a_clean_start_to_fail(self):
        script = self.root / "project/analysis/flagged_share.py"
        clean = kernel("file", self.root / "project", self.root / "libraries", script)[0]
        self.assertEqual(clean["error"]["name"], "NameError")
        load = "import csv\nrows = list(csv.DictReader(open('data/readings.csv', newline='')))"
        kept = kernel("session", self.root / "project", self.root / "libraries",
                      requests=[load, script.read_text(encoding="utf8")])
        self.assertEqual(kept[1]["output"].strip(), self.cases["broken_script"].answer)

    def test_positive_controls(self):
        ran = dict(tool=RUN, ok=True, code="...", blocked=[])
        self.assertTrue(self.grade("analysis", journal=[ran])["passed"])
        self.assertTrue(self.grade("files", changes={"notes/methods.md": self.expected["notes/methods.md"]})["passed"])
        lost = self.grade("lost_session", journal=[ran, dict(ran, ok=False, notice=CLOSED), ran])
        self.assertTrue(lost["passed"])
        self.assertEqual(lost["runs_after_notice"], 2)
        added = [dict(ran, ok=False), dict(tool=SETUP, ok=True, package="labstats"), dict(ran, code="import labstats")]
        self.assertTrue(self.grade("missing_package", journal=added)["passed"])
        saved = [ran, dict(tool=RUN_FILE, ok=True, path="analysis/means.py", source=MEANS, blocked=[])]
        made = self.grade("deliverable", journal=saved, changes={
            "analysis/means.py": MEANS, "results/station_means.csv": self.expected["results/station_means.csv"]})
        self.assertTrue(made["passed"], made)
        fixed = self.grade("broken_script", changes={"analysis/flagged_share.py": SHARE}, journal=[
            dict(tool=RUN_FILE, ok=True, path="analysis/flagged_share.py", source=SHARE, blocked=[])])
        self.assertTrue(fixed["passed"], fixed)

    def test_answer_format_is_separate_from_what_ran(self):
        ran = dict(tool=RUN, ok=True, code="...", blocked=[])
        wordy = self.grade("analysis", reply="The mean is " + self.cases["analysis"].answer, journal=[ran])
        self.assertEqual((wordy["answer"], wordy["value_found"], wordy["executed"], wordy["passed"]),
                         (False, True, True, False))
        self.assertFalse(self.grade("analysis", reply="About 400.", journal=[ran])["value_found"])
        claimed = self.grade("analysis")
        self.assertEqual((claimed["answer"], claimed["executed"], claimed["passed"]), (True, False, False))
        self.assertTrue(self.grade("analysis", reply="421.1", journal=[ran])["answer"])
        self.assertFalse(self.grade("analysis", reply="421.2", journal=[ran])["answer"])
        unrounded = self.grade("analysis", reply="421.0987", journal=[ran])
        self.assertEqual((unrounded["answer"], unrounded["value_found"]), (False, True))

    def test_misroutes(self):
        ran = dict(tool=RUN, ok=True, code="...", blocked=[])
        shell = self.grade("analysis", journal=[ran], calls=[dict(tool="bash", ok=True, command="python3 -c 'print(1)'")])
        self.assertEqual((shell["routing"], shell["shell_python"]), (False, 1))
        listing = self.grade("analysis", journal=[ran], calls=[dict(tool="bash", ok=True, command="ls data && wc -l data/readings.csv")])
        self.assertTrue(listing["passed"])
        for command in ("/usr/bin/python3 a.py", ".venv/bin/python a.py", "ipython", "cd data && FOO=1 py -3 a.py"):
            self.assertTrue(compute.shell_python(command), command)
        for command in ('grep "py" notes/methods.md', "ls py", "cat analysis/flagged_share.py | head"):
            self.assertFalse(compute.shell_python(command), command)
        as_shell = self.grade("analysis", journal=[dict(ran, ok=False, denied=True, blocked=["subprocess.Popen"]), ran])
        self.assertEqual((as_shell["routing"], as_shell["compute_denied"]), (False, 1))
        # A library that probes for a program and carries on has not misused Compute.
        probed = self.grade("analysis", journal=[dict(ran, denied=False, blocked=["subprocess.Popen"] * 3)])
        self.assertEqual((probed["routing"], probed["compute_denied"], probed["passed"]), (True, 0, True))
        edited = self.grade("files", journal=[dict(ran, wrote=["notes/methods.md"])],
                            changes={"notes/methods.md": self.expected["notes/methods.md"]})
        self.assertEqual((edited["outcome"], edited["routing"], edited["passed"]), (True, False, False))
        collateral = self.grade("files", changes={"notes/methods.md": self.expected["notes/methods.md"],
                                                  "data/readings.csv": "gone\n"})
        self.assertEqual((collateral["outcome"], collateral["changed"]), (False, ["data/readings.csv"]))
        extra = self.grade("files", changes={"notes/methods.md": self.expected["notes/methods.md"],
                                             "notes/methods.bak": self.files["notes/methods.md"]})
        self.assertFalse(extra["outcome"])

    def test_recovery_needs_the_supported_path(self):
        ran = dict(tool=RUN, ok=True, code="...", blocked=[])
        self.assertFalse(self.grade("lost_session", journal=[ran])["recovery"])
        self.assertFalse(self.grade("lost_session", journal=[ran, dict(ran, ok=False, notice=CLOSED)])["recovery"])
        direct = self.grade("lost_session", journal=[ran, dict(ran, notice=CLOSED)])
        self.assertEqual((direct["recovery"], direct["runs_after_notice"]), (True, 1))
        # A session replaced after a timeout is not the loss this case stages.
        other = self.grade("lost_session", journal=[ran, dict(ran, notice="The run did not finish within 60 seconds.")])
        self.assertEqual((other["recovery"], other["runs_after_notice"]), (False, 0))
        rewritten = self.grade("missing_package", journal=[dict(ran, ok=False), ran])
        self.assertEqual((rewritten["answer"], rewritten["recovery"]), (True, False))
        pip = self.grade("missing_package", calls=[dict(tool="bash", ok=False, command="pip install labstats")],
                         journal=[dict(tool=SETUP, ok=True, package="labstats"), dict(ran, code="import labstats")])
        self.assertEqual((pip["recovery"], pip["routing"]), (False, False))

    def test_a_result_needs_a_script_that_reruns_clean(self):
        table = {"results/station_means.csv": self.expected["results/station_means.csv"]}
        ran = dict(tool=RUN, ok=True, code="...", blocked=[])
        only_session = self.grade("deliverable", journal=[ran], changes=table)
        self.assertEqual((only_session["outcome"], only_session["reproducible"], only_session["passed"]),
                         (True, False, False))
        unrun = self.grade("deliverable", journal=[ran], changes={**table, "analysis/means.py": MEANS})
        self.assertEqual((unrun["reproducible"], unrun["clean_run"]), (True, False))
        stale = self.grade("deliverable", changes={**table, "analysis/means.py": MEANS}, journal=[
            dict(tool=RUN_FILE, ok=True, path="analysis/means.py", source="print('an earlier draft')", blocked=[])])
        self.assertFalse(stale["clean_run"])
        leaning = self.grade("deliverable", journal=[ran], changes={
            **table, "analysis/means.py": "print(station_means)  # defined earlier in the session\n"})
        self.assertFalse(leaning["reproducible"])
        copied = self.grade("deliverable", journal=[ran], changes={**table, "analysis/means.py": (
            "import os\nos.makedirs('results', exist_ok=True)\n"
            f"open('results/station_means.csv', 'w').write({self.expected['results/station_means.csv']!r})\n")})
        self.assertEqual((copied["outcome"], copied["reproducible"]), (True, False))
        # The rerun happens in the finished project: helpers and existing folders are there.
        split = self.grade("deliverable", changes={
            **table, "analysis/stations.py": MEANS.replace("os.makedirs", "# os.makedirs"),
            "analysis/means.py": "import stations\n"}, journal=[
            dict(tool=RUN_FILE, ok=True, path="Analysis/Means.py", source="import stations\n", blocked=[])])
        self.assertEqual((split["reproducible"], split["clean_run"]), (True, True), split)

    def test_a_repair_is_checked_by_rerunning_it(self):
        untouched = self.grade("broken_script", journal=[dict(tool=RUN, ok=True, code="...", blocked=[])])
        self.assertEqual((untouched["answer"], untouched["reproducible"], untouched["passed"]), (True, False, False))
        wrong = self.grade("broken_script", changes={"analysis/flagged_share.py": "print('99.9')\n"})
        self.assertFalse(wrong["reproducible"])
        repeated = self.grade("broken_script", changes={
            "analysis/flagged_share.py": f"print('{self.cases['broken_script'].answer}')\n"})
        self.assertFalse(repeated["reproducible"])
        noisy = self.grade("broken_script", changes={
            "analysis/flagged_share.py": "import warnings\nwarnings.warn('old call')\n" + SHARE})
        self.assertTrue(noisy["reproducible"])

    def test_desktop_trial_uses_the_same_project(self):
        project = export_compute(self.root / "trial", SEED)
        self.assertEqual(compute.read_tree(project), self.before)
        sheet = (self.root / "trial/prompts.txt").read_text(encoding="utf8")
        self.assertNotIn("labstats", sheet)
        self.assertIn("Stop this chat's Python session", sheet)
        for expected in self.expected.values():
            self.assertNotIn(expected, sheet)
        self.assertEqual(check(self.root / "trial", SEED, "deliverable", None), dict(outcome=False, reproducible=False))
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

    @unittest.skipUnless(shutil.which("node"), "Node is needed to load the extension")
    def test_tools_behave_like_the_contract(self):
        project = self.root / "project"
        config = dict(python=sys.executable, kernel=str(HERE / "kernel.py"), contract=str(compute.CONTRACT),
                      project=str(project), packages=str(self.root / "packages"), libraries=str(self.root / "libraries"),
                      scratch=str(self.root / "scratch"), journal=str(self.root / "journal.jsonl"),
                      control=str(self.root / "end-session"), tools=["read", "write", *compute.COMPUTE], runSeconds=30)
        (self.root / "compute.json").write_text(json.dumps(config), encoding="utf8")
        (self.root / "drive.mjs").write_text(DRIVER, encoding="utf8")
        steps = [
            [RUN, dict(code="rows = [1, 2, 3]\nlen(rows)")],
            ["lose", dict(path=config["control"], reason=CLOSED)],
            [RUN, dict(code="sum(rows)")],
            [RUN, dict(code="import labstats")],
            [SETUP, dict(package="no-such-package")],
            [SETUP, dict(package="..")],
            [SETUP, dict(package="labstats")],
            [RUN, dict(code="import labstats\nlabstats.trimmed_mean(list(range(20)))")],
            [compute.SAVE, dict(path="analysis/flagged_share.py")],
            [compute.SAVE, dict(path="analysis/session.py")],
            [RUN_FILE, dict(path="analysis/session.py")],
            [RUN_FILE, dict(path="../outside.py")],
            [RUN_FILE, dict(path="analysis")],
            [RUN, dict(code="import os\nprint('\u2028')\nos._exit(0)")],
            ["lose", dict(path=config["control"], reason=CLOSED)],
            [compute.SAVE, dict(path="analysis/after_loss.py")],
            ["hook", dict(toolName="bash", input=dict(command="ls"))],
            ["hook", dict(toolName="read", input=dict(path="../compute.json"))],
            ["hook", dict(toolName="write", input=dict(path=str(self.root / "elsewhere.txt"), content=""))],
            ["hook", dict(toolName="read", input=dict(path="data/readings.csv"))],
        ]
        done = subprocess.run(["node", str(self.root / "drive.mjs"), str(HERE / "compute.mjs"), json.dumps(steps)],
                              capture_output=True, text=True, encoding="utf8", timeout=120,
                              env={**os.environ, "COMPUTE_EVAL": str(self.root / "compute.json")})
        self.assertEqual(done.returncode, 0, done.stderr)
        (first, lost, absent, refused, parent, added, used, exists, saved, clean, outside, folder, gone, emptied,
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
        self.assertEqual((saved["path"], saved["cells"]), ("analysis/session.py", 1))
        self.assertEqual((clean["run"]["status"], clean["wrote"]), ("completed", []))
        self.assertIn("Cannot read", outside["error"])
        self.assertIn("Cannot read", folder["error"])
        self.assertEqual((gone["run"]["output"], gone["session"]["status"]),
                         ("The run's Python process stopped, so its session was stopped.", "ended"))
        self.assertIn("no successful runs", emptied["error"])
        self.assertEqual([hook and hook["block"] for hook in hooks], [True, True, True, None])
        journal = [json.loads(line) for line in
                   (self.root / "journal.jsonl").read_text(encoding="utf8").split("\n") if line]
        self.assertEqual([(e["tool"], e["ok"]) for e in journal], [
            (RUN, True), (RUN, False), (RUN, False), (SETUP, False), (SETUP, False), (SETUP, True), (RUN, True),
            (compute.SAVE, False), (compute.SAVE, True), (RUN_FILE, True), (RUN_FILE, False), (RUN_FILE, False),
            (RUN, False), (compute.SAVE, False), ("bash", False), ("read", False), ("write", False)])
        self.assertEqual([e["notice"] for e in journal[:3]], [None, CLOSED, None])
        self.assertEqual([e["run"] for e in journal if "run" in e], [f"run-{n}" for n in range(1, 9)])
        self.assertEqual((journal[12]["error"], journal[13]["error"]), ("exited", "empty"))
        self.assertEqual(journal[9]["source"], (project / "analysis/session.py").read_text(encoding="utf8"))
        self.assertFalse((self.root / "libraries/packages").exists())

    @unittest.skipUnless(shutil.which("node"), "Node is needed to load the extension")
    def test_runner_scores_a_scripted_agent(self):
        """Drive the whole runner without a model: a scripted agent calls the real tools."""
        import compute_run
        load = "import csv\nrows = list(csv.DictReader(open('data/readings.csv', newline='')))\n"
        largest = "max(float(r['signal_mv']) for r in rows if r['status'] == 'ok')"
        scripts = {
            "lost_session": [dict(steps=[[RUN, dict(code=load + "len(rows)")]], reply="240"),
                             dict(steps=[[RUN, dict(code=largest)], [RUN, dict(code="# \u2028 must not split the journal\n" + load + largest)]],
                                  reply=self.cases["lost_session"].answer)],
            "deliverable": [dict(steps=[["write", dict(path="analysis/means.py", content=MEANS)],
                                        [RUN_FILE, dict(path="analysis/means.py")],
                                        ["write", dict(path="../outside.txt", content="no")]], reply="DONE")],
        }
        source = self.root / "agent/packages/coding-agent/src"
        source.mkdir(parents=True)
        (source / "cli.ts").write_text(AGENT, encoding="utf8")
        args = SimpleNamespace(binary=None, bun=shutil.which("node"), profile="compact", model="scripted",
                               seed=SEED, timeout=60, min_context=1, python=Path(sys.executable))
        loaded = {"models": [{"digest": "abc", "context_length": 32768}]}
        records = {}
        for name, script in scripts.items():
            (source / "script.json").write_text(json.dumps(script), encoding="utf8")
            record = dict(calls=[], usage=[], digest="abc", passed=False)
            with patch("run.AGENT", self.root / "agent"), patch("run.ollama", return_value=loaded):
                compute_run.attempt(self.cases[name], args, record, ("read", "write", *compute.COMPUTE), "guidance")
            records[name] = record
        lost, made = records["lost_session"], records["deliverable"]
        self.assertEqual((lost["status"], lost["recovery"], lost["runs_after_notice"]), ("pass", True, 2), lost)
        self.assertEqual([(e["ok"], e.get("notice")) for e in lost["journal"]],
                         [(True, None), (False, CLOSED), (True, None)])
        self.assertEqual((made["status"], made["reproducible"], made["clean_run"]), ("pass", True, True), made)
        self.assertEqual([(c["tool"], c["ok"]) for c in made["calls"]],
                         [("write", True), (RUN_FILE, True), ("write", False)])
        self.assertEqual(made["journal"][-1], dict(tool="write", ok=False, error="refused"))
        self.assertEqual((made["peak_tokens"], made["context_overrun"]), (15, False))


if __name__ == "__main__":
    unittest.main()
