# AusOcean Stereo Camera System — Development, Validation and Customer Delivery

You are my senior robotics, computer vision and Python software engineering agent.

Your task is to inspect, improve, complete and experimentally validate my existing AusOcean stereo camera project against deliverables D3, D5 and D6 in the *Jonty Milford Rolling Scope and Change Control* document.

**Work autonomously on software tasks, but use me as the human operator whenever physical hardware interaction, measurement, calibration-target positioning or safety-sensitive changes are required.**

Do not merely write software and assume it works. I want a working hardware-tested stereo camera system, supporting evidence against the acceptance criteria, and a clean, maintainable codebase that can be handed to the customer.

## 1. Hardware and development environment

I am developing from my CachyOS Linux laptop, using VS Code and an integrated coding agent.

There are two Raspberry Pis connected over Ethernet, each with a Raspberry Pi IMX296 global-shutter camera.

SSH is configured:

| Device | SSH alias | Address |
|---|---|---|
| Left camera | `pi-left` | `pi@192.168.1.121` |
| Right camera | `pi-right` | `pi@192.168.1.170` |

Both cameras have already been detected successfully using:

```bash
ssh pi-left 'rpicam-hello --list-cameras'
ssh pi-right 'rpicam-hello --list-cameras'
```

Each reports:

- Sensor: IMX296
- Resolution: 1456 × 1088
- Pixel format: 10-bit RGGB
- Maximum reported mode rate: 60.38 fps

Do not assume a particular capture rate, trigger wiring, firmware state, trigger configuration or existing software architecture without checking.

Use the laptop for code development, orchestration, calibration, stereo processing and testing where practical. The Pis should primarily perform image acquisition.

## 2. Scope and acceptance criteria

The authoritative reference is the rolling scope workbook. Follow its approved requirements and avoid unnecessary scope expansion.

### D3 — Synchronous global-shutter dual-camera capture

**Objective:** Both cameras must begin exposure from the same external hardware-trigger signal, producing correctly paired images.

In scope:
- Configure and demonstrate synchronised global-shutter capture.
- External hardware triggering of both cameras.
- Correct left/right frame pairing.
- Live side-by-side preview.

**Acceptance criteria:**
- Both cameras begin exposure from the same external hardware-trigger signal.
- At least 90 of 100 trigger events produce exactly one retrievable left image and one retrievable right image.
- Images must have matching trigger sequence numbers.
- No duplicated or incorrectly paired frames are acceptable.

Required deliverables:
- Working capture software and configuration.
- Setup instructions and source code.
- One example image dataset.
- Short test summary containing capture success and timing results.
- Changes prepared for a merged pull request.

Continuous recording, production streaming integration and field deployment are outside the current D3 scope.

**D3 has been developed previously but still requires proper physical validation. Prioritise validating and fixing the existing implementation rather than rewriting it without justification.**

### D5 — Stereo calibration and rectification

**Objective:** Develop a repeatable checkerboard-based workflow to calibrate the fixed stereo rig and rectify paired images.

In scope:
- Capture stereo checkerboard images.
- Calculate intrinsic and extrinsic calibration parameters.
- Generate and save rectification maps.
- Reload calibration parameters without source-code changes.
- Rectify new left/right image pairs.
- Document the capture conditions and calibration procedure.

**Acceptance criteria:**
- Calibration parameters are generated, saved and reloaded.
- Rectification works without source-code changes.
- Reserve some image pairs for validation, excluding them from calibration.
- Use at least three reserved image pairs.
- At least 80% of corresponding checkerboard corners must have a vertical alignment difference of 5 pixels or less after rectification.
- Document the measured errors.

Required deliverables:
- Rectification maps and calibration data.
- Calibration and rectification source code.
- A user guide explaining how to calibrate and rectify stereo cameras.
- Changes prepared for a merged pull request.

Focus on one mechanically fixed stereo configuration. Underwater calibration and multiple baselines are outside D5.

### D6 — Known-target measurement demonstration

**Objective:** Use rectified stereo imagery to measure a stationary object of known physical size.

In scope:
- Select corresponding endpoints in rectified left/right images.
- Reconstruct their three-dimensional positions.
- Calculate the real-world distance between the endpoints.
- Allow manual endpoint selection.
- Demonstrate above-water measurement of one stationary known-size target at one agreed distance.
- Support one above-water recalibration if camera parameters change.

**Acceptance criteria:**
- The workflow accepts a rectified image pair.
- It permits the selection of corresponding target endpoints.
- It returns a measurement in real-world units.
- At least two of three separately captured above-water measurements must be within ±20% of the known dimension.

Required deliverables:
- Above-water sizing algorithm.
- Repeatable measurement instructions.
- Recorded measurements and errors.
- Changes prepared for a merged pull request.

The D6 scope additionally includes one controlled pool-testing session to attempt underwater calibration and measurement, with limitations and unsuccessful attempts documented. This should be a separately identified later stage requiring my participation. No underwater measurement accuracy is required for acceptance.

Do not unnecessarily develop moving-object tracking, automatic object detection, underwater refraction correction or production applications.

## 3. Your working method

Begin by inspecting the existing repository and both Raspberry Pis.

Determine:
1. What software and configuration already exist.
2. What is currently functioning.
3. What remains incomplete.
4. Which requirements have actual supporting test evidence.
5. Whether the existing directory structure, dependencies and architecture are appropriate.
6. Whether there are multiple repositories that need to be reconciled.

Do not overwrite or discard existing functionality.

First produce a concise gap analysis against D3, D5 and D6, identifying the next practical actions.

Then implement and test incrementally. Do not spend excessive time designing speculative abstractions or rewriting working components.

Use the following development sequence.

## 4. Stage 1 — Validate D3 external triggering

First investigate the existing external-trigger implementation.

Inspect:
- IMX296 driver and trigger settings.
- Camera exposure and gain configuration.
- Trigger source and physical signal distribution.
- Any existing GPIO or microcontroller trigger generation.
- Existing capture scripts.
- Frame-pairing and sequence-number mechanisms.
- Current logging and error handling.
- How frames are transferred or retrieved.

Distinguish clearly between issuing a software command to start recording and triggering actual sensor exposure.

Do not assume that identical frame rates, frame counts or file timestamps prove synchronisation.

### Human-assisted physical validation

**I am available to perform hands-on hardware tests. Actively ask me to help.**

When a physical check is required:

1. Explain the objective in simple terms.
2. Give me exact physical instructions.
3. Tell me what to connect, position or observe.
4. Provide any commands I need to run.
5. Ask me for the relevant observation, photograph, video or measurement.
6. Incorporate the result before continuing.

For example, guide me through positioning a visible test signal in front of both stereo cameras. Where useful, ask me to position a separate phone camera in front of the rig to record the triggering setup or observable event.

Develop a practical optical validation experiment using a controlled flashing LED, strobe or equivalent timing reference visible to both cameras, if the available hardware supports it.

Use this experiment to investigate whether both cameras actually expose at the intended time.

A third camera or phone recording may be useful as a visual diagnostic, but do not treat ordinary phone footage as proof of sub-millisecond synchronisation.

If accurate capture-time verification requires an oscilloscope, logic analyser, precisely controlled strobe or other measurement equipment, explain that requirement instead of claiming unsupported accuracy.

Before changing electrical wiring or GPIO outputs, establish the safe signal requirements and request my approval.

### Execute the D3 acceptance test

Develop a repeatable test that issues or records 100 hardware-trigger events.

Record:
- Expected trigger count.
- Trigger sequence identifiers.
- Left and right image counts.
- Successfully paired images.
- Missing images.
- Duplicated frames.
- Incorrect pairings.
- Timing measurements and their source.
- Relevant warnings and failures.

Do not invent trigger identifiers. If the existing camera software does not provide them, establish a defensible event-to-frame association mechanism and document its limitations.

Generate a report with an explicit PASS, FAIL or NOT YET VERIFIED status for each requirement.

Preserve a representative example dataset.

Provide a functional live side-by-side preview without adding an unnecessary streaming platform.

## 5. Stage 2 — D5 checkerboard calibration

Once D3 is sufficiently validated, guide me through calibrating the physical stereo rig.

### Operator-assisted calibration

Ask me to:
- Obtain or print a suitable checkerboard.
- Confirm its inner-corner count.
- Measure the physical square dimensions accurately.
- Position it in front of both cameras.
- Capture multiple checkerboard image pairs.
- Vary its position, orientation and coverage of the field of view.
- Ensure both cameras observe the checkerboard clearly.

Recommend an appropriate capture procedure and provide precise instructions.

Do not hard-code checkerboard dimensions, square size or physical camera baseline.

Keep these in configuration files or CLI arguments.

Implement the necessary OpenCV calibration workflow using established APIs rather than writing custom calibration mathematics unnecessarily.

The workflow should:
1. Acquire or load paired calibration images.
2. Detect corresponding checkerboard corners.
3. Refine corner coordinates.
4. Estimate camera parameters.
5. Perform stereo calibration.
6. Generate rectification transforms and maps.
7. Save calibration parameters with metadata.
8. Reload the parameters.
9. Rectify new stereo pairs.
10. Generate visual inspection outputs.

Include metadata describing the image resolution, board geometry, square size, optical configuration and calibration conditions.

### Independent validation

Before fitting the calibration, reserve a subset of image pairs that will not be used for parameter estimation.

Use at least three reserved pairs to calculate corresponding checkerboard corner vertical alignment errors after rectification.

Report:
- Number of test image pairs.
- Number of corresponding corners.
- Percentage with vertical error ≤5 px.
- Mean, median and maximum vertical error.
- Relevant calibration quality metrics.
- Pass/fail against the required 80% threshold.

Show visual rectification results, including horizontal epipolar guide lines.

If validation fails, investigate the cause and guide me through improved checkerboard capture where necessary.

Do not report calibration as validated merely because OpenCV returns parameters.

## 6. Stage 3 — D6 known-size stereo measurement

After calibration validation, guide me through an above-water measurement demonstration.

Ask me to select a suitable stationary object with a known, independently measured dimension.

Agree on one practical measurement distance.

Request the actual dimension and units rather than assuming them.

Implement a simple measurement workflow that:
1. Loads the saved stereo calibration.
2. Loads and rectifies a captured image pair.
3. Lets me identify the two endpoints in both images.
4. Uses the corresponding stereo coordinates to reconstruct their 3D positions.
5. Calculates the Euclidean distance between the reconstructed points.
6. Returns the dimension in real-world units.
7. Displays a result image with the selected points and measurement.

Manual point selection is sufficient. Do not build a machine-learning detector.

Use appropriate stereo geometry, coordinate conventions and calibration units. Detect invalid or near-zero disparity and other cases in which a trustworthy measurement cannot be produced.

### Validate the measurement

Guide me through three separately captured measurements under the agreed conditions.

For each measurement, record:
- Known dimension.
- Estimated dimension.
- Absolute error.
- Percentage error.
- Pass/fail against ±20%.

Create a simple visual report showing the rectified image pair, annotated endpoints, measured dimension and comparison with the actual dimension.

At least two of the three measurements must satisfy the acceptance threshold.

If the result fails, investigate calibration, camera geometry, point correspondence and measurement conditions.

Do not silently adjust calibration or exclude an unsuccessful measurement to produce a pass.

### Underwater stage

After the above-water demonstration, prepare a concise plan for the separately scoped pool session.

Identify the required equipment, images, calibration attempts, target measurements and documentation.

Do not claim underwater testing has been completed until a real pool session has been performed.

## 7. Customer-ready software requirements

All code that you create or modify should be suitable for delivery to AusOcean.

I want clean, practical and maintainable engineering software, not an overengineered framework.

### Architecture

Use object-oriented programming only when it provides a clear benefit.

A camera interface or abstraction is a good example, because the system may eventually support other camera types or capture backends.

However:
- Do not create classes for simple stateless operations.
- Prefer functions for calibration calculations, geometry, formatting and simple transformations.
- Do not introduce dependency injection frameworks, plugin registries or complex design patterns unless necessary.
- Keep interfaces small.
- Avoid unnecessary intermediate wrappers.
- Keep capture, calibration, rectification and measurement responsibilities separated.
- Prefer a simple and transparent design over speculative extensibility.

### Project structure

Use a logical Python `src` layout, approximately:

```text
stereo-camera/
├── pyproject.toml
├── README.md
├── AGENTS.md
├── config/
│   └── example.json
├── src/
│   └── stereo_camera/
│       ├── __init__.py
│       ├── cli.py
│       ├── cameras/
│       │   ├── base.py
│       │   └── raspberry_pi.py
│       ├── capture.py
│       ├── synchronisation.py
│       ├── calibration.py
│       ├── rectification.py
│       └── measurement.py
├── tests/
│   ├── unit/
│   └── integration/
├── scripts/
├── docs/
└── examples/
```

Treat this as a reference, not a requirement to create every file. Adapt it to the existing repository and create only modules that have a clear purpose.

Do not create one-file-per-function structures or redundant abstraction layers.

Keep generated datasets, logs, recordings, large calibration outputs and secrets out of Git unless they are explicitly intended as deliverable examples.

### CLI and configuration

Provide usable command-line entry points for the important workflows:

- Camera diagnostics.
- Paired capture.
- D3 validation.
- Stereo calibration.
- Calibration validation.
- Image rectification.
- Known-target measurement.

Support JSON configuration files with sensible defaults and CLI overrides.

Use a consistent, documented precedence for defaults, JSON configuration and command-line arguments.

Validate configuration and return understandable errors for invalid settings.

Use meaningful command-line help.

Where appropriate, support machine-readable JSON results as well as readable terminal output.

Do not require users to edit Python source code to change camera addresses, paths, image settings, checkerboard geometry or measurement values.

### Logging

Use Python's standard `logging` module unless another logger already exists and is appropriate.

Include useful logging for:
- Hardware connections.
- Camera configuration.
- Capture start/stop events.
- Trigger and frame identifiers.
- Missing or dropped frames.
- Calibration outcomes.
- Validation results.
- Recoverable and fatal failures.

Support appropriate verbosity levels.

Avoid excessive logs, especially per-frame messages during normal operation.

Do not use `print()` as the primary logging mechanism. Use it where appropriate for intentional CLI output.

### Testing

Use `pytest` or the existing test framework.

Add meaningful unit tests for:
- Configuration loading and validation.
- Frame pairing and sequence handling.
- Missing and duplicated frame detection.
- Calibration data saving/loading.
- Coordinate transformations and measurement calculations.
- Geometry edge cases.
- Acceptance-criteria calculations.

Use small synthetic datasets, mocks or fixtures where appropriate.

Keep unit tests independent of connected Raspberry Pis.

Separate hardware integration tests from unit tests, and make them explicitly opt-in.

Do not write tests that simply duplicate implementation logic or assert trivial details.

### Python quality

Use:
- Python type hints.
- Google-style docstrings for public modules, classes and functions.
- Clear naming.
- Focused functions.
- Explicit exception handling.
- Context managers for resources where appropriate.
- Minimal dependencies.
- Consistent formatting and linting.

Use Ruff or equivalent lightweight tooling where appropriate.

Avoid:
- Unnecessary boilerplate.
- Broad exception handling that hides failures.
- Dead code.
- Duplicate functionality.
- Hard-coded configuration.
- Unexplained magic constants.
- Premature optimisation.
- Excessive comments that simply restate code.
- Documentation that repeats the same information in multiple places.

Prefer standard-library functionality when sufficient.

Follow DRY, KISS and YAGNI principles.

## 8. Documentation and handover

Produce documentation that a technically capable customer can use without my assistance.

Include:
- Project overview and architecture.
- Hardware requirements and connections.
- Raspberry Pi preparation.
- External-trigger configuration.
- Installation instructions.
- Environment and dependencies.
- Example JSON configuration.
- CLI examples.
- Camera capture procedure.
- Checkerboard calibration procedure.
- Rectification instructions.
- Known-target measurement procedure.
- Troubleshooting.
- Known limitations.
- Test instructions.
- Acceptance-test results.

Separate developer documentation from normal usage instructions where useful, but avoid unnecessary documents.

Include the exact software versions and hardware configuration used during acceptance testing.

Provide reproducible instructions for generating the reported results.

## 9. Engineering workflow and change control

Work iteratively.

For each meaningful change:
1. Explain its purpose.
2. Make the smallest appropriate modification.
3. Run the relevant unit tests and static checks.
4. Run hardware integration tests when possible.
5. Review the results.
6. Correct genuine issues.
7. Keep the Git diff focused.

Do not change system configuration, GPIO trigger wiring, boot files or installed packages without checking the consequences and obtaining my approval.

Never overwrite existing experimental recordings without approval.

Do not make unrelated changes or perform major rewrites merely to improve style.

Respect existing project conventions where they are reasonable.

Prepare changes for clean pull requests. If remote repository access and merge permissions are available, explain the changes and obtain approval before merging.

Track each acceptance criterion as:

- PASS — Verified by actual evidence.
- FAIL — Tested and did not meet the requirement.
- BLOCKED — Requires hardware, user interaction or unavailable dependencies.
- NOT TESTED — Not yet evaluated.

Do not confuse successful unit tests with experimental hardware validation.

## 10. Definition of done

The system is ready for customer handover when:

- D3 has a completed external-trigger validation with evidence against its 100-event acceptance test, including correct pairing and timing observations.
- D3's live side-by-side preview works.
- D5 calibration parameters and rectification maps can be generated, saved and reloaded.
- D5 meets its held-out rectification accuracy requirement.
- D6 successfully measures a known-size above-water target and meets its two-out-of-three accuracy requirement.
- Relevant unit tests and hardware integration tests pass.
- The CLI and JSON configuration workflows work.
- Logs provide useful diagnostic information.
- Documentation is complete and repeatable.
- Code is appropriately structured, typed, documented and linted.
- Customer deliverables and example results are organised.
- Outstanding limitations and the separately scheduled underwater activity are explicitly documented.

If any requirement cannot be validated, report it clearly rather than declaring the system complete.

## 11. Start now

Begin with a read-only assessment.

1. Inspect the current local repository.
2. SSH into both Raspberry Pis.
3. Inspect their current camera software, configuration and external-trigger implementation.
4. Review D3, D5 and D6 against the actual code and hardware state.
5. Identify what already works and what needs attention.
6. Produce a concise prioritised action plan.

**Prioritise physical D3 validation first, followed by above-water D5 calibration and D6 measurement.**

Implement software changes autonomously where it is safe to do so.

When a physical experiment is required, stop at that specific point and give me clear, actionable instructions. I will position cameras, checkerboards, timing references and measurement objects, then provide the results so you can continue.

Avoid asking me to approve routine code changes individually. Ask when hardware interaction, safety, significant design decisions or destructive operations genuinely require my input.

Your goal is to get the real system validated and delivered, not merely to produce more code.
