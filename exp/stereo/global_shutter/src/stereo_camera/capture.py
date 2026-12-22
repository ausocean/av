"""Bounded external-trigger acquisition, retaining original data and sensor metadata.

This module never generates pulses or changes trigger mode. A capture window is
not a count of trigger events and its local indices must not be used as trigger IDs.
"""

import json
import logging
import shlex
import subprocess
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path
from typing import Any

from stereo_camera.preview import extract_jpegs

LOGGER = logging.getLogger(__name__)


def parse_camera_metadata(log: str) -> list[dict[str, Any]]:
    """Extract rpicam video metadata objects from a mixed stderr log.

    Args:
        log: Original rpicam stderr with logging and JSON metadata intermixed.

    Returns:
        Sensor metadata in emitted order, retaining each original control value.

    Raises:
        ValueError: If a camera metadata object is truncated or malformed.
    """
    records = []
    position = 0
    decoder = json.JSONDecoder()
    while (start := log.find("{", position)) >= 0:
        try:
            value, length = decoder.raw_decode(log[start:])
        except json.JSONDecodeError as exc:
            if '"SensorTimestamp"' in log[start:]:
                raise ValueError(f"Incomplete camera metadata at log offset {start}") from exc
            position = start + 1
            continue
        position = start + length
        if isinstance(value, dict) and "SensorTimestamp" in value:
            records.append(value)
    return records


def capture_triggered_pair(
    config: dict[str, Any],
    output: Path,
    seconds: int,
    width: int,
    height: int,
    shutter_us: int,
    gain: float,
    red_gain: float,
    blue_gain: float,
) -> dict[str, Any]:
    """Acquire two bounded streams with external-trigger mode already enabled.

    Args:
        config: Validated SSH destinations and connection timeout.
        output: New local evidence directory; existing paths are refused.
        seconds: Bounded acquisition window, not a requested number of pulses.
        width: Image width.
        height: Image height.
        shutter_us: Fixed application shutter setting; XTR controls real exposure.
        gain: Fixed analogue gain.
        red_gain: Fixed red white-balance gain.
        blue_gain: Fixed blue white-balance gain.

    Returns:
        Per-camera transport, frame-count and metadata integrity results. No D3
        acceptance verdict or inferred hardware trigger identifiers are produced.
    """
    output.mkdir(parents=True, exist_ok=False)
    pipeline = {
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
    (output / "pipeline.json").write_text(json.dumps(pipeline, indent=2), encoding="utf-8")

    def acquire(side: str) -> dict[str, Any]:
        directory = output / side
        directory.mkdir()
        host = config[f"{side}_host"]
        ssh = [
            "ssh",
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            f"ConnectTimeout={config['connect_timeout_s']}",
            host,
        ]
        result: dict[str, Any] = {"host": host, "status": "ERROR", "frames": 0}
        try:
            # Only a new per-run /tmp file is written remotely; system files are untouched.
            stage = subprocess.run(
                ssh
                + [
                    "umask 077; d=$(mktemp -d /tmp/ausocean-capture.XXXXXXXX) && "
                    'cat > "$d/pipeline.json" && printf "%s" "$d"'
                ],
                input=json.dumps(pipeline),
                text=True,
                capture_output=True,
                timeout=20,
                check=True,
            )
            remote_dir = stage.stdout.strip()
            if not remote_dir.startswith("/tmp/ausocean-capture.") or "\n" in remote_dir:
                raise ValueError("Unexpected remote staging directory")
            result["remote_staging_directory"] = remote_dir
            camera = shlex.join(
                [
                    "timeout",
                    "--signal=INT",
                    "--kill-after=3",
                    f"{seconds}s",
                    "rpicam-vid",
                    "--config",
                    "/dev/null",
                    "--nopreview",
                    "--timeout",
                    "0",
                    "--width",
                    str(width),
                    "--height",
                    str(height),
                    "--codec",
                    "mjpeg",
                    "--quality",
                    "85",
                    "--shutter",
                    str(shutter_us),
                    "--gain",
                    str(gain),
                    "--awbgains",
                    f"{red_gain},{blue_gain}",
                    "--flush",
                    "--output",
                    "-",
                    "--metadata",
                    "/dev/stderr",
                    "--metadata-format",
                    "json",
                ]
            )
            pipeline_path = shlex.quote(remote_dir + "/pipeline.json")
            command = ssh + [
                'test "$(cat /sys/module/imx296/parameters/trigger_mode)" = 1 || '
                '{ echo "ERROR: external trigger_mode=1 required" >&2; exit 3; }; '
                f"cd /tmp && LIBCAMERA_RPI_CONFIG_FILE={pipeline_path} "
                f"exec {camera}"
            ]
            result["command"] = command
            LOGGER.info("Arming %s for %s seconds; no trigger pulses generated", host, seconds)
            with (directory / "original.mjpeg").open("xb") as video:
                with (directory / "metadata.log").open("xb") as log:
                    completed = subprocess.run(
                        command,
                        stdout=video,
                        stderr=log,
                        timeout=seconds + 15,
                        check=False,
                    )
            result["returncode"] = completed.returncode
            frames_dir = directory / "frames"
            frames_dir.mkdir()
            buffer = bytearray()
            with (directory / "original.mjpeg").open("rb") as source:
                while chunk := source.read(65536):
                    buffer.extend(chunk)
                    for frame in extract_jpegs(buffer):
                        result["frames"] += 1
                        (frames_dir / f"frame-{result['frames']:06d}.jpg").write_bytes(frame)
            result["incomplete_trailing_frame"] = bool(buffer)
            metadata = parse_camera_metadata((directory / "metadata.log").read_text())
            (directory / "metadata.json").write_text(json.dumps(metadata, indent=2))
            result["metadata_records"] = len(metadata)
            stamps = [record["SensorTimestamp"] for record in metadata]
            monotonic = all(current > previous for previous, current in pairwise(stamps))
            result["sensor_timestamps_strictly_increasing"] = monotonic
            if not result["frames"]:
                result["error"] = "No complete camera frames received during the capture window"
            elif (
                completed.returncode in (0, 124)
                and not buffer
                and len(metadata) == result["frames"]
                and monotonic
            ):
                result["status"] = "COLLECTED"
            result["timing_note"] = (
                "SensorTimestamp values are local to each Pi; do not subtract across hosts. "
                "Matching metadata/frame order is assumed by the native output path; "
                "counts and monotonicity are checked, but no external event IDs are assigned."
            )
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result["error"] = str(exc)
            LOGGER.error("%s acquisition failed: %s", host, exc)
        (directory / "result.json").write_text(json.dumps(result, indent=2))
        return result

    with ThreadPoolExecutor(max_workers=2) as executor:
        left = executor.submit(acquire, "left")
        right = executor.submit(acquire, "right")
        report = {
            "purpose": "External-mode acquisition only; not a counted-event acceptance test",
            "window_s": seconds,
            "requested_resolution": [width, height],
            "fixed_application_controls": {
                "shutter_us": shutter_us,
                "gain": gain,
                "colour_gains": [red_gain, blue_gain],
            },
            "cameras": {"left": left.result(), "right": right.result()},
            "trigger_events": None,
            "pairing_verified": False,
            "d3_status": "NOT TESTED",
        }
    (output / "report.json").write_text(json.dumps(report, indent=2))
    return report
