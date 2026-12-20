"""Offline Linux image assembly. Only run inside the disposable ARM64 builder."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

from . import archive, packages, sparse, stage
from .sources import ROOT, files


def run(*cmd, **kwargs):
    print("+", *map(str, cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def unpack_iso(iso, root):
    # The installer stores its complete, packaged root as a Btrfs subvolume
    # inside SquashFS. Both layers can be read without loop devices or mounts.
    sfs = Path("omarchy-root.sfs")
    with sfs.open("xb") as f:
        run("bsdtar", "-xOf", iso, "arch/aarch64/omarchy-root.sfs", stdout=f)
    run("unsquashfs", "-no-progress", "-processors", os.environ["JOBS"], "-d", "images", sfs, "omarchy-root.img")
    sfs.unlink()
    root.mkdir()
    run("btrfs", "restore", "-r", "256", "-mS", "-x", "images/omarchy-root.img", root)
    shutil.rmtree("images")
    root.chmod(0o755)
    if not (root / "usr/bin/omarchy").is_file():
        raise ValueError("unexpected upstream root subvolume")


def main():
    if Path.cwd() != Path("/work") or os.uname().machine != "aarch64":
        sys.exit("Run the build wrapper on an ARM64 Docker host.")
    os.umask(0o022)
    root, seed = Path("/work/root"), Path("/work/fullseed")
    cache, out = Path("/inputs"), Path("/out")
    lock, sources = files(cache)
    if root.exists() or seed.exists():
        raise ValueError("expected an empty builder volume")
    unpack_iso(sources["omarchy"], root)
    db = root / packages.DATABASE
    if not any(db.glob("omarchy-" + lock["omarchy"]["version"] + "-*/desc")):
        raise ValueError("the ISO and Omarchy package versions differ")

    # Compiler tools use /dev/null in the chroot. No host devices are mounted.
    null = root / "dev/null"
    os.mknod(null, stat.S_IFCHR | 0o666, os.makedev(1, 3))
    stage.stage(root, cache)
    run("chroot", root, "/usr/bin/bash", "/tmp/henge-build/compile.sh")
    shutil.rmtree(root / "tmp/henge-build")

    payload = Path("payload")
    archive.unpack(sources["henge"], payload)
    seed.mkdir()
    run("debugfs", "-R", f"rdump / {seed}", payload / "disk.img")
    (payload / "disk.img").unlink()
    packages.install_packages(root, seed)
    run("bash", ROOT / "builder/configure.sh")
    shutil.rmtree(seed)
    run("bash", ROOT / "builder/disk.sh")
    compressed = payload / archive.DISK
    with Path("guest.raw").open("rb") as disk, compressed.open("xb") as f:
        with subprocess.Popen(["xz", "--check=crc32", "-T" + os.environ["JOBS"], "-6", "-c"],
                              stdin=subprocess.PIPE, stdout=f) as xz:
            with xz.stdin:
                sparse.pack(disk, xz.stdin)
        if xz.returncode:
            raise RuntimeError("XZ compression failed")
    run("xz", "-t", compressed)
    manifest = archive.package(payload, out, os.environ.get("RELEASE_URL"))
    print(f"{archive.NAME}  {manifest['bytes']} bytes  {manifest['sha256']}", flush=True)


if __name__ == "__main__":
    main()
