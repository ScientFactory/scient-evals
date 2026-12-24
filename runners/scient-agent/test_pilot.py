import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from desktop import export
from run import Session, check_state
from study import context_case, score, study


class PilotTests(unittest.TestCase):
    def setUp(self):
        _, cases = study(24)
        self.cases = {case.name: case for case in cases}

    def test_positive_controls(self):
        for case in self.cases.values():
            calls = [dict(page=p, ok=True) for p in case.required]
            self.assertTrue(score(case, case.answer, calls)["passed"])

    def test_guesses_and_shortcuts(self):
        case = self.cases["correction"]
        for pages in [[], [3], [3, 1], [1, 3, 4]]:
            calls = [dict(page=p, ok=True) for p in pages]
            self.assertFalse(score(case, case.answer, calls)["passed"])
        self.assertFalse(score(case, case.answer, [dict(page=1, ok=True), dict(page=3, ok=False)])["passed"])

    def test_format_is_separate(self):
        result = score(self.cases["lookup"], "12 ms per frame", [dict(page=2, ok=True)])
        self.assertTrue(result["evidence"])
        self.assertFalse(result["answer_exact"])
        self.assertFalse(result["passed"])

    def test_no_tool(self):
        self.assertFalse(score(self.cases["no_tool"], "23", [dict(page=2, ok=True)])["passed"])

    def test_missing_and_recovery(self):
        self.assertFalse(score(self.cases["missing"], "AX-123", [dict(page=4, ok=True)])["passed"])
        case = self.cases["recovery"]
        self.assertFalse(score(case, case.answer, [dict(page=7, ok=True)])["passed"])

    def test_matched_positions(self):
        cases = [context_case(24, 50, pos) for pos in ("early", "middle", "late")]
        self.assertEqual(len({c.answer for c in cases}), 1)
        self.assertEqual(len({tuple(sorted(c.question.splitlines())) for c in cases}), 1)
        self.assertEqual([c.question.splitlines().index(f"Archive sample T00001. Calibration batch {c.answer}. Exposure 12 ms.")
                          for c in cases], [1, 26, 51])

    def test_desktop_uses_same_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "trial"
            project = export(root, 24)
            self.assertEqual(len(list(project.iterdir())), 8)
            for page, value in study(24)[0].items():
                self.assertEqual((project / f"page-{page}.txt").read_text().strip(), value)
            with self.assertRaises(FileExistsError):
                export(root, 24)

    def test_preflight_fails_closed(self):
        model = dict(provider="ollama", id="test", baseUrl="http://127.0.0.1:11434/v1", contextWindow=32768)
        state = dict(model=model, dumpTools=[dict(name="paper_page")], messageCount=0, isStreaming=False)
        self.assertEqual(check_state(state, "test"), 32768)
        for change in (dict(model=dict(model, baseUrl="https://example.org")), dict(messageCount=1),
                       dict(dumpTools=[]), dict(dumpTools=state["dumpTools"] + [dict(name="bash")])):
            with self.assertRaises(RuntimeError):
                check_state({**state, **change}, "test")

    def test_runtime_context_overrules_catalog(self):
        session = Session.__new__(Session)
        session.send = lambda *a, **kw: None
        session.request = lambda cmd: {
            "model": dict(provider="ollama", id="local", baseUrl="http://127.0.0.1:11434/v1", contextWindow=32768),
            "sessionId": "example", "messageCount": 0, "isStreaming": False,
            "dumpTools": [dict(name="paper_page")],
        }
        events = iter([
            dict(type="response", id="prompt", success=True),
            dict(type="message_end", message=dict(role="assistant", provider="ollama", model="local",
                 content=[dict(type="text", text="23")], stopReason="stop", usage={"input": 120, "cacheRead": 50})),
            dict(type="prompt_result", id="prompt", status="completed", agentInvoked=True),
        ])
        session.next = lambda deadline: next(events)
        record = dict(calls=[], usage=[], digest="abc")
        args = SimpleNamespace(model="local", timeout=10, min_context=32768)
        with patch("run.ollama", return_value={"models": [{"digest": "abc", "context_length": 4096}]}):
            session.run(self.cases["no_tool"], args, record)
        self.assertEqual(record["status"], "context_unverified")
        self.assertTrue(record["answer_exact"])
        self.assertFalse(record["passed"])
        self.assertEqual(record["first_input_with_cache"], 170)


if __name__ == "__main__":
    unittest.main()
