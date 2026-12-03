# Raspberry Pi inspection — 2026-11-17

## Connectivity and software

Batch SSH using aliases `pi-left` and `pi-right` succeeded after the VS Code
relaunch. Both return hostname `raspberrypi`; use aliases rather than the identical
hostnames when identifying evidence. Both enumerate camera 0 as IMX296, 1456 ×
1088, 10-bit RGGB, advertised SRGGB10_CSI2P maximum mode rate 60.38 fps. This is
an advertised mode, not a measured external-trigger capture rate.

Both run Raspbian 12 Bookworm, armv7l kernel
`6.6.51+rpt-rpi-v7` (2024-10-08), rpicam-apps v1.5.2
`a8ccf9f3cd9d`, and libcamera `v0.3.2+27-7330f29b`.
`rpicam-still`, `v4l2-ctl` and `pinctrl` are installed. Python distribution
metadata did not list Picamera2, NumPy or OpenCV; this alone is not an import test.
No camera acquisition process was found during inspection. The unrelated
`triggerhappy` service handles input hotkeys, not camera trigger pulses.

Raw diagnostic output is retained in
[diagnostics.json](../results/inspection-20261117T020240Z/diagnostics.json).
Generated inspection evidence remains outside Git under ignored `results/`.

## Existing source

Both devices have `/home/pi/stereo_capture`, with no Git repository. Preserved
[original source snapshots](../examples/legacy-trigger/README.md) include:

| Device | Files discovered | Interpretation |
| --- | --- | --- |
| pi-left | main.cpp, executable trigger, left.h264, normal_test.h264, test.h264 | Linux PWM source, binary and recordings; no capture application source found in this directory |
| pi-right | main.cpp, CMakeLists.txt | Same Linux PWM source plus an incompatible Pico SDK build recipe |
| pi-right, home directory | /home/pi/right.h264 | Existing right recording; not inside the project directory |

The two C++ files differ only in trailing whitespace. They write Linux sysfs at
`/sys/class/pwm/pwmchip0/pwm0/`: export channel 0 if needed, disable it, set period
33,333,333 ns, duty cycle 5,985,740 ns and inverse polarity, then enable it.
The intended values are 30 Hz and 6,000 µs exposure. These are source constants,
not measured outputs. No per-event identifiers or timestamps are emitted. The
process exits without disabling PWM, so process absence does not establish that a
previously enabled hardware PWM stopped. The source checks write failures but
cannot roll back partially applied settings. Do not run it as a diagnostic.

The right CMake recipe imports a missing Pico SDK file and links Pico hardware
libraries, while its source uses Linux filesystem paths and C++ threads. It is
not a verified build procedure for this program. The left executable's build
provenance is unknown. No saved image-capture commands, pairing code, frame logs,
or trigger-event logs were found in the two project directories. No shell history
or credentials were inspected to search for commands.

## Current trigger configuration

| Observation | pi-left | pi-right |
| --- | --- | --- |
| IMX296 module trigger_mode | 0 | 0 |
| Camera auto-detection in boot file | 1 | 1 |
| Explicit imx296 always-on overlay in inspected boot lines | Not present | Not present |
| PWM overlay requested in boot file | pwm,pin=18,func=2 | pwm,pin=18,func=2 |
| Exposed PWM controllers | None | pwmchip0, two channels |
| Exported PWM channels | None | None |
| Live GPIO18 mux from pinctrl | PCM_CLK, low | PWM0, low |

The left boot file also enables I²S and audio. Its live GPIO18 mux conflicts with
the trigger program's intended PWM use. The exact binding/overlay cause still
needs investigation before a configuration fix. Neither camera is currently
enabled for external-trigger mode. These observations do not establish the
configuration used when the old recordings were made.

Physical XTR distribution, grounds, signal levels, board modifications and the
actual trigger source remain unverified. Do not start either PWM generator until
the operator confirms wiring and approves any changes. Never drive two outputs
onto the same trigger net.

The [official Raspberry Pi documentation](https://www.raspberrypi.com/documentation/accessories/global-shutter-camera.html#external-trigger-on-the-gs-camera)
states that XTR is a 1.8 V input and exposure is the low pulse duration plus
14.26 µs. Board preparation depends on whether Q2 is fitted. It specifies external
trigger enablement and recommends keeping connected cameras powered with the
always-on overlay for parallel XTR wiring. These recommendations must be checked
against the actual board revision and installed software before approved changes;
no wiring, board modification, overlay, GPIO or trigger-mode change has been made.

## Existing recordings and image-quality evidence

Original recordings were copied read-only and checked against remote SHA-256
hashes. See [the manifest](../results/inspection-20261117T020240Z/manifest.json),
[decoder results](../results/inspection-20261117T020240Z/video-analysis.json) and
[pixel summary](../results/inspection-20261117T020240Z/pixel-summary.json).

| Source recording | Decoded frames | Output | Observation |
| --- | --- | --- | --- |
| pi-left stereo_capture/left.h264 | 581 | 640 × 480 YUV420p | First frame reproduces the green blurred image; colour bias is already in the recording |
| pi-right /home/pi/right.h264 | 583 | 640 × 480 YUV420p | First decoded RGB frame is exactly black; all frames have mean luma near black |
| pi-left stereo_capture/normal_test.h264 | 142 | 640 × 480 YUV420p | Mean luma stays around 17; near black despite filename |
| pi-left stereo_capture/test.h264 | 282 | 640 × 480 YUV420p | First decoded RGB frame black; remaining mean luma near black |

FFprobe/FFmpeg decoded the recordings without reported errors. The right stream's
per-frame average Y ranges about 14.99–16.00 in limited-range YUV, close to black.
Left average Y ranges 62.33–156.59 with strongly biased chroma. The fault predates
PNG extraction, although acquisition/ISP processing versus lighting/optics remains
unresolved. There is no justification yet to apply arbitrary colour correction.
FFprobe reports nominal 60/1 stream rate; this is not a measured trigger rate.
581 versus 583 frames neither proves synchronisation nor identifies missing
trigger events. No defensible event IDs, acquisition metadata or shared clock
reference accompany these recordings.

## Next physical diagnostic

1. Leave wiring and focus unchanged. Operator removes lens caps and positions a
   well-lit printed page or checkerboard roughly 1 m away in both fields of view.
   Record lens type, whether apertures are open, and any optical obstruction.
2. Operator supplies a wiring photograph/description identifying the single
   trigger source, both XTR connections, grounds, voltage conversion and board
   preparation. Record available timing instruments and controlled LED/strobe.
3. After the scene is ready and safe to acquire with the present wiring, take
   new, full-resolution native rpicam-still images with auto exposure/white balance
   and metadata. Use unique outputs and preserve stderr. This is a free-running
   image-quality baseline with trigger_mode still 0, not a D3 trigger experiment.
   Inspect measured exposure, gain and colour gains before selecting fixed values.
4. If the baseline remains bad, use the images/metadata and operator lens checks
   to separate lighting, closed aperture, focus, processing and sensor faults.
   Do not calibrate while images are black or severely blurred.
5. Propose the smallest trigger configuration fix only after wiring is verified;
   request approval before system/GPIO/trigger changes. Then design finite trigger
   counting, defensible frame association and optical timing verification.
   An instrumented common pulse and controlled optical reference can support the
   test; ordinary phone footage cannot establish sub-millisecond timing.

D3's 100-event test, live preview, held-out D5 accuracy and D6 sizing trials have
not run. No hardware acceptance pass is claimed.
