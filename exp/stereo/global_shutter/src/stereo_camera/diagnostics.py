"""Collect read-only camera diagnostics over SSH without enabling triggers."""

import logging
import subprocess
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

LOGGER = logging.getLogger(__name__)


def probe_camera(host: str, config: dict[str, Any]) -> dict[str, Any]:
    """Inspect one Pi and retain raw output, errors and SSH failure status.

    Args:
        host: Validated SSH destination.
        config: Validated timeout settings.

    Returns:
        Diagnostic evidence. A successful SSH session is not a hardware acceptance pass.
    """
    command = [
        "ssh",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        f"ConnectTimeout={config['connect_timeout_s']}",
        host,
        "sh",
        "-s",
    ]
    LOGGER.info("Inspecting camera host %s", host)
    result: dict[str, Any] = {
        "host": host,
        "started_utc": datetime.now(UTC).isoformat(),
        "command": command,
    }
    try:
        completed = subprocess.run(
            command,
            input=files("stereo_camera").joinpath("probe.sh").read_text(encoding="utf-8"),
            capture_output=True,
            text=True,
            timeout=config["probe_timeout_s"],
            check=False,
        )
        result.update(
            status="COLLECTED" if completed.returncode == 0 else "ERROR",
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
    except subprocess.TimeoutExpired as exc:
        # TimeoutExpired may retain bytes even when text=True.
        def decode(value: str | bytes | None) -> str:
            return value.decode(errors="replace") if isinstance(value, bytes) else value or ""

        result.update(
            status="ERROR",
            returncode=None,
            stdout=decode(exc.stdout),
            stderr=decode(exc.stderr),
            error="SSH diagnostic probe timed out",
        )
    except OSError as exc:
        result.update(status="ERROR", returncode=None, stdout="", stderr="", error=str(exc))
    result["finished_utc"] = datetime.now(UTC).isoformat()
    if result["status"] == "ERROR":
        LOGGER.error("Diagnostics failed for %s: %s", host, result.get("error", result["stderr"]))
    return result
