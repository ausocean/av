# Original Pi trigger source — inspection snapshot

Retrieved read-only on 2026-11-17 from `/home/pi/stereo_capture` on `pi-left` and
`pi-right`. Files are byte-for-byte originals; hashes and remote paths are recorded
in [provenance.json](provenance.json). This preserves the starting implementation
for review and future reconciliation. Remote files have not been changed.

- [Left main.cpp](pi-left/main.cpp): Linux sysfs PWM generator.
- [Right main.cpp](pi-right/main.cpp): same implementation, differing only in trailing whitespace.
- [Right CMakeLists.txt](pi-right/CMakeLists.txt): Pico SDK build recipe that does
  not match the Linux sysfs implementation. No Pico SDK import file was present.

**Do not execute these programs without approved hardware preparation.** They
configure PWM channel 0, invert its polarity and leave it running after process
exit. They contain no stop handler, finite event count, trigger log, image capture
or pairing. Two independent PWM generators would not establish a common signal.
An executable named `trigger` exists on the left Pi but its provenance has not
been established from this source. It was not executed or modified.

See [the inspection report](../../docs/pi-inspection.md) for the observed hardware
state and next diagnostic experiment. These files are historical evidence, not the
customer-ready acquisition backend or an approved wiring procedure.
