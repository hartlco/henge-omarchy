#!/bin/bash
# Exercise the stock Henge Swift installer and native XZ decoder on macOS.
# Henge deliberately refuses an existing target. Always allocate a new one.
set -euo pipefail
if [[ $# != 1 || ! -x "$1" ]]; then
    echo "Usage: $0 /path/to/Henge/build/test_arch_installer" >&2
    exit 2
fi
project=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d "${TMPDIR:-/tmp}/henge-omarchy-import.XXXXXX")
trap 'rm -rf "$scratch"' EXIT
out="$project/build/out"
"$1" import "$out/installer.json" "$out/Henge-Omarchy-ARM.zip" "$scratch/Machine"
test -s "$scratch/Machine/ArchLinux/Image"
test -s "$scratch/Machine/ArchLinux/henge.dtb"
test "$(stat -f %z "$scratch/Machine/ArchLinux/disk.img")" = 8589934592
