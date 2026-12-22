# AusOcean Stereo development

This project runs a loopback web workspace for a pair of Raspberry Pi IMX296
cameras. The browser offers saved calibration loading and a four-step setup
wizard. A finished calibration opens the sizing workspace for live measurement,
recording, and replay. Operator instructions are embedded in the workspace.

## Local environment

Use Python 3.11 or newer and OpenSSH. The vision extra supplies OpenCV and NumPy
for calibration and sizing. MP4 export uses local FFmpeg with libx264. The VS Code
tasks use `.venv/bin/python`. For a fresh checkout:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[vision,dev]'
```

Run from this directory. The repository uses batch SSH with the laptop's
`pi-left` and `pi-right` aliases. Both VS Code and the shell need access to the
operator's SSH agent. Verify them from the launch environment before using live
acquisition.

```bash
ssh -o BatchMode=yes pi-left hostname
ssh -o BatchMode=yes pi-right hostname
```

<a id="live-focus-page"></a>

## Run locally

The **Stereo focus preview** VS Code task runs the live command below. The
server binds to [127.0.0.1:8080](http://127.0.0.1:8080). Stop it with Ctrl+C
before another application takes ownership of either camera.

```bash
env PYTHONPATH=src .venv/bin/python -m stereo_camera.cli preview --port 8080 --external-trigger --fps 30
```

`PYTHONPATH=src` loads this checkout even if the virtual environment has
`stereo_camera` installed from another checkout.

The live task requires both sensors in trigger mode 1 and the approved trigger
source running. It uses a 6,000 µs shutter, analogue gain 1 and colour gains
2.4/2.2. With a rig already configured in mode 0, omit `--external-trigger` for
automatic exposure and white balance.
See [boot-time trigger setup and operation](deployment/README.md).

Use **Stereo offline sizing** or add `--offline` to serve existing sessions
without opening SSH camera streams. `--port` selects the loopback port.
`--recording-dir` selects storage. The CLI accepts `--help` on each subcommand.
Configuration order is built-in defaults, JSON config, then CLI overrides.

### Diagnostics

```bash
.venv/bin/python -m stereo_camera.cli diagnostics --output diagnostics-01.json
```

The output path must be new. Exit status 0 means both SSH probes completed, 1
indicates an SSH failure, and 2 indicates invalid input or an output error.
Review the individual sections for camera and driver status. The read-only
probe reports device enumeration, driver parameters, package versions,
processes, boot settings and PWM state. Reports include hostnames and process
arguments.

Preview reconnects after 1, 2, 4, 8 and 16 seconds, then at intervals capped at
30 seconds. A received frame resets the delay. SSH keepalives use a 15-second
interval and four missed replies. Exit 255 can indicate transport or
authentication failure. Compare the error shown in the app with batch SSH
from the same launch environment.

<a id="d5--d6-desktop-wizard"></a>

## Code and data

| Component                                                        | Responsibility                                                         |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `src/stereo_camera/preview.py`                                   | Shared MJPEG workers, SSH recovery and local HTTP server               |
| `src/stereo_camera/wizard.html`, `workspace.css`, `workspace.js` | Guided setup and the sizing workspace                                  |
| `src/stereo_camera/wizard.py`, `calibration.py`                  | Session state, camera geometry, held-out validation and ROI processing |
| `src/stereo_camera/recording.py`                                 | Original JPEGs, receipt logs and MP4/ZIP export                        |

The acquisition workers rotate images by 180°. Profiles store acquisition
settings, including orientation, and live loading checks them against the
current preview. Keep distinct calibrations for distinct optical configurations
and media. Wet fits approximate refraction with a pinhole model. Check a known
length at the intended working distance before relying on wet measurements.

- `results/calibration/<id>/` holds the session index, raw capture attempts,
  fit directories, and saved measurement views. An editable review copy keeps
  the original captured images and training/held-out roles. A report
  `fit-*/calibration.json` can also be imported for sizing.
- `results/recordings/<id>/` holds numbered source JPEGs, `manifest.json`,
  `frames.jsonl`, and exports. The calibration directory is a sibling of the
  configured recording directory. Extract a frames ZIP into a new recording
  directory to restore it for replay. Offline review uses the original JPEGs
  and manifest. MP4s are playback exports.
- **Save view** writes source indices or preview counters, hashes, raw and
  rectified images, disparity, and any selected ROI result. Existing trial
  evidence remains in its original session and evidence ZIPs.

Receiver counters, file indices and arrival logs describe transport and storage.
D3 trigger-event association remains unverified. Use a shared hardware event
reference to establish which exposures belong to each trigger.

## Tests

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check src tests
sh -n src/stereo_camera/probe.sh
```

The unit suite runs without cameras and skips vision tests when the optional
dependencies are unavailable. Use a separate port and recording directory for
development servers with synthetic data.
