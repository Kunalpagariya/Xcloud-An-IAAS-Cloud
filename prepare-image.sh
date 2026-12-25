#!/bin/sh
# Install a desktop into a new, unpublished base image on a graphical Linux host.
set -eu
umask 077
case "${1:-}" in ubuntu|debian|fedora) ;; *) echo "Usage: sh prepare-image.sh ubuntu|debian|fedora /path/to/desktop.iso"; exit 1;; esac
iso=${2:?Provide the absolute path to the installer ISO}
test -f "$iso" || { echo "ISO not found"; exit 1; }
case "$iso" in /*) ;; *) echo "Use an absolute ISO path"; exit 1;; esac
cd "$(dirname "$0")"
mkdir -p images
target="images/$1.qcow2"
disk="images/$1.installing"
if test -e "$target" || test -e "$disk"; then
    echo "Refusing to overwrite an existing image or installation."
    exit 1
fi
accel=tcg
if test -r /dev/kvm && test -w /dev/kvm; then accel=kvm; fi
qemu-img create -f qcow2 "$disk" 40G
boot() {
    qemu-system-x86_64 -accel "$accel" -smp 2 -m 4096 \
        -drive "file=$disk,format=qcow2,if=virtio" -nic none -vga std \
        -usb -device usb-tablet -display gtk -monitor none -serial none "$@"
}
echo "Complete the offline installation and shut down the guest."
boot -cdrom "$iso" -boot once=d -no-reboot
echo "Check that the desktop boots from disk, then shut down from inside the guest."
boot
printf "Did the installed desktop work and shut down cleanly? [y/N] "
read -r answer
case "$answer" in y|Y) ln "$disk" "$target"; rm "$disk"; chmod 400 "$target"; echo "Published $target";; *) echo "Kept unpublished disk at $disk";; esac
