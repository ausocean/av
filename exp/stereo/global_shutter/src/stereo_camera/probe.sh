#!/bin/sh
# Read-only inspection. Each section preserves its own exit status.
section() {
    printf '\n--- %s ---\n' "$1"
    shift
    "$@" 2>&1
    result=$?
    printf '[exit_status=%s]\n' "$result"
}

section hostname hostname
section kernel uname -a
section os cat /etc/os-release
section camera_tools sh -c 'command -v rpicam-hello; command -v rpicam-still; command -v libcamera-hello; command -v v4l2-ctl; command -v python3'
if command -v rpicam-hello >/dev/null 2>&1; then
    section camera_version rpicam-hello --version
    section camera_modes rpicam-hello --list-cameras
elif command -v libcamera-hello >/dev/null 2>&1; then
    section camera_version libcamera-hello --version
    section camera_modes libcamera-hello --list-cameras
fi
section trigger_parameters sh -c '
found=0
for p in /sys/module/imx296/parameters/*; do
    [ -f "$p" ] || continue
    found=1
    printf "%s=" "$p"
    cat "$p"
done
[ "$found" -eq 1 ]'
section camera_boot_settings sh -c '
for p in /boot/firmware/config.txt /boot/config.txt /etc/modprobe.d/*.conf; do
    [ -f "$p" ] || continue
    grep -nE "camera|imx296|trigger|dtoverlay|include" "$p" | sed "s|^|$p:|"
done'
section pwm_state sh -c '
found=0
for p in /sys/class/pwm/pwmchip*/npwm /sys/class/pwm/pwmchip*/pwm*/enable /sys/class/pwm/pwmchip*/pwm*/period /sys/class/pwm/pwmchip*/pwm*/duty_cycle /sys/class/pwm/pwmchip*/pwm*/polarity; do
    [ -f "$p" ] || continue
    found=1
    printf "%s=" "$p"
    cat "$p"
done
if [ "$found" -eq 0 ]; then printf "No readable PWM controllers/channels\n"; fi'
section gpio18_state sh -c 'if command -v pinctrl >/dev/null 2>&1; then pinctrl get 18; else printf "pinctrl unavailable\n"; exit 127; fi'
section camera_processes sh -c 'ps -eo pid,comm,args | grep -E "[r]picam|[l]ibcamera|[p]icamera|[p]igpio|[t]rigger"'
section camera_services sh -c 'systemctl list-units --all --no-pager --plain | grep -Ei "camera|trigger|pigpio"'
section software_packages sh -c 'dpkg-query -W | grep -Ei "rpicam|libcamera|picamera|raspberrypi-kernel|linux-image"'
section v4l_devices sh -c 'if command -v v4l2-ctl >/dev/null 2>&1; then v4l2-ctl --list-devices; else printf "v4l2-ctl unavailable\n"; exit 127; fi'
section python_camera_libraries python3 -c 'import importlib.metadata as m
for name in ("picamera2", "numpy", "opencv-python"):
    try:
        print(name, m.version(name))
    except m.PackageNotFoundError:
        print(name, "not registered as a Python distribution")'
