# Clock recording analysis — 2026-11-19

## Conclusion

The recordings do **not demonstrate compliance with D3 external-trigger
synchronisation**. They came from the independent free-running preview. Five
readable same-index image comparisons show the left displayed clock approximately
15–17 ms later than the right (median 16 ms). Additional images contain blended
clock digits; one suggests approximately 37 ms but cannot support a precise reading.
These are displayed-clock differences, not calibrated exposure-start measurements.

The rig may still be suitable for stationary stereo work once calibrated, but this
test does not validate stereo measurement accuracy or reliable moving-object capture.

## Dataset and provenance

The operator supplied `/home/jontym/Downloads/left` and
`/home/jontym/Downloads/right`. Each contains frame-000001.jpg through
frame-000348.jpg, with no accompanying metadata files. All 696 JPEGs were hashed
and matched byte-for-byte to local session
[20261119T070939Z-e37879dd](../results/recordings/20261119T070939Z-e37879dd/).
No downloaded files were modified.

The [session manifest](../results/recordings/20261119T070939Z-e37879dd/manifest.json)
records 34.826 seconds, a requested rate of 10 fps, and independent free-running
acquisition. The preview implementation requires both cameras to have trigger_mode=0
when starting acquisition. After the approved right-camera recovery, the left PWM
trigger was stopped and no agent action re-enabled it or enabled external-trigger
mode before this recording. Generating a GPIO waveform alone would not enable the
cameras' external-trigger modes.

Both input directories contain 348 distinct JPEG byte hashes. The local frame log
also contains 348 entries per side. Receiver counters increment by one throughout:
left 1076–1423; right 1074–1421. There are no byte-identical duplicate JPEGs or gaps
in those local receiver counters. This does **not** establish that every sensor
exposure was captured or that equal-numbered files share a hardware trigger.

## Visible clock comparisons

Original images are upside down. Derived inspection images were rotated, cropped
and labelled; no clock values were altered. The comparison uses the same file
index on each side for diagnosis only, without asserting a trigger association.

Ten sample indices were examined in clock crops: 50, 75, 100, 125, 150, 175, 200,
225, 250 and 275. Five allowed straightforward millisecond-field transcription:

| File index | Left displayed time | Right displayed time | Left minus right |
| --- | --- | --- | --- |
| 75 | 17:39:46.881 | 17:39:46.866 | +15 ms |
| 100 | 17:39:49.374 | 17:39:49.358 | +16 ms |
| 125 | 17:39:51.873 | 17:39:51.857 | +16 ms |
| 150 | 17:39:54.389 | 17:39:54.372 | +17 ms |
| 175 | 17:39:56.889 | 17:39:56.872 | +17 ms |

For those five readable samples only: mean **16.2 ms**, median **16 ms**, minimum
**15 ms**, maximum **17 ms**. These summary values describe the transcribed display
numbers; they do not have ±1 ms exposure-measurement accuracy and are not a bound
on the whole recording's synchronisation error.

Indices 50 and 200 show blended old/new digits. Index 225 has a dominant left
reading of 17:40:01.924 against right 17:40:01.887 (about +37 ms), but the left
digits are transitioning. It is retained as ambiguous evidence, not silently
discarded to claim a 17 ms worst case. At 250 and 275 the clock row is outside the
chosen crop as the screen is repositioned. No all-frame OCR assessment was made.

![Labelled clock crops, left and right by file index](../results/clock-analysis-20261119/clock-samples.png)

Evidence: [manual readings CSV](../results/clock-analysis-20261119/manual-clock-readings.csv),
[machine-readable analysis](../results/clock-analysis-20261119/analysis.json),
[all input hashes](../results/clock-analysis-20261119/input-hashes.json).
The sample sheet includes the ambiguous and off-crop cases described above.

## Why the clock does not establish precise exposure timing

- The same physical display is visible to both cameras, which is useful for
  coarse relative comparison. Its “device clock is 14 ms behind” banner is a
  screen-to-server clock indication, **not** a left/right camera offset. That common
  clock correction is not added to or subtracted from the relative readings.
- Three millisecond digits and a microsecond field do not mean the screen presents
  new optical information every millisecond or microsecond. Browser repainting and
  monitor refresh limit visible changes. At 60 Hz, one refresh is 16.67 ms; the
  actual monitor rate was not measured. [Browser refresh guidance](https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame)
- Screen scanout, LCD pixel response and finite camera exposures can blend values.
  This is visible in these images. Exposure durations and sensor timestamps were
  not retained for this recording. A global-shutter sensor does not eliminate a
  display's own update behaviour.
- Consequently, the five clock readings support a coarse temporal mismatch in the
  order of a display update, not a calibrated bound on exposure-start skew. A
  controlled optical reference and instrumented common trigger are needed for
  tighter verification.

Separately, all 348 same-index entries in the laptop arrival log give left-minus-
right receipt offsets of **25.898–60.119 ms**, mean **31.952 ms**, median **30.914 ms**.
These include encoding, SSH transport and host scheduling. They must not be
reported as exposure timing or averaged with the displayed-clock measurements.

## Assessment against approved requirements

The [rolling scope workbook](Jonty_Milford_Rolling_Scope_and_Change_Control.xlsx)
specifies a common external exposure trigger, at least 90 successful pairs from
100 trigger events, matching trigger sequence numbers, and no duplicated or
incorrectly paired frames. It does not specify an independent numerical
millisecond synchronisation tolerance.

| D3 requirement | Status from this dataset | Reason |
| --- | --- | --- |
| Exposure begins from the same external hardware signal | FAIL for this capture mode | Dataset was acquired via the free-running preview, not an external-trigger test |
| At least 90 of 100 hardware events yield one retrievable frame per side | NOT TESTED | No finite 100-event run or expected-trigger log |
| Matching trigger IDs and no incorrect pairings | NOT TESTED | Local receiver/file counters are not hardware trigger IDs |
| No duplicated frames | NOT TESTED at trigger level | No identical JPEGs detected, but this cannot prove event-to-frame uniqueness |
| Live side-by-side preview | PASS, previously demonstrated | Independent live feeds work; that does not imply synchronised exposures |

The [official camera guidance](https://www.raspberrypi.com/documentation/accessories/global-shutter-camera.html#external-trigger-on-the-gs-camera)
describes the common XTR signal and enabling external-trigger mode. Those are
separate from starting two camera applications or recording equal frame counts.

## Is it sufficient for stereo cameras?

For a stationary target and stationary rig, temporal mismatch can have little
effect on geometry, so these cameras can still be useful for the planned D5
checkerboard work and stationary D6 demonstration. Actual calibration quality and
measurement accuracy must still meet their independent acceptance tests. This
recording alone does not validate either deliverable or remove the D3 prerequisite.

For moving objects or a moving rig, this timing has not been demonstrated
sufficient. As a simple illustration, motion at 1 m/s over 16 ms covers 16 mm;
over 37 ms it covers 37 mm. That displacement can corrupt correspondence and depth.
The effect depends on motion direction, baseline, range, focal length and allowable
measurement error. No single timing threshold can certify all stereo applications.
These examples use hypothetical true timing offsets; the clock test has not
established those exact exposure offsets.

## Next test

1. Adapt capture to support externally triggered acquisition and retain useful
   sensor metadata. The existing focus-preview guard intentionally rejects that mode.
2. With operator approval, stop preview, enable external triggering on both cameras,
   and use the one confirmed safe trigger source. Verify any necessary board
   preparation, shared-XTR power configuration and actual XTR waveform first.
3. Demonstrate frames depend on the trigger, then use a controlled optical signal
   and recorded trigger edges to investigate exposure alignment.
4. Establish defensible event association before a finite 100-event test. Retain
   expected-event IDs, frames, failures, timing sources and limitations. Do not
   relabel frame indices as trigger IDs or shift streams merely to obtain a pass.

No system, GPIO, trigger or camera configuration was changed during this analysis.
