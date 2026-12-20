"""Henge installer ZIP, manifest, and Linux disk interchange."""
import json
import lzma
from pathlib import Path
import shutil
import stat
import tempfile
from urllib.parse import urlsplit
import zipfile

from . import sparse
from .sources import digest

NAME = "Henge-Omarchy-ARM.zip"
DISK = "arch.hvsparse.xz"
LIMITS = {"Image": 128 << 20, "henge.dtb": 1 << 20, DISK: 4 << 30}


def check_size(name, size):
    if not 0 < size <= LIMITS[name]:
        raise ValueError(f"{name} exceeds Henge installer bounds or is empty")


def unpack(path, destination):
    destination.mkdir()
    with zipfile.ZipFile(path) as src:
        if sorted(src.namelist()) != sorted(LIMITS):
            raise ValueError("unexpected installer entries")
        for entry in src.infolist():
            check_size(entry.filename, entry.file_size)
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError("symlinks are not allowed in a Henge installer")
            with src.open(entry) as f:
                if entry.filename == DISK:
                    with (destination / "disk.img").open("xb") as disk, lzma.LZMAFile(f, format=lzma.FORMAT_XZ) as decoded:
                        sparse.unpack(decoded, disk)
                else:
                    with (destination / entry.filename).open("xb") as out:
                        shutil.copyfileobj(f, out)
    with (destination / "disk.img").open("rb") as disk:
        disk.seek(1024 + 56)
        if disk.read(2) != b"\x53\xef":
            raise ValueError("not a raw ext4 volume")


def validate_url(url):
    if not url:
        return
    u = urlsplit(url)
    if (u.scheme != "https" or not u.hostname or u.username is not None
            or u.password is not None or u.query or u.fragment
            or not u.path.endswith("/" + NAME) or any(c.isspace() for c in url)):
        raise ValueError(f"expected a direct HTTPS release URL ending in /{NAME}")


def manifest(path, url=None):
    validate_url(url)
    result = {"bytes": path.stat().st_size, "sha256": digest(path)}
    if not 0 < result["bytes"] <= 5 << 30:
        raise ValueError("invalid installer archive size")
    if url:
        result["url"] = url
    return result


def package(payload, out, url=None):
    """Keep the original file names and stable ZIP timestamps Henge expects."""
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / NAME
        with zipfile.ZipFile(path, "w") as archive:
            for name in LIMITS:
                info = zipfile.ZipInfo(name)
                info.file_size = (payload / name).stat().st_size
                check_size(name, info.file_size)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.compress_type = zipfile.ZIP_STORED if name == DISK else zipfile.ZIP_DEFLATED
                with (payload / name).open("rb") as f, archive.open(info, "w") as dest:
                    shutil.copyfileobj(f, dest, length=1 << 20)
        data = manifest(path, url)
        index = path.with_name("installer.json")
        index.write_text(json.dumps(data, indent=2) + "\n")
        path.replace(out / NAME)
        index.replace(out / index.name)
        return data
