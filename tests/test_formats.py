from io import BytesIO
import json
import lzma
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from builder import archive, sources, sparse


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)


class SparseTests(TempCase):
    def test_roundtrip_holes_and_multi_record_extents(self):
        disk = self.root / "disk"
        capacity = 24 << 20
        with disk.open("wb") as file:
            file.truncate(capacity)
            file.seek(8192)
            file.write(b"x" * (sparse.LIMIT + 123))
            file.seek(capacity - 4)
            file.write(b"tail")
        encoded = BytesIO()
        with disk.open("rb") as file:
            sparse.pack(file, encoded, capacity)
        encoded.seek(0)
        decoded = self.root / "decoded"
        with decoded.open("wb") as file:
            sparse.unpack(encoded, file, capacity)
        self.assertEqual(sources.digest(decoded), sources.digest(disk))

    def test_integrity(self):
        stream = BytesIO()
        with tempfile.TemporaryFile() as f:
            f.truncate(8192)
            sparse.pack(f, stream, 8192)
        data = stream.getvalue()
        self.assertEqual(data[:8], b"HVSPARSE")
        self.assertEqual(data[-12:-8], b"CRC1")
        for bad in [data[1:], data[:-1], data + b"x", data[:-9] + b"!" + data[-8:]]:
            with self.assertRaises(ValueError):
                sparse.unpack(BytesIO(bad), BytesIO(), 8192)

    def test_reject_out_of_bounds_overlaps_and_truncation(self):
        first = struct.pack("<QQ", 16, 8) + b"12345678"
        for record in [struct.pack("<QQ", 23, 1), struct.pack("<QQ", 127, 2),
                       struct.pack("<QQ", 24, sparse.LIMIT + 1), struct.pack("<QQ", 24, 4) + b"x"]:
            stream = BytesIO(b"HVSPARSE" + struct.pack("<Q", 128) + first + record)
            with self.assertRaises(ValueError):
                sparse.unpack(stream, BytesIO(), 128)


class InstallerTests(TempCase):
    def test_installer_roundtrip(self):
        data = self.root / "payload"
        data.mkdir()
        (data / "Image").write_bytes(b"kernel")
        (data / "henge.dtb").write_bytes(b"tree")
        # A full-capacity sparse test disk occupies just a few KiB.
        with tempfile.TemporaryFile() as f:
            f.truncate(sparse.SIZE)
            f.seek(1080)
            f.write(b"\x53\xef")
            f.flush()
            with lzma.open(data / archive.DISK, "wb", check=lzma.CHECK_CRC32) as xz:
                sparse.pack(f, xz)
        url = f"https://example.org/releases/test/{archive.NAME}"
        out = self.root / "out"
        info = archive.package(data, out, url)
        path = out / archive.NAME
        self.assertEqual(info, json.loads((out / "installer.json").read_bytes()))
        self.assertEqual(info["url"], url)
        self.assertEqual(info["sha256"], sources.digest(path))
        self.assertEqual(info["bytes"], path.stat().st_size)
        self.assertNotIn("url", archive.package(data, out))
        self.assertEqual(info["sha256"], sources.digest(path))
        archive.unpack(path, self.root / "machine")
        self.assertEqual((self.root / "machine/disk.img").stat().st_size, sparse.SIZE)

    def test_flat_zip_only(self):
        with ZipFile(self.root / "bad.zip", "w") as archive_file:
            for name in [*archive.LIMITS, "../file"]:
                archive_file.writestr(name, b"wrong")
        with self.assertRaises(ValueError):
            archive.unpack(self.root / "bad.zip", self.root / "machine")
        self.assertFalse((self.root / "file").exists())

    def test_require_exactly_one_entry_per_payload(self):
        for i, names in enumerate([["Image", archive.DISK], ["Image", "Image", "henge.dtb", archive.DISK]]):
            with ZipFile(self.root / "bad.zip", "w") as installer:
                for name in names:
                    if name in installer.namelist():
                        with self.assertWarns(UserWarning):
                            installer.writestr(name, b"duplicate")
                    else:
                        installer.writestr(name, b"data")
            with self.assertRaisesRegex(ValueError, "unexpected installer entries"):
                archive.unpack(self.root / "bad.zip", self.root / str(i))

    def test_reject_symlinks_and_leave_existing_machines_untouched(self):
        link = ZipInfo("Image")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with ZipFile(self.root / "bad.zip", "w") as installer:
            installer.writestr(link, b"../active")
            installer.writestr("henge.dtb", b"tree")
            installer.writestr(archive.DISK, b"disk")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            archive.unpack(self.root / "bad.zip", self.root / "new")
        target = self.root / "existing"
        target.mkdir()
        (target / "disk.img").write_bytes(b"active")
        with self.assertRaises(FileExistsError):
            archive.unpack(self.root / "bad.zip", target)
        self.assertEqual((target / "disk.img").read_bytes(), b"active")

    def test_invalid_archive_sizes_and_urls(self):
        for name, limit in archive.LIMITS.items():
            for n in (0, limit + 1):
                with self.assertRaises(ValueError):
                    archive.check_size(name, n)
        for url in ["http://example.org/" + archive.NAME, "https://example.org/wrong.zip",
                    "https://u@example.org/" + archive.NAME, "https://example.org/" + archive.NAME + "?test"]:
            with self.assertRaises(ValueError):
                archive.manifest(sources.LOCK, url)


class SourceTests(TempCase):
    def test_cached_part_is_verified_before_promotion(self):
        part = self.root / "file.iso.part"
        part.write_bytes(b"good")
        lock = self.root / "lock.json"
        lock.write_text(json.dumps({"input": {"url": "https://example.org/file.iso",
                                               "sha256": sources.digest(part), "bytes": 4}}))
        target = self.root / "file.iso"
        with patch("builder.sources.download") as download:
            part.write_bytes(b"oops")
            with self.assertRaises(ValueError):
                sources.fetch(self.root, lock=lock)
            self.assertFalse(target.exists())
            self.assertFalse(part.exists())
            part.write_bytes(b"good")
            sources.fetch(self.root, lock=lock)
            download.assert_not_called()
        self.assertEqual(target.read_bytes(), b"good")
        self.assertFalse(part.exists())

    def test_offline_hash_and_size(self):
        sample = self.root / "file.iso"
        sample.write_bytes(b"good")
        lock = self.root / "test.json"
        lock.write_text(json.dumps({"input": {"url": "https://example.org/file.iso",
                                                "sha256": sources.digest(sample), "bytes": 4}}))
        with patch("builder.sources.download") as download:
            sources.fetch(self.root, True, lock)
            sample.write_bytes(b"evil")
            with self.assertRaises(ValueError):
                sources.fetch(self.root, True, lock)
            self.assertEqual(sample.read_bytes(), b"evil")
            sample.unlink()
            with self.assertRaises(FileNotFoundError):
                sources.fetch(self.root, True, lock)
            download.assert_not_called()

    def test_download_retries_only_an_unsupported_range(self):
        target = self.root / "example.part"
        target.write_bytes(b"partial")
        with patch("builder.sources.subprocess.run") as run:
            run.side_effect = [subprocess.CompletedProcess([], 33), subprocess.CompletedProcess([], 0)]
            sources.download("https://example.org/file", target)
            self.assertEqual(len(run.call_args_list), 2)
            self.assertIn("--continue-at", run.call_args_list[0].args[0])
            self.assertNotIn("--continue-at", run.call_args_list[1].args[0])
        with patch("builder.sources.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 28)
            with self.assertRaises(subprocess.CalledProcessError):
                sources.download("https://example.org/file", target)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(target.read_bytes(), b"partial")

    def test_no_unsafe_cache_names(self):
        for path in ["../secret", "", "/tmp/escape", ".", "a/b"]:
            with self.assertRaises(ValueError):
                sources.filename({"url": "https://example.org/file", "file": path, "sha256": "a" * 64})
        sources.files(self.root)
