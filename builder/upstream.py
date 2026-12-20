"""Check the upstream ARM64 release. Writes only on explicit --update."""
import argparse
import json
import re
import subprocess

from .sources import LOCK


def get(url, *args):
    return subprocess.check_output(
        ["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
         "--retry", "3", *args, url], text=True)


def release(info):
    version = info["tag_name"].removeprefix("v")
    if info.get("draft") or info.get("prerelease") or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("expected a stable Omarchy release")
    name = f"omarchy-{version}-aarch64.iso"
    url = "https://iso.omarchy.org/" + name
    body = info["body"].replace("\r", "")
    match = re.search(re.escape(url) + r"\)\n-\s+SHA256:\s+\x60([a-f0-9]{64})\x60", body)
    if not match:
        raise ValueError("no release checksum for the generic aarch64 ISO")
    sidecar = get(url + ".sha256").split()
    if sidecar != [match[1], name]:
        raise ValueError("upstream checksums disagree")
    lengths = re.findall(r"^content-length:\s*(\d+)", get(url, "--head"), re.M | re.I)
    if not lengths or not int(lengths[-1]):
        raise ValueError("upstream omitted ISO size")
    return {"version": version, "url": url, "sha256": match[1], "bytes": int(lengths[-1])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="replace only the Omarchy ISO pin")
    args = parser.parse_args()
    lock = json.loads(LOCK.read_bytes())
    current = lock["omarchy"]
    candidate = release(json.loads(get("https://api.github.com/repos/omacom/omarchy/releases/latest")))
    print(f"Locked {current['version']}  Upstream {candidate['version']}")
    if candidate == current:
        print("The ARM64 ISO pin is current.")
        return
    print(json.dumps(candidate, indent=2))
    if args.update:
        if current["version"] == candidate["version"]:
            raise ValueError("an existing release changed in place, review manually")
        lock["omarchy"] = candidate
        LOCK.write_text(json.dumps(lock, indent=2) + "\n")
        print("Updated the ISO only. Rebuild and verify the compositor versions before release.")


if __name__ == "__main__":
    main()
