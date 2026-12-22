"""Operator CLI for stereo camera diagnostics and live focus preview."""

import argparse
import json
import logging
import math
import platform
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from stereo_camera.config import load_config
from stereo_camera.diagnostics import probe_camera


def main(argv: list[str] | None = None) -> int:
    """Run diagnostics or the local focus server.

    Args:
        argv: Arguments excluding the program name, or None for process arguments.

    Returns:
        Exit status: 0 collected or preview stopped, 1 diagnostic SSH failure,
        2 invalid input/output. Preview failures are shown on its status page.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="JSON settings (CLI overrides JSON)")
    parser.add_argument("--verbose", action="store_true", help="Enable diagnostic logging")
    sub = parser.add_subparsers(dest="command", required=True)
    diag = sub.add_parser("diagnostics", help="Read camera state over SSH; never drive GPIO")
    diag.add_argument("--left-host", help="Left SSH alias or user@host")
    diag.add_argument("--right-host", help="Right SSH alias or user@host")
    diag.add_argument("--connect-timeout-s", type=int, help="SSH connection timeout")
    diag.add_argument("--probe-timeout-s", type=int, help="Overall timeout per Pi")
    diag.add_argument("--output", type=Path, help="New JSON report; existing files are refused")
    preview = sub.add_parser("preview", help="Local side-by-side live focus page over SSH")
    preview.add_argument(
        "--offline",
        action="store_true",
        help="Review saved recordings without starting SSH or cameras",
    )
    preview.add_argument("--left-host", help="Left SSH alias")
    preview.add_argument("--right-host", help="Right SSH alias")
    preview.add_argument("--connect-timeout-s", type=int, help="SSH connection timeout")
    preview.add_argument("--probe-timeout-s", type=int, help=argparse.SUPPRESS)
    preview.add_argument("--port", type=int, default=8080, help="Loopback HTTP port (default 8080)")
    preview.add_argument("--width", type=int, default=1456, help="Even image width, 320–1456")
    preview.add_argument(
        "--external-trigger",
        action="store_true",
        help="Require trigger_mode=1; fixed gain/colour, emits no pulses",
    )
    preview.add_argument("--fps", type=int, default=10, help="Requested preview rate, 1–30")
    preview.add_argument(
        "--recording-dir",
        type=Path,
        default=Path("results/recordings"),
        help="Local recording directory (default results/recordings)",
    )
    capture = sub.add_parser(
        "trigger-capture", help="Bounded acquisition with existing trigger_mode=1; emits no pulses"
    )
    capture.add_argument("--left-host", help="Left SSH alias")
    capture.add_argument("--right-host", help="Right SSH alias")
    capture.add_argument("--connect-timeout-s", type=int, help="SSH connection timeout")
    capture.add_argument("--probe-timeout-s", type=int, help=argparse.SUPPRESS)
    capture.add_argument("--output", type=Path, required=True, help="New local evidence directory")
    capture.add_argument("--seconds", type=int, default=10, help="Capture window, 1–120 seconds")
    capture.add_argument("--width", type=int, default=1456, help="Even image width, 320–1456")
    capture.add_argument("--height", type=int, default=1088, help="Even image height, 240–1088")
    capture.add_argument("--shutter-us", type=int, default=6000, help="Fixed application shutter")
    capture.add_argument("--gain", type=float, default=1, help="Fixed analogue gain, 1–16")
    capture.add_argument("--red-gain", type=float, default=2.4, help="Fixed red colour gain")
    capture.add_argument("--blue-gain", type=float, default=2.2, help="Fixed blue colour gain")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        config = load_config(
            args.config,
            left_host=args.left_host,
            right_host=args.right_host,
            connect_timeout_s=args.connect_timeout_s,
            probe_timeout_s=args.probe_timeout_s,
        )
        if args.command == "trigger-capture":
            if not 1 <= args.seconds <= 120:
                raise ValueError("seconds must be between 1 and 120")
            if not 320 <= args.width <= 1456 or args.width % 2:
                raise ValueError("width must be even and between 320 and 1456")
            if not 240 <= args.height <= 1088 or args.height % 2:
                raise ValueError("height must be even and between 240 and 1088")
            if not 1 <= args.shutter_us <= 1000000:
                raise ValueError("shutter-us must be between 1 and 1000000")
            for name in ("gain", "red_gain", "blue_gain"):
                value = getattr(args, name)
                if not math.isfinite(value) or not 1 <= value <= 16:
                    raise ValueError(f"{name} must be finite and between 1 and 16")
            from stereo_camera.capture import capture_triggered_pair

            report = capture_triggered_pair(
                config,
                args.output,
                args.seconds,
                args.width,
                args.height,
                args.shutter_us,
                args.gain,
                args.red_gain,
                args.blue_gain,
            )
            print(json.dumps(report, indent=2))
            return (
                0
                if all(item["status"] == "COLLECTED" for item in report["cameras"].values())
                else 1
            )
        if args.command == "preview":
            if not 1 <= args.port <= 65535:
                raise ValueError("port must be between 1 and 65535")
            if not 320 <= args.width <= 1456 or args.width % 2:
                raise ValueError("width must be an even number between 320 and 1456")
            if not 1 <= args.fps <= 30:
                raise ValueError("fps must be between 1 and 30")
            from stereo_camera.preview import serve_preview

            serve_preview(
                config,
                args.port,
                args.width,
                args.fps,
                args.recording_dir,
                external_trigger=args.external_trigger,
                offline=args.offline,
            )
            return 0
        # Reserve the report before contacting hardware; mode x preserves old evidence.
        if args.output is not None:
            with args.output.open("x", encoding="utf-8") as stream:
                report = collect_diagnostics(config)
                json.dump(report, stream, indent=2)
                stream.write("\n")
        else:
            report = collect_diagnostics(config)
        print(json.dumps(report, indent=2))
        return 0 if all(p["status"] == "COLLECTED" for p in report["cameras"].values()) else 1
    except (ValueError, OSError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 2


def collect_diagnostics(config: dict[str, Any]) -> dict[str, Any]:
    """Collect both hosts concurrently, without inferring acceptance from SSH success.

    Args:
        config: Validated connection settings.

    Returns:
        Versioned report containing unmodified diagnostic outputs for each camera.
    """
    with ThreadPoolExecutor(max_workers=2) as executor:
        left = executor.submit(probe_camera, config["left_host"], config)
        right = executor.submit(probe_camera, config["right_host"], config)
        return {
            "schema_version": 1,
            "purpose": "Read-only inspection; no D3/D5/D6 acceptance conclusions",
            "laptop_python": platform.python_version(),
            "config": config,
            "cameras": {"left": left.result(), "right": right.result()},
        }


if __name__ == "__main__":
    raise SystemExit(main())
