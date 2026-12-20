#!/bin/bash
set -euo pipefail
cd /work
test ! -e guest.raw
test -x root/usr/local/bin/henge-helper
test -x root/usr/local/lib/henge/omarchy/Hyprland
test -s root/home/arch/.config/hypr/hyprland.lua
test ! -e root/etc/pacman.d/gnupg
test ! -s root/etc/machine-id
test ! -e root/tmp/henge-build
mke2fs -q -d root -t ext4 -F -b 4096 -i 32768 -m 0 -L HengeOmarchy \
    -E lazy_itable_init=1,lazy_journal_init=1 guest.raw 8G
e2fsck -fn guest.raw
free=$(LC_ALL=C dumpe2fs -h guest.raw 2>/dev/null | awk '/^Free blocks:/ {print $3}')
echo "Free space on first boot: $((free / 256)) MiB"
((free >= 262144)) || { echo "Less than 1 GiB free in the guest" >&2; exit 1; }
