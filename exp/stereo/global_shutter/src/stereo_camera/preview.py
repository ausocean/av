"""Local MJPEG focus preview over SSH; frames are not synchronised pairs."""

import json
import logging
import shlex
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from stereo_camera.recording import RecordingManager
from stereo_camera.wizard import CalibrationWizard

LOGGER = logging.getLogger(__name__)
MAX_FRAME_BYTES = 8 * 1024 * 1024


def extract_jpegs(buffer: bytearray) -> list[bytes]:
    """Extract complete JPEGs, retaining a bounded partial frame between reads.

    Args:
        buffer: Mutable MJPEG bytes, updated to contain only unconsumed data.

    Returns:
        Complete JPEG images in byte-stream order.

    Raises:
        ValueError: If a partial frame exceeds the maximum permitted size.
    """
    frames = []
    while True:
        start = buffer.find(b"\xff\xd8")
        if start < 0:
            buffer[:] = buffer[-1:] if buffer.endswith(b"\xff") else b""
            break
        del buffer[:start]
        end = buffer.find(b"\xff\xd9", 2)
        if end < 0:
            if len(buffer) > MAX_FRAME_BYTES:
                raise ValueError("Oversized or incomplete MJPEG frame")
            break
        if end + 2 > MAX_FRAME_BYTES:
            raise ValueError("Oversized MJPEG frame")
        frames.append(bytes(buffer[: end + 2]))
        del buffer[: end + 2]
    return frames


class CameraStream:
    """Own one SSH acquisition process and its latest frame for all viewers."""

    def __init__(
        self,
        host: str,
        config: dict[str, Any],
        width: int,
        fps: int,
        external_trigger: bool = False,
    ):
        """Initialise a stream without changing hardware state.

        Args:
            host: Validated SSH alias.
            config: Validated connection configuration.
            width: Even output width; height retains the native sensor aspect.
            fps: Requested preview frame rate, not a measured trigger rate.
            external_trigger: Require existing trigger mode 1 and fixed exposure controls.
        """
        self.host = host
        self.condition = threading.Condition()
        self.frame: bytes | None = None
        self.sequence = 0
        self.updated = 0.0
        self.error = ""
        self.last_stderr = ""
        self.reconnects = 0
        self.process: subprocess.Popen | None = None
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None
        self.recorder: RecordingManager | None = None
        self.side = ""
        height = round(width * 1088 / 1456 / 2) * 2
        controls = (
            ["--shutter", "6000", "--gain", "1", "--awbgains", "2.4,2.2"]
            if external_trigger
            else ["--awb", "auto"]
        )
        camera = shlex.join(
            [
                "rpicam-vid",
                "--config",
                "/dev/null",
                "--nopreview",
                "--rotation",
                "180",
                "--timeout",
                "0",
                "--width",
                str(width),
                "--height",
                str(height),
                "--framerate",
                str(fps),
                "--codec",
                "mjpeg",
                "--quality",
                "85",
                *controls,
                "--flush",
                "--output",
                "-",
            ]
        )
        mode = int(external_trigger)
        # Acquisition checks existing state; it never changes GPIO or trigger mode.
        remote = (
            "test -r /sys/module/imx296/parameters/trigger_mode || "
            '{ echo "ERROR: IMX296 trigger parameter unavailable; check camera detection '
            'and connection" >&2; exit 2; }; '
            f'test "$(cat /sys/module/imx296/parameters/trigger_mode)" = {mode} || '
            f'{{ echo "Preview requires existing trigger_mode={mode}" >&2; exit 2; }}; '
            f"cd /tmp && exec {camera}"
        )
        if external_trigger:
            pipeline = json.dumps(
                {
                    "version": 1.0,
                    "target": "bcm2835",
                    "pipeline_handler": {
                        "min_unicam_buffers": 2,
                        "min_total_unicam_buffers": 4,
                        "disable_startup_frame_drops": True,
                        "raw_mandatory_stream": True,
                        "output0_mandatory_stream": True,
                        "camera_timeout_value_ms": 60000,
                    },
                }
            )
            remote = remote.replace(
                f"cd /tmp && exec {camera}",
                "umask 077; d=$(mktemp -d /tmp/ausocean-preview.XXXXXXXX) || exit 2; "
                f'printf %s {shlex.quote(pipeline)} > "$d/pipeline.json"; '
                'cd /tmp && LIBCAMERA_RPI_CONFIG_FILE="$d/pipeline.json" '
                f"exec {camera}",
            )
        self.command = [
            "ssh",
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            "ServerAliveInterval=15",
            "-o",
            "ServerAliveCountMax=4",
            "-o",
            f"ConnectTimeout={config['connect_timeout_s']}",
            host,
            remote,
        ]

    def start(self) -> None:
        """Start the acquisition worker once."""
        self.thread = threading.Thread(target=self._run, name=self.host, daemon=True)
        self.thread.start()

    def _read_errors(self, process: subprocess.Popen) -> None:
        if process.stderr is None:
            return
        for line in process.stderr:
            message = line.decode(errors="replace").strip()
            # Routine libcamera INFO output is not an SSH failure diagnostic.
            if message and (not message.startswith("[") or "ERROR" in message or "WARN" in message):
                with self.condition:
                    self.last_stderr = message[-500:]
            LOGGER.debug("%s: %s", self.host, message)
            if (
                "ERROR" in message
                or "Permission denied" in message
                or "requires existing" in message
            ):
                with self.condition:
                    self.error = message[-500:]

    def _run(self) -> None:
        """Reconnect until explicitly stopped; never prompt for authentication."""
        delay = 1
        while not self.stopping.is_set():
            previous = self.sequence
            self._run_once()
            if self.stopping.is_set():
                break
            with self.condition:
                self.reconnects += 1
            if self.sequence > previous:
                delay = 1
            LOGGER.warning("%s: reconnecting in %s seconds", self.host, delay)
            if self.stopping.wait(delay):
                break
            delay = min(delay * 2, 30)

    def _run_once(self) -> None:
        process = None
        error_thread = None
        try:
            LOGGER.info("Starting focus preview on %s", self.host)
            with self.condition:
                self.last_stderr = ""
            process = subprocess.Popen(self.command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            with self.condition:
                self.process = process
            error_thread = threading.Thread(target=self._read_errors, args=(process,), daemon=True)
            error_thread.start()
            if self.stopping.is_set():
                process.terminate()
            buffer = bytearray()
            if process.stdout is None:
                raise OSError("Camera output pipe unavailable")
            while not self.stopping.is_set():
                chunk = process.stdout.read1(65536)
                if not chunk:
                    break
                buffer.extend(chunk)
                for frame in extract_jpegs(buffer):
                    with self.condition:
                        self.frame = frame
                        self.error = ""
                        self.sequence += 1
                        self.updated = time.monotonic()
                        sequence = self.sequence
                        self.condition.notify_all()
                    if self.recorder is not None:
                        self.recorder.append(self.side, frame, sequence)
            code = process.wait(timeout=5)
            error_thread.join(timeout=2)
            if not self.stopping.is_set():
                detail = f": {self.last_stderr}" if self.last_stderr else ""
                raise OSError(f"Camera stream ended (SSH exit {code}){detail}")
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            with self.condition:
                self.error = str(exc)
                self.condition.notify_all()
            LOGGER.error("%s: %s", self.host, self.error)
        finally:
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                if process.stdout:
                    process.stdout.close()
                if error_thread is not None:
                    error_thread.join(timeout=2)
                if process.stderr:
                    process.stderr.close()
            with self.condition:
                self.process = None

    def stop(self) -> None:
        """Stop this session's SSH stream without touching unrelated processes."""
        self.stopping.set()
        with self.condition:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
            self.condition.notify_all()
        if self.thread is not None:
            self.thread.join(timeout=12)

    def status(self) -> dict[str, Any]:
        """Return frame freshness and errors; counters are preview counters only."""
        with self.condition:
            age = time.monotonic() - self.updated if self.updated else None
            return {
                "host": self.host,
                "frames": self.sequence,
                "age_s": age,
                "live": age is not None and age < 3 and not self.error,
                "error": self.error,
                "reconnects": self.reconnects,
            }


def serve_preview(
    config: dict[str, Any],
    port: int,
    width: int,
    fps: int,
    recording_dir: Path = Path("results/recordings"),
    external_trigger: bool = False,
    offline: bool = False,
) -> None:
    """Serve a loopback-only page and two latest-frame MJPEG streams.

    Args:
        config: Validated SSH configuration.
        port: Laptop loopback HTTP port.
        width: Requested even image width.
        fps: Requested frame rate.
        recording_dir: Local directory for operator-requested recordings and exports.
        external_trigger: Require external-trigger mode instead of free-running mode.
        offline: Serve saved recordings without starting camera workers.
    """
    streams = {
        side: CameraStream(config[f"{side}_host"], config, width, fps, external_trigger)
        for side in ("left", "right")
    }
    recorder = RecordingManager(
        recording_dir,
        fps,
        {side: config[f"{side}_host"] for side in streams},
        external_trigger=external_trigger,
        rotation_degrees=180,
    )
    for side, stream in streams.items():
        stream.recorder, stream.side = recorder, side
    assets = {
        "/" + name: (files("stereo_camera").joinpath(name).read_bytes(), mime + "; charset=utf-8")
        for name, mime in (
            ("wizard.html", "text/html"),
            ("workspace.css", "text/css"),
            ("workspace.js", "text/javascript"),
        )
    }
    wizard = CalibrationWizard(
        streams,
        recording_dir.parent / "calibration",
        {
            "external_trigger": external_trigger,
            "rotation_degrees": 180,
            "width": width,
            "requested_fps": fps,
            "hosts": {side: config[f"{side}_host"] for side in streams},
        },
        recorder=recorder,
        offline=offline,
    )

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            LOGGER.debug(fmt, *args)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/wizard"):
                path = "/wizard.html"
            if path in assets:
                self._send(*assets[path])
            elif path in ("/wizard/status", "/wizard/inspect"):
                try:
                    result = wizard.status() if path.endswith("status") else wizard.inspect()
                    self._send(json.dumps(result, allow_nan=False).encode(), "application/json")
                except (ValueError, OSError) as exc:
                    self._send(json.dumps({"error": str(exc)}).encode(), "application/json", 409)
            elif path.startswith("/wizard/capture-preview/"):
                try:
                    parts = unquote(path).split("/")
                    if len(parts) != 6:
                        raise ValueError("Invalid capture preview URL")
                    preview = wizard.capture_preview(*parts[3:])
                except (ValueError, OSError, KeyError) as exc:
                    self.send_error(404, str(exc))
                else:
                    self._send(preview, "image/jpeg")
            elif path.startswith("/wizard/file/"):
                try:
                    parts = unquote(path).split("/", 4)
                    if len(parts) != 5:
                        raise ValueError("Invalid evidence URL")
                    artifact = wizard.artifact(parts[3], parts[4])
                    types = {
                        ".jpg": "image/jpeg",
                        ".json": "application/json",
                        ".zip": "application/zip",
                    }
                    self.send_response(200)
                    self.send_header(
                        "Content-Type", types.get(artifact.suffix, "application/octet-stream")
                    )
                    self.send_header("Content-Length", str(artifact.stat().st_size))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    with artifact.open("rb") as source:
                        shutil.copyfileobj(source, self.wfile)
                except (ValueError, OSError) as exc:
                    self.send_error(404, str(exc))
            elif path == "/status":
                self._send(
                    json.dumps({k: s.status() for k, s in streams.items()}).encode(),
                    "application/json",
                )
            elif path == "/recording":
                self._send(json.dumps(recorder.status()).encode(), "application/json")
            elif path.startswith("/download/"):
                parts = path.split("/")
                try:
                    if len(parts) != 4:
                        raise ValueError("Invalid download")
                    download = recorder.download(parts[2], parts[3])
                    self.send_response(200)
                    self.send_header(
                        "Content-Type",
                        "application/zip" if download.suffix == ".zip" else "video/mp4",
                    )
                    self.send_header("Content-Length", str(download.stat().st_size))
                    self.send_header(
                        "Content-Disposition", f'attachment; filename="{parts[2]}-{parts[3]}"'
                    )
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    with download.open("rb") as source:
                        shutil.copyfileobj(source, self.wfile)
                except (ValueError, OSError) as exc:
                    self.send_error(404, str(exc))
            elif path in ("/left.mjpg", "/right.mjpg"):
                if offline:
                    self.send_error(503, "Offline review")
                else:
                    self._stream(streams[path[1:].split(".")[0]])
            elif path in ("/left.jpg", "/right.jpg"):
                stream = streams[path[1:].split(".")[0]]
                with stream.condition:
                    frame = stream.frame
                if frame is None or not stream.status()["live"]:
                    self.send_error(503, "No live camera frame")
                else:
                    self._send(frame, "image/jpeg")
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
                self.send_error(403, "Same-origin requests required")
                return
            if self.headers.get("Content-Type") != "application/json":
                self.send_error(415, "JSON request required")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                limit = 262144 if self.path == "/wizard/import" else 16384
                if not 0 <= length <= limit:
                    raise ValueError("Invalid request length")
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
                if self.path.startswith("/wizard/"):
                    result = wizard.action(self.path.removeprefix("/wizard/"), body)
                elif self.path == "/record/start":
                    if not all(stream.status()["live"] for stream in streams.values()):
                        raise ValueError("Both cameras must be live before recording")
                    result = recorder.start()
                elif self.path == "/record/stop":
                    result = recorder.stop()
                else:
                    self.send_error(404)
                    return
                self._send(json.dumps(result).encode(), "application/json")
            except (ValueError, OSError, TypeError) as exc:
                self._send(json.dumps({"error": str(exc)}).encode(), "application/json", 409)
            except Exception:
                LOGGER.exception("Preview request failed")
                self._send(
                    b'{"error":"Vision processing failed; see server log. Raw evidence retained."}',
                    "application/json",
                    500,
                )

        def _send(self, data: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _stream(self, stream: CameraStream) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            sequence = 0
            try:
                while not stream.stopping.is_set():
                    with stream.condition:
                        stream.condition.wait_for(
                            lambda previous=sequence: (
                                (stream.sequence != previous and not stream.error)
                                or stream.stopping.is_set()
                            ),
                            timeout=2,
                        )
                        if stream.stopping.is_set():
                            break
                        if stream.error or stream.frame is None or stream.sequence == sequence:
                            continue
                        frame, sequence = stream.frame, stream.sequence
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(frame)).encode()
                        + b"\r\n\r\n"
                        + frame
                        + b"\r\n"
                    )
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
            finally:
                self.close_connection = True

    # Bind before starting acquisition so port conflicts cannot strand camera workers.
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    try:
        if not offline:
            for stream in streams.values():
                stream.start()
        LOGGER.info("Stereo workspace: http://127.0.0.1:%s", port)
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        LOGGER.info("Stopping focus preview")
    finally:
        wizard.close()
        for stream in streams.values():
            stream.stop()
        recorder.close()
        server.server_close()
