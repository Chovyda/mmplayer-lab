"""End-to-end contract: real C++ engine, temporary data, no hardware or FFmpeg."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from lab.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "对比 01"
        self.data = self.out / "results.json"
        self.plan = self.base / "plan.json"
        self.media = self.base / "test clip.bin"
        self.media.write_bytes(b"synthetic")
        self.config = {
            "input": self.media.name,
            "expected_frames": 300,
            "a": {"executable": "{python}", "args": ["-c", 'print("Total frames: 300\\nDecoding time: 5.236 s\\nFPS: 57.295")', "{input}"]},
            "b": {"executable": "{python}", "args": ["-c", 'print("Total frames: 300\\nDecoding time: 5.000 s\\nFPS: 60.000")', "{input}"]},
        }
        self.plan.write_text(json.dumps(self.config), encoding="utf-8")

    def invoke(self, *args, success=True):
        result = subprocess.run([sys.executable, "-m", "lab", *args, "--out", self.out],
                                capture_output=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_demo_is_labelled_and_does_not_overwrite(self):
        self.invoke("demo")
        html = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn("Synthetic demo", html)
        self.invoke("demo", success=False)
        self.assertEqual(html, (self.out / "report.html").read_text(encoding="utf-8"))

    def test_local_engine_and_import(self):
        self.invoke("run", self.plan, "--platform", "local", "--pairs", "2")
        parsed = json.loads(self.data.read_text(encoding="utf-8"))
        self.assertEqual([p["order"] for p in parsed["rounds"]], ["AB", "BA"])
        self.assertAlmostEqual(parsed["summary"]["a"]["median"], 57.295)
        with (self.out / "rounds.csv").open(encoding="utf-8") as f:
            self.assertEqual([r["variant"] for r in csv.DictReader(f)], list("ABBA"))
        logs = self.out / "logs"
        self.out = self.base / "import"
        self.invoke("compare", logs / "001-a.log", logs / "001-b.log")
        imported = json.loads((self.out / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(imported["rounds"][0]["order"], "Unknown")
        self.assertAlmostEqual(imported["summary"]["delta_pct"], parsed["summary"]["delta_pct"])

    def test_wrong_count_stops_before_report(self):
        self.config["expected_frames"] = 301
        self.plan.write_text(json.dumps(self.config), encoding="utf-8")
        result = self.invoke("run", self.plan, "--platform", "local", "--warmup", "0", success=False)
        self.assertIn("Expected 301 frames", result.stderr)
        self.assertFalse(self.data.exists())
        self.assertTrue((self.out / "logs" / "001-a.log").exists())

    def test_no_implicit_device(self):
        self.invoke("run", self.plan, "--platform", "android", success=False)
        self.assertFalse(self.out.exists())

    @patch("lab.runner.Device")
    def test_mobile_staging_and_cleanup(self, transport):
        for variant in "ab":
            self.config[variant] = {"executable": self.media.name, "args": ["-i", "{input}"]}
        self.plan.write_text(json.dumps(self.config), encoding="utf-8")
        device = transport.return_value
        device.run.return_value = "Total frames: 300\nDecoding time: 5 s\nFPS: 60\n"
        argv = ["lab", "run", str(self.plan), "--out", str(self.out), "--platform",
                "harmony", "--serial", "device-id", "--pairs", "2"]
        with patch.object(sys, "argv", argv):
            self.assertEqual(main(), 0)
        transport.assert_called_once_with("harmony", "device-id", 120)
        self.assertEqual(device.push.call_count, 3)
        calls = [call.args[0] for call in device.run.call_args_list]
        directory = calls[0][1]
        self.assertTrue(directory.startswith("/data/local/tmp/mmbench-"))
        self.assertEqual([c[0][-1] for c in calls if c[0].startswith(directory)], list("ababba"))
        self.assertEqual(calls[-1], ["rmdir", directory])
        self.assertNotIn("device-id", self.data.read_text(encoding="utf-8"))
