# Image-quality test after opening the irises

Date: 2026-11-17, capture start 02:53:49 UTC. The operator reported opening the
irises on the Raspberry Pi 6 mm CS-mount lenses, with caps removed and a lit scene.

Both Pis passed batch SSH and camera enumeration. Both IMX296 trigger_mode values
were checked as 0. New native stills were acquired concurrently over SSH using
automatic exposure/gain and automatic white balance. They are free-running
diagnostic images, not externally triggered or verified stereo pairs.

## Acquisition and evidence

On each host, the capture command was run from `/tmp` with an empty application
configuration, avoiding unknown working-directory configuration:

```bash
rpicam-still --config /dev/null --nopreview --timeout 5000 \
  --width 1456 --height 1088 --encoding png --awb auto \
  --output - --metadata /dev/stderr --metadata-format json
```

The laptop retained binary stdout as the PNG and stderr as the raw log, then
extracted structured metadata. No existing recordings were overwritten. No remote
files, boot configuration, GPIO configuration or trigger configuration were changed.
These application settings apply only to the diagnostic capture process; they do
not update the settings of any previous capture command or program.

Evidence directory: [iris-open run](../results/iris-open-20261117T025349Z/).
The [manifest](../results/iris-open-20261117T025349Z/manifest.json) records exact
SSH commands, laptop start/end times, exit codes, byte counts and SHA-256 hashes.
These laptop times are not sensor synchronisation measurements.

| Measured value | Left | Right |
| --- | --- | --- |
| Capture exit status | 0 | 0 |
| Image resolution | 1456 × 1088 | 1456 × 1088 |
| Exposure | 21,555 µs | 22,043 µs |
| Analogue gain | 1.0 | 1.0 |
| Digital gain | 1.000644 | 1.000302 |
| Red white-balance gain | 2.432571 | 2.411605 |
| Blue white-balance gain | 2.212434 | 2.237911 |
| Estimated colour temperature | 3796 K | 3749 K |
| Automatic exposure locked | true | true |

Original native outputs: [left](../results/iris-open-20261117T025349Z/left.png),
[right](../results/iris-open-20261117T025349Z/right.png).
Structured metadata: [left](../results/iris-open-20261117T025349Z/left-metadata.json),
[right](../results/iris-open-20261117T025349Z/right-metadata.json).
Raw logs retain the legacy SDN tuning warning from the installed camera stack;
capture nevertheless completed. No tuning files or packages were modified.

## Results and limits

- PASS for this diagnostic: both cameras deliver visible, non-black native images.
- PASS for this diagnostic: the previous strong green cast is absent with automatic
  white balance after a five-second settling phase. Both cameras selected similar
  colour gains. This is visual improvement, not a calibrated colour-accuracy test:
  there is no identified neutral card or known-colour target in the scene.
- FAIL for usable calibration imagery: both images remain severely defocused,
  showing broad colour regions without recognisable fine detail.
- Cause attribution remains limited: iris position, native capture settings,
  exposure, settling time and white balance differ from the old recordings. There
  is no controlled evidence that one change alone caused all improvements.
- No fixed white-balance values were installed. The observed gains are specific
  to this lighting and should not be assumed correct for another environment.
- D3 external triggering, event pairing and timing remain unvalidated. D5 and D6
  cannot proceed experimentally until image detail is restored.

## Next operator step

Place a printed page or checkerboard approximately 1 m from both cameras. Supply
a side photograph of each lens mounting so the C-to-CS adapter can be distinguished
from the camera back-focus ring. The 6 mm CS lens must use the appropriate CS
spacing; do not blindly unscrew the camera back-focus assembly. Then adjust each
lens's manual focus against fresh images, holding the camera and mount steady.
Do not change trigger wiring. For a colour check, include a matte white or neutral
grey reference under the same illumination, avoiding glare and clipping.

Keep automatic exposure and white balance for this initial optical diagnosis.
After focus and lighting are established, measure and select explicit capture
settings for external-trigger tests, retaining their metadata. Do not reuse the
approximately 22 ms free-running shutter value as a 6 ms trigger setting.
