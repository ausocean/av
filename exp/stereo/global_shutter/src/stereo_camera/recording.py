"""Local preview recordings with original JPEGs and downloadable video exports."""

import json
import logging
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)
SESSION_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


class RecordingManager:
    """Serialize recording state and preserve each received frame on the laptop."""

    def __init__(
        self,
        root: Path,
        fps: int,
        hosts: dict[str, str],
        external_trigger: bool = False,
        rotation_degrees: int = 0,
    ):
        """Initialise storage settings without starting a recording.

        Args:
            root: Local output directory, never a Pi recording directory.
            fps: Requested preview rate used for constant-rate video exports.
            hosts: Camera side to SSH alias mapping for provenance.
            external_trigger: Whether acquisition requires existing sensor trigger mode 1.
            rotation_degrees: Capture orientation recorded in the manifest.
        """
        self.root = root.resolve()
        self.fps = fps
        self.hosts = hosts
        self.rotation_degrees = rotation_degrees
        self.external_trigger = external_trigger
        self.lock = threading.RLock()
        self.current: dict[str, Any] | None = None
        self.worker: threading.Thread | None = None
        self.started = 0.0

    def start(self) -> dict[str, Any]:
        """Start a unique recording, refusing an active or unfinished export."""
        with self.lock:
            if self.current and self.current["state"] in ("recording", "exporting"):
                raise ValueError("Stop the current recording and wait for its exports first")
            session_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
            directory = self.root / session_id
            directory.mkdir(parents=True, exist_ok=False)
            for side in self.hosts:
                (directory / side).mkdir()
            self.current = {
                "id": session_id,
                "state": "recording",
                "started_utc": datetime.now(UTC).isoformat(),
                "hosts": self.hosts,
                "requested_fps": self.fps,
                "frames": dict.fromkeys(self.hosts, 0),
                "error": "",
                "videos": [],
                "frames_zip": False,
                "acquisition": {
                    "trigger_mode": int(self.external_trigger),
                    "event_identifiers_available": False,
                    "rotation_degrees": self.rotation_degrees,
                },
                "timing_note": (
                    "External-trigger mode 1, fixed shutter 6000 us, gain 1, "
                    "colour gains 2.4/2.2. Event association is unverified. "
                    if self.external_trigger
                    else "Independent free-running frames. "
                )
                + "Counters are local preview "
                "counters, not trigger IDs. Timestamps are laptop arrival times, not exposures. "
                "MP4 playback uses the requested constant frame rate, not measured timing.",
            }
            self.started = time.monotonic()
            self._save()
            LOGGER.info("Recording started: %s", directory)
            return dict(self.current)

    def _save(self) -> None:
        if self.current is None:
            return
        directory = self.root / self.current["id"]
        temporary = directory / "manifest.tmp"
        temporary.write_text(json.dumps(self.current, indent=2) + "\n", encoding="utf-8")
        temporary.replace(directory / "manifest.json")

    def append(self, side: str, frame: bytes, sequence: int) -> None:
        """Persist one original frame and its arrival record while recording.

        Args:
            side: Left or right camera.
            frame: Original JPEG bytes received from the Pi.
            sequence: Preview receiver counter, not a trigger identifier.
        """
        with self.lock:
            if self.current is None or self.current["state"] != "recording":
                return
            try:
                count = self.current["frames"][side] + 1
                relative = f"{side}/frame-{count:06d}.jpg"
                directory = self.root / self.current["id"]
                with (directory / relative).open("xb") as output:
                    output.write(frame)
                record = {
                    "side": side,
                    "file": relative,
                    "preview_sequence": sequence,
                    "arrival_utc": datetime.now(UTC).isoformat(),
                    "elapsed_s": time.monotonic() - self.started,
                }
                with (directory / "frames.jsonl").open("a", encoding="utf-8") as output:
                    output.write(json.dumps(record) + "\n")
                self.current["frames"][side] = count
            except OSError as exc:
                self.current["state"] = "error"
                self.current["error"] = f"Recording stopped: {exc}; existing files retained"
                LOGGER.error("%s", self.current["error"])
                try:
                    self._save()
                except OSError:
                    LOGGER.error("Could not update manifest; raw recording files retained")

    def stop(self) -> dict[str, Any]:
        """Stop accepting frames and start background MP4/ZIP export."""
        with self.lock:
            if self.current is None:
                raise ValueError("No recording to stop")
            if self.current["state"] == "recording" or (
                self.current["state"] == "error" and "stopped_utc" not in self.current
            ):
                previous = self.current
                self.current = previous | {
                    "state": "exporting",
                    "stopped_utc": datetime.now(UTC).isoformat(),
                    "duration_s": time.monotonic() - self.started,
                }
                try:
                    self._save()
                    worker = threading.Thread(target=self._export, daemon=False)
                    worker.start()
                except (OSError, RuntimeError):
                    self.current = previous
                    try:
                        self._save()
                    except OSError:
                        LOGGER.error("Could not restore recording manifest; raw files retained")
                    raise
                self.worker = worker
            return dict(self.current)

    def _export(self) -> None:
        try:
            self._write_exports()
        except OSError as exc:
            with self.lock:
                self.current.update(state="error", error=f"Export failed: {exc}. Raw files kept")
                try:
                    self._save()
                except OSError:
                    LOGGER.error("Could not save export failure; raw files retained")
            LOGGER.error("Recording export failed: %s", exc)

    def _write_exports(self) -> None:
        with self.lock:
            session = dict(self.current)
        directory = self.root / session["id"]
        errors = [session["error"]] if session["error"] else []
        videos = []
        for side, count in session["frames"].items():
            if not count:
                errors.append(f"No {side} frames recorded")
                continue
            if shutil.which("ffmpeg") is None:
                errors.append("FFmpeg unavailable; original frames are retained")
                break
            command = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-framerate",
                str(self.fps),
                "-i",
                str(directory / side / "frame-%06d.jpg"),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(directory / f"{side}.mp4"),
            ]
            try:
                result = subprocess.run(command, capture_output=True, timeout=300, check=False)
                (directory / f"{side}-export.log").write_bytes(result.stderr)
                if result.returncode:
                    errors.append(f"{side} video export failed; original JPEGs retained")
                else:
                    videos.append(side)
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"{side} video export failed: {exc}")
        with self.lock:
            self.current.update(videos=videos, error="; ".join(errors))
            self._save()
        try:
            with zipfile.ZipFile(directory / "frames.zip", "x", zipfile.ZIP_STORED) as archive:
                for path in sorted(directory.glob("*/frame-*.jpg")):
                    archive.write(path, path.relative_to(directory))
                archived_manifest = dict(self.current)
                archived_manifest.update(frames_zip=True, state="ready" if not errors else "error")
                archive.writestr("manifest.json", json.dumps(archived_manifest, indent=2))
                if (directory / "frames.jsonl").exists():
                    archive.write(directory / "frames.jsonl", "frames.jsonl")
            with self.lock:
                self.current.update(frames_zip=True, state="ready" if not errors else "error")
                self._save()
        except OSError as exc:
            with self.lock:
                self.current.update(state="error", error=f"{self.current['error']} ZIP: {exc}")
                self._save()
        LOGGER.info("Recording export finished: %s", session["id"])

    def status(self) -> dict[str, Any]:
        """Return the current session and preserved download links after restart."""
        with self.lock:
            sessions = []
            if self.root.exists():
                for path in sorted(self.root.glob("*/manifest.json"), reverse=True):
                    try:
                        item = json.loads(path.read_text(encoding="utf-8"))
                        if self.current and item["id"] == self.current["id"]:
                            item = dict(self.current)
                        elif item["state"] in ("recording", "exporting"):
                            item.update(state="interrupted", error="Server stopped. Raw files kept")
                        sessions.append(item)
                    except (OSError, ValueError, KeyError):
                        LOGGER.warning("Cannot read recording manifest %s", path)
            return {"current": self.current, "sessions": sessions}

    def read_pair(self, session_id, left, right, acquisition):
        """Read original JPEGs by independent 1-based indices, never by supplied paths."""
        if not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id):
            raise ValueError("Invalid recording ID")
        folder = self.root / session_id
        if folder.is_symlink() or (folder / "manifest.json").is_symlink():
            raise ValueError("Invalid recording path")
        manifest = json.loads((folder / "manifest.json").read_text())
        if manifest["id"] != session_id or manifest["state"] not in ("ready", "error"):
            raise ValueError("Select a finished recording")
        mode = manifest.get("acquisition", {})
        if (
            mode.get("rotation_degrees") not in (0, 180)
            or mode["rotation_degrees"] != acquisition.get("rotation_degrees")
            or manifest.get("hosts") != acquisition.get("hosts")
            or mode.get("trigger_mode") != int(acquisition["external_trigger"])
        ):
            raise ValueError(
                "Recording camera order, rotation or trigger mode differs or is unknown"
            )
        raw = {}
        for side, index in (("left", left), ("right", right)):
            if type(index) is not int or not 1 <= index <= manifest["frames"][side]:
                raise ValueError(f"Invalid {side} frame number")
            path = folder / side / f"frame-{index:06d}.jpg"
            if not path.resolve().is_relative_to(folder):
                raise ValueError("Invalid recording frame path")
            raw[side] = path.read_bytes()
        return raw, manifest

    def download(self, session_id: str, name: str) -> Path:
        """Resolve only completed, allowlisted downloads beneath this output root.

        Args:
            session_id: Generated session identifier.
            name: One of frames.zip, left.mp4 or right.mp4.

        Returns:
            Existing completed export file.

        Raises:
            ValueError: If the request is invalid or the export is not ready.
        """
        allowed = ("frames.zip", "left.mp4", "right.mp4")
        if not SESSION_ID.fullmatch(session_id) or name not in allowed:
            raise ValueError("Invalid recording download")
        with self.lock:
            if self.current and self.current["id"] == session_id:
                if self.current["state"] in ("recording", "exporting"):
                    raise ValueError("Wait for recording exports to finish")
            path = self.root / session_id / name
            manifest = json.loads((path.parent / "manifest.json").read_text(encoding="utf-8"))
            if name.endswith(".mp4") and name.split(".")[0] not in manifest["videos"]:
                raise ValueError("Video export unavailable")
            if name == "frames.zip" and not manifest["frames_zip"]:
                raise ValueError("Frame archive unavailable")
            if not path.is_file():
                raise ValueError("Export file unavailable")
            return path

    def close(self) -> None:
        """Finish an active recording during a normal server shutdown."""
        with self.lock:
            if self.current and (
                self.current["state"] == "recording"
                or (self.current["state"] == "error" and "stopped_utc" not in self.current)
            ):
                self.stop()
        if self.worker:
            self.worker.join()
