# D5/D6 design and flat-port underwater calibration research

Design checkpoint: 2026-11-21. Software implementation is described below;
physical calibration and acceptance evidence remain pending. Operator reports
**100 mm spacing**, **one shared clear acrylic flat window, 5 mm thick**, and
**5 mm lens-to-window gaps**. The target is **300 mm at 2,000 mm**, and the
checkerboard has **15 × 11 inner corners with 40 mm squares**. All are editable
wizard defaults. Lens-front gap is an approximate setup dimension, not a measured
projection-centre offset. Port tilt, mechanical spacing uncertainty, independent
target measurement method and water conditions remain unverified.

## Scope and present gaps

The [AusOcean Scope of Works](Jonty_Milford_Rolling_Scope_and_Change_Control.xlsx),
v1.0 sheets **D5 - Calibration** and **D6 - Sizing Demo**, is authoritative:

| Deliverable | Required behaviour | Present gap |
| --- | --- | --- |
| D3 | Common trigger and defensible event association; ≥90/100 correctly paired events; live preview | Trigger-dependent delivery and sampled clock agreement observed, but physical event count and association remain unverified |
| D5 | Generate/save/reload calibration and maps; rectify new pairs without source changes; ≥3 pairs held out before fitting; ≥80% corresponding corners with vertical error ≤5 px | Wizard and numerical checks pass after approved local vision installation; real calibration imagery and measured validation pending |
| D6 laboratory | Rectified input; manual corresponding endpoints; 3D length in physical units; ≥2/3 separately captured above-water trials within ±20% at one agreed distance | Manual endpoint workflow implemented; validated real calibration and physical trials pending |
| D6 pool | One day controlled pool session; capture calibration/target images, attempt underwater calibration or adjustment and measurement; retain failures and limitations | Operator-assisted session not yet performed |

D5 explicitly excludes underwater calibration, multiple baselines, automatic
quality rejection and production application development. D6 explicitly includes
an exploratory underwater attempt and one above-water recalibration for changed
parameters; underwater accuracy is not an acceptance condition. Configurable
spacing records this nominated rig; it does not promise multiple-rig validation.
See also [the project instructions](AusOcean_Stereo_Camera_Agent_Prompt.md).

The webpage now has a five-step **desktop wizard**, implemented in
[the wizard service](../src/stereo_camera/wizard.py),
[OpenCV geometry functions](../src/stereo_camera/calibration.py) and
[the browser UI](../src/stereo_camera/wizard.html).
It captures stationary preview snapshots, computes advisory per-camera coverage,
freezes a training/held-out split, fits/saves/reloads pinhole stereo calibration,
validates rectification, saves views/disparity, and provides manual endpoint
trials and experimental ROI tracking. See [usage](../README.md#d5--d6-desktop-wizard).
These remain independent received-frame snapshots, not defensible hardware
event associations. No D3 acceptance is inferred.

The operator explicitly requested ROI drawing/tracking and projected size. This
additional experimental software does not replace D6's stationary endpoint test
or extend the workbook's acceptance commitments. Lucas–Kanade tracking uses
forward/backward consistency and robust affine motion; low texture, inconsistent
flow or large gaps lose tracking. StereoSGBM disparity uses a reverse-match check,
positive-disparity/overlap masking, uniqueness and speckle filtering. Invalid depth
is retained as NaN. ROI size assumes a front-facing rectangle at median supported
disparity; ≥30% valid support and limited disparity spread are required. These
heuristics are not uncertainty bounds or semantic object segmentation.

The desktop layout uses a wide content area, paired views and a persistent
coverage sidebar. Original camera proportions are preserved within the widescreen
workspace. Saved training samples update X/Y/apparent-size/skew/roll coverage,
using the less-covered camera. Optional tape distances fill near/working/far bins
at 75% and 125% of the configured demonstration distance. Fitted board distances
and orientation angles are saved after calibration and identified as estimates.

The implementation is informed by the
[ROS camera-calibration workflow](https://github.com/ros-perception/image_pipeline/blob/rolling/camera_calibration/doc/tutorial_mono.rst),
[OpenCV optical flow](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html) and
[StereoSGBM documentation](https://docs.opencv.org/4.x/d2/d85/classcv_1_1StereoSGBM.html).
No ROS dependency was added and no ROS source was copied.

## What the flat port changes

Agrawal et al. establish that imaging through parallel flat refracting layers is
generally an **axial camera**, rather than a central pinhole camera: outgoing rays
do not all meet at one centre. A conventional focal-length/distortion adjustment
cannot generally reproduce that geometry over all scene distances. This supplies
the physical basis for an explicit multilayer model [2].

For this rig, an air–port–water ray must obey Snell's law at both interfaces.
Unknown port tilt and lens-to-port offset matter separately for each camera.
A shared window can share a physical plane, but its normal must still be
expressed in each camera's coordinates. Separate ports may have different
normals, thicknesses and offsets. Do not infer parallel camera axes from a
100 mm mechanical separation. Do not apply a universal 1.33 multiplier to
measurements or treat nominal separation as the full stereo translation.

Calibmar's discussion explains why absorbing refraction into camera intrinsics
can work over a limited distance range, particularly with a small camera-to-port
gap, yet introduce systematic error away from that range. Its simulations also
show sensitivity to port spacing and refractive-index changes. The result is a
conditional approximation, not a transferable correction for every pool or
deployment condition [5].

## Methods assessed

| Method | Inputs and benefits | Limitations and recommendation |
| --- | --- | --- |
| In-air pinhole stereo calibration | Measured checkerboard, varied poses and fixed optics; established OpenCV pipeline | Recommended for D5 and above-water D6. Does not by itself model water refraction |
| In-water pinhole/distortion fit | Calibrate the assembled housing in water; convenient existing image pipeline | Practical first D6 pool attempt near the intended working distance. Validate independent physical lengths and record the tested distance/image region. Do not extrapolate accuracy |
| Explicit refractive flat-port calibration | Air intrinsics, wet target imagery, port normals/offsets, thickness and refractive indices | Better physical model; requires refractive triangulation and additional parameter knowledge. Candidate second route using Calibmar, not a new home-grown solver |
| Pinax virtual-camera lookup maps | Combines axial geometry with a virtual pinhole representation; efficient correction | Assumptions on camera/window geometry and reference range need checking. Published code has reuse restrictions; research comparison rather than immediate dependency |
| Per-pixel/generalised ray calibration | Map pixels to calibrated rays and triangulate rays | Potentially flexible but needs substantially more calibration data/tooling; disproportionate for the present scope |

Shortis reviews both implicit and explicit calibration, emphasising stable optical
configuration, reliable scale constraints, diverse calibration geometry and
independent validation. Underwater measurement can retain scale bias despite a
plausible image fit; known-length checks are therefore essential [1].

The Pinax authors derive a fast lookup approach under camera-to-window geometric
constraints. Their published repository contains MATLAB and legacy C++/ROS code,
with a default CC BY-NC-ND 4.0 notice and a commercial-use contact requirement.
We have not installed, copied or adopted that implementation [6].

## Recommended implementation sequence

1. **Resolve the physical inputs.** Confirm whether 100 mm is lens-centre spacing,
   its measurement uncertainty, common/separate flat windows, port thickness and
   material, approximate left/right lens-front-to-inner-window gaps, and whether
   either camera is tilted. Operator performs measurements; keep unknowns blank.
   Record water type, temperature/salinity if available, housing state and focus.
2. **Finish air workflow first.** Use a measured rigid checkerboard. A practical
   starting dataset is 20–30 distinct stationary poses plus at least three
   separately captured reserved poses. Choose square size only after working
   distance and available target size are known. Cover centre, edges and corners,
   vary tilt and distance within usable overlap, and keep all corners visible in
   both views. Pause all rig/target motion before each acquisition. Similar poses
   from adjacent video frames are not independent validation examples.
3. **Establish pair provenance and freeze the split.** Preserve original JPEGs,
   resolution, acquisition settings, hashes, operator pose notes and pairing
   method. Existing received counters and laptop times are not event IDs.
   Stationary development capture is possible while D3 is unresolved, but label
   it accordingly and keep D3 BLOCKED. Freeze held-out pair IDs before fitting.
4. **Implement established APIs.** Proposed OpenCV sequence:
   `findChessboardCorners` + `cornerSubPix` (or the subpixel `findChessboardCornersSB`),
   `calibrateCamera` per camera, `stereoCalibrate`, `stereoRectify`,
   `initUndistortRectifyMap` and `remap`. Validate the model on held-out data,
   not merely its returned RMS. OpenCV uses a pinhole/distortion formulation [3].
5. **Save and reload the complete calibration.** Include K/distortion per camera,
   stereo R/T, rectification R/P/Q/maps, target dimensions and units, input
   resolution/crop, optical conditions, source hashes, split IDs, software
   version and quality metrics. Save a unique calibration ID and medium. Estimate
   metric T from measured board geometry; report its norm beside nominal 100 mm.
   Never silently rescale T to force nominal agreement. Parameter, focus or medium
   changes invalidate compatibility until checked/recalibrated.
6. **D5 independent test.** Rectify ≥3 reserved pairs; transform corresponding
   corners consistently into the rectified coordinate system. Across all tested
   corners report count, percentage with |yL−yR| ≤5 px, mean/median/maximum error,
   per-pair results and horizontal-guide images. Retain failed detections and
   attempted pairs; do not silently discard failures. Require ≥80% for PASS.
7. **D6 above water.** Operator supplies one stationary target, independently
   measured length and one agreed camera-to-target distance with a defined
   reference point. Select A-left/A-right and B-left/B-right. Triangulate each
   endpoint with compatible rectified projection matrices; calculate Euclidean
   length. Reject nonfinite/near-zero disparity, nonfinite homogeneous division,
   points behind cameras and incompatible profile/image metadata. Preserve three
   independent capture IDs, endpoints, annotated images, length, absolute and
   percentage error. Require at least two of three errors ≤20%; retain failures.
8. **One pool session.** Photograph the assembled setup, inspect port cleanliness,
   trapped bubbles and visibility; operator positions a rigid waterproof target
   under locally approved pool procedures. Capture wet calibration poses and
   independent known-length trials at the intended distance, with the complete
   optical path submerged. Fit a separate wet approximation first if practical.
   Record all attempts. Additional ranges or image positions can diagnose model
   bias if time allows; they are exploratory, not new acceptance promises.

For a first-order air stereo sensitivity estimate, depth is approximately
Z=fB/d and disparity uncertainty gives σZ≈Z²σd/(fB), with f in pixels and B/Z in
the same physical units. At 100 mm baseline, increasing range worsens depth
precision rapidly. Actual usable range cannot be promised without calibrated f,
overlap, target visibility and endpoint uncertainty. This relation is a planning
aid; it is not the refractive reconstruction equation.

## Explicit refractive route: practical implications

Calibmar's housing workflow starts with air intrinsics and about 20 or more wet
target images. For flat ports it optimises normal and interface distance while
treating supplied thickness and refractive indices as constants. Lens-to-port
distance is an initial guess, not a direct measurement of the perspective centre.
Its scene and port dimensions must use consistent units [4].

If selected, preserve air intrinsics as the physical lens model and estimate a
housing model per camera. Check how a shared window constraint is represented;
do not assume the tool enforces a common plane. Calibmar's stereo pose is reported
as camera-two-to-camera-one, so an OpenCV import requires explicit direction and
unit conversion rather than copying R/T blindly [7].

Housing parameters alone are not an OpenCV distortion vector or Q matrix. A
downstream refractive measurement must back-project each pixel through the
interfaces, transform the two water rays into a common frame, and triangulate
their closest intersection while checking the ray miss distance. Ordinary
`triangulatePoints` on uncorrected underwater pixels remains a pinhole operation.
Likewise one pair of standard rectification homographies is not a general
distance-independent solution for noncentral rays. Any virtual-camera mapping
must state its reference range and tested validity region.

This route is a candidate for the D6 attempt, not an implemented feature or a
guarantee to finish within the pool day. Calibmar itself uses a BSD license; its
documentation says dependency licenses must be assessed separately [8]. No
packages, camera settings, GPIO, PWM or wiring were changed for this research.

## Remaining design questions and next decisions

Target size/distance, board dimensions and shared acrylic window dimensions have
been answered and incorporated as editable defaults. Still confirm:

- The target's independent dimension measurement method and the reference point
  used for the 2,000 mm setup distance.
- Whether 100 mm is measured between lens centres, and its measurement uncertainty.
- Port normal/alignment and whether the checkerboard is rigid and waterproof.
- Pool fresh/salt water conditions and whether focus/housing assembly will change.
- The requested ROI mode currently estimates projected rectangle width/height;
  manual four-endpoint selection remains the D6 acceptance method. An optional
  clarification about ROI dimensions versus endpoints is pending.

The operator approved local OpenCV/NumPy installation. OpenCV 5.1.0 and NumPy
2.5.5 are installed in the project virtual environment; all 38 tests now pass
without skips after correcting the OpenCV-version-dependent SB corner-array
shape. Source, failure paths, known-geometry calibration/reload, held-out validation,
disparity, endpoint/ROI geometry and synthetic optical tracking are tested.
The real HTTP wizard and free-running camera feeds work; no real board dataset,
physical calibration result or camera-fed object-tracking success is claimed.
See [the current runtime checkpoint](validation-status.md) for evidence and limits.

## Research sources

Accessed 2026-11-21. Recommendations and the proposed test sequence above are
engineering judgments for this rig, not reported experimental results.

1. [Shortis (2015), Calibration Techniques for Accurate Measurements by Underwater Camera Systems](https://pmc.ncbi.nlm.nih.gov/articles/PMC4721751/), Sensors 15, 30810–30826, DOI 10.3390/s151229831.
2. [Agrawal, Ramalingam, Taguchi & Chari (2012), A Theory of Multi-Layer Flat Refractive Geometry](https://www.merl.com/publications/TR2012-047), CVPR, 3346–3353.
3. [OpenCV, Camera Calibration and 3D Reconstruction](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html).
4. [Calibmar, Housing Calibration](https://mdskiel.github.io/calibmar_documentation/housing_calibration.html).
5. [Calibmar, Should I Calibrate My Housing?](https://mdskiel.github.io/calibmar_documentation/should_i_calibrate_my_housing.html).
6. [Łuczyński, Pfingsthorn & Birk (2017), Pinax model and published code/license](https://github.com/tomluc/Pinax-camera-model), Ocean Engineering 133, 9–22, DOI 10.1016/j.oceaneng.2017.01.029.
7. [Calibmar, Stereo Calibration and Stereo Pose](https://mdskiel.github.io/calibmar_documentation/stereo_calibration.html).
8. [Calibmar, License](https://mdskiel.github.io/calibmar_documentation/license.html).

## Verification checkpoint

- Batch SSH succeeded on both aliases; both enumerate IMX296 1456 × 1088.
  This was read-only detection, not an acquisition or timing test.
- Existing offline suite: 27 tests passed with `PYTHONPATH=src` and the configured
  Python 3.14 interpreter. The first invocation omitted `PYTHONPATH` and failed
  imports; rerunning with the documented source layout resolved that invocation error.
- Browser verification is recorded in the validation status after UI review.
- D5/D6 physical criteria remain NOT TESTED; D3 event association remains BLOCKED.
