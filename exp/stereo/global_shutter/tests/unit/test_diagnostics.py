"""Offline tests for configuration, SSH failures and evidence preservation."""

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stereo_camera.cli import main
from stereo_camera.config import load_config
from stereo_camera.diagnostics import probe_camera


class ConfigurationTests(unittest.TestCase):
    def test_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"left_host":"pi@192.168.1.121","connect_timeout_s":12}')
            config = load_config(path, connect_timeout_s=15, right_host=None)
        self.assertEqual(config["left_host"], "pi@192.168.1.121")
        self.assertEqual(config["right_host"], "pi-right")
        self.assertEqual(config["connect_timeout_s"], 15)

    def test_invalid_settings(self):
        cases = [
            {"left_host": "-oProxyCommand=anything"},
            {"right_host": "pi-right; touch example"},
            {"left_host": "pi-left\n"},
            {"left_host": "pi-right"},
            {"connect_timeout_s": True},
            {"connect_timeout_s": 0},
            {"probe_timeout_s": 8},
            {"unknown": "value"},
        ]
        for settings in cases:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                load_config(**settings)

    def test_non_object_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text("[]")
            with self.assertRaises(ValueError):
                load_config(path)


class DiagnosticTests(unittest.TestCase):
    @patch("stereo_camera.diagnostics.subprocess.run")
    def test_authentication_failure_retained(self, run):
        run.return_value = subprocess.CompletedProcess([], 255, "", "Permission denied")
        report = probe_camera("pi-left", load_config())
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual(report["returncode"], 255)
        self.assertEqual(report["stderr"], "Permission denied")
        command = run.call_args.args[0]
        self.assertIn("BatchMode=yes", command)
        self.assertEqual(command[-3:], ["pi-left", "sh", "-s"])
        self.assertNotIn("shell", run.call_args.kwargs)

    @patch("stereo_camera.diagnostics.subprocess.run")
    def test_success_preserves_probe_warnings_without_claiming_acceptance(self, run):
        output = "trigger_parameters\n[exit_status=1]\n"
        run.return_value = subprocess.CompletedProcess([], 0, output, "warning")
        report = probe_camera("pi-left", load_config())
        self.assertEqual(report["status"], "COLLECTED")
        self.assertEqual(report["stdout"], output)
        self.assertEqual(report["stderr"], "warning")

    @patch("stereo_camera.diagnostics.subprocess.run")
    def test_timeout_retains_partial_evidence(self, run):
        run.side_effect = subprocess.TimeoutExpired("ssh", 45, output=b"partial", stderr=b"err")
        report = probe_camera("pi-left", load_config())
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual(report["stdout"], "partial")
        json.dumps(report)

    @patch("stereo_camera.diagnostics.subprocess.run")
    def test_missing_ssh_is_reported(self, run):
        run.side_effect = FileNotFoundError("ssh unavailable")
        report = probe_camera("pi-left", load_config())
        self.assertEqual(report["status"], "ERROR")
        self.assertIn("ssh unavailable", report["error"])

    @patch("stereo_camera.cli.collect_diagnostics")
    def test_existing_evidence_is_not_overwritten(self, collect):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "existing.json"
            path.write_text("existing evidence")
            self.assertEqual(main(["diagnostics", "--output", str(path)]), 2)
            self.assertEqual(path.read_text(), "existing evidence")
            collect.assert_not_called()

    @patch("stereo_camera.cli.collect_diagnostics")
    def test_failed_probe_has_nonzero_exit_and_saved_report(self, collect):
        collect.return_value = {"cameras": {"left": {"status": "ERROR"}}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            with contextlib.redirect_stdout(io.StringIO()):
                status = main(["diagnostics", "--output", str(path)])
            self.assertEqual(status, 1)
            self.assertEqual(json.loads(path.read_text()), collect.return_value)
