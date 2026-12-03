# Boot-time external triggering

Operator approval: 2026-11-21, explicitly requesting automatic external triggering
at every boot and rebooting both Pis. Install only through the authorised batch-SSH
aliases `pi-left` and `pi-right`, after checking current state and preserving any
recording. This deployment installs no packages and preserves legacy camera code
and recordings.

## Roles

- Both Pis: [module defaults](modprobe/ausocean-imx296-trigger.conf) request
  `imx296 trigger_mode=1`. The [camera-mode service](systemd/ausocean-camera-trigger-mode.service)
  also verifies/sets the live parameter after module loading, covering a module
  loaded earlier by an initramfs. Missing parameters cause a bounded failure and
  a systemd retry rather than a false success.
- **Left only**: [PWM service](systemd/ausocean-trigger-pwm.service) waits for the
  local mode service and invokes [the PWM helper](scripts/ausocean-trigger-pwm).
  It checks GPIO18 is already PWM0, configures the previously used period
  33,333,333 ns, inverse polarity and low duration 5,985,740 ns, checks readback,
  then enables output. It disables output on stop/shutdown or failed start.
- Right: no PWM service/helper is installed or enabled. It receives the common
  external signal; never start a second independent generator on the shared net.

The helper reproduces the inspected legacy timing without running the old binary
of unverified build provenance or overwriting its source. It does not reconfigure
pin muxes, alter wiring, count finite events or generate event identifiers.
The already configured `imx296,always-on` and PWM boot overlays are retained.

## Deployment and persistence

[The installer](install.sh) takes `left|right`, an extracted source directory and
a unique backup checkpoint. It backs up only the exact destination files it
manages under `/var/backups/ausocean-trigger/<checkpoint>/`, records absent paths,
installs root-owned scripts/configuration/units, verifies units using the target's
`systemd-analyze verify`, reloads systemd and enables units **without starting**.
No persistent module option is applied to the running module until the boot
service runs or the operator explicitly starts it.

Use a unique archive and backup checkpoint for each deployment. Review current
configuration before replacing these files; do not replace unrelated services.
The initial checkpoint is `20261121T034039Z` on each Pi. Raw install and reboot
evidence is in [the evidence directory](../results/trigger-autostart-20261121T034039Z/).

Both Pis were rebooted and verified on 2026-11-21. Right boot ID is
`46a28c36-0a53-4b93-83d6-745ae42d28d3`; final left boot ID is
`572e0bb2-b1ae-440f-b2af-8112a37ac315`. Both mode services are enabled/active
with mode 1; left PWM is enabled/active with all configured values read back.
Right has no exported PWM channel or source service. Boot-file and legacy-source
hashes remain unchanged. Both external-mode preview feeds resumed.

The first left boot exposed a fresh-channel driver constraint: writing disable
or duty cycle with period zero returned I/O errors. Failed attempts are retained.
The corrected helper skips writes to an already disabled channel and sets a valid
period before duty cycle on a fresh channel. A second left reboot verified clean
startup without retries. `deployment-final.tar` and `local-final-sha256.txt` in
the evidence directory identify the corrected deployed payload; the original
archive is retained as failed-attempt provenance.

Existing boot configuration already disables camera auto-detection and enables
the always-on IMX296 overlay. The installer does not change that boot file.
Keep the previously approved shared-ground, single-driver and 1.8 V signal
conversion arrangement. This software does not verify board preparation or
electrical waveform safety.

## Operation

Read-only checks:

```sh
ssh -o BatchMode=yes pi-left 'systemctl is-enabled ausocean-camera-trigger-mode.service ausocean-trigger-pwm.service; systemctl is-active ausocean-camera-trigger-mode.service ausocean-trigger-pwm.service; cat /sys/module/imx296/parameters/trigger_mode'
ssh -o BatchMode=yes pi-right 'systemctl is-enabled ausocean-camera-trigger-mode.service; systemctl is-active ausocean-camera-trigger-mode.service; cat /sys/module/imx296/parameters/trigger_mode'
```

With the corresponding operator authorisation, stop the source before rebooting
the receiving Pi or performing physical work:

```sh
ssh -o BatchMode=yes pi-left 'sudo -n systemctl stop ausocean-trigger-pwm.service'
```

For a planned two-Pi reboot: stop the source and acquisition, reboot **right first**,
verify the right camera and mode service, then reboot **left**. Its local startup
service starts the shared source automatically. A future independent right-Pi
reboot does not remotely stop/restart the left service: coordinate the source
explicitly. No cross-Pi health/safety interlock is implemented.

After boot, use **Stereo focus preview** (`--external-trigger --fps 30`), not the
mode-0 calibration task. Preview never enables/disables PWM or changes trigger
mode. A changed mode invalidates acquisition compatibility for an older wizard
session; preserve its raw data and create a matching session for new captures.

Disabling autostart or restoring previous configuration is a further system change
requiring operator authorisation. Stop/disable these units, restore the exact
checkpoint files (remove only files explicitly recorded as previously absent),
reload systemd and arrange an approved reboot. Do not remove legacy recordings or
camera programs during rollback. Inspect the backup before executing a rollback.

Systemd oneshot services use `RemainAfterExit=yes` so that their active state
tracks configured hardware state and stop actions run during normal shutdown.
See [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html).
An active service and matching sysfs values are configuration evidence, not
measured exposure synchronisation. D3's instrumented 100-event association and
timing criteria remain separately unverified.
