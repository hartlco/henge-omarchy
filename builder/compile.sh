#!/bin/bash
# Run inside the extracted ARM64 tree. Leave the packaged desktop untouched.
set -euo pipefail
cd /tmp/henge-build
export HOME=$PWD/home
mkdir -p "$HOME"
export CMAKE_PREFIX_PATH=$PWD/prefix
export PKG_CONFIG_PATH=$CMAKE_PREFIX_PATH/lib/pkgconfig:$CMAKE_PREFIX_PATH/share/pkgconfig
export PATH="$CMAKE_PREFIX_PATH/bin:/usr/bin"
export CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-4}"
export SOURCE_DATE_EPOCH=1796210640
for tool in hyprwayland-scanner hyprland-protocols; do
    cmake -S "$tool" -B "$tool/out" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$CMAKE_PREFIX_PATH"
    cmake --build "$tool/out" --target install
done

# Both libraries must match the runtime ABI in the ISO.
cmake -S aquamarine -B aquamarine/out -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$CMAKE_PREFIX_PATH"
cmake --build aquamarine/out --target aquamarine

export GIT_TAG="v$(cat hyprland/VERSION)" GIT_DIRTY=dirty GIT_BRANCH=henge
cmake -S hyprland -B hyprland/out -DCMAKE_BUILD_TYPE=Release -DNO_HYPRPM=ON \
    -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DFETCHCONTENT_SOURCE_DIR_GLAZE="$PWD/glaze" \
    -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON '-DCMAKE_INSTALL_RPATH=$ORIGIN'
cmake --build hyprland/out --target Hyprland
dst=/usr/local/lib/henge/omarchy
install -d "$dst"
install -s -m755 hyprland/out/Hyprland "$dst/Hyprland"
cp -a aquamarine/out/libaquamarine.so* "$dst/"
strip --strip-unneeded "$dst"/libaquamarine.so.0.*
/usr/lib/ld-linux-aarch64.so.1 --list "$dst/Hyprland" | grep -F "$dst/libaquamarine.so"
