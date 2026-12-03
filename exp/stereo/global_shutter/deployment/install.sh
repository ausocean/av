#!/bin/sh
# Run locally on a Pi through batch SSH only after explicit operator approval.
# Enable for the next boot, without starting pulses during installation.
set -eu
role=${1:?Specify left or right}
source_dir=${2:?Specify extracted deployment directory}
checkpoint=${3:?Specify unique backup checkpoint}
case "$role" in left|right) ;; *) exit 2 ;; esac
case "$checkpoint" in *[!a-zA-Z0-9_-]*|'') exit 2 ;; esac
backup=/var/backups/ausocean-trigger/$checkpoint
mkdir -p /var/backups/ausocean-trigger
mkdir -m 0700 "$backup"
install_file() {
    source=$1
    target=$2
    mode=$3
    if [ -e "$target" ] || [ -L "$target" ]; then
        cp -a --parents "$target" "$backup/"
    else
        printf '%s\n' "$target" >> "$backup/previously-absent.txt"
    fi
    install -D -m "$mode" "$source_dir/$source" "$target"
}
install_file modprobe/ausocean-imx296-trigger.conf \
    /etc/modprobe.d/ausocean-imx296-trigger.conf 0644
install_file scripts/ausocean-camera-trigger-mode \
    /usr/local/sbin/ausocean-camera-trigger-mode 0755
install_file systemd/ausocean-camera-trigger-mode.service \
    /etc/systemd/system/ausocean-camera-trigger-mode.service 0644
if [ "$role" = left ]; then
    install_file scripts/ausocean-trigger-pwm /usr/local/sbin/ausocean-trigger-pwm 0755
    install_file systemd/ausocean-trigger-pwm.service \
        /etc/systemd/system/ausocean-trigger-pwm.service 0644
    systemd-analyze verify /etc/systemd/system/ausocean-camera-trigger-mode.service \
        /etc/systemd/system/ausocean-trigger-pwm.service
else
    systemd-analyze verify /etc/systemd/system/ausocean-camera-trigger-mode.service
fi
systemctl daemon-reload
systemctl enable ausocean-camera-trigger-mode.service
if [ "$role" = left ]; then
    systemctl enable ausocean-trigger-pwm.service
fi
echo "Installed for $role; backup: $backup; no services started during installation"
