FROM debian:trixie-slim@sha256:353279db7fe205451ab3aaf24621c31ce51c344b72fc8a1e9e8003dc03833747
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    btrfs-progs e2fsprogs libarchive-tools python3 squashfs-tools xz-utils zstd \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
