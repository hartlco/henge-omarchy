"""Choose an installed package closure from the two verified ARM64 guests.

Omarchy wins for every shared package. pacman -Dk in the finished chroot
is the authority for version constraints and conflicts.
"""
from pathlib import Path
import re
import shutil

from .sources import ROOT

DATABASE = Path("var/lib/pacman/local")


def fields(path):
    result = {}
    for block in path.read_text().split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("%"):
            result[lines[0].strip("%")] = lines[1:]
    return result


def database(root):
    entries = {}
    for path in sorted((root / DATABASE).glob("*/desc")):
        record = fields(path)
        key = record["NAME"][0]
        if key in entries:
            raise ValueError(f"duplicate package {key}")
        record["directory"] = path.parent
        entries[key] = record
    if not entries:
        raise ValueError(f"missing pacman database in {root}")
    return entries


def unversioned(dependency):
    return re.split("[=<>]", dependency, maxsplit=1)[0]


def closure(packages, want):
    provides = {}
    for name, metadata in packages.items():
        for dep in metadata.get("PROVIDES", []):
            provides.setdefault(unversioned(dep), []).append(name)
    keep = set(want)
    pending = sorted(keep)
    while pending:
        name = pending.pop()
        if name not in packages:
            raise ValueError(f"missing requested package {name}")
        for dep in packages[name].get("DEPENDS", []):
            key = unversioned(dep)
            if key not in packages:
                choices = provides.get(key, [])
                if not choices:
                    raise ValueError(f"missing {dep} required by {name}")
                key = next((p for p in choices if p in keep), choices[0])
            if key not in keep:
                keep.add(key)
                pending.append(key)
    return keep


def selection(omarchy, henge, package_list=ROOT / "guest/packages.txt"):
    want = {word for line in package_list.read_text().splitlines()
            for word in line.split("#")[0].split()}
    # Insertion order puts the ISO's virtual providers first.
    combined = {**omarchy, **{k: v for k, v in henge.items() if k not in omarchy}}
    keep = closure(combined, want)
    return {k: combined[k] for k in sorted(keep)}


def owned(package):
    for entry in fields(package["directory"] / "files").get("FILES", []):
        name = Path(entry)
        if name.is_absolute() or ".." in name.parts or not name.parts:
            raise ValueError(f"invalid package path {entry!r}")
        if not entry.endswith("/"):
            yield name


def install_packages(root, seed):
    omarchy, henge = database(root), database(seed)
    selected = selection(omarchy, henge)
    total = sum(int(p.get("SIZE", [0])[0]) for p in selected.values())
    print(f"Selecting {len(selected)} packages ({total >> 20} MiB)", flush=True)
    # Work on an offline throwaway tree. No uninstall hooks or services.
    for name in sorted(omarchy.keys() - selected.keys()):
        package = omarchy[name]
        for rel in owned(package):
            (root / rel).unlink(missing_ok=True)
        shutil.rmtree(package["directory"])
    for name in sorted(selected.keys() - omarchy.keys()):
        package = henge[name]
        for rel in owned(package):
            dst = root / rel
            if dst.is_symlink() or dst.exists():
                raise ValueError(f"file collision adding {name} at {rel}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(seed / rel, dst, follow_symlinks=False)
        db = package["directory"]
        shutil.copytree(db, root / DATABASE / db.name, symlinks=True)
    return selected
