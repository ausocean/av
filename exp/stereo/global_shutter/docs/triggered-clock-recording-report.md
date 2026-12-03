# Externally triggered clock recording — 2026-11-19

**Result: sampled clock displays agree; exact exposure skew and D3 acceptance
remain unverified.** This is a marked qualitative improvement over the earlier
free-running recording's readable 15–17 ms displayed differences. Zero displayed
difference is not a measurement of zero exposure-start difference.

## Dataset and integrity

The operator identified download `20261119T080146Z-8d3d8a9e-frames.zip`. The
Downloads path is unavailable to this agent environment. Analysis therefore used
the original server-side session with that same identifier, not an independently
verified copy of the supplied download:
[original session](../results/recordings/20261119T080146Z-8d3d8a9e/).

- Duration: 19.758922 s, 08:01:46.054260–08:02:05.813312 UTC.
- Original images: 593 left, 593 right; 1186 total.
- Manifest: mode 1, requested 30 fps, application shutter 6000 us, analogue gain 1,
  red/blue gains 2.4/2.2. Prior causal stop/start test is documented in
  [external-trigger results](external-trigger-test.md).
- ZIP CRC check passed; every archived JPEG matches its corresponding original
  byte-for-byte. The arrival log matches byte-for-byte. Parsed manifests match;
  their byte difference is only surrounding whitespace.
- No repeated JPEG SHA-256 hashes within either camera's recording. This does not
  prove every hardware event was unique or exclude acquisition loss.
- Receiver counters run 21033–21625 on both cameras, without gaps. Counters advance
  on receipt, so their continuity does not independently detect sensor-side drops.
- Original ZIP SHA-256:
  `a0a3bda904d339f180c8c9e09ca142af08125c6bc537a08a4df8fd9b006ddb5a`.

[Machine-readable checks](../results/clock-triggered-20261119T080146Z/integrity-and-arrivals.json)
retain counts, hashes and arrival statistics. No original recording was modified.

## Optical comparison

Twenty-seven same-index candidates were inspected across the recording. Four
show the browser recording UI rather than the clock (#1, #30, #563, #590), leaving
23 clock comparisons spanning approximately 17 seconds. All 23 show corresponding
clock content consistent with the same displayed state, including similar blended
digit transitions. Nine have readable millisecond fields tabulated below; the
remaining 14 contain ambiguous transitions and are not assigned exact times.
This is manual visual sampling, not automated OCR of all 593 candidate pairs.

The screen separately displays centiseconds and milliseconds. Times below use
hours, minutes, seconds and the three-digit millisecond field; the centisecond
field is not appended as another time component. Some centisecond digits are
blended even where the millisecond field is readable.

| Frame index | Left displayed time | Right displayed time | Displayed difference (ms) |
| --- | --- | --- | ---: |
| 45 | 18:31:47.306 | 18:31:47.306 | 0 |
| 60 | 18:31:47.806 | 18:31:47.806 | 0 |
| 79 | 18:31:48.439 | 18:31:48.439 | 0 |
| 100 | 18:31:49.138 | 18:31:49.138 | 0 |
| 123 | 18:31:49.905 | 18:31:49.905 | 0 |
| 150 | 18:31:50.805 | 18:31:50.805 | 0 |
| 250 | 18:31:54.138 | 18:31:54.138 | 0 |
| 255 | 18:31:54.303 | 18:31:54.303 | 0 |
| 550 | 18:32:04.139 | 18:32:04.139 | 0 |

There is no visible offset in these readable fields, unlike the earlier sampled
free-running result. Equal indices are candidate comparisons, not established
hardware trigger IDs. The sampled matches and prior causal trigger-dependency
test support alignment, but do not prove every frame is correctly paired.

Contact sheets preserve both successes and unusable candidates:
[initial samples, part 1](../results/clock-triggered-20261119T080146Z/samples-1.png),
[part 2](../results/clock-triggered-20261119T080146Z/samples-2.png),
[varied samples, part 1](../results/clock-triggered-20261119T080146Z/varied-samples-1.png),
[part 2](../results/clock-triggered-20261119T080146Z/varied-samples-2.png).
[Individual observations](../results/clock-triggered-20261119T080146Z/visual-observations.json)
identify each sampled index and ambiguous reading. Crops were rotated 180 degrees
for inspection; originals are preserved.

## What timing can be claimed

**Observed displayed-time difference: 0 ms in the nine readable sampled fields.**
**Actual exposure-start skew: not numerically established.** The clock is a browser
rendering on a physical display, not a verified high-speed optical timing source.
Display refresh/scanout, pixel response and visible transition blending limit the
interpretation. Refresh rate and optical response were not measured. Consequently
this recording does not justify a <1 ms bound, nor even a rigorous refresh-period
upper bound. No exposure-skew mean, maximum or confidence interval is claimed.

Same-index laptop receipt differences (left minus right) across all 593 entries:
median −3.265 ms, mean −3.373 ms, range −44.659 to +36.870 ms. These measure transport
and local processing, not sensor exposure skew. They must not replace the optical
comparison. First-to-last received-frame rates are 30.032 fps left and 30.027 fps
right; these are receiver observations, not independently counted trigger rates.

## Scope assessment and next step

| Requirement or diagnostic | Status | Evidence/remaining work |
| --- | --- | --- |
| Both cameras configured for external acquisition | PASS | Mode-1 configuration and previous stop/start dependency observations |
| Sampled coarse optical alignment diagnostic | PASS | Nine matching readable fields; other clock samples visually consistent |
| D3 common exposure start / measured exposure skew | BLOCKED | Shared source confirmed by operator; precise optical/electrical timing evidence absent |
| D3 at least 90/100 actual events with one frame each | BLOCKED | No independently counted finite event source |
| D3 matching hardware event identifiers; no incorrect/duplicate pairing | NOT TESTED | No defensible recorded event IDs; hashes and local indices are insufficient |
| D3 live side-by-side preview | PASS | Previously validated and used to make this recording |
| D5 held-out rectification and D6 known-target accuracy | NOT TESTED | Actual calibration and measurement datasets still needed |

This is useful evidence for proceeding with stationary checkerboard acquisition
and developing D5 while keeping the outstanding D3 criteria open. It does not
certify stereo accuracy, especially for moving subjects; that requires calibration
and task-appropriate timing evidence. Next prepare a rigid checkerboard, confirm
its inner-corner count and independently measured square size, then capture a
fixed-rig dataset with at least three pairs reserved before fitting.

The formal D3 test still requires a counted source or recorded physical edges
with defensible event-to-frame association. The operator reports that the current
instrument cannot count 100 pulses. Repeating clock recordings cannot close that
gap. No new hardware changes were made during this analysis.

## Reproduction

Use the preserved original session, not re-encoded MP4 frames. The JSONL rows
identify files, receiver counters and ISO arrival times. For each side, SHA-256
all original JPEGs and compare them with the archive entries; run Python
`zipfile.ZipFile.testzip()` and compare parsed manifests. Calculate arrival
statistics over same-index candidates using left UTC minus right UTC.

The visual sample indices and readings are saved in the observations JSON.
With installed ImageMagick, reproduce each upright crop as follows (replace NNNNNN):

```bash
magick results/recordings/20261119T080146Z-8d3d8a9e/left/frame-NNNNNN.jpg \
  -rotate 180 -crop 820x160+620+295 +repage left-crop.png
magick results/recordings/20261119T080146Z-8d3d8a9e/right/frame-NNNNNN.jpg \
  -rotate 180 -crop 850x160+170+320 +repage right-crop.png
```

These fixed crops cover the clock while it is displayed. Inspect the full frame
when the crop shows another application or obscured content. No interpolation or
brightness adjustment was used to infer numerical clock differences; contact
sheets resize the crops for layout.
