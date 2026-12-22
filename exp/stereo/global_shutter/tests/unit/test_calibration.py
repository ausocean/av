"""Known-geometry offline checks; none establish physical acceptance."""

import importlib.util
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from stereo_camera import calibration as geometry
from stereo_camera.wizard import CalibrationWizard

HAS_VISION = bool(importlib.util.find_spec("cv2")) and bool(importlib.util.find_spec("numpy"))


class SetupTests(unittest.TestCase):
    def test_random_split_rounds_up_has_minimum_and_does_not_reshuffle(self):
        for total, heldout in ((23, 3), (51, 6), (120, 12)):
            wizard = CalibrationWizard({}, Path("unused"), {})
            wizard.session = {
                "settings": {"training_goal": 20},
                "pairs": [{"id": str(i), "role": "training"} for i in range(total)],
            }
            with patch.object(wizard, "_coverage", return_value={}), patch.object(wizard, "_save"):
                wizard._freeze_random_split()
                selected = dict(wizard.session["split_frozen"])
                self.assertEqual(sum(v == "heldout" for v in selected.values()), heldout)
                wizard._freeze_random_split()
                self.assertEqual(wizard.session["split_frozen"], selected)

    def test_capture_deletion_restore_and_frozen_split_protection(self):
        wizard = CalibrationWizard({}, Path("unused"), {})
        wizard.session = {"pairs": [{"id": "0001"}, {"id": "0002"}]}
        with patch.object(wizard, "_coverage", return_value={}), patch.object(wizard, "_save"):
            wizard.action("edit-captures", {"ids": ["0002"]})
            self.assertEqual([p["id"] for p in wizard.session["pairs"]], ["0001"])
            self.assertEqual(wizard.session["excluded_pairs"][0]["id"], "0002")
            wizard.action("edit-captures", {"ids": ["0002"], "restore": True})
            self.assertEqual(len(wizard.session["pairs"]), 2)
            self.assertEqual(len(wizard.session["capture_edits"]), 2)
            with self.assertRaises(ValueError):
                wizard.action("edit-captures", {"ids": ["missing"]})
            wizard.session["split_frozen"] = {"0001": "training"}
            with self.assertRaises(ValueError):
                wizard.action("edit-captures", {"ids": ["0001"]})

    def test_stationary_confirmation_only_required_for_free_running_capture(self):
        for external in (False, True):
            wizard = CalibrationWizard({}, Path("unused"), {"external_trigger": external})
            wizard.session = {"attempts": [], "pairs": []}
            with patch.object(
                wizard, "_snapshot", side_effect=ValueError("snapshot reached")
            ) as snapshot:
                expected = "snapshot reached" if external else "Confirm target and rig"
                with self.assertRaisesRegex(ValueError, expected):
                    wizard._capture({"role": "training"})
                self.assertEqual(snapshot.called, external)

    def test_no_port_clears_inapplicable_dimensions(self):
        setup = geometry.validate_setup({"port_layout": "none", "port_thickness_mm": None})
        for key in (
            "port_material",
            "port_thickness_mm",
            "left_port_distance_mm",
            "right_port_distance_mm",
        ):
            self.assertIsNone(setup[key])
        self.assertEqual(geometry.validate_setup(setup), setup)
        with self.assertRaises(ValueError):
            geometry.validate_setup(setup | {"port_layout": "shared"})

    def test_operator_dimensions_are_editable_and_finite(self):
        result = geometry.validate_setup({})
        self.assertEqual(
            (result["board_columns"], result["board_rows"], result["square_mm"]), (13, 9, 40)
        )
        self.assertEqual((result["known_dimension_mm"], result["test_distance_mm"]), (300, 2000))
        self.assertEqual(result["port_layout"], "shared")
        self.assertEqual(geometry.validate_setup({"baseline_mm": 125})["baseline_mm"], 125)
        for invalid in (
            {"baseline_mm": 0},
            {"square_mm": float("nan")},
            {"board_rows": 11.2},
            {"num_disparities": 17},
            {"unknown": 1},
            {"reverse_right": "false"},
            {"medium": "other"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                geometry.validate_setup(invalid)

    def test_evidence_traversal_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            wizard = CalibrationWizard({}, Path(directory), {})
            for value in ("../outside", "", "anything"):
                with self.assertRaises(ValueError):
                    wizard.safe_session(value)

    def test_missing_vision_is_reported_without_creating_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "calibration"
            wizard = CalibrationWizard({}, root, {})
            with patch.object(geometry, "vision", side_effect=ValueError("vision unavailable")):
                self.assertFalse(wizard.status()["dependencies"]["available"])
                with self.assertRaisesRegex(ValueError, "vision unavailable"):
                    wizard.action("new", {"settings": {}})
            self.assertFalse(root.exists())

    def test_invalid_session_settings_do_not_change_active_session(self):
        with tempfile.TemporaryDirectory() as directory:
            wizard = CalibrationWizard({}, Path(directory), {})
            wizard.session = {"id": "preserved"}
            with self.assertRaises(ValueError):
                wizard.action("new", {"settings": {"known_dimension_mm": float("inf")}})
            self.assertEqual(wizard.session["id"], "preserved")


@unittest.skipUnless(HAS_VISION, "Install the approved local vision extra for geometry tests")
class GeometryTests(unittest.TestCase):
    def test_reversed_corner_order_is_aligned_without_mutating_evidence(self):
        pairs = self.pairs(12)
        original = pairs[2][1].copy()
        pairs[2] = (pairs[2][0], pairs[2][1][::-1].copy())
        left, right, reversed_order = geometry.align_corner_order(*pairs[2], 13)
        self.assertTrue(reversed_order)
        self.np.testing.assert_array_equal(right, original)
        self.np.testing.assert_array_equal(pairs[2][1], original[::-1])
        model, metrics = geometry.fit_stereo(pairs, self.setup, (640, 480))
        self.assertEqual(metrics["corner_order_reversals"], 1)
        self.assertAlmostEqual(metrics["fitted_baseline_mm"], 100, delta=1)
        self.assertLess(metrics["stereo_rms_px"], 0.1)

    def test_auto_save_uses_detected_snapshot_and_skips_duplicates_and_missing_board(self):
        image = self.np.full((480, 640, 3), 120, self.np.uint8)
        raw = geometry.jpeg(image)
        streams = {
            side: SimpleNamespace(
                condition=threading.Condition(),
                frame=raw,
                sequence=1,
                updated=time.monotonic(),
                status=lambda: {"live": True},
            )
            for side in ("left", "right")
        }
        corners = self.pairs(1)[0]
        with tempfile.TemporaryDirectory() as directory:
            wizard = CalibrationWizard(streams, Path(directory), {"external_trigger": True})
            wizard.action("new", {"settings": {}})
            detections = list(corners) * 2 + [ValueError("missing board"), corners[1]]
            with (
                patch.object(wizard, "_snapshot", wraps=wizard._snapshot) as snapshot,
                patch.object(geometry, "detect", side_effect=detections),
            ):
                saved = wizard.action("inspect", {"auto_save": True, "role": "heldout"})
                duplicate = wizard.action("inspect", {"auto_save": True, "role": "heldout"})
                missing = wizard.action("inspect", {"auto_save": True, "role": "training"})
            self.assertEqual(snapshot.call_count, 3)
            self.assertEqual(saved["auto_save"]["state"], "saved")
            self.assertEqual(duplicate["auto_save"]["state"], "skipped")
            self.assertFalse(missing["detected_both"])
            self.assertNotIn("auto_save", missing)
            self.assertEqual(len(wizard.session["pairs"]), 1)
            self.assertEqual(len(wizard.session["attempts"]), 1)
            self.assertEqual(wizard.session["pairs"][0]["role"], "heldout")
            self.assertEqual((wizard.directory / "captures/0001/left.jpg").read_bytes(), raw)
            with self.np.load(wizard.directory / "captures/0001/corners.npz") as stored:
                self.np.testing.assert_array_equal(stored["left"], corners[0])
            self.assertTrue(wizard._similar_pose([c + 1 for c in corners], 640))
            self.assertFalse(wizard._similar_pose([c + 30 for c in corners], 640))

    def test_saved_origin_flip_updates_overlay_and_calibration_after_reload(self):
        left = geometry.object_points(self.setup)[:, :2].reshape(-1, 1, 2) / 2 + [180, 130]
        left = left.astype(self.np.float32)
        stored_right = (left - self.np.float32([35, 0]))[::-1].copy()
        raw = geometry.jpeg(self.np.full((480, 640, 3), 90, self.np.uint8))
        with tempfile.TemporaryDirectory() as directory:
            wizard = CalibrationWizard({}, directory, {}, offline=True)
            session_id = wizard.action("new", {"settings": {}})["id"]
            wizard._capture(
                {"role": "training", "stationary": True},
                snapshot=({"left": raw, "right": raw}, {}),
                detected=(left, stored_right),
            )
            folder = wizard.directory / "captures/0001"
            original_corners = (folder / "corners.npz").read_bytes()
            left_preview = wizard.capture_preview(session_id, "0001", "left")
            right_preview = wizard.capture_preview(session_id, "0001", "right")

            change = {"session_id": session_id, "id": "0001", "flipped": True}
            wizard.action("reverse-origin", change)
            wizard.action("reverse-origin", change)
            wizard.action("load", {"id": session_id})
            self.assertEqual(len(wizard.session["capture_edits"]), 1)
            pair = wizard.session["pairs"][0]
            _, effective_right = wizard._load_corners([pair])[0]
            self.np.testing.assert_array_equal(effective_right, stored_right)
            self.assertEqual(wizard.capture_preview(session_id, "0001", "left"), left_preview)
            self.assertNotEqual(wizard.capture_preview(session_id, "0001", "right"), right_preview)

            wizard.action("edit-captures", {"ids": ["0001"]})
            with self.assertRaisesRegex(ValueError, "retained capture"):
                wizard.action("reverse-origin", change | {"flipped": False})
            wizard.action("edit-captures", {"ids": ["0001"], "restore": True})
            self.assertTrue(wizard.session["pairs"][0]["flip_right_origin"])
            wizard.action("reverse-origin", change | {"flipped": False})
            self.assertEqual(wizard.capture_preview(session_id, "0001", "right"), right_preview)
            self.assertEqual((folder / "corners.npz").read_bytes(), original_corners)
            self.assertEqual((folder / "right.jpg").read_bytes(), raw)

            wizard.session["split_frozen"] = {"0001": "training"}
            with self.assertRaisesRegex(ValueError, "Frozen calibration split"):
                wizard.action("reverse-origin", change)

    def setUp(self):
        self.cv, self.np = geometry.vision()
        self.setup = geometry.validate_setup({})
        self.k = self.np.float64([[800, 0, 320], [0, 800, 240], [0, 0, 1]])
        self.pl = self.np.c_[self.k, self.np.zeros(3)]
        self.pr = self.pl.copy()
        self.pr[0, 3] = -800 * 100

    def pairs(self, count=15):
        rng = self.np.random.default_rng(18)
        pairs = []
        for _ in range(count):
            rotation = rng.uniform(-0.35, 0.35, 3)
            translation = self.np.array(
                [rng.uniform(-350, -150), rng.uniform(-250, -80), rng.uniform(1400, 2600)]
            )
            left, _ = self.cv.projectPoints(
                geometry.object_points(self.setup), rotation, translation, self.k, None
            )
            right, _ = self.cv.projectPoints(
                geometry.object_points(self.setup),
                rotation,
                translation - [100, 0, 0],
                self.k,
                None,
            )
            pairs.append((left, right))
        return pairs

    def test_fit_reload_and_independent_vertical_errors(self):
        pairs = self.pairs()
        model, metrics = geometry.fit_stereo(pairs[:12], self.setup, (640, 480))
        self.assertAlmostEqual(metrics["fitted_baseline_mm"], 100, delta=0.1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calibration.npz"
            self.np.savez_compressed(path, **model)
            with self.np.load(path, allow_pickle=False) as saved:
                model = {key: saved[key] for key in saved.files}
        heldout = geometry.heldout_errors(model, pairs[12:])
        self.assertEqual(heldout["status"], "PASS")
        self.assertEqual(heldout["corners"], 3 * 117)
        bad = [(left.copy(), right + self.np.float32([[[0, 10]]])) for left, right in pairs[12:]]
        self.assertEqual(geometry.heldout_errors(model, bad)["status"], "FAIL")
        with self.assertRaises(ValueError):
            geometry.heldout_errors(model, pairs[:2])
        with self.assertRaises(ValueError):
            geometry.rectify(
                model,
                self.np.zeros((240, 320, 3), self.np.uint8),
                self.np.zeros((240, 320, 3), self.np.uint8),
            )

    def test_endpoint_measurement_and_invalid_disparity(self):
        # fx=800, B=100, Z=2000 -> disparity=40; 300 mm -> 120 px.
        self.assertAlmostEqual(
            geometry.endpoint_length(
                (self.pl, self.pr), [[200, 200], [320, 200]], [[160, 200], [280, 200]]
            ),
            300,
            places=5,
        )
        for right in ([[200, 200], [320, 200]], [[160, 210], [280, 210]], [[210, 200], [330, 200]]):
            with self.assertRaises(ValueError):
                geometry.endpoint_length((self.pl, self.pr), [[200, 200], [320, 200]], right)

    def test_roi_support_and_projected_dimensions(self):
        disparity = self.np.full((480, 640), 40, self.np.float32)
        result = geometry.roi_size((self.pl, self.pr), disparity, [200, 100, 120, 80])
        self.assertAlmostEqual(result["width_mm"], 300, places=5)
        self.assertAlmostEqual(result["height_mm"], 200, places=5)
        with self.assertRaises(ValueError):
            geometry.roi_size((self.pl, self.pr), disparity * self.np.nan, [200, 100, 120, 80])
        disparity[100:140, 200:320] = 80
        with self.assertRaises(ValueError):
            geometry.roi_size((self.pl, self.pr), disparity, [200, 100, 120, 80])

    def test_dense_disparity_known_shift_and_resized_projections(self):
        rng = self.np.random.default_rng(2)
        left = rng.integers(0, 256, (240, 480, 3), dtype=self.np.uint8)
        right = self.np.zeros_like(left)
        right[:, :-24] = left[:, 24:]
        model = {
            "P1": self.pl,
            "P2": self.pr,
            "roi1": self.np.array([0, 0, 480, 240]),
            "roi2": self.np.array([0, 0, 480, 240]),
        }
        setup = self.setup | {"processing_width": 320, "num_disparities": 64}
        views, projections, disparity, _ = geometry.disparity_view(model, (left, right), setup)
        self.assertEqual(views[0].shape, (160, 320, 3))
        self.assertAlmostEqual(float(self.np.nanmedian(disparity[20:-20, 100:-30])), 16, delta=0.5)
        self.assertAlmostEqual(projections[1][0, 3], self.pr[0, 3] * 2 / 3)

    def test_tracker_translation_and_texture_failure(self):
        rng = self.np.random.default_rng(3)
        image = rng.integers(0, 256, (240, 320, 3), dtype=self.np.uint8)
        moved = self.cv.warpAffine(image, self.np.float32([[1, 0, 5], [0, 1, 3]]), (320, 240))
        roi = geometry.track_roi(image, moved, [80, 60, 90, 80])
        self.assertAlmostEqual(roi[0], 85, delta=2)
        self.assertAlmostEqual(roi[1], 63, delta=2)
        with self.assertRaises(ValueError):
            geometry.track_roi(image * 0, image * 0, [80, 60, 90, 80])

    def test_detect_full_configured_board(self):
        board = self.np.full((560, 720, 3), 255, self.np.uint8)
        for row in range(10):
            for col in range(14):
                if (row + col) % 2 == 0:
                    board[40 + row * 40 : 80 + row * 40, 40 + col * 40 : 80 + col * 40] = 0
        corners = geometry.detect(board, self.setup)
        self.assertEqual(corners.shape, (117, 1, 2))
        # The wizard indexes the origin and draws these same normalized corners.
        origin = tuple(int(v) for v in corners[0, 0])
        self.assertEqual(len(origin), 2)
        self.cv.drawChessboardCorners(board, (13, 9), corners, True)
        descriptor = geometry.pose_descriptor(corners, (720, 560), self.setup)
        self.assertEqual(len(descriptor), 5)

    def test_session_fit_preserves_split_and_rejects_duplicate_trials(self):
        pairs = self.pairs(11)
        image = self.np.full((480, 640, 3), 120, self.np.uint8)
        streams = {}
        for side in ("left", "right"):
            stream = SimpleNamespace(
                condition=threading.Condition(),
                frame=geometry.jpeg(image),
                sequence=1,
                updated=time.monotonic(),
            )
            stream.status = lambda: {"live": True}
            streams[side] = stream
        with tempfile.TemporaryDirectory() as directory:
            wizard = CalibrationWizard(streams, Path(directory), {"fixture": "SYNTHETIC"})
            wizard.action("new", {"settings": {"training_goal": 8}})
            for index, pair in enumerate(pairs):
                for stream in streams.values():
                    changed = image.copy()
                    changed[0:15, 0:15] = index * 20
                    stream.frame = geometry.jpeg(changed)
                    stream.sequence += 1
                with patch.object(geometry, "detect", side_effect=pair):
                    wizard.action(
                        "capture",
                        {"role": "training" if index < 8 else "heldout", "stationary": True},
                    )
            with self.assertRaises(ValueError):
                with patch.object(geometry, "detect", side_effect=pairs[-1]):
                    wizard.action("capture", {"role": "heldout", "stationary": True})
            self.assertEqual(len(wizard.session["attempts"]), 12)
            wizard.action("fit", {})
            wizard.worker.join(timeout=60)
            self.assertEqual(wizard.job["state"], "complete", wizard.job)
            self.assertEqual(wizard.session["calibration"]["validation"]["status"], "PASS")
            with self.assertRaises(ValueError):
                wizard.action("capture", {"role": "heldout", "stationary": True})
            session_id = wizard.session["id"]
            restored = CalibrationWizard(streams, Path(directory), {"fixture": "SYNTHETIC"})
            restored.action("load", {"id": session_id})
            self.assertIsNotNone(restored.model)
            self.assertEqual(
                restored.session["calibration"]["heldout_ids"],
                wizard.session["calibration"]["heldout_ids"],
            )
            review = CalibrationWizard(streams, Path(directory), {"fixture": "SYNTHETIC"})
            original_index = (wizard.directory / "session.json").read_bytes()
            copy_id = review.action("review-copy", {"id": session_id})["id"]
            self.assertNotEqual(copy_id, session_id)
            self.assertEqual(review.session["review_source"]["id"], session_id)
            self.assertIsNone(review.model)
            self.assertEqual(review.session["attempts"], wizard.session["attempts"])
            heldout = wizard.session["calibration"]["heldout_ids"]
            capture = f"captures/{heldout[0]}/right.jpg"
            self.assertEqual(
                (review.directory / capture).read_bytes(), (wizard.directory / capture).read_bytes()
            )
            overlays = review.directory / "review-overlays" / heldout[0]
            self.assertEqual(
                review.capture_preview(copy_id, heldout[0], "right"),
                (overlays / "right.jpg").read_bytes(),
            )
            review.action(
                "reverse-origin", {"session_id": copy_id, "id": heldout[0], "flipped": True}
            )
            self.assertEqual(
                review.capture_preview(copy_id, heldout[0], "right"),
                (overlays / "right-reversed.jpg").read_bytes(),
            )
            review.action(
                "reverse-origin", {"session_id": copy_id, "id": heldout[0], "flipped": False}
            )
            review.action("edit-captures", {"ids": [heldout[0]]})
            with self.assertRaisesRegex(ValueError, "three original held-out"):
                review.action("fit", {})
            review.action("edit-captures", {"ids": [heldout[0]], "restore": True})
            review.action("fit", {})
            review.worker.join(timeout=60)
            self.assertEqual(review.job["state"], "complete", review.job)
            self.assertEqual(review.session["split_frozen"], wizard.session["split_frozen"])
            self.assertEqual(review.session["calibration"]["heldout_ids"], heldout)
            self.assertEqual(review.session["calibration"]["validation"]["status"], "NOT TESTED")
            self.assertEqual(
                review.session["calibration"]["validation"]["threshold_status"], "PASS"
            )
            self.assertEqual((wizard.directory / "session.json").read_bytes(), original_index)
            for traversal in ("../../outside.json", "/etc/passwd"):
                with self.assertRaises(ValueError):
                    restored.artifact(session_id, traversal)
            # Use known projection matrices so the test isolates evidence/trial handling.
            restored.session["calibration"]["validation"]["status"] = "PASS"
            for index in range(3):
                restored.frame = {
                    "id": str(index),
                    "raw": {s: streams[s].frame for s in streams},
                    "source": {"sources": {s: {"sha256": str(index)} for s in streams}},
                    "rectified": (image, image),
                    "views": (image, image),
                    "colored": image,
                    "disparity": self.np.ones((480, 640)),
                    "projections": (self.pl, self.pr),
                }
                data = {
                    "frame_id": str(index),
                    "left": [[200, 200], [320, 200]],
                    "right": [[160, 200], [280, 200]],
                    "stationary_at_distance": True,
                }
                if index == 0:
                    data["right"] = data["left"]  # Retain failed reconstruction.
                result = restored.action("measure", data)
                self.assertEqual(result["status"], "FAIL" if index == 0 else "PASS")
                with self.assertRaises(ValueError):
                    restored.action("measure", data)
            self.assertEqual(restored.session["d6"]["status"], "PASS")
            self.assertEqual(len(restored.session["trials"]), 3)


if __name__ == "__main__":
    unittest.main()
