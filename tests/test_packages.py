from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from builder import packages, upstream


class Packages(unittest.TestCase):
    def test_virtual_and_versioned_dependencies_and_cycles(self):
        db = {"shell": {"DEPENDS": ["renderer>=1.2", "libGL.so=1-64"]},
              "renderer": {"DEPENDS": ["libGL.so"]},
              "mesa": {"PROVIDES": ["libGL.so=1-64"], "DEPENDS": ["renderer"]},
              "unused": {}}
        self.assertEqual(packages.closure(db, ["shell"]), {"shell", "renderer", "mesa"})

    def test_missing_dependency_is_fatal(self):
        with self.assertRaisesRegex(ValueError, "missing shell"):
            packages.closure({"omarchy": {"DEPENDS": ["shell"]}}, ["omarchy"])

    def test_iso_owns_common_abis(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "packages"
            src.write_text("henge-helper omarchy # use the ISO's gtk3\n")
            omarchy = {"omarchy": {}, "gtk3": {"VERSION": ["1"]}}
            seed = {"henge-helper": {"DEPENDS": ["gtk3"]}, "gtk3": {"VERSION": ["2"]}}
            selected = packages.selection(omarchy, seed, src)
            self.assertIs(selected["gtk3"], omarchy["gtk3"])

    def test_package_file_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("/usr/escape", "../outside", "lib/../../escape"):
                (folder / "files").write_text("%FILES%\n" + name + "\n")
                with self.assertRaises(ValueError):
                    list(packages.owned({"directory": folder}))


class Upstream(unittest.TestCase):
    def test_update_requires_two_matching_checksums(self):
        d = "a" * 64
        name = "omarchy-4.6.1-aarch64.iso"
        url = "https://iso.omarchy.org/" + name
        info = {"tag_name": "v4.6.1", "body": f"- Download: [{url}]({url})\r\n- SHA256: \x60{d}\x60"}
        with patch("builder.upstream.get", side_effect=[f"{d}  {name}", "Content-Length: 42\n"]):
            self.assertEqual(upstream.release(info), dict(url=url, version="4.6.1", sha256=d, bytes=42))
        with patch("builder.upstream.get", return_value=f"{'b' * 64}  {name}"):
            with self.assertRaisesRegex(ValueError, "disagree"):
                upstream.release(info)
        with self.assertRaises(ValueError):
            upstream.release(dict(info, prerelease=True))
