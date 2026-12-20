#!/usr/bin/env python3
"""Build a Henge guest on an ARM64 Docker host."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from builder import archive, sources


def build(args):
    archive.validate_url(args.url)
    build_dir = sources.ROOT / "build"
    cache = build_dir / "cache"
    sources.fetch(cache, args.offline)
    if args.fetch_only:
        return
    dest = build_dir / "out"
    dest.mkdir(exist_ok=True)
    tag = "henge-omarchy:builder"
    if not args.offline:
        with (sources.ROOT / "Dockerfile").open("rb") as f:
            subprocess.run(["docker", "build", "--platform=linux/arm64", "-t", tag, "-"], stdin=f, check=True)
    with tempfile.TemporaryDirectory(dir=build_dir) as tmp:
        stage = Path(tmp)
        # Expose only the build instructions and the verified cache. Never
        # mount a user home directory, installed machine or Docker socket.
        src = stage / "src"
        src.mkdir()
        for directory in ("builder", "guest", "patches", "gpu", "licenses"):
            shutil.copytree(sources.ROOT / directory, src / directory,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
        shutil.copyfile(sources.LOCK, src / "sources.json")
        shutil.copyfile(sources.ROOT / "LICENSE", src / "LICENSE")
        out = stage / "out"
        out.mkdir()
        subprocess.run(["docker", "run", "--rm", "--pull=never", "--platform=linux/arm64", "--network=none",
                        "--volume", "/work", "-v", f"{src}:/src:ro", "-v", f"{cache}:/inputs:ro",
                        "-v", f"{out}:/out", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/src",
                        "-e", f"JOBS={args.jobs}", "-e", f"RELEASE_URL={args.url or ''}",
                        tag, "python3", "-m", "builder.image"], check=True)
        index = json.loads((out / "installer.json").read_bytes())
        if index != archive.manifest(out / archive.NAME, args.url):
            raise ValueError("the exported ZIP does not match the installer manifest")
        for name in (archive.NAME, "packages.txt", "installer.json"):
            os.replace(out / name, dest / name)
    print(f"Built {dest / archive.NAME}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use cached downloads and the existing builder image")
    parser.add_argument("--fetch-only", action="store_true", help="fetch and verify the source cache, then stop")
    parser.add_argument("--url", help="optional direct HTTPS URL of this ZIP for the Henge manifest")
    parser.add_argument("--jobs", default=4, type=int, choices=range(1, 17), help="parallel C++ and XZ jobs")
    build(parser.parse_args())
