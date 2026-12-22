"""Offline framing and freshness checks for the focus preview."""

import io
import time
import unittest
from unittest.mock import Mock, patch

from stereo_camera.cli import main
from stereo_camera.config import load_config
from stereo_camera.preview import MAX_FRAME_BYTES, CameraStream, extract_jpegs


class FrameTests(unittest.TestCase):
    def test_fragmented_markers_and_multiple_frames(self):
        buffer = bytearray(b"noise\xff")
        self.assertEqual(extract_jpegs(buffer), [])
        buffer.extend(b"\xd8one\xff")
        self.assertEqual(extract_jpegs(buffer), [])
        buffer.extend(b"\xd9\xff\xd8two\xff\xd9junk\xff")
        self.assertEqual(extract_jpegs(buffer), [b"\xff\xd8one\xff\xd9", b"\xff\xd8two\xff\xd9"])
        self.assertEqual(buffer, b"\xff")

    def test_unframed_noise_does_not_accumulate(self):
        buffer = bytearray(b"x" * (MAX_FRAME_BYTES + 1))
        self.assertEqual(extract_jpegs(buffer), [])
        self.assertEqual(buffer, b"")

    def test_oversized_partial_frame_is_rejected(self):
        with self.assertRaises(ValueError):
            extract_jpegs(bytearray(b"\xff\xd8" + b"x" * MAX_FRAME_BYTES))

    def test_freshness_and_failure_are_not_reported_live(self):
        stream = CameraStream("pi-left", load_config(), 1456, 10)
        self.assertFalse(stream.status()["live"])
        stream.sequence = 1
        stream.updated = time.monotonic()
        self.assertTrue(stream.status()["live"])
        stream.updated -= 5
        self.assertFalse(stream.status()["live"])
        stream.updated = time.monotonic()
        stream.error = "Disconnected"
        self.assertFalse(stream.status()["live"])

    @patch("stereo_camera.preview.serve_preview")
    def test_invalid_preview_settings_do_not_start_cameras(self, serve):
        for args in (["--fps", "0"], ["--port", "70000"], ["--width", "641"]):
            with self.subTest(args=args):
                self.assertEqual(main(["preview", *args]), 2)
        serve.assert_not_called()


class TriggerPreviewTests(unittest.TestCase):
    def test_reconnect_recovers_after_transport_error_and_preserves_counter(self):
        stream = CameraStream("pi-left", load_config(), 1456, 30, True)
        stream.sequence = 20
        failed = Mock(stdout=io.BytesIO(), stderr=io.BytesIO(b"ssh: Broken pipe\n"))
        failed.wait.return_value = 255
        recovered = Mock(stdout=io.BytesIO(b"\xff\xd8new-frame\xff\xd9"), stderr=io.BytesIO())
        recovered.wait.return_value = 0
        recorder = Mock()
        recorder.append.side_effect = lambda *args: stream.stopping.set()
        stream.recorder = recorder
        with (
            patch("stereo_camera.preview.subprocess.Popen", side_effect=[failed, recovered]),
            patch.object(stream.stopping, "wait", return_value=False) as wait,
        ):
            stream._run()
        self.assertEqual(stream.sequence, 21)
        self.assertEqual(stream.reconnects, 1)
        self.assertEqual(stream.error, "")
        self.assertTrue(stream.status()["live"])
        recorder.append.assert_called_once_with("", b"\xff\xd8new-frame\xff\xd9", 21)
        wait.assert_called_once_with(1)

    def test_repeated_failures_back_off_until_stop_and_keep_diagnostic(self):
        stream = CameraStream("pi-left", load_config(), 1456, 30, True)
        failed = Mock(stdout=io.BytesIO(), stderr=io.BytesIO(b"ssh: Connection timed out\n"))
        failed.wait.return_value = 255
        with (
            patch("stereo_camera.preview.subprocess.Popen", return_value=failed),
            patch.object(stream.stopping, "wait", return_value=True),
        ):
            stream._run()
        self.assertIn("SSH exit 255", stream.error)
        self.assertIn("Connection timed out", stream.error)
        self.assertFalse(stream.status()["live"])
        self.assertIsNone(stream.process)

    def test_retry_delay_is_bounded_and_spawn_failures_are_retried(self):
        stream = CameraStream("pi-left", load_config(), 1456, 30, True)
        with (
            patch("stereo_camera.preview.subprocess.Popen", side_effect=OSError("no ssh")) as spawn,
            patch.object(stream.stopping, "wait", side_effect=[False] * 7 + [True]) as wait,
        ):
            stream._run()
        self.assertEqual(spawn.call_count, 8)
        self.assertEqual([c.args[0] for c in wait.call_args_list], [1, 2, 4, 8, 16, 30, 30, 30])

    def test_explicit_mode_guards_and_controls(self):
        free = CameraStream("pi-left", load_config(), 1456, 10).command[-1]
        external = CameraStream("pi-right", load_config(), 1456, 30, True).command[-1]
        self.assertIn('trigger_mode)" = 0', free)
        self.assertIn("--awb auto", free)
        self.assertIn("--rotation 180", free)
        self.assertIn("--rotation 180", external)
        self.assertIn('trigger_mode)" = 1', external)
        self.assertIn("--shutter 6000 --gain 1 --awbgains 2.4,2.2", external)
        self.assertIn('"disable_startup_frame_drops": true', external)
        self.assertNotIn("sudo", external)

    @patch("stereo_camera.preview.serve_preview")
    def test_external_mode_is_forwarded_explicitly(self, serve):
        self.assertEqual(main(["preview", "--external-trigger", "--fps", "30"]), 0)
        self.assertTrue(serve.call_args.kwargs["external_trigger"])
