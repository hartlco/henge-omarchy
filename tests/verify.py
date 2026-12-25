"""Verify the shipped ZIP in an offline Docker volume. Run with make verify."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

from builder import archive, sources


def debugfs(disk, command):
    # debugfs can exit with status 0 even if a path is missing. Require
    # positive evidence from every command before accepting the result.
    return subprocess.check_output(["debugfs", "-R", command, disk], stderr=subprocess.DEVNULL)


def executable(disk, path):
    info = debugfs(disk, f"stat {path}").decode()
    if not re.search(r"Type:\s+regular\s+Mode:\s+0755\b", info) or not re.search(r"Size:\s+[1-9]", info):
        raise ValueError(f"missing executable {path} in {disk}")


def verify_packages(disk, listing, lock):
    packages = {}
    for line in listing.read_text().splitlines():
        name, version = line.split()
        if name in packages:
            raise ValueError(f"duplicate package {name}")
        packages[name] = version
    entries = debugfs(disk, "ls -p /var/lib/pacman/local").decode().splitlines()
    directories = {line.split("/")[5] for line in entries if "/040" in line}
    expected = {f"{name}-{version}" for name, version in packages.items()}
    if not expected or directories - {".", ".."} != expected:
        raise ValueError("packages.txt differs from the on-disk pacman database")
    for name in ("omarchy", "aquamarine", "hyprland"):
        if packages[name].rsplit("-", 1)[0] != lock[name]["version"]:
            raise ValueError(f"{name} package is out of sync with sources.json")
    print(f"Checked {len(packages)} installed packages.")
    return packages


def verify_desktop(disk, version):
    # The boot overlay checks the same records before touching the desktop.
    # A patch accidentally applied during assembly would disable that overlay.
    mtree = debugfs(disk, f"cat /var/lib/pacman/local/omarchy-{version}/mtree")
    digests = dict(re.findall(rb"^\.(\S+) .*? sha256digest=([0-9a-f]{64})\b",
                              gzip.decompress(mtree), re.MULTILINE))
    for path in ("/usr/share/omarchy/shell/Ui/OverlayWindow.qml",
                 "/usr/share/omarchy/shell/plugins/background/Background.qml",
                 "/usr/share/omarchy/shell/services/BackgroundIntro.qml",
                 "/usr/share/omarchy/shell/plugins/notifications/Service.qml",
                 "/usr/bin/omarchy-launch-webapp"):
        data = debugfs(disk, f"cat {path}")
        if not data or hashlib.sha256(data).hexdigest().encode() != digests.get(path.encode()):
            raise ValueError(f"{path} differs from the Omarchy package")
    executable(disk, "/usr/bin/patch")
    executable(disk, "/usr/bin/omarchy-launch-webapp")
    print("Verified original Omarchy desktop and web launcher against the package database.")


def main():
    out = Path("/out")
    installer = out / archive.NAME
    index = json.loads((out / "installer.json").read_bytes())
    if index != archive.manifest(installer, index.get("url")):
        raise ValueError("installer manifest does not match the ZIP")
    lock, inputs = sources.files(Path("/inputs"))
    if sources.digest(inputs["henge"]) != lock["henge"]["sha256"]:
        raise ValueError("Henge reference ZIP does not match sources.json")
    guest, seed = Path("omarchy"), Path("henge")
    print("Unpacking Omarchy and the pinned Henge reference.")
    archive.unpack(installer, guest)
    archive.unpack(inputs["henge"], seed)
    disk = guest / "disk.img"
    subprocess.run(["e2fsck", "-fn", disk], check=True)
    packages = verify_packages(disk, out / "packages.txt", lock)
    verify_desktop(disk, packages["omarchy"])
    for name in ("Image", "henge.dtb"):
        if sources.digest(guest / name) != sources.digest(seed / name):
            raise ValueError(f"{name} differs from the pinned Henge image")
    for path in ("/usr/local/bin/henge-helper", "/usr/local/bin/henge-gpu",
                 "/usr/local/lib/henge/libhenge-vulkan.so", "/usr/lib/dri/henge_drv_video.so",
                 "/usr/local/lib/henge/gl/lib/libEGL_henge.so.0.0.0"):
        executable(disk, path)
        data = debugfs(disk, f"cat {path}")
        if not data.startswith(b"\x7fELF") or data != debugfs(seed / "disk.img", f"cat {path}"):
            raise ValueError(f"{path} differs from the pinned Henge image")
    for path in ("bin/henge-session", "bin/henge-desktop", "bin/henge-check", "bin/henge-video",
                 "bin/henge-display", "lib/henge/viewport", "lib/henge/omarchy/Hyprland"):
        executable(disk, "/usr/local/" + path)
    print("Verified installer, boot files, Henge Helper and GPU components.")


if __name__ == "__main__":
    main()
