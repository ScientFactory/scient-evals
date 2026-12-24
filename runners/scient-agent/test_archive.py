"""Check the published synthetic study and historical controls offline."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from collections import Counter

from desktop import export
from study import score, study

ROOT = Path(__file__).resolve().parents[2]


class ArchiveTests(unittest.TestCase):
    def test_example_matches_generator(self):
        def contents(folder):
            return {p.relative_to(folder): p.read_text(encoding="utf8")
                    for p in folder.rglob("*") if p.is_file()}

        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp) / "example"
            export(generated, 24)
            self.assertEqual(contents(generated), contents(ROOT / "fixtures/study-v1"))

    def test_screening_tables(self):
        def read(stem):
            with (ROOT / f"models/{stem}-2026-12-24.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertTrue(all(None not in row and None not in row.values() for row in rows))
            return rows

        screen = read("local-model-screen")
        profiles = read("local-agent-capabilities")
        self.assertEqual((len(screen), len(profiles)), (168, 172))
        self.assertEqual(sum(r["review"] == "Profile" for r in profiles), 45)

    def test_replay_recorded_answers(self):
        path = ROOT / "results/windows-pilot-2026-12-24.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        self.assertEqual(Counter(r["status"] for r in rows),
                         {"pass": 4, "fail": 4, "setup_error": 2, "timeout": 1})
        cases = {case.name: case for case in study(24)[1]}
        for row in rows:
            self.assertTrue({"session", "error"}.isdisjoint(row))
            if row["status"] in ("pass", "fail"):
                actual = score(cases[row["case"]], row["reply"], row["calls"])
                self.assertEqual(actual, {k: row[k] for k in actual})


if __name__ == "__main__":
    unittest.main()
