"""Load and validate operator configuration."""

import json
import re
from pathlib import Path
from typing import Any

DEFAULTS = {
    "left_host": "pi-left",
    "right_host": "pi-right",
    "connect_timeout_s": 8,
    "probe_timeout_s": 45,
}


def load_config(path: Path | None = None, **overrides: Any) -> dict[str, Any]:
    """Load settings using defaults, JSON, then non-None CLI overrides.

    Args:
        path: Optional JSON object containing configuration values.
        **overrides: Explicit settings taking precedence over the JSON file.

    Returns:
        Validated configuration.

    Raises:
        ValueError: If any setting is unknown, malformed or unsafe for SSH.
        OSError: If the configuration file cannot be read.
    """
    config = dict(DEFAULTS)
    if path is not None:
        supplied = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict):
            raise ValueError("Configuration must be a JSON object")
        config.update(supplied)
    config.update({key: value for key, value in overrides.items() if value is not None})
    unknown = config.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f"Unknown configuration settings: {', '.join(sorted(unknown))}")
    for key in ("left_host", "right_host"):
        value = config[key]
        if not isinstance(value, str) or not re.fullmatch(
            r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9_][A-Za-z0-9_.-]*", value
        ):
            raise ValueError(f"{key} must be an SSH alias, IPv4 address or user@host")
    if config["left_host"] == config["right_host"]:
        raise ValueError("Left and right hosts must differ")
    for key in ("connect_timeout_s", "probe_timeout_s"):
        if type(config[key]) is not int or not 1 <= config[key] <= 300:
            raise ValueError(f"{key} must be an integer from 1 to 300 seconds")
    if config["probe_timeout_s"] <= config["connect_timeout_s"]:
        raise ValueError("probe_timeout_s must exceed connect_timeout_s")
    return config
