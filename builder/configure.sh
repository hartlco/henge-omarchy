#!/bin/bash
# Runs in the offline Linux build container, never in the macOS host.
set -euo pipefail
umask 022
cd /work/root
test -x usr/bin/omarchy
test -x usr/local/lib/henge/omarchy/Hyprland
chmod 0755 . dev proc sys var var/lib var/lib/pacman var/lib/pacman/sync
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
seed=/work/fullseed
cfg=home/arch/.config

# Transport the Henge protocols as one versioned unit. Preserve the two
# display binaries byte-for-byte for Henge's boot-time compatibility check.
cp -a "$seed/usr/local/." usr/local/
cp -a "$seed/etc/udev/rules.d/"70-henge-*.rules etc/udev/rules.d/
install -Dm644 "$seed/etc/ld.so.conf.d/henge-gl.conf" etc/ld.so.conf.d/henge-gl.conf
install -Dm644 "$seed/usr/share/vulkan/icd.d/henge.aarch64.json" usr/share/vulkan/icd.d/henge.aarch64.json
install -Dm755 "$seed/usr/lib/dri/henge_drv_video.so" usr/lib/dri/henge_drv_video.so
install -m755 /src/guest/henge-{session,desktop,display,check} usr/local/bin/
install -m644 /src/guest/henge-keyring.service etc/systemd/system/
install -d var/lib/henge etc/sudoers.d etc/systemd/system/getty@tty1.service.d
install -d etc/systemd/logind.conf.d etc/systemd/sleep.conf.d
cp /src/gpu/{display.h,viewport.c} tmp/
chroot . gcc -std=gnu17 -Wall -Wextra -Werror -O2 -s /tmp/viewport.c -o /usr/local/lib/henge/viewport
rm tmp/{display.h,viewport.c}
# Keep the shell within the Metal budget and match the browser and
# codec launchers to this image. Fail closed on incompatible upstream files.
for project in omarchy henge; do
    chroot . patch --batch -p1 --fuzz=0 < "/src/patches/$project.patch"
done
for file in usr/bin/omarchy-launch-webapp usr/local/bin/henge-video; do
    test -x "$file"
    bash -n "$file"
done
install -d usr/local/share/licenses/henge-omarchy
install -m644 /src/licenses/*.txt /src/LICENSE usr/local/share/licenses/henge-omarchy/
chroot . ldconfig
for exe in /usr/local/bin/{henge-helper,henge-gpu} /usr/local/lib/henge/{omarchy/Hyprland,libhenge-vulkan.so,gl/lib/libEGL_henge.so.0} \
    /usr/bin/{quickshell,foot,folio,herdr,thunar,mousepad,fuzzel}; do
    chroot . /usr/lib/ld-linux-aarch64.so.1 --list "$exe" >/dev/null
done
chroot . /usr/lib/ld-linux-aarch64.so.1 --library-path /usr/local/lib/henge --list /usr/bin/labwc |
    grep -F '/usr/local/lib/henge/libwlroots-0.20.so'

printf 'henge-omarchy\n' > etc/hostname
printf '127.0.0.1 localhost\n::1 localhost\n127.0.1.1 henge-omarchy\n' > etc/hosts
printf 'LANG=C.UTF-8\n' > etc/locale.conf
printf 'KEYMAP=us\nXKBLAYOUT=us\n' > etc/vconsole.conf
ln -sfn ../usr/lib/os-release etc/os-release
ln -sfn ../usr/share/zoneinfo/UTC etc/localtime
ln -sfn ../run/systemd/resolve/stub-resolv.conf etc/resolv.conf
cp "$seed/etc/fstab" etc/fstab
cat > etc/systemd/system/getty@tty1.service.d/autologin.conf <<'GETTY'
[Service]
ExecStart=
ExecStart=-/usr/bin/agetty --autologin arch - ${TERM}
GETTY
cat > etc/systemd/logind.conf.d/99-henge.conf <<'END'
[Login]
HandlePowerKey=poweroff
HandleLidSwitch=ignore
END
cat > etc/systemd/sleep.conf.d/99-henge.conf <<'END'
[Sleep]
AllowSuspend=no
AllowHibernation=no
END
pac=usr/share/omarchy/default/pacman/aarch64
cp "$pac/pacman-stable.conf" etc/pacman.conf
cp "$pac/mirrorlist-stable" etc/pacman.d/mirrorlist
rm -f var/lib/pacman/sync/offline.db
chroot . systemctl enable NetworkManager.service systemd-resolved.service getty@tty1.service henge-keyring.service
chroot . systemctl mask serial-getty@ttyAMA0.service
chroot . systemctl set-default multi-user.target
chroot . useradd -u 1000 -m -G wheel -s /bin/bash arch
install -m440 "$seed/etc/sudoers.d/arch" etc/sudoers.d/arch
chroot . visudo -c
chroot . glib-compile-schemas /usr/share/glib-2.0/schemas
chroot . update-desktop-database /usr/share/applications
chroot . update-mime-database /usr/share/mime
chroot . fc-cache -f
chroot . gtk-update-icon-cache -fq /usr/share/icons/hicolor

# The supplied Omarchy skel seeds user settings and completed migrations.
# Keep the normal shell at the bottom, away from Henge's top layer surface.
install -m644 /src/guest/profile home/arch/.bash_profile
install -m644 /src/guest/hyprland.lua "$cfg/hypr/hyprland.lua"
cp -a "$seed/home/arch/.config/"{fuzzel,labwc,mimeapps.list,mpv} "$cfg/"
printf 'inode/directory=thunar.desktop\n' >> "$cfg/mimeapps.list"
printf 'foot.desktop\n' > "$cfg/xdg-terminals.list"
# Game Vibes needs the optional Node runtime to start its local server.
if [[ ! -x usr/bin/node ]]; then
    rm -f "home/arch/.local/share/applications/Game Vibes.desktop"
fi
mkdir -p home/arch/{Shared,Downloads,Documents,Music,Pictures,Projects,Videos} "$cfg/gtk-3.0"
echo 'file:///home/arch/Shared Henge Shared' > "$cfg/gtk-3.0/bookmarks"
python3 - "$cfg/omarchy/shell.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
settings = json.loads(p.read_bytes())
settings["bar"]["position"] = "bottom"
# Show only applications actually present in this image.
pins = ["folio", "firefox", "foot", "omacalc", "omawrite", "omaview", "btop"]
for app in pins:
    if not Path(f"usr/share/applications/{app}.desktop").is_file():
        raise SystemExit(f"missing dock application: {app}")
settings["dock"]["pinned"] = pins
# As with Arch, no shared password is baked into this image.
settings["idle"].update(lock=0, screensaver=0)
p.write_text(json.dumps(settings, indent=2) + "\n")
PY
chroot . chown -R arch:arch /home/arch
chown root:root home/arch/Shared
chmod 0555 home/arch/Shared
# Keep all per-machine identity, secret key and entropy generation in the VM.
: > etc/machine-id
rm -rf var/lib/omarchy-iso etc/pacman.d/gnupg var/log/journal
rm -f var/lib/systemd/random-seed var/lib/dbus/machine-id etc/ssh/ssh_host_* etc/hostid
rm -f var/lib/systemd/credential.secret var/log/pacman.log
chroot . pacman -Dk
chroot . pacman -Q > /out/packages.txt
rm -f dev/null
