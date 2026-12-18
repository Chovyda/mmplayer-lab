"""Transport contract tests. Never start an ADB or HDC process."""

import shlex
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.device import Device, list_devices


def reply(output, code=0):
    return subprocess.CompletedProcess([], code, stdout=output)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        process = patch("lab.device.subprocess.run")
        self.run_process = process.start()
        self.addCleanup(process.stop)
        token = patch("lab.device.secrets.token_hex", return_value="nonce")
        token.start()
        self.addCleanup(token.stop)

    def test_enumeration(self):
        self.run_process.side_effect = [
            reply("* daemon started successfully *\nList of devices attached\n"
                  "abc\tdevice\nxyz\toffline\nlocked\tunauthorized\n"),
            reply("[Empty]\n"),
            reply("abc\r\n192.0.2.1:9080\r\n"),
        ]
        self.assertEqual(list_devices("android"), ["abc"])
        self.assertEqual(list_devices("harmony"), [])
        self.assertEqual(list_devices("harmony"), ["abc", "192.0.2.1:9080"])
        self.assertEqual([c.args[0] for c in self.run_process.call_args_list], [
            ["adb", "devices"], ["hdc", "list", "targets"], ["hdc", "list", "targets"]
        ])

    def test_shell_quoting_and_output(self):
        argv = ["/data/local/tmp/decoder", "clip's name", "", "a; echo $(id)", "$0", "中文"]
        for platform, prefix in [("android", ["adb", "-s"]), ("harmony", ["hdc", "-t"])]:
            with self.subTest(platform=platform):
                self.run_process.return_value = reply("FPS: 42\r\n__mmbench_nonce__0\r\n")
                self.assertEqual(Device(platform, "abc", 8).run(argv), "FPS: 42")
                args, kwargs = self.run_process.call_args
                self.assertEqual(args[0][:-1], [*prefix, "abc", "shell"])
                script = args[0][-1]
                line = script.split(" ) 2>&1;", 1)[0].removeprefix("( command ")
                self.assertEqual(shlex.split(line), argv)
                self.assertIn('__mmbench_nonce__', script)
                self.assertIn('"$?"', script)
                self.assertIs(kwargs["shell"], False)
                self.assertEqual(kwargs["timeout"], 8)
                self.assertEqual(kwargs["stderr"], subprocess.STDOUT)

    def test_reject_incomplete_or_failed_runs(self):
        self.run_process.side_effect = [
            reply("decode error\n__mmbench_nonce__127\n"),
            reply("frames: 3\n__mmbench_some_other_run__0\n"),
            reply("transport lost", 1),
            subprocess.TimeoutExpired("hdc", 1),
            FileNotFoundError(),
        ]
        for diagnostic in ["remote exit 127", "missing remote exit", "transport lost",
                           "timed out", "Cannot run hdc"]:
            with self.assertRaisesRegex(RuntimeError, diagnostic):
                Device("harmony", "abc").run(["decoder"])

    def test_transfer(self):
        self.run_process.return_value = reply("ok")
        local = Path("test clip.bin")
        absolute = str(local.absolute())
        remote = "/data/local/tmp/sample.bin"
        for platform in ["android", "harmony"]:
            device = Device(platform, "abc")
            device.push(local, remote)
            device.pull(remote, local)
        self.assertEqual([c.args[0] for c in self.run_process.call_args_list], [
            ["adb", "-s", "abc", "push", absolute, remote],
            ["adb", "-s", "abc", "pull", remote, absolute],
            ["hdc", "-t", "abc", "file", "send", absolute, remote],
            ["hdc", "-t", "abc", "file", "recv", remote, absolute],
        ])

    def test_hdc_text_failure(self):
        self.run_process.return_value = reply("[Fail]Error opening file")
        with self.assertRaisesRegex(RuntimeError, "Error opening file"):
            Device("harmony", "abc").push(Path("clip"), "/data/local/tmp/clip")

    def test_invalid_request_never_launches_client(self):
        for platform, serial in [("other", "id"), ("android", ""), ("harmony", "-v")]:
            with self.assertRaises(RuntimeError):
                Device(platform, serial)
        for timeout in [0, -1, float("nan"), float("inf")]:
            with self.assertRaises(RuntimeError):
                Device("android", "id", timeout)
        for argv in [[], [""], ["-v"], ["bad\n"], ["exe", "a\0b"], "ls"]:
            with self.assertRaises(RuntimeError):
                Device("android", "id").run(argv)
        with self.assertRaises(RuntimeError):
            Device("harmony", "id").push(Path("clip"), "-option")
        self.run_process.assert_not_called()
