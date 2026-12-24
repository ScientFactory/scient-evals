import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import hardware
import run


class HardwareTests(unittest.TestCase):
    def test_apple_silicon_under_translation(self):
        responses = {
            "machdep.cpu.brand_string": "Apple M4 Pro", "hw.optional.arm64": "1",
            "hw.logicalcpu": "14", "hw.physicalcpu": "14", "hw.memsize": str(48 * 1024**3),
            "/usr/bin/vm_stat": "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:  1200.",
            "-json": json.dumps({"SPDisplaysDataType": [
                {"sppci_model": "Apple M4 Pro", "sppci_cores": "20",
                 "spdisplays_ndrvs": [{"serial": "PRIVATE"}]}]}),
        }
        with patch("hardware.platform.system", return_value="Darwin"), \
             patch("hardware.platform.machine", return_value="x86_64"), \
             patch("hardware.command", side_effect=lambda *cmd: responses[cmd[-1]]):
            info = hardware.detect()
        self.assertTrue(info["unified_memory"])
        self.assertEqual(info["architecture"], "arm64")
        self.assertEqual(info["ram_bytes"], 48 * 1024**3)
        self.assertEqual(info["free_ram_bytes"], 1200 * 16384)
        self.assertEqual(info["gpus"], [{"name": "Apple M4 Pro", "cores": 20,
                                         "dedicated_memory_bytes": None}])
        self.assertNotIn("PRIVATE", json.dumps(info))

    def test_windows_mixed_graphics(self):
        data = {"cpu": " Example   CPU ", "cores": 8, "installed": 16 * 1024**3,
                "visibleKiB": 15 * 1024**2, "freeKiB": 0,
                "gpu": ["Intel HD", "NVIDIA Example"], "serial": "PRIVATE"}
        with patch("hardware.platform.system", return_value="Windows"), \
             patch("hardware.command", side_effect=[json.dumps(data), "NVIDIA Example, 8192"]):
            info = hardware.detect()
        self.assertEqual(info["physical_cores"], 8)
        self.assertEqual(info["cpu"], "Example CPU")
        self.assertEqual(info["installed_ram_bytes"], 16 * 1024**3)
        self.assertEqual(info["ram_bytes"], 15 * 1024**3)
        self.assertEqual(info["free_ram_bytes"], 0)
        self.assertIsNone(info["gpus"][0]["dedicated_memory_bytes"])
        self.assertEqual(info["gpus"][1]["dedicated_memory_bytes"], 8 * 1024**3)
        self.assertNotIn("PRIVATE", json.dumps(info))

    def test_partial_or_failed_probe(self):
        for exc in [FileNotFoundError(), subprocess.TimeoutExpired("probe", 15)]:
            with patch("hardware.subprocess.run", side_effect=exc):
                self.assertEqual(hardware.command("probe"), "")
        with patch("hardware.platform.system", return_value="Windows"), \
             patch("hardware.command", return_value="unexpected output"), \
             patch("hardware.shutil.disk_usage", side_effect=OSError):
            info = hardware.detect()
        self.assertIsNone(info["ram_bytes"])
        self.assertIsNone(info["disk_free_bytes"])
        self.assertEqual(info["gpus"], [])

    def test_snapshot_exclusive_create(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "runtime" / "hardware.json"
            with patch("sys.argv", ["hardware.py", "--output", str(dest)]), \
                 patch("hardware.detect", return_value={"schema": 1}):
                hardware.main()
                self.assertEqual(json.loads(dest.read_text()), {"schema": 1})
                with self.assertRaises(FileExistsError):
                    hardware.main()

    def test_runner_records_one_snapshot_for_whole_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "trial.jsonl"
            args = ["run.py", "example", "--binary", __file__, "--case", "no_tool",
                    "--repeat", "2", "--output", str(dest)]
            with patch("sys.argv", args), patch("run.installed", return_value={"digest": "abc"}), \
                 patch("run.ollama", return_value={"version": "test"}), \
                 patch("run.detect", return_value={"schema": 1}) as detect, \
                 patch("run.Session") as session:
                session.return_value.request.return_value = {"cancelled": False}
                session.return_value.run.side_effect = [
                    lambda: None, TimeoutError("RPC time limit")]
                def trial(case, args, record):
                    if record["repeat"] == 2:
                        raise TimeoutError("RPC time limit")
                    record.update(passed=True, status="pass")
                session.return_value.run.side_effect = trial
                with patch("sys.stdout"):
                    self.assertEqual(run.main(), 2)
            detect.assert_called_once_with(dest.parent)
            rows = [json.loads(line) for line in dest.read_text().splitlines()]
            self.assertEqual([r["status"] for r in rows], ["pass", "timeout"])
            self.assertEqual([r["hardware"] for r in rows], [{"schema": 1}] * 2)
