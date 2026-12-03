# External-trigger test preparation

Current update (2026-11-21): operator-approved boot services restore camera mode 1
on both Pis and the single shared PWM source on the left only. Both Pis were
rebooted and startup verified. See [deployment and operation](../deployment/README.md)
and [validation status](validation-status.md). Historical preparation below is
retained; its mode-0 observations are not the current configuration.

Status on 2026-11-19: boot configuration applied and both cameras rebooted;
trigger-dependent delivery verified. See the dated activation section below.
The original preparation observations are retained as historical evidence.

## Verified prerequisites and preflight evidence

Both devices are Raspberry Pi Zero 2 W Rev 1.0 with working IMX296 enumeration.
The installed imx296 overlay supports `always-on`. Both boot files currently use
`camera_auto_detect=1`, with no explicit always-on IMX296 overlay. The installed
libcamera binary contains both `camera_timeout_value_ms` and
`disable_startup_frame_drops` configuration keys.

Both driver trigger_mode parameters remain 0. Left PWM was read as disabled,
period 33333333 ns, duty cycle 5985740 ns and inverse polarity. Boot camera-mode
enumeration during active preview produced inconsistent crop/mode reporting;
after preview was stopped, the left advertised normal RGGB full-resolution mode.
Do not interpret active-stream enumeration as measured frame timing.

The native capture preflight used fixed application shutter 6000 µs, gain 1,
and red/blue colour gains 2.4/2.2. Right acquired three complete JPEGs and three
sensor metadata records. The first left SSH session failed with exit 255,
65536 partial image bytes and truncated metadata. That attempt is retained.
A separate left retry returned exit 0 with three complete JPEGs and three metadata
records. These are free-running software-path checks, not trigger tests.

Evidence directory: [d3-preflight-20261119T073344Z](../results/d3-preflight-20261119T073344Z/).
It retains native MJPEG, raw metadata logs, commands, the failed attempt, retry
result, and exact original/proposed boot files and diffs. Kernel power flags on
left read `throttled=0x0` after the interruption; the interruption's cause is unknown.

## Concrete proposed boot change

For each Pi, preserve its existing boot file and change only:

```ini
camera_auto_detect=0
```

Then append under the existing `[all]` section:

```ini
# AusOcean: keep shared-XTR camera IO powered between acquisitions
dtoverlay=imx296,always-on
```

Reviewable diffs: [left](../results/d3-preflight-20261119T073344Z/left-boot.patch),
[right](../results/d3-preflight-20261119T073344Z/right-boot.patch).
The original files and proposed replacements are beside those diffs. Applying
them requires operator approval and a reboot of each Pi. Keep the common trigger
inactive while either camera is restarting, and stop preview before reconfiguration.
Before applying, re-read the live file and refuse if it differs from the saved
original. Keep a uniquely named remote backup. Rollback restores that exact
backup and requires another approved reboot.

The [official Raspberry Pi instructions](https://www.raspberrypi.com/documentation/accessories/global-shutter-camera.html#external-trigger-on-the-gs-camera)
specify this regulator setting for shared XTR wiring and describe enabling the
module trigger mode. They also specify conditional R11 removal on boards fitted
with Q2. Software inspection cannot establish whether each physical board has
been prepared. Do not perform soldering or wire changes without operator handling
and explicit agreement.

## Bounded triggered-acquisition command

The new CLI collects native JPEGs and per-frame sensor metadata, using the
installed rpicam tools rather than installing a new camera stack:

```bash
PYTHONPATH=src python -m stereo_camera.cli --config config/example.json \
  trigger-capture --output results/trigger-trial-01 --seconds 10 \
  --width 1456 --height 1088 --shutter-us 6000 --gain 1 \
  --red-gain 2.4 --blue-gain 2.2
```

Run only after the approved hardware setup and trigger-mode configuration. The
command requires trigger_mode=1 on each Pi; it never enables it or emits pulses.
Stop the preview first because it owns the cameras, in either acquisition mode.
The output directory must not already exist. All addresses, image dimensions,
duration and fixed application controls have CLI overrides. Global config settings
use the normal defaults < JSON < CLI precedence.

Each run writes a new per-run pipeline JSON under `/tmp/ausocean-capture.*` on
each Pi, with a 60-second camera timeout and startup frame dropping disabled.
Its location is recorded; installed pipeline files are not edited. The remote
application is bounded by the `timeout` utility, including when there are no
pulses. These small staging files are retained. The laptop preserves each original
MJPEG, raw metadata log, extracted JPEG, metadata JSON and result report.

Fixed shutter, gain and white-balance gains prevent automatic algorithms from
adjusting them during the trial. The physical XTR low pulse controls actual
external-mode exposure; the CLI shutter value alone does not establish it. The
example colour gains are diagnostic starting values from prior observations,
not a validated colour calibration. Increase lighting or choose documented gain
settings if the 6 ms exposure is too dark.

The command checks complete JPEG framing, metadata/frame counts and strictly
increasing local sensor timestamps. COLLECTED means internally consistent
acquisition evidence, including a possibly empty window; it is not a D3 pass.
Malformed/partial metadata or transport failure returns an error and retains
the original files. Correspondence between metadata and encoded frames uses
native output order with count checks; no hardware event IDs are invented.
Each Pi has its own sensor timestamp clock, so do not subtract those timestamps
across hosts to claim exposure skew.

## Trigger-dependence experiment

After board preparation, shared-XTR power configuration and runtime
trigger_mode=1 are verified:

1. Arm both acquisitions while the trigger line is held at its verified inactive
   level. Observe a quiet interval with zero delivered pulses and zero frames.
   A missing frame alone is not enough: confirm the applications are armed and
   preserve their logs, so startup or driver failure is not mistaken for waiting.
2. Emit a small, independently counted set of pulses at a conservative rate.
   Record actual XTR voltage, polarity, low width and event edges at both cameras.
   Verify that each pulse yields one retrievable image per side.
3. Stop pulses and allow already-exposed/queued frames to drain. Observe another
   quiet interval with no newly triggered exposures. Retain all startup, shutdown
   and transition frames; do not silently trim them to make counts match.
4. Use a controlled optical timing reference visible in both images to investigate
   real exposure alignment. GPIO frequency alone cannot establish exposure timing.

## Instrumented 100-event test

Required remaining operator information: instrument used for the 30 Hz reading,
whether it can count/record exactly 100 physical trigger events, and whether both
boards have the required external-trigger preparation. A multimeter frequency
reading alone is insufficient for finite event counting or pulse-shape evidence.

The existing PWM executable is continuous and has no event counter. Do not enable
it for `100/30` seconds and label that exactly 100 pulses: scheduler delays and
start/stop phase make that unsupported. Select a finite-count source or independently
record the actual edges with an oscilloscope/logic analyser, based on available
hardware. Any loopback/counter wiring change requires operator action and approval.

The 100-event acquisition must use the recorded event identifiers with a defensible
frame association. Options must be selected from the actual instrument/source:
for example isolated, instrument-confirmed events with only one outstanding event,
causal frame acknowledgement and recorded quiet windows, or an optical event code
visible in each image. Unbounded delayed frames, startup drops and missed events
must be handled without shifting all subsequent pairings. This association is not
implemented merely by the bounded capture command and must be validated before
acceptance testing. Preserve ambiguous events as failures or unverified associations.

Acceptance report must separately state expected/observed physical event count,
successful left/right pairs, misses, extra frames, duplicates, incorrect/ambiguous
pairings, event IDs, waveform measurements, optical results and timing limitations.
The success threshold is at least 90/100 with no duplicated or incorrect pairs.
An instrumented run has not yet occurred, and no timing accuracy is claimed.

## Current status

| Item | Status |
| --- | --- |
| Native JPEG/metadata acquisition preflight | PASS after one retained left retry; free-running only |
| Offline tests | PASS: 27 tests; editor diagnostics clear |
| Boot changes and reboots | PASS: approved, backed up, applied and rebooted |
| Conditional board preparation | BLOCKED pending operator confirmation |
| Actual external-trigger configuration | PASS: mode 1 readback on both after reboot |
| Trigger-dependent capture | PASS: observed stop/start dependency on both |
| Finite event instrumentation and association | BLOCKED pending equipment details |
| Instrumented 100-event acceptance | NOT TESTED |

## Approved activation and dependency test (2026-11-19)

The operator approved the prepared boot changes and both reboots, and reported
that the available instrument cannot count 100 pulses. Both original boot hashes
were checked before deployment; uniquely named backups remain on each Pi at
`/boot/firmware/config.txt.ausocean-external-activation-20261119T074834Z.bak`.
Only `camera_auto_detect=0` and `dtoverlay=imx296,always-on` were applied.
Both boot IDs changed and both cameras enumerated normally after reboot.
Runtime trigger_mode was then set to 1 on both Pis. This runtime setting must be
rechecked after any future reboot; no persistent modprobe setting was added.

[Activation evidence](../results/external-activation-20261119T074834Z/) includes
backup paths, hashes, boot IDs, postboot enumeration, PWM readbacks, status
snapshots and original example JPEGs. The existing left trigger alone was run.
Readback was enabled, period 33333333 ns, duty 5985740 ns, inverse polarity.
No new wiring, packages or other boot options were changed.

Observed camera dependency through the external-mode preview:

| Phase | Left received counter | Right received counter |
| --- | ---: | ---: |
| Armed without PWM pulses | 0 | 0 |
| Four seconds later, still without pulses | 0 | 0 |
| Six seconds after enabling PWM | 178 | 178 |
| Before stopping PWM later | 1237 | 1237 |
| Three seconds after stopping, queued frames drained | 1283 | 1283 |
| Seven seconds after stopping | 1283 | 1283 |
| Three seconds after restoring PWM | 1370 | 1370 |

**PASS: observed trigger-dependent delivery from both cameras.** Counts stop
when the common source stops and resume when it returns. These are receiver
counters, not measured pulse counts or trigger identifiers. Equal counts do not
establish correct pairing or an exposure-skew bound. Conditional Q2/R11 physical
preparation remains uninspected. No XTR voltage or pulse-width trace was acquired.
The 100-event criterion and precise common exposure timing remain unverified.

The webpage now supports explicit `preview --external-trigger --fps 30`. It
requires existing mode 1, uses fixed application shutter 6000 us, analogue gain 1
and red/blue gains 2.4/2.2, and disables startup drops through a unique temporary
pipeline config with 60-second timeout. These controls do not change GPIO or
sensor trigger mode. Each new recording manifest identifies acquisition mode;
old free-running sessions remain preserved. The existing VS Code task now uses
this external mode. Twenty-seven offline tests pass; editor diagnostics are clear.

At handoff both external-mode feeds are running and left PWM is enabled. The
sample scene is very dark in both original JPEGs; a bright clock screen must be
visible and readable in both views before recording. No clock timing result is
claimed for these samples.

### Next operator clock recording

1. Open the local page and confirm its EXTERNAL TRIGGER MODE 1 label.
2. Put the same stationary clock screen in both views, with seconds and
   milliseconds large enough to read. Use adequate screen brightness and ambient
   illumination; retain focus, rig geometry and all timing settings.
3. Select Record both cameras, record 15–20 seconds, then Stop recording.
4. Wait for export and download all frames (ZIP). Preserve its manifest and
   frames.jsonl alongside both image folders. Provide the ZIP or local session ID.

Clock display refresh, digit blending and pixel scanout limit this check. It can
reveal coarse differences but cannot prove sub-millisecond exposure alignment,
matching hardware event IDs or the required 100-event acceptance. Those criteria
remain separately BLOCKED by missing event instrumentation/association.
