# AusOcean stereo camera

Incremental development for one fixed pair of Raspberry Pi IMX296 cameras.
The local workspace supports focusing, recording, calibration, live sizing
and offline review. For first use, open [Camera setup](#live-focus-page).
For a rig already calibrated, go to [Sizing](#sizing) or
[recorded footage](#offline-review). See [validation status](docs/validation-status.md)
for the limits of the hardware evidence and [Pi inspection](docs/pi-inspection.md)
for historical trigger and recording details.

## Run diagnostics

Requires Python 3.11+ and the OpenSSH client on the laptop. No Python packages
need to be installed for diagnostics. Run from the project root:

```bash
PYTHONPATH=src python -m stereo_camera.cli --config config/example.json diagnostics --output diagnostics-01.json
```

The JSON file must not already exist. Choose a new filename for every run.
Normal logs go to stderr; JSON goes to stdout and, when specified, the report file.
Exit codes: 0 = both SSH probes completed, 1 = an SSH probe failed, 2 = input or
output error. Completion does not mean that the cameras or D3 passed: each
remote inspection section retains its exit status and must be reviewed.

Settings precedence is defaults < JSON file < explicit command-line options.
Unknown JSON keys and invalid settings fail before connecting. Use
`PYTHONPATH=src python -m stereo_camera.cli diagnostics --help` for overrides.
Global `--config` and `--verbose` options precede the subcommand.

The probe reads OS/kernel and camera tool versions, advertised modes, IMX296
module parameters, relevant boot/modprobe lines, camera processes/services,
installed camera package versions and V4L device names. It does not change GPIO,
boot files, trigger modes, packages or camera controls, and does not take images.
Camera enumeration may fail if another application already owns the camera;
that failure is retained. Boot includes are listed but not recursively expanded.
Driver parameters alone cannot establish physical trigger wiring or exposure timing.
Reports contain hostnames and process arguments; review before sharing externally.
It also reads exposed PWM controller/channel settings and the live GPIO18 mux,
so requested boot overlays can be compared with actual pin configuration.

## SSH authentication

Diagnostics use batch authentication, so they cannot prompt for passwords or key
passphrases. First verify `ssh -o BatchMode=yes pi-left hostname` and the same
command for `pi-right` from the shell that launches the CLI. If using an SSH agent,
that shell needs its `SSH_AUTH_SOCK`. Never place passwords or private keys in
project configuration or evidence.

If batch SSH works from your terminal but not from the coding agent, the agent
needs access to your existing SSH authentication agent. It must inherit a usable
`SSH_AUTH_SOCK`; never provide passwords, passphrases or private keys. You can run
the same read-only probe from the terminal where batch SSH already works:

```bash
ssh -o BatchMode=yes pi-left 'sh -s' < src/stereo_camera/probe.sh
ssh -o BatchMode=yes pi-right 'sh -s' < src/stereo_camera/probe.sh
```

Send both outputs for inspection. Do not use `sudo` or change configuration to
make a diagnostic section pass.

## Live focus page

The VS Code task **Stereo focus preview** currently runs external-trigger mode,
following the approved rig configuration. Equivalent command:

```bash
PYTHONPATH=src python -m stereo_camera.cli --config config/example.json preview --external-trigger --fps 30
```

This requires existing trigger_mode=1 on both cameras and an active approved
external source. It never enables either. Fixed application settings are shutter
6000 us, analogue gain1 and colour gains2.4/2.2; provide sufficient illumination.
Recording manifests identify mode1, but frame indices are not trigger IDs.

For a separately approved free-running rig configuration (existing trigger_mode=0),
run from the laptop project root:

```bash
PYTHONPATH=src python -m stereo_camera.cli --config config/example.json preview
```

Open **http://127.0.0.1:8080**. Without --external-trigger, both feeds use automatic exposure and white balance.
Use **Focus left/right** to enlarge one view, **Actual pixels** for native pixel
inspection (scroll as needed), and **Side by side** to compare. Place printed text
or a checkerboard about 1 m away and gently adjust each lens's manual focus.
The webpage cannot move these manual lenses. Do not force lens rings or confuse
the removable C-CS adapter with the camera's back-focus assembly.

Default output is 1456 × 1088 at a requested 10 fps. For a slower connection use
`preview --width 960 --fps 8`. `--port` changes the local port. The server binds only
to laptop loopback; it is not published or exposed to the LAN. No packages need
installation. Each camera uses one native `rpicam-vid` MJPEG process over batch SSH,
shared by browser clients. Sizing retains the displayed pair and one adjacent
update in memory for freezing. Local counters indicate received preview frames, not trigger IDs.

### D5 / D6 desktop wizard

Open **Camera setup** for a new rig. On first use this opens automatically.
The four steps end at **Finish & open sizing**. The browser remembers the last
completed or loaded calibration for the same local server address. You can
always return to setup. The workspace reuses the two preview streams.

The vision functions require the optional local **vision** dependencies (NumPy
and OpenCV). After operator approval, install into the project's virtual environment
with `.venv/bin/python -m pip install -e '.[vision]'`. Basic preview/recording
remains available without them; wizard startup explains missing dependencies.
The VS Code preview task uses this virtual environment. Restart an older server
to load updated Python/HTML. Open the HTTP preview URL, not an HTML file directly.

The [boot-time triggering notes](deployment/README.md) describe the configured
external mode. Use only one preview task per port. The VS Code tasks expect
`.venv/bin/python` in this checkout. You can also run the CLI with an existing
Python environment containing the vision extra and `PYTHONPATH=src`.

1. **Focus** before housing. Check the detail at your working distance in
   both cameras, inspect actual pixels, and lock focus. Fit the housing before
   calibrating for use with that housing.
2. **Rig & housing** — editable defaults are 100 mm nominal spacing, one shared clear
   acrylic flat window 5 mm thick, 5 mm lens-to-window gaps on both sides, a
   13 × 9 inner-corner checkerboard with 40 mm squares, and a 300 mm target at
   2,000 mm. Save a browser draft or create a session that locks and stores these
   settings. Resume sessions from disk; start a new one after physical changes.
   Select **No port** for bare-camera calibration; material, thickness and window
   gaps become optional and are stored as null. Choosing a flat port restores
   the required window fields. Use separate sessions for port/no-port setups.
3. **Capture board** — check full-board detection and matching physical ORIGIN
   markers. Hold the board and rig still for each pose. Use **Capture this pose** or
   enable **Save every detected pair** for automatic collection. The default
   is manual saving. Review the retained images before fitting. Aim for 20
   training pairs and at least three independently captured held-out pairs. Horizontal/vertical/size/skew/roll
   bars show advisory coverage for the less-covered camera. Optional tape-entered
   distances supply a separate near/working/far coverage bar (below 75%, within
   75–125%, or above 125% of the agreed test distance). Size is a distance proxy,
   not a metric range measurement. Failed attempts and their originals are retained.
4. **Calibrate** — freeze the split, fit OpenCV intrinsics/stereo pose, save
   and reload parameters/maps, and test held-out corners at native resolution.
   The progress bar reports processing stages, not an estimated completion time.
   Save guide-line rectification images and the first held-out disparity map.
   D5 geometry passes only with ≥80% corners ≤5 px vertically over ≥3 reserved
   pairs. Training coverage itself is not a pass. Nominal spacing is compared
   against estimated translation, never used to force scale.

### Sizing

Use the toolbar to **Load** a saved session. Completed sessions go straight to
Sizing. Unfinished sessions resume setup. Live mode checks the saved acquisition
settings against the current preview. To transfer a complete session, copy its
whole ID directory, including `session.json`, captures and fit folders, into the
calibration directory without overwriting an existing session.

Alternatively choose **Import** and select an AusOcean `fit-*/calibration.json`
from a previous fit. Check the physical setup, medium, camera order and rotation
before confirming. The server rebuilds rectification maps, checks the stored
projections and creates a separate sizing session. A legacy report without
acquisition metadata uses the current launch settings. An imported report alone
does not supply the reserved captures for D5, reprocessing or D6 acceptance.

1. Select **Live cameras** and **Start live**, or select a recording. Drag a
   rectangle in the rectified left image. The displayed pair freezes. Draw again
   on the same image at any time or resume live updates with **Start live**.
2. Read projected width, height and median depth in mm, plus valid pixel support.
   Use a textured, approximately front-facing surface. The ROI covers the drawn
   box, including any background. Mixed or insufficient disparity withholds size.
   Black disparity pixels indicate rejected matches.
3. For live optical tracking, select **Track ROI** and draw within 15 seconds.
   Tracking resumes automatically. Use **Stop tracking** to clear it.
4. **Save view** preserves raw JPEGs, native rectified images, disparity preview,
   float disparity (NaN for invalid pixels), projections and provenance. The
   selected box, result or depth error are in `views/<id>/view.json`.
   **Export ZIP** includes the complete session.

### Offline review

Start **Stereo offline sizing** in VS Code, or use the following command for
the external-trigger rig. This starts no SSH processes and needs no cameras.

```bash
PYTHONPATH=src python -m stereo_camera.cli preview --offline --external-trigger --fps 30
```

Open **http://127.0.0.1:8080**, load the matching calibration, then choose
**Recordings → Open in sizing**. Use the slider, previous/next controls or left
frame number. **Right offset** adds a signed number of frames to the left index.
Check both images visually. A fixed offset cannot correct arbitrary missing frames
or verify event identity. Saved views retain both indices and image hashes.

Review uses the recording's original numbered JPEGs and manifest, independent
of MP4 export. Keep these on disk or unpack the frames ZIP into a new
`results/recordings/<recording-id>/` directory. Standalone MP4 files are not
review inputs. Resolution, camera order, rotation and trigger mode must match.
Older recordings without orientation metadata cannot be verified for sizing.
Check that focus, housing and medium still match the chosen calibration.

### D6 trials

Select **D6 trials** with a validated above-water session. Capture a fresh
stationary pair, select A/B in the left image and corresponding A/B in the right,
confirm the independently measured dimension and distance, and save. Three
separate attempts form the acceptance run. At least two must fall within ±20%.
Failures remain recorded. Extra trials cannot replace failed attempts.
Recorded frames and ROI measurements cannot be submitted as D6 trials.

Sessions live under `results/calibration/` (alongside the configured recordings
directory). Each uses a unique ID; fitting freezes roles. Resume reloads saved
calibration/maps. Complete evidence ZIPs include settings, raw attempts, hashes,
held-out results, annotated measurements and numeric outputs. Existing sessions
are preserved. Live processing runs at the laptop's available speed, not the
camera frame rate; lowering processing width trades disparity resolution for speed.

These captures use independent latest preview frames and operator-confirmed
stationary scenes. They **do not establish D3 event association**; receiver
counters and receipt timestamps remain transport observations. Moving-object
tracking is operator-requested experimental work outside the original stationary
D6 acceptance test. Physical acceptance requires actual evidence.

Use separate air/water sessions. D5 excludes underwater calibration; D6 includes
an exploratory pool attempt. The implemented wet OpenCV model is an approximation:
port dimensions are preserved metadata, not explicit refractive ray tracing.
See [research and design](docs/underwater-calibration-design.md) for limitations
and possible future explicit flat-port calibration. Changing tabs or closing the
page leaves acquisition/recording running; stop recording and the preview task
explicitly when finished.

### Record and download

Select **Record both**, then **Stop**. When export finishes, open **Recordings** and
download the left/right **MP4 videos** or **all frames (ZIP)** from the session
listed on the page. The ZIP contains every received original JPEG in numbered
left/right folders, plus a manifest and a JSONL frame log. Current single-frame
downloads are also available without starting a recording.

Recordings are saved on the laptop under unique `results/recordings/` directories;
use `preview --recording-dir PATH` to select another location. Existing sessions
are preserved and recent downloads remain listed after a server restart. Normal
Ctrl+C shutdown finishes an active recording; an abrupt shutdown can leave an
interrupted session with its original files retained. Closing the webpage does
not stop an active recording. Stop recording explicitly and monitor available
disk space; recordings continue until stopped or a disk error occurs.

MP4 export requires the laptop's existing FFmpeg with the libx264 encoder. No
packages are installed automatically. Video export failures are displayed and
the original JPEG frame archive remains available when disk space permits.
Video playback uses the requested constant preview rate. JSONL timestamps are
laptop frame-arrival times; they are not exposure times. Left/right sequence
numbers count received preview frames and do not establish trigger association
or synchronised stereo pairs. Use the frame log when inspecting timing gaps.

Stop the task or press Ctrl+C in its terminal to release both cameras. Closing
the browser does not stop acquisition. Stop preview before running still capture
or other camera applications. The page reports stale feeds and errors; after
fixing SSH or camera ownership issues, restart the task. **Reconnect views** only
reconnects the browser images, not a failed camera process.

Preview requires existing `trigger_mode=0` by default, or existing mode1 with
`--external-trigger`. It never
changes trigger mode, GPIO, boot settings or PWM. These free-running views support
focus adjustment; they do not establish D3 exposure synchronisation or provide
verified calibration pairs.

## Developer checks

For the staged external-trigger workflow, review
[external-trigger preparation](docs/external-trigger-test.md) before using
`trigger-capture`. It requires existing external-trigger mode and does not generate
or count pulses. Trigger-dependent delivery was verified after approved boot changes/reboots.
The 100-event acceptance run and precise exposure timing remain unverified.
See the dated activation evidence and operator clock procedure in that guide.

The unit tests run offline and are compatible with pytest. With approved local
development dependencies available, use `pytest` and `ruff check .`.
No packages are installed automatically. A dependency-free check is also available:

```bash
PYTHONPATH=src python -m unittest discover -s tests/unit -v
sh -n src/stereo_camera/probe.sh
```

These checks validate diagnostic software, not hardware acceptance. There are no
hardware acceptance tests yet. Generated data, logs and calibration outputs should
live under ignored `data/` or `results/`; preserve intended example deliverables
separately after review. The provided source PNGs and scope workbook are unchanged.

Both preview streams capture with `rpicam-vid --rotation 180` for the upside-down
mounts. Preview, downloaded frames, new recordings and wizard inputs share this
upright orientation. New calibration sessions record the orientation and reject
resuming older sessions with different acquisition settings; preserved images and
calibrations are not rewritten. The default board is 13 × 9 inner corners (14 × 10
squares), with editable square size 40 mm.

### SSH disconnect recovery

Preview reconnects indefinitely until the task is stopped. Each failed attempt
waits 1, 2, 4, 8, 16, then at most 30 seconds; receiving frames resets the delay.
SSH keepalives use 15 seconds and four unanswered probes (about 60 seconds of
unresponsive transport). They detect failed connections; they cannot prevent
Wi-Fi interruptions, reboot or laptop suspend. The browser waits for recovery,
shows the failure detail/reconnect count, and counters continue across attempts.
Recording retains received frames and arrival logs; missing frames during an
outage cannot be recovered. Constant-rate MP4 exports do not preserve gap timing.

Exit 255 is a general SSH failure, not proof that an agent/key expired. Check the
reported SSH diagnostic. The preview uses `BatchMode=yes` and never prompts.
If it reports an authentication failure, run `ssh-add -l` and batch hostname
checks in the environment launching the task. Loading a key in a new fish shell
works for processes started from that shell; an already running VS Code process
may still retain its previous `SSH_AUTH_SOCK`. Fully quit VS Code, then launch
`code .` from the working authenticated shell, or run the preview directly there.
Do not repeatedly create new agents or disclose passphrases/private keys.

### Review captures and automatic validation split

In Capture, open **Review and delete captured pairs** to pause automatic saving
and see the rainbow corner overlays on saved pairs. The yellow **ORIGIN** labels
should mark the same physical corner. **Reverse origin corner** flips the right
corner order for that pair. Press it again to return to automatic alignment.
The original images are linked below each view.

Select individual pairs, all retained pairs, or the last 50. **Delete selected
from calibration** excludes them from fitting and preserves raw evidence.
**Restore selected** brings them back. Fitting locks the split.

To edit pairs from a completed calibration, load it and select **Capture →
Review and delete captured pairs → Create editable copy**. The copy uses the
same saved images and keeps the original training and held-out assignments.
The annotated JPEGs are also saved in the copy's `review-overlays/` folder,
including both right-origin choices. The original fit remains available. A fit
from the copy reports the rectification threshold on the previously evaluated
held-out pairs.

**Generate calibration** randomly reserves 10% of retained pairs, rounded up with
a minimum of three, before fitting starts. The remaining pairs must meet the
training goal. The saved split is reused on retry; manual held-out capture is no
longer required for unfrozen sessions. Existing completed splits remain intact.
Automatic capture also skips near-identical corner poses, so sensor noise alone
should not keep adding stationary-board samples. Change pose to improve coverage.
