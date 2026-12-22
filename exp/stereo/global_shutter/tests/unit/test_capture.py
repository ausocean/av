"""Native capture metadata and incomplete-evidence validation."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stereo_camera.capture import capture_triggered_pair, parse_camera_metadata
from stereo_camera.cli import main
from stereo_camera.config import load_config


class MetadataTests(unittest.TestCase):
    def test_mixed_native_log_preserves_sensor_metadata_order(self):
        log = 'INFO libcamera\n[\nMode selection\n{"SensorTimestamp":100,"ExposureTime":5999},'
        log += '\n{"SensorTimestamp":200,"ColourGains":[2.4,2.2]}\n]\n'
        rows = parse_camera_metadata(log)
        self.assertEqual([row["SensorTimestamp"] for row in rows], [100, 200])
        self.assertEqual(rows[0]["ExposureTime"], 5999)
        self.assertEqual(rows[1]["ColourGains"], [2.4, 2.2])

    def test_truncated_native_metadata_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Incomplete camera metadata"):
            parse_camera_metadata('INFO\n[{"SensorTimestamp":100,"ExposureTime":5999,')

    @patch("stereo_camera.capture.subprocess.run")
    def test_metadata_frame_mismatch_does_not_report_collected(self, run):
        def native(command, **kwargs):
            if "input" in kwargs:
                return subprocess.CompletedProcess(command, 0, "/tmp/ausocean-capture.test", "")
            kwargs["stdout"].write(b"\xff\xd8frame\xff\xd9")
            kwargs["stderr"].write(b'INFO\n[{"SensorTimestamp":100},{"SensorTimestamp":200}]')
            return subprocess.CompletedProcess(command, 124)

        run.side_effect = native
        with tempfile.TemporaryDirectory() as directory:
            result = capture_triggered_pair(
                load_config(), Path(directory) / "new-run", 1, 640, 480, 6000, 1, 2.4, 2.2
            )
            self.assertFalse(result["pairing_verified"])
            self.assertIsNone(result["trigger_events"])
            for camera in result["cameras"].values():
                self.assertEqual(camera["status"], "ERROR")
                self.assertEqual(camera["frames"], 1)
                self.assertEqual(camera["metadata_records"], 2)

    @patch("stereo_camera.capture.subprocess.run")
    def test_empty_capture_fails_even_when_other_camera_collects(self, run):
        def native(command, **kwargs):
            if "input" in kwargs:
                return subprocess.CompletedProcess(command, 0, "/tmp/ausocean-capture.test", "")
            if "pi-left" in command:
                kwargs["stdout"].write(b"\xff\xd8frame\xff\xd9")
                kwargs["stderr"].write(b'[{"SensorTimestamp":100}]')
            return subprocess.CompletedProcess(command, 124)

        run.side_effect = native
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new-run"
            self.assertEqual(
                main(["trigger-capture", "--output", str(output), "--seconds", "1"]), 1
            )
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(report["cameras"]["left"]["status"], "COLLECTED")
            right = report["cameras"]["right"]
            self.assertEqual(right["status"], "ERROR")
            self.assertEqual(right["frames"], 0)
            self.assertIn("No complete camera frames", right["error"])

    @patch("stereo_camera.capture.subprocess.run")
    def test_existing_evidence_directory_is_refused_before_ssh(self, run):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileExistsError):
                capture_triggered_pair(
                    load_config(), Path(directory), 1, 640, 480, 6000, 1, 2.4, 2.2
                )
        run.assert_not_called()

    @patch("stereo_camera.capture.capture_triggered_pair")
    def test_invalid_controls_do_not_reach_hardware(self, capture):
        for option in (["--gain", "nan"], ["--seconds", "0"], ["--height", "481"]):
            with self.subTest(option=option):
                self.assertEqual(main(["trigger-capture", "--output", "unused", *option]), 2)
        capture.assert_not_called()
