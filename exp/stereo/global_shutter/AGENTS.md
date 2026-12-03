# AusOcean stereo camera agent instructions

## SSH access and credentials

- The operator has configured SSH keys and an SSH authentication agent for both
  Raspberry Pis. Verify access from the current agent environment before relying
  on it; working access in the operator's terminal does not establish agent access.
- Use the SSH aliases `pi-left` (`pi@192.168.1.121`) and `pi-right`
  (`pi@192.168.1.170`) for all remote operations.
- Always use `ssh -o BatchMode=yes` to prevent interactive password prompts.
- Never request, read, display or store SSH passwords, passphrases or private keys.
  Do not place credentials in configuration, source, logs or reports.
- Develop software and orchestrate workflows locally; access the Pis through SSH.

## GitHub publishing

- The operator registered an SSH authentication key with the `jonty-ausocean`
  GitHub account and loads it into their SSH agent. Verify access from the
  current session before pushing. The public identity file selects the agent key:

  ```bash
  ssh -o BatchMode=yes -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519_stereo.pub -T git@github.com
  ```

- Confirm that GitHub greets `jonty-ausocean`. A successful greeting exits with
  status 1 because GitHub provides no interactive shell. Use the same SSH
  options with `git@github.com:ausocean/av.git` when pushing.
- Use `Jonty Milford <jonty@ausocean.org>` as the commit identity for this
  project. Omit agent co-author trailers. Keep credentials out of the repository.

## Permitted actions and approval boundaries

- File inspection, configuration reads, recording retrieval and non-destructive
  diagnostics are authorised.
- Ask the operator before changing system configurations, GPIO settings or
  hardware-trigger configurations, installing packages, or rebooting either Pi.
- Preserve existing recordings and working camera software. Never overwrite
  experimental recordings without explicit approval.
- Use the operator for physical hardware interaction, calibration-target placement,
  measurements and safety-sensitive work. Establish safe electrical signal
  requirements and obtain approval before changing wiring or GPIO outputs.
- Routine local software changes within the agreed scope do not require separate
  approval. Keep changes small and run relevant offline checks.

## Initial verification

First verify connectivity:

```bash
ssh -o BatchMode=yes pi-left hostname
ssh -o BatchMode=yes pi-right hostname
```

Once connectivity is verified, check camera detection:

```bash
ssh -o BatchMode=yes pi-left 'rpicam-hello --list-cameras'
ssh -o BatchMode=yes pi-right 'rpicam-hello --list-cameras'
```

If batch authentication fails, report the failure and inspect only non-secret
authentication-agent availability. Do not fall back to password authentication,
search for private keys, or change authentication configuration without approval.

## Development and acceptance priorities

- Follow the approved D3, D5 and D6 scope in
  [the rolling scope workbook](docs/Jonty_Milford_Rolling_Scope_and_Change_Control.xlsx)
  and [the project instructions](docs/AusOcean_Stereo_Camera_Agent_Prompt.md).
- Prioritise D3 external-trigger validation and valid camera imagery, then D5
  calibration and rectification, then D6 above-water known-size measurement.
- Do not claim a hardware acceptance criterion passed without measured evidence.
  Offline unit tests and successful camera enumeration do not prove synchronisation.
- Track criteria as PASS, FAIL, BLOCKED or NOT TESTED, retaining failures and
  documenting timing sources and limitations.
- D3 requires a common external exposure trigger, at least 90 correctly paired
  events out of 100, matching defensible trigger sequence identifiers, no duplicate
  or incorrect pairings, and live side-by-side preview. File order or network
  timestamps alone are insufficient evidence of exposure synchronisation.
- For D5, reserve at least three independent pairs before calibration. At least
  80% of corresponding held-out corners must have vertical error at most 5 pixels.
- For D6, record three separately captured above-water measurements at one agreed
  distance; at least two must be within ±20% of an independently known dimension.
  Identify the operator-assisted pool session separately and document actual
  attempts and limitations without assuming underwater accuracy.
- Preserve raw evidence and maintain [the validation status](docs/validation-status.md).
  No physical acceptance criterion is complete until its evidence is available.

## Verified Pi project context (2026-11-17)

- After relaunch, batch SSH and IMX296 enumeration succeeded on both aliases.
  Both devices have hostname `raspberrypi`; distinguish them by alias in evidence.
- Existing source lives remotely at `/home/pi/stereo_capture` on both Pis, not
  initially in the laptop workspace. Preserve and inspect it before replacing any
  trigger functionality. Neither remote directory has Git metadata.
- [Original source snapshots](examples/legacy-trigger/README.md) preserve both
  main.cpp files and the right CMake recipe, with SHA-256 provenance. Read
  [the inspection report](docs/pi-inspection.md) before capture or trigger changes.
- Both main.cpp files implement Linux sysfs PWM channel 0, intended for GPIO18:
  nominal 30 Hz, inverse polarity, 5,985,740 ns low pulse and 6 ms exposure.
  They leave PWM enabled after process exit. They do not acquire images, count
  finite events, log trigger IDs, stop cleanly or pair frames. Do not execute
  these programs without approved hardware preparation.
- Left has a `trigger` executable of unverified build provenance and three H.264
  recordings inside its project. Right has `/home/pi/right.h264` outside its
  project. Right CMakeLists.txt targets Pico SDK while its source uses Linux sysfs;
  do not assume that recipe builds this code. Capture command provenance is unknown.
- On inspection, both IMX296 trigger_mode parameters were 0. Left exposed no PWM
  controller and GPIO18 was PCM_CLK; right exposed pwmchip0 but no exported channel
  and GPIO18 was PWM0. Both boot files requested GPIO18 PWM; left also enabled I²S.
  Do not assume the requested overlay matches live pin state or that current state
  matches historical captures. Verify the physical source and wiring first.
- Native recordings reproduce the green left image and near-black right image;
  the problem is present before PNG extraction. Existing left/right recordings
  contain 581/583 decoded frames, with no defensible trigger association. Neither
  counts nor nominal stream rate establish synchronisation.
- Both run Raspbian 12, kernel 6.6.51+rpt-rpi-v7, rpicam-apps v1.5.2 and libcamera
  v0.3.2+27-7330f29b. Native rpicam tools are available; do not install another
  acquisition stack without justification and operator approval.
- Next: operator prepares a lit detailed scene and identifies trigger wiring and
  signal levels; capture a native free-running image-quality baseline, then obtain
  approval for any required trigger/PWM configuration fixes. D3 remains unvalidated.

## Image-quality update after iris opening (2026-11-17)

- Operator identified Raspberry Pi 6 mm CS-mount lenses and reported opening the
  irises. New full-resolution native stills were successfully acquired from both
  Pis with trigger_mode still 0, automatic exposure and `--awb auto`, allowing
  five seconds to settle. No system, GPIO or trigger settings were changed.
- Both images are now visible and lack the previous strong green cast. Exposure
  was 21,555/22,043 µs; red/blue colour gains were approximately 2.43/2.21 left and
  2.41/2.24 right. These are measured lighting-dependent values, not permanent
  fixed-gain recommendations. Colour accuracy has not been tested with a neutral
  reference. Original historical settings remain unknown.
- Both cameras remain severely defocused. Next obtain lens-mount photographs,
  check CS adapter spacing, and guide manual focus on a detailed stationary target.
  See [the image-quality test](docs/image-quality-test.md) for raw images, metadata,
  exact commands and limitations. D3/D5/D6 acceptance remains unverified.

## Live focusing preview (2026-11-17)

- The local `preview` CLI subcommand serves a loopback-only page at
  `http://127.0.0.1:8080`, using one native MJPEG `rpicam-vid` stream per Pi over
  batch SSH. It uses automatic exposure/white balance and requires trigger_mode=0;
  it never changes trigger/PWM/GPIO/system settings. Recording is available only
  through explicit operator Record/Stop controls, described below.
- [Usage instructions](README.md#live-focus-page) cover the VS Code task
  **Stereo focus preview**, resolution/rate options and shutdown. Stop preview
  before other camera acquisitions; it owns both cameras while running. Closing
  the webpage does not stop acquisition. Ctrl+C or stopping the task releases it.
- Both 1456 × 1088 feeds were verified in the browser with advancing counters;
  the focus-left and side-by-side controls were exercised. Fourteen offline tests
  passed. The D3 live-view criterion is verified, but external exposure triggering,
  event association and the 100-event acceptance test remain unvalidated.

## Focus checkpoint (2026-11-19)

- Operator reports focus is adjusted. Both preview feeds were live when checked.
  [Preserved frames](results/focus-check-20261119T054023Z/) show improved detail but
  nearby fabric obscures much of the scene; focus at a defined working distance
  still needs a detailed target in both views. These are independent preview
  frames, not a synchronised pair.
- Next physical gate is D3 trigger wiring/source identification and safe signal
  verification. Do not enable trigger mode, change GPIO/PWM or run the legacy
  trigger executable before the wiring is understood and changes are approved.

## Operator-requested recording controls (2026-11-19)

- The operator explicitly requested webpage recording and video/frame downloads.
  The preview now supports local recording through Record/Stop controls, preserving
  original received JPEGs, arrival logs and manifests in unique directories under
  `results/recordings/` (CLI override: `--recording-dir`). Existing data is retained.
- Video export uses the laptop's installed FFmpeg/libx264; no packages or remote
  files/settings are changed. Downloads provide left/right MP4s and a ZIP of all
  original frames. Browser single-frame downloads are also available.
- These remain independent free-running recordings: frame counters are not trigger
  IDs, timestamps are laptop arrivals, and MP4s play at the requested constant rate.
  They do not supply D3 synchronisation evidence or verified calibration pairs.
- Live browser Record/Stop validation produced 149 left and 150 right frames.
  Both MP4 decoded counts match those originals; ZIP contents match all 299 JPEGs
  byte-for-byte with consistent manifests/logs. HTTP downloads matched saved file
  hashes. The 19 offline tests passed. Evidence is in
  [the test session](results/recordings/20261119T055156Z-9a5fdf5f/).

## Trigger activation and right-camera detection update (2026-11-19)

- Operator confirmed the requested common-ground, single-driver and 1.8 V
  conversion checks, then explicitly authorised running the existing left trigger.
  It was started on pi-left only. PWM readback: enable=1, period=33333333 ns,
  duty_cycle=5985740 ns, polarity=inversed. Operator subsequently reported measuring
  30 Hz at GPIO. Measurement instrument, XTR voltage/waveform and exposure timing
  have not been recorded. Do not infer a D3 acceptance pass from that reading.
- Last right-camera check returned `No cameras available!` and the IMX296 module
  parameter was absent, rather than trigger_mode=1. No camera process was running
  on pi-right; the left free-running preview remained live. No trigger_mode was
  enabled by the agent. Cause of lost right-camera detection remains unresolved.
- The preview guard has been updated locally to distinguish an unavailable driver
  parameter from a nonzero trigger mode; the running server retains its old guard
  until restart. Do not reseat ribbon cables under power. Before physical cable
  work, arrange trigger shutdown and safe rig power-down with the operator.

## Right-camera recovery (2026-11-19)

- Operator reported reseating the loose ribbon and explicitly approved stopping
  the left trigger, rebooting only pi-right, and restarting preview. Left PWM was
  disabled and read back as enable=0. It has not been re-enabled by the agent.
- Right boot ID changed from e2a198bb-4cfe-48fb-b871-58b5c01cd754 to
  a98a4fae-e1f1-4b21-9fd3-959970853c53. IMX296 enumeration returned after reboot at
  1456 × 1088 with trigger_mode=0. No boot configuration or packages were changed.
- The preview task was restarted and both browser feeds resumed with advancing
  counters. Existing recordings remain available. This restores free-running
  acquisition; external-trigger exposure and D3 acceptance remain unvalidated.

## Clock-recording analysis (2026-11-19)

- Operator supplied Downloads/left and Downloads/right, 348 JPEGs each. All 696
  hashes match local session `20261119T070939Z-e37879dd`, a 34.826 s free-running
  preview recording at requested 10 fps. Equal file indices are not trigger pairs.
- Five readable same-index clock comparisons show displayed-time differences
  +15–17 ms (left later; median 16 ms). Three other inspected samples have blended
  digits, including a possible ~37 ms difference; two crops miss the clock row.
  These are not precise exposure-start offsets or a whole-recording upper bound.
- All 348 same-index laptop arrival differences are +25.898–60.119 ms, median
  30.914 ms. Those are transport/receipt timing, not exposure timing. No identical
  JPEG bytes or local receiver-counter gaps were found, but event completeness,
  trigger uniqueness and correct pairing remain untested.
- Read [the clock report](docs/clock-recording-report.md) for evidence, uncertainty,
  acceptance assessment and the next instrumented test. This dataset does not
  demonstrate D3 common external-trigger capture or the 100-event requirement.

## External-trigger preparation (2026-11-19)

- Operator requested actual external-trigger acquisition, dependency verification
  and the instrumented 100-event test. Specific boot changes/reboots are pending
  an approval question: camera_auto_detect=0 plus imx296,always-on on both Pis.
  Original/proposed boot files and diffs are preserved locally; none applied yet.
- Instrument availability/event counting and conditional Q2/R11 board preparation
  remain unanswered physical prerequisites. Previously confirmed signal conversion,
  shared ground and single driver need not be requested again without new evidence.
- Native three-frame metadata preflight succeeded on right. Left first failed with
  SSH 255 and truncated data; retry succeeded with three frames and three metadata
  objects. Both attempts are retained. Twenty-four offline tests pass. Read
  [the external-trigger preparation guide](docs/external-trigger-test.md).
- `trigger-capture` CLI requires existing trigger_mode=1 and preserves bounded
  MJPEG, JPEG frames, raw logs and sensor metadata. It uses per-run /tmp pipeline
  configuration, disables startup drops, and fixes app exposure/gain/colour gains.
  It never enables GPIO or trigger mode, emits pulses or claims acceptance. It has
  not yet been tested in external-trigger mode. Native timestamps are per-Pi clocks.
- Do not equate COLLECTED, empty capture windows, equal frame counts, arbitrary
  capture duration or local indices with a successful event-count/pairing test.
  Continuous PWM timed with sleep is not evidence of exactly 100 physical events.

## External-trigger activation (2026-11-19)

- Operator explicitly approved prepared boot changes and both reboots; they were
  applied after original-hash checks and unique remote backups. Both boot IDs
  changed, both cameras enumerated, and runtime trigger_mode=1 was set on both.
  No persistent trigger-mode module setting was added: recheck after reboot.
- Left-only legacy PWM is currently enabled: period 33333333 ns, duty 5985740 ns,
  inverse polarity. Both feeds delivered zero frames before pulses, advanced
  with pulses, stopped advancing after disabling/draining, and resumed when
  pulses returned. This verifies observed trigger dependency, not precise exposure
  timing, event count, sequence identity or correct stereo pairing.
- Preview now explicitly supports --external-trigger and the existing task uses
  it at requested 30 fps. Fixed shutter 6000 us, gain 1, colour gains 2.4/2.2;
  temporary per-process pipeline enables startup frames and 60-second timeout.
  Acquisition never changes GPIO/mode. New recording manifests identify mode 1;
  receiver counters still are not hardware event IDs. 27 offline tests pass.
- Operator says instrument cannot count 100 pulses and requests another clock
  recording. This is a coarse timing diagnostic only; 100-event D3 acceptance
  remains unverified. Both example views at handoff are very dark; operator must
  position a large, bright, readable clock in both views before Record/Stop.
- See [activation evidence](results/external-activation-20261119T074834Z/) and
  [procedure/results](docs/external-trigger-test.md). Conditional Q2/R11 physical
  inspection and instrumented timing remain unresolved; do not infer them from
  successful delivery. No new wiring changes or packages were made.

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
- See [the triggered clock report](docs/triggered-clock-recording-report.md) and
  [analysis evidence](results/clock-triggered-20261119T080146Z/).
