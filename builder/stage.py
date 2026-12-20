"""Stage pinned compositor sources into a temporary directory in the guest."""
from pathlib import Path
import shutil
import subprocess

from .sources import ROOT, files


def stage(root, cache):
    lock, sources = files(cache)
    target = root / "tmp/henge-build"
    target.mkdir()
    for key in ("hyprland", "aquamarine", "hyprwayland-scanner", "hyprland-protocols", "glaze", "udis86"):
        dest = target / ("hyprland/subprojects/udis86" if key == "udis86" else key)
        dest.mkdir(exist_ok=True)
        subprocess.run(["bsdtar", "-xf", sources[key], "--strip-components", "1",
                        "-C", dest], check=True)
    for project in ("hyprland", "aquamarine"):
        version = lock[project]["version"]
        if (target / project / "VERSION").read_text().strip() != version:
            raise ValueError(f"{project} source and lock versions differ")
        db = root / "var/lib/pacman/local"
        if not any(db.glob(f"{project}-{version}-*/desc")):
            raise ValueError(f"{project} {version} does not match this Omarchy image")
        patch = ROOT / f"patches/{project}.patch"
        shutil.copyfile(patch, target / patch.name)
        subprocess.run(["chroot", root, "/usr/bin/patch", "-p1", "--batch", "--fuzz=0",
                        "-d", f"/tmp/henge-build/{project}", "-i", f"/tmp/henge-build/{patch.name}"], check=True)
    for header in ("display.h", "HengeOutput.hpp"):
        shutil.copyfile(ROOT / "gpu" / header, target / "hyprland/src/render" / header)
    shutil.copyfile(ROOT / "gpu/HengeAllocator.hpp", target / "aquamarine/src/backend/HengeAllocator.hpp")
    shutil.copyfile(ROOT / "builder/compile.sh", target / "compile.sh")
