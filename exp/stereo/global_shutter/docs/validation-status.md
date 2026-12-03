# Assessment and validation status

## No-port configuration option (2026-11-21)

Rig setup now offers **No port**. Selecting it disables material, thickness and
lens-to-window fields and stores those inapplicable values as null. Flat-port
selection restores required inputs. Backend validation accepts and round-trips
the no-port configuration without weakening validation for flat-port profiles.
All 39 offline tests pass; lint/editor checks are clear. Real HTTP browser checks
verified disabled/optional fields, null serialization and restored flat-port
inputs. The idle preview server was restarted and the existing saved session
resumed; both feeds are live. No recordings/captures were overwritten, and no
Pi settings or physical acceptance statuses changed.

## Approved local vision installation and runtime checks (2026-11-21)

The operator explicitly approved installing the local vision dependencies.
OpenCV **5.1.0** and NumPy **2.5.5** were installed into the existing project
virtual environment. `pip check` reports no broken requirements. Nothing was
installed on either Pi.

The first full numerical run found a real compatibility problem: this OpenCV
version returns checkerboard SB corners as N×2, while the wizard expects N×1×2
for origin labels and drawing. The detector now normalises its output to
float32 N×1×2. The regression check also exercises origin indexing, checkerboard
overlay drawing and coverage descriptors. After the fix, **all 38 tests pass,
with no skipped vision tests**; Ruff checks pass.

The numerical suite exercises known stereo geometry, saved/reloaded calibration,
independent held-out errors (including a failing case), metric endpoint length,
invalid disparity/vertical mismatch, resized SGBM disparity/projections, ROI
support/depth rejection, synthetic tracking motion and texture loss, retained
failed attempts, frozen splits and duplicate-trial refusal. These are software
tests with synthetic inputs, not physical acceptance evidence.

Fresh read-only checks found IMX296 on both aliases and **trigger_mode=0 on both**,
with no native video process reported. This current readback supersedes older
mode-1 handoff observations; no trigger-mode change was made in this session.
The existing external-mode task was preserved. A separate **Stereo free-running
calibration preview** task now runs the local server at http://127.0.0.1:8080/
using the already configured mode 0 and the local virtual environment.

Real HTTP checks verified dependency availability, creation of session
`20261121T024831Z-69625814`, live camera feeds with advancing counters, and native
frame decoding/corner-inspection responses. No full board was detected in both
current views. There are **zero training/held-out captures and zero trials**;
no real calibration has been generated. The session contains setup metadata only.

An HTTP export of this empty setup session returned 200; its downloaded bytes
matched the on-disk ZIP SHA-256
`068bac9399f370535322a6c7b53607ca45b7c0ab41865d7f3f74b9f41f005086`.
The archive contains only `session.json`, as expected. This tests the export
and download route, not a completed calibration bundle or delivery to the
operator's Downloads folder. [Runtime evidence](../results/wizard-runtime-20261121T024831Z/)
retains the HTTP response summary and a screenshot; that screenshot reflects the
narrow shared-browser viewport, while the preceding desktop layout check used a
wide synthetic UI fixture.

No GPIO, PWM, wiring, boot settings, trigger mode or Pi packages were changed.
Physical D3 association remains **BLOCKED**. Physical D5 held-out calibration,
D6 three measurements and the pool attempt remain **NOT TESTED**. Next the operator
positions the complete 15 × 11-corner board in both views and captures independent
stationary poses, reserving at least three before fitting.

## Desktop wizard implementation checkpoint (2026-11-21, later update)

The design form has been replaced by a five-step desktop wizard. Operator-supplied
editable defaults: 300 mm known target at 2,000 mm, one shared 5 mm clear acrylic
flat window, 5 mm lens-to-window gaps, 15 × 11 inner corners with 40 mm squares,
and nominal 100 mm camera spacing. These are reported setup values, not new
independent physical measurements.

Implemented code now captures operator-confirmed stationary preview snapshots,
records raw attempts, computes ROS-style coverage guidance, freezes the
training/held-out split, fits OpenCV stereo calibration, saves/reloads maps and
parameters, evaluates held-out corners, saves rectified/disparity views, and
provides manual endpoint measurements with retained failures. First-three trials
form an immutable D6 acceptance run. Optional tape distances supply independent
near/working/far coverage; fitted board ranges/angles are labelled estimates.

The operator explicitly requested live ROI tracking/size. It is implemented as
an experimental mode separate from D6's stationary endpoint acceptance. It tracks
textured features, checks forward/backward flow and estimates a projected rectangle
at median supported depth. It does not segment an object or guarantee physical
object length. Stale frames, lost tracking, weak/ambiguous disparity and mixed
depth withhold a current size or stop tracking. D3 association remains BLOCKED.

Verification at this checkpoint: **31 offline tests passed; seven numerical
vision tests skipped** because OpenCV/NumPy are absent from the local virtual
environment. The project instructions require approval before installing packages;
a local-only installation approval question is pending. No packages were installed
and no unexecuted geometry test is claimed as passed. Syntax compilation, Ruff
checks of changed Python modules/tests and editor diagnostics passed.
Desktop browser checks with a **synthetic mocked API** exercised session creation,
all five steps, configurable spacing, no-data gating for fitting/live view and
the 300 mm / 2,000 mm trial instructions. A 1600 × 1000 desktop screenshot was
visually inspected: paired-content/sidebar layout is readable. These UI checks
are not a runtime calibration, stereo matching or physical test. Operator download
delivery and camera-fed wizard testing remain NOT TESTED.

Batch SSH and IMX296 enumeration succeeded again on both aliases. No system,
GPIO, trigger, PWM, wiring, reboot or remote package changes were made. Existing
camera processes and recordings were preserved. The preview task now selects
the existing project virtual environment for optional laptop vision dependencies.
See [wizard usage](../README.md#d5--d6-desktop-wizard) and
[research/design](underwater-calibration-design.md).

| Current physical criterion | Status | Remaining evidence |
| --- | --- | --- |
| D3 physical event count and defensible association | BLOCKED | Instrumented 100-event test / association |
| D5 actual rig calibration and held-out threshold | NOT TESTED | Approved local dependencies, runtime verification and real dataset |
| D6 above-water ≥2/3 within ±20% | NOT TESTED | Real validated calibration and three independent physical captures |
| D6 one pool attempt and documented limitations | NOT TESTED | Actual operator-assisted session |

## D5/D6 design checkpoint (2026-11-21)

The preview page now includes a **D5 Calibration & D6 Measurement** design tab.
Nominal camera spacing defaults to the operator-reported 100 mm and is editable;
flat-port arrangement/dimensions, medium, checkerboard geometry, known dimension
and agreed distance are configurable design inputs. Browser-local save and JSON
export preserve these inputs; they do not change capture settings or implement
calibration, rectification or endpoint measurement.

[Research and proposed workflow](underwater-calibration-design.md) map the actual
scope: underwater calibration is excluded from D5 and attempted within D6's one
day exploratory pool session. Air and water profiles require separate validation.
Operator questions about target/distance, port geometry and target availability
remain open. No physical acceptance status has been upgraded.

Verification: all 27 existing offline tests passed with `PYTHONPATH=src`.
Browser checks on the actual HTML with mocked camera/status endpoints confirmed
the 100 mm default, an edit to 125 mm surviving reload, zero spacing rejected
without overwriting the saved value, medium-specific guidance, keyboard tab
navigation and existing focus/side-by-side controls. Exported JSON Blob contents
were parsed and checked (numeric spacing, medium and null unknown dimensions).
The browser reported a download request, but its automated download event timed
out: successful delivery to the operator's Downloads folder is **NOT TESTED**.
Narrow viewport inspection found no element extending past the viewport
(a one-pixel document rounding difference was observed). Editor HTML diagnostics
reported no errors. These were UI checks, not live acquisition validation.

Read-only batch SSH succeeded on both aliases and each enumerated IMX296
1456 × 1088. An initial sandbox SSH configuration permission restriction required
retry outside the sandbox. No system configuration, GPIO, PWM, trigger-mode,
package, reboot or physical changes were performed. Current trigger state was
not remeasured. Existing historical observations below remain retained.

| Criterion at this checkpoint | Status | Evidence still required |
| --- | --- | --- |
| D3 100 physical events and defensible frame association | BLOCKED | Instrumented event count and event-to-frame evidence |
| D5 calibration, save/reload, rectification | NOT TESTED | Implemented workflow and real dataset |
| D5 ≥3 held-out pairs, ≥80% corners ≤5 px | NOT TESTED | Frozen split and actual error measurements |
| D6 ≥2/3 above-water trials within ±20% | NOT TESTED | Known dimension, agreed distance and separate measured captures |
| D6 controlled pool attempt with documented results | NOT TESTED | Actual operator-assisted session and retained attempts |

Assessment date: 2026-11-17. Authoritative requirements: approved v1.0 D3, D5 and
D6 sheets in [the rolling scope workbook](Jonty_Milford_Rolling_Scope_and_Change_Control.xlsx),
with operator instructions in [the project prompt](AusOcean_Stereo_Camera_Agent_Prompt.md).

## Established observations

- The laptop workspace initially contained only the prompt, workbook and two PNGs;
  Git metadata was not usable. The operator subsequently identified existing code
  on both Pis at `/home/pi/stereo_capture`. These directories are not Git repositories.
  Original sources were inspected and preserved as
  [local snapshots](../examples/legacy-trigger/README.md), without changing the Pis.
  No remote Git repository has been supplied.
- Both supplied images are 640 × 480, not the operator-reported full sensor mode.
  Right PNG: all RGB pixels equal zero. Left PNG: channel means approximately
  (12.35, 124.44, 5.87) on an 8-bit scale, with visible severe blur. Measured using
  ImageMagick against the original files. These observations do not identify whether
  capture, decoding, settings or optics caused the problem.
- After VS Code relaunch, batch SSH and camera enumeration succeeded on both Pis.
  Each enumerates IMX296 1456 × 1088 10-bit RGGB, maximum advertised 60.38 fps.
  This is not a measured capture rate. See [the Pi inspection](pi-inspection.md)
  for exact software versions, source analysis and retained diagnostic evidence.
- Both cameras currently report trigger_mode=0. Left has no exposed PWM controller
  and GPIO18 is PCM_CLK; right has pwmchip0 but no exported channel, GPIO18 PWM0.
  Both source files configure continuous 30 Hz inverse PWM with no event count,
  trigger identifiers, capture or pairing. The right CMake recipe does not match
  its Linux source. No trigger configuration or executable has been changed/run.
- Retrieved source/recording hashes match their remote originals. Native H.264
  decoding reproduces the green left image and near-black right stream, placing
  the problem before PNG extraction. Old captures contain 581 left and 583 right
  frames, without event-association evidence. Historical camera settings remain
  unknown; current exposure/gain during acquisition, optics, physical wiring,
  voltage levels and exposure timing still require measurement/operator input.
- A dependency-free diagnostic CLI now exists. Python 3.14.9 is available in the
  development environment. Pytest, Ruff, NumPy and OpenCV were not available on
  initial inspection. No packages or system settings have been changed.

## Acceptance evidence register

2026-11-19 external-trigger preparation: a bounded `trigger-capture` CLI and
[reviewable test procedure](external-trigger-test.md) are prepared. Native
three-frame free-running preflight returned three JPEGs and matching metadata on
each Pi after one retained left SSH interruption/retry. Twenty-four offline tests
pass. Exact always-on boot changes are drafted but await approval and reboots.
Board preparation and event-counting instrument details await operator responses.
No external-trigger mode change, pulse-dependence test or 100-event run has occurred.
The free-running preview was restored while these physical/approval gates remain.

2026-11-19 clock-recording analysis: both downloaded directories (348 frames each)
hash-match the independent free-running preview session 20261119T070939Z-e37879dd.
Five readable sampled clock differences are +15–17 ms, median 16 ms (left later).
Transitioning digits in other samples prevent a precise worst-case claim, with a
possible ~37 ms displayed difference. This is not measured exposure-start skew.
See [the full report](clock-recording-report.md). The dataset does not satisfy the
common external-trigger requirement and is not a 100-event test. No acceptance
pass is inferred from matching image counts, byte uniqueness or receipt times.

2026-11-19 camera recovery: right-camera detection was lost with a loose ribbon.
After the operator reseated it and approved recovery, left trigger PWM was disabled
(enable readback 0), only pi-right was rebooted, and IMX296 enumeration returned
with trigger_mode=0. The preview task was restarted and both browser feeds resumed.
The trigger remains stopped; externally triggered exposure has not been validated.

2026-11-19 focus checkpoint: operator reports focus is now adjusted. Both live
feeds were confirmed fresh and [current frames](../results/focus-check-20261119T054023Z/)
were preserved. They show substantially more scene detail than the earlier
defocused stills, but nearby fabric obscures most of the view; focus at an agreed
working distance has not yet been independently checked. Next position a detailed
target in both views and verify the physical common-trigger wiring and signal
levels before proposing approved trigger configuration changes.

Update after operator opened the lens irises: fresh native stills from both cameras
are visible and no longer strongly green with automatic white balance. At that time
both remained severely defocused. The [image-quality test](image-quality-test.md) records actual
exposure, gains, raw images and limitations. This diagnostic improvement is not
a D3 acceptance pass. See the later focus checkpoint above for current progress.

| Requirement | Status | Missing evidence / next action |
| --- | --- | --- |
| D3 external-trigger configuration | FAIL | Both current trigger_mode values are 0; left GPIO18/PWM state also differs from source intent. Fix only after physical checks and approval |
| D3 common external signal starts both exposures | BLOCKED | Physical wiring, safe signal levels and optical/instrumented exposure timing unverified |
| D3 at least 90/100 events yield exactly one retrievable image per camera | NOT TESTED | Logged 100-event physical run and preserved dataset |
| D3 matching trigger identifiers, no duplicate or incorrect pairs | NOT TESTED | Establish defensible event-to-frame association before implementing pairing |
| D3 live side-by-side preview | PASS | Native MJPEG from both Pis displayed at 1456 × 1088 in local browser, both received-frame counters advancing; free-running only, no synchronisation claim |
| D3 timing results, setup instructions and example dataset | NOT TESTED | Record instruments, settings, versions and limitations during physical test |
| D5 generate, save, reload parameters/maps; rectify without source changes | NOT TESTED | Implement after D3 inspection and image-quality resolution |
| D5 reserve at least three pairs before fitting | NOT TESTED | Create immutable training/validation split before calibration |
| D5 at least 80% of held-out corner errors ≤5 px, document errors | NOT TESTED | Actual checkerboard dataset and independent validation |
| D6 rectified pair input, manual endpoints and physical-unit measurement | NOT TESTED | Implement after validated calibration |
| D6 at least two of three captures within ±20% at one agreed distance | NOT TESTED | Operator supplies target dimension, units and agreed distance; retain all trials |
| D6 one controlled pool session completed or attempted with documented results | NOT TESTED | Separately scheduled operator-assisted activity; no underwater accuracy guarantee |
| D3/D5/D6 pull requests and customer handover | BLOCKED | Remote repository, completed workflows and actual acceptance evidence required |

Successful offline checks are software evidence only. The live-preview criterion is verified; external-trigger acceptance remains incomplete. No data has been discarded to obtain a favourable result.

Initial software checks: all nine diagnostic offline unit tests passed using Python's standard
unittest runner; the same tests are pytest-compatible. The probe passed `sh -n`,
CLI help ran successfully, and the editor reported no errors. Pytest and Ruff were
not run because they are unavailable. These checks do not exercise an authenticated
trigger actuation. Both authenticated read-only diagnostic probes completed.
Subsequent iris-open native still captures are documented separately, as is the
live focus preview below. No physical external-trigger experiment has run.

Live preview validation (2026-11-17): 14 offline tests passed, including fragmented
MJPEG framing, size bounds, invalid preview options and stale/error detection.
Both camera MJPEG streams were then started through the VS Code task and inspected
in the browser. The page showed advancing counters beyond 370 frames per camera;
browser image dimensions were 1456 × 1088 for each. Focus-left and side-by-side
controls were exercised. Both trigger_mode values remained 0 during startup.
This verifies the live-view requirement only. Preview requests 10 fps; no exposure
synchronisation, paired frames or calibrated focus accuracy is claimed.

## Prioritised next steps

Operator-requested preview recording/download validation (2026-11-19): 19 offline
tests passed. Browser Record/Stop produced a 14.97-second local session containing
149 left and 150 right original JPEGs. H.264 MP4 exports are 1456 × 1088 at constant
10 fps; their decoded counts exactly match the respective originals. The frame ZIP
passes CRC checking, includes all 299 originals byte-for-byte, and has consistent
metadata and arrival logs. All three HTTP download bodies matched saved SHA-256
hashes. The browser download link was exercised; the automation download-event
listener timed out, so completion was verified directly through HTTP and file
checks rather than claiming an observed browser save-dialog result. See
[content verification](../results/recordings/20261119T055156Z-9a5fdf5f/verification.json)
and [HTTP verification](../results/recordings/20261119T055156Z-9a5fdf5f/http-download-verification.json).
This is recording/export software evidence, not a hardware synchronisation test.

1. Completed: verify batch SSH, inspect source, versions, advertised modes, trigger
   parameters and live PWM/pin state; retrieve original recordings and reproduce
   the green/black symptoms with independent decoding.
2. Operator confirms clear lenses and prepares a lit detailed scene, leaving focus
   and wiring unchanged. Obtain new full-resolution native camera output plus
   exposure/gain/colour metadata as a free-running baseline, without enabling
   external trigger. Resolve the fault and focus before calibration.
3. Operator identifies trigger generator, connections, pulse voltage/width, camera
   modifications and available timing equipment. Verify electrical requirements
   against official hardware documentation before proposing approved wiring changes.
4. Design event association from available evidence. Local frame counters and file
   ordering alone cannot stand in for trigger sequence IDs when frames can drop.
   Use controlled optical evidence and instrumented trigger records as available;
   document uncertainty rather than inferring synchronisation from network timestamps.
5. Implement paired acquisition and a simple preview, then execute the physical
   100-event test. Retain failures, raw metadata, configuration, example images and
   an explicit criterion-by-criterion report.
6. When D3 is sufficiently validated, capture checkerboard data with fixed focus,
   rig geometry and resolution; reserve at least three pairs before fitting. Use
   OpenCV calibration, persist maps and metadata, and report held-out vertical errors.
7. Agree a stationary known-size target and one above-water distance. Implement
   manual endpoint measurement and record three separately captured trials without
   excluding failed attempts. Plan the separate pool session afterwards.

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

## Externally triggered clock recording analysis (2026-11-19)

- Operator supplied the download path for session 20261119T080146Z-8d3d8a9e.
  Downloads is unavailable in this environment; the matching original local
  session was analysed instead. It contains 593 JPEGs per side over 19.758922 s,
  with mode 1 recorded in its manifest. All 1186 archived JPEGs match originals;
  CRC, arrival-log and parsed-manifest checks passed. No repeated JPEG hashes.
- Twenty-seven candidates were inspected: four show UI rather than clock, leaving
  23 clock comparisons. Nine readable millisecond fields agree (displayed
  difference 0 ms); 14 additional comparisons have matching-looking blended
  transitions without an assigned numerical time. This is sampled visual evidence,
  not an all-frame test or a measured exposure-start skew bound. Earlier sampled
  15–17 ms free-running displayed differences are absent in these readable samples.
- Receiver arrival difference median −3.265 ms, range −44.659 to +36.870 ms
  (left minus right). These are transport timings, not exposure timings.
- D3 100-event count and defensible event association remain unverified; clock
  matching does not close them. Stationary checkerboard acquisition can proceed
  as development with these limitations retained. No hardware changes were made.
- See [the triggered clock report](triggered-clock-recording-report.md) and
  [analysis evidence](../results/clock-triggered-20261119T080146Z/).

## Boot-time external triggering (2026-11-21)

Operator explicitly authorised automatic triggering at every boot and rebooting
both Pis. **PASS: boot configuration persistence and live delivery after reboot.**
Both IMX296 cameras enumerate and return trigger_mode=1; both camera-mode services
are enabled/active. Left alone runs the enabled/active PWM service, with sysfs
readback enable=1, period=33333333 ns, duty_cycle=5985740 ns, polarity=inversed.
These are nominal configuration values, not measured electrical timing. Right
has no source service/helper or exported PWM channel.

Right boot changed from `dc34f165-9333-4f57-ac46-9d02f3ba5837` to
`46a28c36-0a53-4b93-83d6-745ae42d28d3`. Left changed from
`9dc38021-5afa-4218-a25e-d4aadb330cca` to an initial test boot
`5d7dfb09-dbee-4be1-83cd-c4838fdc31a6`, then final boot
`572e0bb2-b1ae-440f-b2af-8112a37ac315`. The initial left boot failed because the
helper wrote disabled/duty state before a valid PWM period existed. Retained logs
document this failure. The helper now avoids those invalid fresh-channel writes;
the final reboot journal shows successful automatic startup without retries.

Target systemd unit verification and local shell syntax checks passed. Installed
helper/unit hashes match the local final payload. Original boot configuration,
legacy source/binary and recordings were preserved; no packages or wiring changed.
Unique backups are under `/var/backups/ausocean-trigger/20261121T034039Z/` on each Pi.

The external-mode preview task was restarted. Browser counters advanced from
773/775 to HTTP status 1409/1411 left/right with both feeds live and no stream
errors. These receiver counts are not trigger IDs. The prior mode-0 wizard session
`20261121T033502Z-a5d194c8` and its capture remain preserved; new mode-1 calibration
captures require a matching session, without relabelling the old pair.

**D3 event counting, correct event association and exposure timing remain BLOCKED
by missing measured evidence; D5/D6 physical acceptance remains NOT TESTED.**
See [deployment and operating procedure](../deployment/README.md) and
[raw installation/reboot evidence](../results/trigger-autostart-20261121T034039Z/).

## Upright camera streams and board defaults (2026-11-21)

Operator requested 13 × 9 inner-corner defaults and 180° rotation of both cameras.
The Python setup defaults and wizard fields/summary now agree (117 corners,
480 × 320 mm inner-corner span at 40 mm square size). Both preview acquisitions
now request native `rpicam-vid --rotation 180`, so display, downloaded JPEGs,
new recordings and wizard processing use the same pixel orientation. Recording
manifests and wizard acquisition settings identify the rotation; old sessions
and files are preserved and incompatible calibration sessions cannot be resumed.

All 39 offline tests passed, including synthetic 13 × 9 detection, held-out
calibration checks and rotation arguments in both acquisition modes. Editor
checks found no errors in changed Python files. The external-mode preview was
restarted; both feeds returned live without errors (399 received frames each at
one snapshot), and served wizard HTML confirms defaults 13/9. This change does
not constitute D3, D5 or D6 hardware acceptance evidence.

## Preview reconnection (2026-11-21)

Operator reported both streams ending with SSH exit 255. Batch hostname checks
succeeded for both aliases from the agent environment, with an available agent
socket and a loaded ED25519 identity. The old worker exited permanently on any
failure and discarded most SSH stderr, so the historical transport failure's
cause cannot be established from its retained generic error.

Preview now retries indefinitely with interruptible backoff capped at 30 seconds,
15-second/four-probe keepalives, failure diagnostics and browser recovery without
manual reconnect. A fresh frame clears the error; counters remain monotonic.
No SSH credentials, server configuration, trigger settings or packages changed.

All 42 offline tests passed, including disconnect/recovery, diagnostic retention,
spawn failures and bounded backoff. A controlled termination of only the local
left preview SSH child reproduced exit 255. The left feed recovered automatically
(reconnect count 1, frames 440 to 1028), while right continued (436 to 1109).
The open browser displayed both live feeds after recovery without reload. No
recording was active. [Raw status snapshots](../results/preview-reconnect-20261121/)
retain the test. This proves application recovery for a simulated disconnect,
not indefinite network availability or exposure synchronisation.

## External-trigger stationary confirmation (2026-11-21)

Operator reports validating the external shutter and requested removal of the
mandatory stationary confirmation for external-trigger calibration captures.
The wizard now hides that checkbox and the backend permits capture without it
when acquisition.external_trigger is true. Free-running capture retains the
stationary confirmation. Raw capture metadata records whether stationary state
was actually confirmed; it is not inferred from trigger mode. Operator-reported
shutter validation does not establish matching event IDs for latest-frame capture;
that software pairing limitation remains visible and D3 acceptance is unchanged.
D6 known-distance trial confirmation is unchanged.

All 43 offline tests passed, including the external/free-running capture gate.
The preview was restarted with recording/job idle and session
20261121T040626Z-bc73bf33 resumed from its preserved files.

## Automatic checkerboard saving (2026-11-21)

Operator requested saving whenever checkerboard vertices are detected. Capture
now enables “Save every detected pair” by default and checks roughly every two
seconds while that step is open. Each successful detection in both views saves
the exact detected JPEG snapshot and corner arrays under the selected Training
or Held-out role. Repeated source frames are skipped without consuming attempts;
incomplete detection saves no automatic sample. The existing frozen split,
free-running stationary gate and 150-attempt session cap remain enforced; save
errors stop automatic saving. Uncheck the option or leave Capture to pause.
At least three independent held-out poses must still be reserved before fitting.

All 44 tests passed, including exact-snapshot saving, retained detected corners,
role preservation, duplicate skipping and incomplete-board behavior. Editor
checks found no wizard errors. Restarted with recording/job idle and resumed
session 20261121T041909Z-3d1dd56b, preserving its seven existing pairs. Automatic
saving was enabled on its Capture step with the previous Training selection.
Sampling is a browser polling workflow, not saving every camera exposure;
coverage and independent validation still require operator-varied poses.

## Existing-capture review and random validation split (2026-11-21)

Operator reported repeated-looking captures and requested a web gallery/deletion,
random 10% held-out selection and applying these features to existing imagery.
The existing session 20261121T041909Z-3d1dd56b resumed with all 120 collected pairs
and 132 attempts preserved; its index was backed up before loading the new code.
No existing pairs were deleted or recaptured. The open gallery displays both
original images per pair, opens full-size images, supports selection of all or
the last 50 retained pairs, bulk deletion from calibration, and restore. Deletion
moves records into excluded_pairs with timestamped edits; raw JPEGs, corners and
attempt records remain untouched. Frozen calibration evidence cannot be edited.
Opening the gallery pauses automatic saving.

At Generate calibration, every unfrozen session (including existing captures)
now reserves ceil(10% of retained pairs), minimum three, using SystemRandom.
The remainder must meet the configured training goal. Selection occurs and is
persisted before fitting; retries reuse the same frozen IDs rather than reshuffle.
Previously manual roles are replaced at that point; completed frozen splits are
preserved. With 120 retained pairs, 12 will be reserved unless pairs are removed.
No calibration or random split was executed during this UI change.

The former automatic duplicate guard compared JPEG hashes. New sensor frames of
an unchanged board need not have identical JPEG bytes. Automatic capture now
also skips any retained pose whose per-camera corner RMS displacement is at most
max(5 px, 0.5% of image width) in both views. This is a pose-similarity heuristic,
not proof of identical exposure. Existing captures are left for operator review.
Among the last 50 existing pairs, 19 of 49 consecutive comparisons meet that
threshold; median maximum per-camera RMS is 42.66 px. The evidence does not imply
all 50 are identical, so no blanket deletion was performed.

All 46 offline tests passed, including split rounding/minimum/retry stability,
delete/restore/frozen protection and near-pose rejection. Editor diagnostics are
clear. Browser verified 240 thumbnail elements for 120 pairs, original thumbnail
loading, exactly 50 selected through Select last 50 retained, automatic saving
paused, and 12 random-at-fit indicator. The last 50 are selected for review only;
no deletion action was submitted. D3/D5/D6 physical acceptance remains unchanged.

## ROI disparity failure and corner-order correction (2026-11-21)

Operator reported “Insufficient consistent disparity inside ROI” and large black
regions. Inspection found virtually no rectification-map out-of-bounds samples
(0% left, 0.000253% right) with existing alpha=0 calibrated rectification. Black
pixels in disparity are rejected matches, not generally invalid rectification
coordinates. Dense matching already uses OpenCV StereoSGBM (3WAY). The ROI gate
requires at least 30% consistent pixels and 50 pixels; this gate is retained and
its error now reports actual support counts/percentage.

The old calibration had stereo RMS 84.7249 px and fitted baseline 26.6856 mm,
despite individual-camera RMS near 0.48 px and a vertical-only held-out PASS.
Five retained training pairs (0017, 0018, 0022, 0023, 0026) had opposite row and
column indexing directions across views. A 180-degree indexing correction on
only the right corner array, inferred from both image-space grid directions,
reduced stereo RMS to 2.8395 px and fitted baseline to 103.9364 mm against the
nominal 100 mm. All 468 held-out corners are now <=5 px vertically, mean 0.7696 px,
maximum 1.3529 px. This geometric alignment assumes near-parallel camera views of
the same board face with relative image rotation below 90 degrees; it is not a
general ambiguity resolver for arbitrary stereo rigs.

The current retained dataset (37 pairs after operator exclusions) and frozen
33-training/4-held-out split were reused. No recapture, re-selection of held-out
IDs, raw-image changes or raw-corner overwrites occurred. Existing fit
fit-4fc80a55ae remains preserved and archived in previous_fits; corrected fit
fit-9b97fcf7db is now loaded. Any prior D6 trial records are archived with the old
fit and not combined with new geometry. New Reprocess saved captures control
supports this operation without changing the frozen split. For the same first
held-out pair and unchanged matcher, finite disparity coverage increased from
47.790% to 59.194%. This whole-image value does not prove a particular drawn ROI
will pass. Texture, occlusion, overlap, repetitive patterns and live frame
association remain practical limits. Stereo RMS 2.84 px is residual error, not
proof of metric sizing accuracy. D6 physical acceptance remains NOT TESTED.

All 47 tests passed including synthetic reversed-order stereo recovery without
mutating raw arrays. Editor checks are clear. The server was restarted with no
recording active, saved session reprocessed and corrected live view reopened.
[Diagnostic comparison](../results/rectification-diagnostic-20261121/comparison.json)
and the original fit/session index are retained for provenance.
