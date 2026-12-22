"""Persistent calibration wizard using the preview's existing camera streams."""

import base64
import hashlib
import json
import math
import random
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from stereo_camera import calibration as geometry


def utc():
    return datetime.now(UTC).isoformat()


def write_json(path, value):
    """Atomically replace this session's index; raw captures always use new paths."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def image_data(image):
    return "data:image/jpeg;base64," + base64.b64encode(geometry.jpeg(image)).decode()


def board_preview(image, corners, settings):
    cv, _ = geometry.vision()
    height, width = image.shape[:2]
    preview_height = round(height * 720 / width)
    preview = cv.resize(image, (720, preview_height))
    if corners is None:
        return preview
    points = corners.copy()
    points[..., 0] *= 720 / width
    points[..., 1] *= preview_height / height
    pattern = (settings["board_columns"], settings["board_rows"])
    cv.drawChessboardCorners(preview, pattern, points, True)
    x, y = (round(float(value)) for value in points[0, 0])
    yellow = (0, 255, 255)
    font = cv.FONT_HERSHEY_SIMPLEX
    font_scale = 0.65
    (label_width, label_height), _ = cv.getTextSize("ORIGIN", font, font_scale, 2)
    label_x = x + 15 if x + 19 + label_width < preview.shape[1] else x - 15 - label_width
    label_y = min(max(y - 7, label_height + 4), preview_height - 5)
    cv.circle(preview, (x, y), 11, (0, 0, 0), 5, cv.LINE_AA)
    cv.circle(preview, (x, y), 11, yellow, 2, cv.LINE_AA)
    cv.putText(preview, "ORIGIN", (label_x, label_y), font, font_scale, (0, 0, 0), 5, cv.LINE_AA)
    cv.putText(preview, "ORIGIN", (label_x, label_y), font, font_scale, yellow, 2, cv.LINE_AA)
    return preview


def read_board_corners(path):
    _, np = geometry.vision()
    with np.load(path, allow_pickle=False) as saved:
        return saved["left"], saved["right"]


def write_review_overlays(directory, session):
    """Save both right-origin choices with the unmodified capture files nearby."""
    settings = session["settings"]
    for pair in session["pairs"] + session.get("excluded_pairs", []):
        capture = directory / "captures" / pair["id"]
        folder = directory / "review-overlays" / pair["id"]
        folder.mkdir(parents=True, exist_ok=True)
        left, right, _ = geometry.align_corner_order(
            *read_board_corners(capture / "corners.npz"), settings["board_columns"]
        )
        left_image = geometry.decode((capture / "left.jpg").read_bytes())
        right_image = geometry.decode((capture / "right.jpg").read_bytes())
        for name, image, corners in (
            ("left", left_image, left),
            ("right", right_image, right),
            ("right-reversed", right_image, right[::-1].copy()),
        ):
            data = geometry.jpeg(board_preview(image, corners, settings))
            (folder / f"{name}.jpg").write_bytes(data)


class CalibrationWizard:
    """Serialize jobs and retain raw attempts, immutable splits and trial evidence."""

    def __init__(self, streams, root, acquisition, *, recorder=None, offline=False):
        self.streams, self.root, self.acquisition = streams, Path(root), acquisition
        self.recorder, self.offline = recorder, offline
        self.previous_frame = None
        self.lock = threading.RLock()
        self.session = None
        self.directory = None
        self.model = None
        self.job = {"state": "idle", "stage": "Create or resume a session", "percent": 0}
        self.worker = None
        self.frame = None
        self.tracker = None

    def _save(self):
        write_json(self.directory / "session.json", self.session)

    def _require_session(self):
        if self.session is None:
            raise ValueError("Create or resume a session first")
        if self.job["state"] == "running":
            raise ValueError("Calibration is running; wait for it to finish")

    def _dependency(self):
        try:
            cv, np = geometry.vision()
            return {"available": True, "opencv": cv.__version__, "numpy": np.__version__}
        except ValueError as exc:
            return {"available": False, "error": str(exc)}

    def status(self):
        with self.lock:
            sessions = []
            if self.root.exists():
                for path in sorted(self.root.glob("*/session.json"), reverse=True):
                    try:
                        saved = json.loads(path.read_text())
                        sessions.append(
                            {
                                "id": path.parent.name,
                                "created": saved["created_utc"],
                                "medium": saved["settings"]["medium"],
                                "fitted": bool(saved.get("fit_directory")),
                                "size": saved.get("image_size"),
                                "validation": saved.get("calibration", {})
                                .get("validation", {})
                                .get("status"),
                                "review_copy": bool(saved.get("review_source")),
                            }
                        )
                    except (OSError, ValueError, KeyError):
                        continue
            return {
                "defaults": geometry.DEFAULT_SETUP,
                "offline": self.offline,
                "acquisition": self.acquisition,
                "dependencies": self._dependency(),
                "sessions": sessions,
                "session": self.session,
                "job": dict(self.job),
                "calibration_loaded": self.model is not None,
                "tracking": self.tracker is not None,
            }

    def _snapshot(self):
        if self.offline:
            raise ValueError("Offline review has no camera streams")
        # TODO(D3): In external-trigger mode, pair frames by shared hardware trigger ID
        # instead of taking each stream's latest frame independently. Retest with a
        # moving checkerboard over 100 counted pulses. Check for missing, duplicate
        # or mismatched pairs and measure vertical corner errors (see pair 0035).
        raw, source = {}, {}
        for side, stream in self.streams.items():
            with stream.condition:
                if stream.frame is None or not stream.status()["live"]:
                    raise ValueError(f"{side} camera is not live")
                raw[side] = bytes(stream.frame)
                source[side] = {
                    "receiver_counter": stream.sequence,
                    "receipt_monotonic_s": stream.updated,
                    "sha256": hashlib.sha256(raw[side]).hexdigest(),
                }
        return raw, {
            "captured_utc": utc(),
            "sources": source,
            "acquisition": self.acquisition,
            "association": "Independent latest preview frames; NOT hardware event IDs",
            "d3_status": "BLOCKED",
            "timing_source": "Laptop receipt clocks",
        }

    def _images(self, raw):
        images = [geometry.decode(raw[side]) for side in ("left", "right")]
        if images[0].shape != images[1].shape:
            raise ValueError("Camera image sizes differ")
        return images

    def _corners(self, images):
        settings = self.session["settings"]
        return [geometry.detect(image, settings, right=i == 1) for i, image in enumerate(images)]

    def _write_raw(self, folder, raw, metadata):
        folder.mkdir(parents=True, exist_ok=False)
        for side, data in raw.items():
            (folder / f"{side}.jpg").write_bytes(data)
        write_json(folder / "source.json", metadata)

    def inspect(self, data=None):
        """Inspect a snapshot and optionally save that exact detected pair."""
        with self.lock:
            self._require_session()
            raw, metadata = self._snapshot()
            images = self._images(raw)
            settings = self.session["settings"]
            output, found, detected = {}, True, []
            for side, image in zip(("left", "right"), images, strict=True):
                try:
                    corners = geometry.detect(image, settings, right=side == "right")
                    detected.append(corners)
                except ValueError:
                    corners = None
                    found = False
                output[side] = image_data(board_preview(image, corners, settings))
            result = {"images": output, "detected_both": found}
            if data and data.get("auto_save") is True and found:
                duplicate = any(
                    previous["source"]["sources"][side]["sha256"]
                    == metadata["sources"][side]["sha256"]
                    for previous in self.session["pairs"]
                    for side in ("left", "right")
                )
                if duplicate:
                    result["auto_save"] = {"state": "skipped", "reason": "Frame already saved"}
                elif self._similar_pose(detected, images[0].shape[1]):
                    result["auto_save"] = {
                        "state": "skipped",
                        "reason": "Same board pose; move or tilt the board",
                    }
                else:
                    try:
                        saved = self._capture(data, snapshot=(raw, metadata), detected=detected)
                        result["auto_save"] = {"state": "saved", "pair_id": saved["pair"]["id"]}
                    except ValueError as exc:
                        result["auto_save"] = {"state": "stopped", "reason": str(exc)}
            return result

    def _similar_pose(self, corners, width):
        """Reject automatic samples with nearly unchanged corner geometry."""
        _, np = geometry.vision()
        threshold = max(5, width * 0.005)
        for pair in self.session["pairs"]:
            path = self.directory / "captures" / pair["id"] / "corners.npz"
            with np.load(path, allow_pickle=False) as previous:
                if all(
                    float(np.sqrt(np.mean(np.sum((current - previous[side]) ** 2, axis=2))))
                    <= threshold
                    for side, current in zip(("left", "right"), corners, strict=True)
                ):
                    return True
        return False

    def _reverse_origin(self, data):
        if self.session.get("split_frozen") or self.session.get("fit_directory"):
            raise ValueError("Frozen calibration split. Start a new session to change origins")
        if data.get("session_id") != self.session["id"]:
            raise ValueError("Active calibration session changed")
        capture_id, flipped = data.get("id"), data.get("flipped")
        if type(flipped) is not bool:
            raise ValueError("Specify whether to reverse the origin")
        pairs = self.session["pairs"]
        pair = next((p for p in pairs if p["id"] == capture_id), None)
        if pair is None:
            raise ValueError("Select a retained capture")
        if pair.get("flip_right_origin", False) != flipped:
            updated = pair | {"flip_right_origin": flipped}
            session = self.session | {
                "pairs": [updated if p is pair else p for p in pairs],
                "capture_edits": [
                    *self.session.get("capture_edits", []),
                    {
                        "utc": utc(),
                        "ids": [capture_id],
                        "action": "set_right_origin_flip",
                        "flipped": flipped,
                    },
                ],
            }
            write_json(self.directory / "session.json", session)
            self.session = session
        return {"id": capture_id, "flipped": flipped}

    def _edit_captures(self, data):
        if self.session.get("split_frozen") or self.session.get("fit_directory"):
            raise ValueError("Frozen calibration split. Start a new session to change captures")
        ids = data.get("ids")
        if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids):
            raise ValueError("Select capture IDs first")
        restore = data.get("restore") is True
        excluded = self.session.setdefault("excluded_pairs", [])
        source = excluded if restore else self.session["pairs"]
        selected = [p for p in source if p["id"] in ids]
        if set(ids) != {p["id"] for p in selected}:
            raise ValueError("Selection contains unavailable captures")
        destination = self.session["pairs"] if restore else excluded
        source[:] = [p for p in source if p["id"] not in ids]
        destination.extend(selected)
        destination.sort(key=lambda p: p["id"])
        self.session.setdefault("capture_edits", []).append(
            {
                "utc": utc(),
                "ids": ids,
                "action": "restore" if restore else "delete_from_calibration",
            }
        )
        self.session["coverage"] = self._coverage()
        self._save()
        return {"changed": len(selected), "raw_files_preserved": True}

    def _freeze_random_split(self):
        if self.session.get("split_frozen"):
            return
        pairs = self.session["pairs"]
        count = max(3, math.ceil(len(pairs) * 0.1))
        if len(pairs) - count < self.session["settings"]["training_goal"]:
            raise ValueError("Collect the training goal plus 10% held out (minimum three)")
        heldout = set(random.SystemRandom().sample([p["id"] for p in pairs], count))
        for pair in pairs:
            pair["role"] = "heldout" if pair["id"] in heldout else "training"
        self.session["split_policy"] = {
            "fraction": 0.1,
            "minimum": 3,
            "selection": "random before fitting",
        }
        self.session["split_frozen"] = {p["id"]: p["role"] for p in pairs}
        self.session["split_frozen_utc"] = utc()
        self.session["coverage"] = self._coverage()
        self._save()

    def _freeze_split(self):
        if not self.session.get("review_source"):
            self._freeze_random_split()
            return
        if self.session.get("split_frozen"):
            return
        pairs = self.session["pairs"]
        training = sum(p["role"] == "training" for p in pairs)
        if training < self.session["settings"]["training_goal"] or len(pairs) - training < 3:
            raise ValueError("Keep the training goal and at least three original held-out pairs")
        self.session["split_frozen"] = {p["id"]: p["role"] for p in pairs}
        self.session["split_frozen_utc"] = utc()
        self._save()

    def _coverage(self):
        records = [p for p in self.session["pairs"] if p["role"] == "training"]
        per_camera = {}
        for side in ("left", "right"):
            per_camera[side] = geometry.coverage([p["descriptors"][side] for p in records])
        # Report the less-covered camera, not an average that hides poor coverage.
        combined = [
            {**left, "percent": min(left["percent"], right["percent"])}
            for left, right in zip(per_camera["left"], per_camera["right"], strict=True)
        ]
        distances = [p["distance_mm"] for p in records if p.get("distance_mm") is not None]
        target = self.session["settings"]["test_distance_mm"]
        bins = {"near": False, "working": False, "far": False}
        for distance in distances:
            key = (
                "near"
                if distance < target * 0.75
                else ("far" if distance > target * 1.25 else "working")
            )
            bins[key] = True
        combined.append(
            {
                "label": "Tape distance ranges",
                "percent": round(sum(bins.values()) / 3 * 100),
                "span": max(distances) - min(distances) if distances else 0,
            }
        )
        return {
            "bars": combined,
            "per_camera": per_camera,
            "training": len(records),
            "heldout": sum(p["role"] == "heldout" for p in self.session["pairs"]),
            "tape_distance_mm": {
                "minimum": min(distances) if distances else None,
                "maximum": max(distances) if distances else None,
                "bins": bins,
                "near_below": target * 0.75,
                "far_above": target * 1.25,
            },
        }

    def _capture(self, data, *, snapshot=None, detected=None):
        self._require_session()
        if self.session.get("review_source"):
            raise ValueError("Review copies use the saved captures from the original session")
        if self.session.get("fit_directory") or self.session.get("split_frozen"):
            raise ValueError(
                "Split is frozen. Create a new session for additional calibration images"
            )
        if not self.acquisition.get("external_trigger") and data.get("stationary") is not True:
            raise ValueError(
                "Confirm target and rig are stationary and origins match before capture"
            )
        role = data.get("role")
        if role not in ("training", "heldout"):
            raise ValueError("Choose training or heldout before capture")
        if len(self.session["attempts"]) >= 150:
            raise ValueError("Session capture limit reached; create a new session")
        distance = data.get("distance_mm")
        if distance is not None:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise ValueError("Measured distance must be numeric or blank")
            if not 1 <= distance <= 100000:
                raise ValueError("Invalid measured distance")
        raw, metadata = snapshot if snapshot is not None else self._snapshot()
        metadata["stationary_confirmed"] = data.get("stationary") is True
        number = len(self.session["attempts"]) + 1
        folder = self.directory / "captures" / f"{number:04d}"
        self._write_raw(folder, raw, metadata)
        record = {
            "id": f"{number:04d}",
            "role": role,
            "source": metadata,
            "distance_mm": distance,
            "status": "FAILED",
        }
        self.session["attempts"].append(record)
        try:
            for previous in self.session["pairs"]:
                if any(
                    previous["source"]["sources"][s]["sha256"] == metadata["sources"][s]["sha256"]
                    for s in ("left", "right")
                ):
                    raise ValueError(
                        "Repeated camera frame; move the board and wait for new frames"
                    )
            images = self._images(raw)
            size = list(images[0].shape[1::-1])
            if self.session.get("image_size") not in (None, size):
                raise ValueError("Image resolution changed; start a new calibration session")
            corners = detected if detected is not None else self._corners(images)
            _, np = geometry.vision()
            np.savez(folder / "corners.npz", left=corners[0], right=corners[1])
            record["descriptors"] = {
                s: geometry.pose_descriptor(c, size, self.session["settings"])
                for s, c in zip(("left", "right"), corners, strict=True)
            }
            record["status"] = "COLLECTED"
            self.session["pairs"].append(dict(record))
            self.session["image_size"] = size
            self.session["coverage"] = self._coverage()
        except Exception as exc:
            record["error"] = str(exc)
            raise
        finally:
            write_json(folder / "attempt.json", record)
            self._save()
        return {"pair": record, "coverage": self.session["coverage"]}

    def _load_corners(self, pairs, normalize=True):
        output = []
        for record in pairs:
            left, right = read_board_corners(
                self.directory / "captures" / record["id"] / "corners.npz"
            )
            if normalize:
                left, right, _ = geometry.align_corner_order(
                    left,
                    right,
                    self.session["settings"]["board_columns"],
                    flip_right=record.get("flip_right_origin", False),
                )
            output.append((left, right))
        return output

    def _stage(self, stage, percent):
        with self.lock:
            self.job = {"state": "running", "stage": stage, "percent": percent}

    def _fit(self):
        try:
            cv, np = geometry.vision()
            training = [p for p in self.session["pairs"] if p["role"] == "training"]
            heldout = [p for p in self.session["pairs"] if p["role"] == "heldout"]
            folder = self.directory / ("fit-" + uuid.uuid4().hex[:10])
            folder.mkdir()
            self._stage("Fit intrinsics and stereo pose (OpenCV)", 15)
            model, metrics = geometry.fit_stereo(
                self._load_corners(training, normalize=False),
                self.session["settings"],
                tuple(self.session["image_size"]),
                flip_right_origins=[p.get("flip_right_origin", False) for p in training],
            )
            self._stage("Save and reload parameters and rectification maps", 55)
            np.savez_compressed(folder / "calibration.npz", **model)
            with np.load(folder / "calibration.npz", allow_pickle=False) as saved:
                model = {key: saved[key] for key in saved.files}
            self._stage("Evaluate reserved pairs (excluded from fitting)", 65)
            validation = geometry.heldout_errors(model, self._load_corners(heldout))
            report = {
                "created_utc": utc(),
                "settings": self.session["settings"],
                "acquisition": self.session["acquisition"],
                "model": "OpenCV pinhole + distortion; wet fit is an approximation",
                "metrics": metrics,
                "validation": validation,
                "training_ids": [p["id"] for p in training],
                "heldout_ids": [p["id"] for p in heldout],
                "corner_order_alignment": {
                    "method": "Camera-view row and column directions with operator overrides",
                    "manual_flip_ids": [
                        p["id"] for p in self.session["pairs"] if p.get("flip_right_origin")
                    ],
                    "right_reversed_ids": [
                        p["id"]
                        for p, corners in zip(
                            self.session["pairs"],
                            self._load_corners(self.session["pairs"], normalize=False),
                            strict=True,
                        )
                        if geometry.align_corner_order(
                            *corners,
                            self.session["settings"]["board_columns"],
                            flip_right=p.get("flip_right_origin", False),
                        )[2]
                    ],
                    "raw_detections_preserved": True,
                },
                "software": self._dependency(),
                "d3_status": "BLOCKED",
                "limitation": "Preview snapshots with unverified trigger-event association",
            }
            if source := self.session.get("review_source"):
                report["review_source"] = source
                validation["threshold_status"] = validation["status"]
                validation["status"] = "NOT TESTED"
                validation["note"] = "Review fit using previously evaluated held-out captures."
                fit_stage = f"Held-out threshold {validation['threshold_status']} (review fit)"
            else:
                fit_stage = f"Held-out geometry {validation['status']}"
            report["training_pose_estimates"] = []
            board = geometry.object_points(self.session["settings"])
            centre = board.mean(axis=0).reshape(3, 1)
            for pair, corners in zip(training, self._load_corners(training), strict=True):
                ok, rotation_vector, translation_vector = cv.solvePnP(
                    board, corners[0], model["K1"], model["D1"]
                )
                if ok:
                    rotation_matrix, _ = cv.Rodrigues(rotation_vector)
                    camera_centre = rotation_matrix @ centre + translation_vector
                    normal_z = abs(float(rotation_matrix[2, 2]))
                    report["training_pose_estimates"].append(
                        {
                            "pair_id": pair["id"],
                            "source": "Fitted pinhole board pose; not tape measurement",
                            "centre_range_mm": float(np.linalg.norm(camera_centre)),
                            "centre_depth_mm": float(camera_centre[2, 0]),
                            "tilt_degrees": float(np.degrees(np.arccos(np.clip(normal_z, 0, 1)))),
                            "roll_degrees": float(
                                np.degrees(np.arctan2(rotation_matrix[1, 0], rotation_matrix[0, 0]))
                            ),
                        }
                    )
            # Persist the actual matrices in portable JSON as well as the map archive.
            report["parameters"] = {
                key: model[key].tolist()
                for key in ("K1", "D1", "K2", "D2", "R", "T", "R1", "R2", "P1", "P2", "Q", "size")
            }
            for i, pair in enumerate(heldout):
                self._stage(f"Save held-out rectified views {i + 1}/{len(heldout)}", 70)
                capture = self.directory / "captures" / pair["id"]
                images = [
                    geometry.decode((capture / f"{s}.jpg").read_bytes()) for s in ("left", "right")
                ]
                rectified = geometry.rectify(model, *images)
                for side, image in zip(("left", "right"), rectified, strict=True):
                    (folder / f"heldout-{pair['id']}-{side}.jpg").write_bytes(geometry.jpeg(image))
                guides = np.hstack(rectified)
                for y in range(0, guides.shape[0], 60):
                    cv.line(guides, (0, y), (guides.shape[1], y), (0, 255, 120), 1)
                (folder / f"heldout-{pair['id']}-guides.jpg").write_bytes(geometry.jpeg(guides))
                if i == 0:
                    _, _, disparity, colored = geometry.disparity_view(
                        model, rectified, self.session["settings"]
                    )
                    np.save(folder / "disparity.npy", disparity)
                    (folder / "disparity.jpg").write_bytes(geometry.jpeg(colored))
            write_json(folder / "calibration.json", report)
            with self.lock:
                if self.session.get("fit_directory"):
                    self.session["trials"] = []
                    self.session.pop("d6", None)
                    self.frame, self.previous_frame, self.tracker = None, None, None
                self.model = model
                self.session["fit_directory"] = folder.name
                self.session["calibration"] = report
                self.session["files"] = [f"{folder.name}/{p.name}" for p in folder.iterdir()]
                self.job = {
                    "state": "complete",
                    "stage": fit_stage,
                    "percent": 100,
                }
                self.session["job"] = dict(self.job)
                self._save()
        except Exception as exc:
            with self.lock:
                self.job = {"state": "error", "stage": str(exc), "percent": 0}
                self.session["job"] = dict(self.job)
                self._save()

    def _recorded(self, data):
        if self.model is None or self.recorder is None:
            raise ValueError("Load a calibration and select a recording first")
        indices = {side: data.get(side) for side in ("left", "right")}
        raw, manifest = self.recorder.read_pair(
            data.get("id"), indices["left"], indices["right"], self.session["acquisition"]
        )
        metadata = {
            "recording_id": manifest["id"],
            "started_utc": manifest["started_utc"],
            "acquisition": manifest["acquisition"],
            "hosts": manifest["hosts"],
            "sources": {
                side: {"index": indices[side], "sha256": hashlib.sha256(image).hexdigest()}
                for side, image in raw.items()
            },
            "association": "Operator-selected recording indices, event association unverified",
            "d3_status": "BLOCKED",
            "timing_source": "File indices only, no exposure timing",
        }
        self.tracker = None
        return self._process(raw, metadata)

    def _live(self, data):
        self._require_session()
        if self.model is None:
            raise ValueError("Fit or reload a calibration first")
        raw, metadata = self._snapshot()
        if (
            self.frame
            and "recording_id" not in self.frame["source"]
            and all(
                source["receiver_counter"]
                == self.frame["source"]["sources"][side]["receiver_counter"]
                for side, source in metadata["sources"].items()
            )
        ):
            if data.get("frame_id") == self.frame["id"]:
                return {"waiting": True}
            return self._frame_response(self.frame)
        return self._process(raw, metadata)

    def _process(self, raw, metadata):
        images = self._images(raw)
        rectified = geometry.rectify(self.model, *images)
        views, projections, disparity, colored = geometry.disparity_view(
            self.model, rectified, self.session["settings"]
        )
        frame = {
            "id": uuid.uuid4().hex,
            "raw": raw,
            "source": metadata,
            "rectified": rectified,
            "views": views,
            "projections": projections,
            "disparity": disparity,
            "colored": colored,
            "created": time.monotonic(),
        }
        tracking = {"state": "off"}
        if self.tracker:
            try:
                if time.monotonic() - self.tracker["updated"] > 3:
                    raise ValueError("Tracking lost: frame gap exceeds three seconds")
                roi = geometry.track_roi(self.tracker["image"], views[0], self.tracker["roi"])
                # Failed depth does not fabricate a size, but optical tracking can continue.
                self.tracker = {"image": views[0], "roi": roi, "updated": time.monotonic()}
                tracking = {"state": "tracking", "roi": roi}
                try:
                    tracking["size"] = geometry.roi_size(projections, disparity, roi)
                except ValueError as exc:
                    tracking["error"] = str(exc)
            except ValueError as exc:
                tracking = {"state": "lost", "error": str(exc)}
                self.tracker = None
        frame["tracking"] = tracking
        # One live request can be in flight when the operator freezes the displayed view.
        self.previous_frame = self.frame if "recording_id" not in metadata else None
        self.frame = frame
        return self._frame_response(frame)

    def _frame_response(self, frame):
        left, right = frame["views"]
        return {
            "frame_id": frame["id"],
            "width": left.shape[1],
            "height": left.shape[0],
            "images": {
                "left": image_data(left),
                "right": image_data(right),
                "disparity": image_data(frame["colored"]),
            },
            "tracking": frame["tracking"],
            "source": frame["source"],
            "calibration_status": self.session["calibration"]["validation"]["status"],
            "warning": frame["source"]["association"],
        }

    def _frame(self, data, *, allow_previous=False):
        previous = self.previous_frame
        if (
            allow_previous
            and previous
            and "recording_id" not in previous["source"]
            and data.get("frame_id") == previous["id"]
        ):
            self.frame, self.previous_frame = previous, None
            self.tracker = None
        if self.frame is None or data.get("frame_id") != self.frame["id"]:
            raise ValueError("Displayed frame expired; refresh or freeze a new view")
        return self.frame

    def _save_view(self, frame, prefix):
        folder = self.directory / prefix / uuid.uuid4().hex[:12]
        self._write_raw(folder, frame["raw"], frame["source"])
        for side, image in zip(("left", "right"), frame["rectified"], strict=True):
            (folder / f"rectified-{side}.jpg").write_bytes(geometry.jpeg(image))
        (folder / "disparity.jpg").write_bytes(geometry.jpeg(frame["colored"]))
        _, np = geometry.vision()
        np.save(folder / "disparity.npy", frame["disparity"])
        write_json(
            folder / "view.json",
            {
                "frame_id": frame["id"],
                "settings": self.session["settings"],
                "calibration": self.session["fit_directory"],
                "projections": [p.tolist() for p in frame["projections"]],
                "tracking": frame.get("tracking", {"state": "off"}),
            },
        )
        return folder

    def _create(self, data, importing):
        _, np = geometry.vision()
        report = data.get("report") if importing else None
        model = None
        acquisition = self.acquisition
        if importing:
            if not isinstance(report, dict) or not isinstance(report.get("settings"), dict):
                raise ValueError("Choose an AusOcean calibration.json report")
            if data.get("confirmed") is not True:
                raise ValueError("Confirm matching optics, medium and image orientation")
            json.dumps(report, allow_nan=False)
            settings = geometry.validate_setup(report["settings"])
            model = geometry.imported_model(report)
            acquisition = report.get("acquisition", self.acquisition)
            if (
                not isinstance(acquisition, dict)
                or acquisition.keys() != self.acquisition.keys()
                or type(acquisition.get("external_trigger")) is not bool
                or acquisition.get("rotation_degrees") not in (0, 180)
                or not isinstance(acquisition.get("hosts"), dict)
                or (not self.offline and acquisition != self.acquisition)
                or acquisition.get("width") != int(model["size"][0])
            ):
                raise ValueError("Calibration acquisition settings differ from this preview")
        else:
            settings = geometry.validate_setup(data.get("settings", {}))
        name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        directory = self.root / name
        directory.mkdir(parents=True, exist_ok=False)
        session = {
            "id": name,
            "created_utc": utc(),
            "settings": settings,
            "pairs": [],
            "attempts": [],
            "trials": [],
            "files": [],
            "acquisition": acquisition,
            "d3_status": "BLOCKED",
        }
        if importing:
            folder = directory / "imported"
            folder.mkdir()
            write_json(folder / "calibration.json", report)
            np.savez_compressed(folder / "calibration.npz", **model)
            # An external report carries no independent capture set for local validation.
            session.update(
                imported=True,
                fit_directory=folder.name,
                image_size=model["size"].tolist(),
                calibration={"validation": {"status": "NOT TESTED"}},
                files=["imported/calibration.json", "imported/calibration.npz"],
                acquisition_inferred="acquisition" not in report,
            )
        self.directory, self.session, self.model = directory, session, model
        self.frame, self.previous_frame, self.tracker = None, None, None
        self.session["coverage"] = self._coverage()
        self.job = {
            "state": "idle",
            "stage": "Imported for sizing" if importing else "Capture varied checkerboard poses",
            "percent": 0,
        }
        session["job"] = dict(self.job)
        self._save()
        return {"id": name}

    def _create_review_copy(self, source_id):
        folder = self.safe_session(source_id)
        source = json.loads((folder / "session.json").read_text())
        if not source.get("fit_directory") or not source.get("split_frozen"):
            raise ValueError("Choose a completed calibration with saved captures")
        if not self.offline and source["acquisition"] != self.acquisition:
            raise ValueError("Saved acquisition mode/settings differ from this preview")
        for pair in source["pairs"]:
            pair["role"] = source["split_frozen"][pair["id"]]
        excluded = source.get("excluded_pairs", [])
        if not source.get("review_source"):
            excluded = [p | {"role": "training"} for p in excluded]
        name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        job = {"state": "idle", "stage": "Review saved calibration pairs", "percent": 0}
        session = {
            key: source[key]
            for key in ("settings", "pairs", "attempts", "image_size", "acquisition", "coverage")
        }
        session.update(
            id=name,
            created_utc=utc(),
            job=job,
            files=[],
            trials=[],
            d3_status="BLOCKED",
            excluded_pairs=excluded,
            capture_edits=source.get("capture_edits", []),
            split_policy={"selection": "Retained roles from the original split", "minimum": 3},
            review_source={"id": source_id, "fit_directory": source["fit_directory"]},
        )
        directory = self.root / name
        with tempfile.TemporaryDirectory(dir=self.root) as temporary:
            staged = Path(temporary) / name
            shutil.copytree(folder / "captures", staged / "captures")
            write_review_overlays(staged, session)
            write_json(staged / "session.json", session)
            staged.rename(directory)
        self.directory, self.session, self.job = directory, session, job
        self.model = self.frame = self.previous_frame = self.tracker = None
        return {"id": name}

    def action(self, action, data):
        with self.lock:
            if action in ("new", "import"):
                if self.job["state"] == "running":
                    raise ValueError("Wait for calibration to finish")
                return self._create(data, importing=action == "import")
            if action == "review-copy":
                if self.job["state"] == "running":
                    raise ValueError("Wait for calibration to finish")
                return self._create_review_copy(data.get("id"))
            if action == "load":
                if self.job["state"] == "running":
                    raise ValueError("Wait for calibration to finish")
                folder = self.safe_session(data.get("id", ""))
                session = json.loads((folder / "session.json").read_text())
                geometry.validate_setup(session["settings"])
                if not self.offline and session["acquisition"] != self.acquisition:
                    raise ValueError("Saved acquisition mode/settings differ from this preview")
                model = None
                if session.get("fit_directory"):
                    _, np = geometry.vision()
                    model_path = (folder / session["fit_directory"] / "calibration.npz").resolve()
                    if not model_path.is_relative_to(folder.resolve()):
                        raise ValueError("Invalid model path")
                    with np.load(model_path, allow_pickle=False) as archive:
                        model = {key: archive[key] for key in archive.files}
                self.directory, self.session, self.model = folder, session, model
                self.frame, self.previous_frame, self.tracker = None, None, None
                self.job = session.get(
                    "job", {"state": "idle", "stage": "Session resumed", "percent": 0}
                )
                if self.job["state"] == "running":
                    self.job = {
                        "state": "error",
                        "stage": "Previous fit interrupted; retry allowed",
                        "percent": 0,
                    }
                return {"id": session["id"]}
            self._require_session()
            if action == "inspect":
                return self.inspect(data)
            if action == "capture":
                return self._capture(data)
            if action == "edit-captures":
                return self._edit_captures(data)
            if action == "reverse-origin":
                return self._reverse_origin(data)
            if action == "reprocess":
                if not self.session.get("split_frozen") or not self.session.get("calibration"):
                    raise ValueError("Generate the first calibration before reprocessing")
                self.session.setdefault("previous_fits", []).append(
                    {
                        "archived_utc": utc(),
                        "fit_directory": self.session["fit_directory"],
                        "calibration": self.session["calibration"],
                        "files": list(self.session["files"]),
                        "trials": list(self.session["trials"]),
                        "d6": self.session.get("d6"),
                    }
                )
                self._save()
                self._stage("Reprocess saved captures with the existing frozen split", 5)
                self.worker = threading.Thread(
                    target=self._fit, daemon=True, name="stereo-calibration"
                )
                self.worker.start()
                return dict(self.job)
            if action == "fit":
                if self.model is not None:
                    raise ValueError("Calibration already saved; create a new session to refit")
                self._freeze_split()
                self._stage("Freeze split and prepare calibration", 5)
                self.worker = threading.Thread(
                    target=self._fit, daemon=True, name="stereo-calibration"
                )
                self.worker.start()
                return dict(self.job)
            if action == "recorded":
                return self._recorded(data)
            if action == "live":
                return self._live(data)
            if action == "stop-tracking":
                frame = (
                    self._frame(data, allow_previous=True) if data.get("frame_id") else self.frame
                )
                if frame is not None:
                    frame["tracking"] = {"state": "off"}
                self.tracker = None
                return {"state": "off"}
            if action in ("roi", "size"):
                tracking = action == "roi"
                frame = self._frame(data, allow_previous=not tracking)
                if tracking and "recording_id" in frame["source"]:
                    raise ValueError("Tracking requires live camera frames")
                if tracking and time.monotonic() - frame["created"] > 15:
                    raise ValueError(
                        "ROI selection view is over 15 seconds old; refresh before tracking"
                    )
                roi = data.get("roi")
                if not isinstance(roi, list) or len(roi) != 4:
                    raise ValueError("Invalid ROI")
                _, np = geometry.vision()
                if not np.isfinite(np.asarray(roi, float)).all():
                    raise ValueError("Invalid ROI coordinates")
                roi = [int(v) for v in roi]
                # Validate bounds even if disparity is unavailable.
                x, y, w, h = roi
                height, width = frame["views"][0].shape[:2]
                if x < 0 or y < 0 or min(w, h) < 12 or x + w > width or y + h > height:
                    raise ValueError(
                        "Draw a rectangle entirely inside the left view, minimum 12 px"
                    )
                self.tracker = None
                if tracking:
                    self.tracker = {
                        "image": frame["views"][0],
                        "roi": roi,
                        "updated": time.monotonic(),
                    }
                result = {"state": "tracking" if tracking else "frozen", "roi": roi}
                try:
                    if tracking and time.monotonic() - frame["created"] > 3:
                        raise ValueError(
                            "ROI selected; waiting for fresh tracking frame before sizing"
                        )
                    result["size"] = geometry.roi_size(
                        frame["projections"], frame["disparity"], roi
                    )
                except ValueError as exc:
                    result["error"] = str(exc)
                frame["tracking"] = result
                return result
            if action == "save-view":
                folder = self._save_view(self._frame(data, allow_previous=True), "views")
                return {"directory": str(folder), "files": self._register(folder)}
            if action == "measure":
                return self._measure(data)
            if action == "export":
                name = "evidence-" + uuid.uuid4().hex[:10] + ".zip"
                target = self.directory / name
                with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as archive:
                    for path in sorted(self.directory.rglob("*")):
                        if path.is_file() and path.suffix not in (".zip", ".tmp"):
                            archive.write(path, path.relative_to(self.directory))
                return {"url": f"/wizard/file/{self.session['id']}/{name}"}
            raise ValueError("Unknown wizard action")

    def _register(self, folder):
        names = [
            str(p.relative_to(self.directory)) for p in sorted(folder.iterdir()) if p.is_file()
        ]
        self.session["files"].extend(names)
        self._save()
        return names

    def _measure(self, data):
        frame = self._frame(data)
        if "recording_id" in frame["source"]:
            raise ValueError("D6 trials require a fresh live capture")
        settings = self.session["settings"]
        if settings["medium"] != "air":
            raise ValueError(
                "D6 acceptance trials are above water; use saved views for pool exploration"
            )
        if self.session["calibration"]["validation"]["status"] != "PASS":
            raise ValueError("Held-out calibration must pass before D6 acceptance trials")
        if data.get("stationary_at_distance") is not True:
            raise ValueError("Confirm stationary target at the agreed measured distance")
        if any(
            any(
                trial["source"]["sources"][s]["sha256"] == frame["source"]["sources"][s]["sha256"]
                for s in ("left", "right")
            )
            for trial in self.session["trials"]
        ):
            raise ValueError("This capture is already a trial; refresh and capture independently")
        cv, np = geometry.vision()
        left, right = data.get("left", []), data.get("right", [])
        h, w = frame["views"][0].shape[:2]
        for points in (left, right):
            a = np.asarray(points, float)
            if a.shape != (2, 2) or not np.isfinite(a).all() or np.any(a < 0):
                raise ValueError("Select two endpoints in each image")
            if np.any(a[:, 0] >= w) or np.any(a[:, 1] >= h):
                raise ValueError("Endpoint outside image")
        # Save the attempted trial even if geometry is invalid.
        folder = self._save_view(frame, "trials")
        result = {
            "id": folder.name,
            "source": frame["source"],
            "left": left,
            "right": right,
            "known_mm": settings["known_dimension_mm"],
            "distance_mm": settings["test_distance_mm"],
            "distance_source": "Operator confirms tape-measured setup; not sensor-estimated range",
            "calibration": self.session["fit_directory"],
            "status": "FAIL",
        }
        try:
            length = geometry.endpoint_length(frame["projections"], left, right)
            error = abs(length - result["known_mm"])
            result.update(
                length_mm=length,
                absolute_error_mm=error,
                percent_error=100 * error / result["known_mm"],
                status="PASS" if error / result["known_mm"] <= 0.2 else "FAIL",
            )
        except ValueError as exc:
            result["error"] = str(exc)
        annotated = []
        for image, points in zip(frame["views"], (left, right), strict=True):
            image = image.copy()
            a, b = [tuple(int(v) for v in p) for p in points]
            cv.line(image, a, b, (0, 255, 200), 2)
            for label, point in zip(("A", "B"), (a, b), strict=True):
                cv.circle(image, point, 6, (0, 255, 200), 2)
                cv.putText(image, label, point, cv.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 200), 2)
            cv.putText(
                image,
                f"{result['status']} {result.get('length_mm', 0):.1f} mm"
                f" / known {result['known_mm']} mm",
                (15, 30),
                cv.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 200),
                2,
            )
            annotated.append(image)
        (folder / "annotated.jpg").write_bytes(geometry.jpeg(np.hstack(annotated)))
        write_json(folder / "measurement.json", result)
        self.session["trials"].append(result)
        trials = self.session["trials"]
        # First three form the immutable acceptance run; later attempts remain exploratory.
        status = (
            "NOT TESTED"
            if len(trials) < 3
            else ("PASS" if sum(t["status"] == "PASS" for t in trials[:3]) >= 2 else "FAIL")
        )
        self.session["d6"] = {
            "status": status,
            "trial_ids": [t["id"] for t in trials[:3]],
            "note": "First three separately captured attempts; D3 remains BLOCKED",
        }
        self._register(folder)
        return result

    def safe_session(self, name):
        if not isinstance(name, str) or not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{8}", name):
            raise ValueError("Invalid session ID")
        directory = (self.root / name).resolve()
        if not directory.is_relative_to(self.root.resolve()):
            raise ValueError("Session outside evidence directory")
        return directory

    def artifact(self, session, relative):
        folder = self.safe_session(session)
        path = (folder / relative).resolve()
        if not path.is_relative_to(folder) or not path.is_file():
            raise ValueError("Invalid artifact path")
        if path.suffix not in (".jpg", ".json", ".npz", ".npy", ".zip"):
            raise ValueError("Unsupported evidence file")
        return path

    def capture_preview(self, session, capture_id, side):
        if not re.fullmatch(r"[0-9]{4}", capture_id) or side not in ("left", "right"):
            raise ValueError("Invalid capture preview URL")
        index = self.artifact(session, "session.json")
        saved = json.loads(index.read_text())
        pairs = saved["pairs"] + saved.get("excluded_pairs", [])
        pair = next((p for p in pairs if p["id"] == capture_id), None)
        if pair is None:
            raise ValueError("Capture unavailable")
        if saved.get("review_source"):
            flipped = side == "right" and pair.get("flip_right_origin")
            variant = "right-reversed" if flipped else side
            try:
                overlay = self.artifact(session, f"review-overlays/{capture_id}/{variant}.jpg")
            except ValueError:
                pass  # Earlier review copies render from saved detections.
            else:
                return overlay.read_bytes()
        folder = f"captures/{capture_id}"
        settings = saved["settings"]
        left, right = read_board_corners(self.artifact(session, f"{folder}/corners.npz"))
        left, right, _ = geometry.align_corner_order(
            left, right, settings["board_columns"], flip_right=pair.get("flip_right_origin", False)
        )
        raw = self.artifact(session, f"{folder}/{side}.jpg").read_bytes()
        corners = left if side == "left" else right
        return geometry.jpeg(board_preview(geometry.decode(raw), corners, settings))

    def close(self):
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=10)
