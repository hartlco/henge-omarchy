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
support="$scratch/Machine"
machine="$support/Omarchy"
"$1" import "$out/installer.json" "$out/Henge-Omarchy-ARM.zip" "$support"
if [[ ! -d "$machine" || -e "$support/ArchLinux" ]]; then
    echo "Expected only the Omarchy machine. Rebuild test_arch_installer from the current Henge checkout." >&2
    exit 1
fi
test -s "$machine/Image"
test -s "$machine/henge.dtb"
test "$(stat -f %z "$machine/disk.img")" = 8589934592
