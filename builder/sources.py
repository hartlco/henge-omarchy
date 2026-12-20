"""Download pinned inputs. No application checkout or GitHub token is needed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources.json"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def filename(item):
    url = urlsplit(item["url"])
    name = item.get("file", url.path.split("/")[-1])
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.password is not None or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", name)
            or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
        raise ValueError(f"invalid source entry for {name!r}")
    return name


def files(cache, lock=LOCK):
    items = json.loads(lock.read_bytes())
    paths = {key: cache / filename(item) for key, item in items.items()}
    if len(set(paths.values())) != len(items):
        raise ValueError("two inputs have the same cache name")
    return items, paths


def download(url, destination):
    args = ["curl", "--fail", "--location", "--proto", "=https", "--proto-redir",
            "=https", "--retry", "4", "--output", str(destination), url]
    if destination.exists() and destination.stat().st_size:
        # Some mirrors do not support HTTP ranges. Retry only curl's
        # resume error from scratch, retaining partial data on network loss.
        result = subprocess.run([*args[:-1], "--continue-at", "-", url])
        if result.returncode != 33:
            result.check_returncode()
            return
    subprocess.run(args, check=True)


def fetch(cache, offline=False, lock=LOCK):
    cache.mkdir(parents=True, exist_ok=True)
    inputs, paths = files(cache, lock)
    for name, path in paths.items():
        item = inputs[name]
        part = path.with_suffix(path.suffix + ".part")
        if path.is_symlink() or part.is_symlink():
            raise ValueError(f"refusing symlinked input {path.name}")
        source = path
        if not path.exists():
            if offline:
                raise FileNotFoundError(path)
            source = part
            if not (part.is_file() and part.stat().st_size == item.get("bytes")):
                download(item["url"], part)
        print(f"Verifying {path.name}", flush=True)
        if (("bytes" in item and source.stat().st_size != item["bytes"])
                or digest(source) != item["sha256"]):
            if source == part:
                part.unlink()
            raise ValueError(f"{path.name} does not match sources.json")
        if source == part:
            part.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "build/cache")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    fetch(args.cache, args.offline)
