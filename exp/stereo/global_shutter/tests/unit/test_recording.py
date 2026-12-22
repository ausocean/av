"""Offline recording evidence, export-failure and path-preservation tests."""

import json
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from stereo_camera.recording import RecordingManager


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.manager = RecordingManager(self.root, 10, {"left": "pi-left", "right": "pi-right"})

    def test_external_recording_preserves_mode_without_inventing_event_ids(self):
        manager = RecordingManager(self.root, 30, {"left": "pi-left"}, external_trigger=True)
        try:
            session = manager.start()
            saved = json.loads((self.root / session["id"] / "manifest.json").read_text())
            self.assertEqual(saved["acquisition"]["trigger_mode"], 1)
            self.assertFalse(saved["acquisition"]["event_identifiers_available"])
            self.assertIn("not trigger IDs", saved["timing_note"])
            self.assertIn("Event association is unverified", saved["timing_note"])
        finally:
            manager.close()

    def tearDown(self):
        self.manager.close()
        self.temporary.cleanup()

    @patch("stereo_camera.recording.shutil.which", return_value=None)
    def test_frames_survive_video_dependency_failure_and_restart(self, which):
        session = self.manager.start()
        original = b"\xff\xd8original-jpeg\xff\xd9"
        self.manager.append("left", original, 100)
        self.manager.append("right", original, 107)
        self.manager.stop()
        self.manager.close()
        status = self.manager.status()["current"]
        self.assertEqual(status["state"], "error")
        self.assertEqual(status["videos"], [])
        path = self.manager.download(session["id"], "frames.zip")
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.read("left/frame-000001.jpg"), original)
            log = [json.loads(line) for line in archive.read("frames.jsonl").splitlines()]
            self.assertEqual([row["preview_sequence"] for row in log], [100, 107])
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["frames"], {"left": 1, "right": 1})
            self.assertEqual(manifest["state"], "error")
            self.assertIn("not trigger IDs", manifest["timing_note"])
        restarted = RecordingManager(self.root, 10, {"left": "pi-left", "right": "pi-right"})
        self.assertEqual(restarted.status()["sessions"][0]["id"], session["id"])
        self.assertEqual(restarted.download(session["id"], "frames.zip"), path)

    @patch("stereo_camera.recording.shutil.which", return_value=None)
    def test_stop_can_retry_after_manifest_or_worker_failure(self, which):
        name = self.manager.start()["id"]
        self.manager.append("left", b"jpeg", 1)
        with patch.object(self.manager, "_save", side_effect=OSError("No space left")):
            with self.assertRaisesRegex(OSError, "No space left"):
                self.manager.stop()
        self.assertEqual(self.manager.status()["current"]["state"], "recording")
        self.assertIsNone(self.manager.worker)

        with patch.object(
            threading.Thread, "start", side_effect=RuntimeError("Cannot start thread")
        ):
            with self.assertRaisesRegex(RuntimeError, "Cannot start thread"):
                self.manager.stop()
        manifest = json.loads((self.root / name / "manifest.json").read_text())
        self.assertEqual(manifest["state"], "recording")
        self.assertNotIn("stopped_utc", manifest)

        self.assertEqual(self.manager.stop()["state"], "exporting")
        self.manager.close()
        with zipfile.ZipFile(self.manager.download(name, "frames.zip")) as archive:
            self.assertEqual(archive.read("left/frame-000001.jpg"), b"jpeg")

    @patch("stereo_camera.recording.shutil.which", return_value=None)
    def test_concurrent_frames_and_new_session_preserve_previous_data(self, which):
        first = self.manager.start()["id"]
        with self.assertRaises(ValueError):
            self.manager.start()
        workers = [
            threading.Thread(
                target=lambda side=side: [self.manager.append(side, b"jpeg", i) for i in range(20)]
            )
            for side in ("left", "right")
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.manager.stop()
        self.manager.close()
        self.assertEqual(self.manager.current["frames"], {"left": 20, "right": 20})
        second = self.manager.start()["id"]
        self.assertNotEqual(first, second)
        self.assertEqual((self.root / first / "left/frame-000001.jpg").read_bytes(), b"jpeg")

    @patch("stereo_camera.recording.subprocess.run")
    @patch("stereo_camera.recording.shutil.which", return_value="ffmpeg")
    def test_partial_failed_video_cannot_be_downloaded(self, which, run):
        def fail(command, **kwargs):
            Path(command[-1]).write_bytes(b"partial video")
            return subprocess.CompletedProcess(command, 1, b"", b"encoder failed")

        run.side_effect = fail
        session = self.manager.start()
        self.manager.append("left", b"jpeg", 1)
        self.manager.stop()
        self.manager.close()
        with self.assertRaises(ValueError):
            self.manager.download(session["id"], "left.mp4")
        self.assertTrue(self.manager.download(session["id"], "frames.zip").exists())

    def test_download_rejects_traversal_and_active_recording(self):
        for session, name in (("../secret", "frames.zip"), ("20261119T000000Z-12345678", "../x")):
            with self.assertRaises(ValueError):
                self.manager.download(session, name)
        session = self.manager.start()
        with self.assertRaises(ValueError):
            self.manager.download(session["id"], "left.mp4")

    def test_frames_outside_recording_are_not_saved(self):
        self.manager.append("left", b"jpeg", 10)
        self.assertEqual(list(self.root.iterdir()), [])
