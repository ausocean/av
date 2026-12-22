"""Offline workspace checks use only synthetic images and temporary evidence."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stereo_camera import calibration
from stereo_camera.cli import main
from stereo_camera.recording import RecordingManager
from stereo_camera.wizard import CalibrationWizard

HOSTS = {"left": "pi-left", "right": "pi-right"}
ACQUISITION = {
    "width": 640,
    "requested_fps": 30,
    "external_trigger": True,
    "rotation_degrees": 180,
    "hosts": HOSTS,
}


class OfflineTests(unittest.TestCase):
    @patch("stereo_camera.preview.CameraStream.start")
    @patch("stereo_camera.preview.ThreadingHTTPServer")
    def test_offline_cli_never_starts_ssh(self, server, start):
        self.assertEqual(main(["preview", "--offline"]), 0)
        server.return_value.serve_forever.assert_called_once()
        start.assert_not_called()

    @patch("stereo_camera.recording.shutil.which", return_value=None)
    def test_recording_checks_indices_and_acquisition(self, _):
        with tempfile.TemporaryDirectory() as directory:
            recorder = RecordingManager(Path(directory), 30, HOSTS, True, 180)
            name = recorder.start()["id"]
            for side in HOSTS:
                recorder.append(side, b"original", 1)
            with self.assertRaises(ValueError):
                recorder.read_pair(name, 1, 1, ACQUISITION)
            recorder.close()
            for bad in ("../invalid", "", None):
                with self.assertRaises(ValueError):
                    recorder.read_pair(bad, 1, 1, ACQUISITION)
            for index in (0, -1, 2, True, "1", 1.5):
                with self.assertRaises(ValueError):
                    recorder.read_pair(name, index, 1, ACQUISITION)
            for change in ({"rotation_degrees": 0}, {"hosts": {}}, {"external_trigger": False}):
                with self.assertRaises(ValueError):
                    recorder.read_pair(name, 1, 1, ACQUISITION | change)


@unittest.skipUnless(
    importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"), "Needs vision extra"
)
class SizingTests(unittest.TestCase):
    def setUp(self):
        _, np = calibration.vision()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.recorder = RecordingManager(root / "recordings", 30, HOSTS, True, 180)
        self.wizard = CalibrationWizard(
            {}, root / "calibration", ACQUISITION, recorder=self.recorder, offline=True
        )
        k = np.float64([[800, 0, 320], [0, 800, 240], [0, 0, 1]])
        d = np.zeros((1, 5))
        model = calibration.rectification_model(
            k, d, k, d, (640, 480), np.eye(3), np.float64([[-100], [0], [0]])
        )
        self.report = {
            "settings": calibration.validate_setup({"medium": "freshwater"}),
            "parameters": {k: v.tolist() for k, v in model.items() if not k.startswith("map")},
            "validation": {"status": "PASS"},
        }
        self.session = self.wizard.action("import", {"report": self.report, "confirmed": True})
        self.image = np.random.default_rng(42).integers(0, 256, (480, 640, 3), dtype=np.uint8)

    def test_portable_calibration_reloads_but_does_not_grant_validation(self):
        self.wizard.action("load", self.session)
        self.assertEqual(self.wizard.session["calibration"]["validation"]["status"], "NOT TESTED")
        self.assertTrue(self.wizard.session["acquisition_inferred"])
        self.assertEqual(self.wizard.model["map1x"].shape, (480, 640))
        with self.assertRaises(ValueError):
            self.wizard.action("reprocess", {})
        with self.assertRaisesRegex(ValueError, "Offline"):
            self.wizard.action("live", {})

    def test_bad_import_preserves_active_session(self):
        with self.assertRaisesRegex(ValueError, "Confirm"):
            self.wizard.action("import", {"report": self.report})
        for bad in ({"size": [99999, 480]}, {"K1": []}, {"T": [[0], [0], [0]]}, {"P2": None}):
            report = self.report | {"parameters": self.report["parameters"] | bad}
            with self.assertRaises(ValueError):
                self.wizard.action("import", {"report": report, "confirmed": True})
        self.assertEqual(self.wizard.session["id"], self.session["id"])
        self.assertEqual(len(self.wizard.status()["sessions"]), 1)

    @patch("stereo_camera.recording.shutil.which", return_value=None)
    def test_recorded_roi_offset_provenance_and_trial_isolation(self, _):
        _, np = calibration.vision()
        name = self.recorder.start()["id"]
        self.recorder.append("left", calibration.jpeg(self.image), 41)
        self.recorder.append("right", calibration.jpeg(self.image), 99)
        self.recorder.append("right", calibration.jpeg(np.roll(self.image, -40, axis=1)), 100)
        self.recorder.close()
        data = {"id": name, "left": 1, "right": 2}
        frame = self.wizard.action("recorded", data)
        self.wizard.frame["created"] -= 60
        selection = {"frame_id": frame["frame_id"], "roi": [220, 150, 120, 80]}
        result = self.wizard.action("size", selection)
        self.assertAlmostEqual(result["size"]["width_mm"], 300, delta=1)
        self.assertAlmostEqual(result["size"]["height_mm"], 200, delta=1)
        self.assertIsNone(self.wizard.tracker)
        with self.assertRaisesRegex(ValueError, "Tracking requires live"):
            self.wizard.action("roi", selection)
        with self.assertRaisesRegex(ValueError, "fresh live"):
            self.wizard.action("measure", selection)
        folder = Path(self.wizard.action("save-view", selection)["directory"])
        source = json.loads((folder / "source.json").read_text())
        self.assertEqual(source["sources"]["right"]["index"], 2)
        self.assertEqual(source["recording_id"], name)
        self.assertEqual(source["d3_status"], "BLOCKED")
        self.assertEqual(json.loads((folder / "view.json").read_text())["tracking"], result)
        self.wizard.action("load", self.session)
        with self.assertRaisesRegex(ValueError, "expired"):
            self.wizard.action("size", selection)

    def test_frozen_live_size_uses_exact_displayed_frame_and_rejects_poor_depth(self):
        raw = dict.fromkeys(HOSTS, calibration.jpeg(self.image))
        metadata = {"sources": dict.fromkeys(HOSTS, {"sha256": "fixture"}), "association": ""}
        displayed = self.wizard._process(raw, metadata)
        self.wizard._process(raw, metadata)
        selection = {"frame_id": displayed["frame_id"], "roi": [220, 150, 120, 80]}
        result = self.wizard.action("size", selection)
        self.assertIn("error", result)
        self.assertNotIn("size", result)
        self.assertEqual(self.wizard.frame["id"], displayed["frame_id"])
        self.wizard.frame["created"] -= 60
        with self.assertRaisesRegex(ValueError, "over 15 seconds"):
            self.wizard.action("roi", selection)

    def test_live_poll_waits_for_new_receipts_without_replacing_frame(self):
        raw = dict.fromkeys(HOSTS, calibration.jpeg(self.image))
        sources = {side: {"sha256": "fixture", "receiver_counter": 1} for side in HOSTS}
        snapshot = (raw, {"sources": sources, "association": ""})
        next_sources = sources | {"right": sources["right"] | {"receiver_counter": 2}}
        next_snapshot = (raw, {"sources": next_sources, "association": ""})
        with patch.object(
            self.wizard, "_snapshot", side_effect=[snapshot, snapshot, snapshot, next_snapshot]
        ):
            frame = self.wizard.action("live", {})
            current = self.wizard.frame
            poll = {"frame_id": frame["frame_id"]}
            self.assertEqual(self.wizard.action("live", poll), {"waiting": True})
            self.assertIs(self.wizard.frame, current)
            self.assertEqual(self.wizard.action("live", {})["frame_id"], frame["frame_id"])
            next_frame = self.wizard.action("live", poll)
            self.assertNotEqual(next_frame["frame_id"], frame["frame_id"])
