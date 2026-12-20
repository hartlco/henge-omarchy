#!/bin/bash
# Run in a terminal in the booted guest, e.g. bash ~/Shared/guest.sh
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

henge-check
[[ $HENGE_OPENGL == 1 && $HENGE_VK_COPY == 1 && $HENGE_METAL == 1 ]]
for process in Hyprland quickshell; do
    active=false
    for pid in $(pgrep -u "$UID" -x "$process"); do
        if grep -Fq 'libhenge-vulkan.so' "/proc/$pid/maps" &&
            grep -Fq 'libEGL_henge.so' "/proc/$pid/maps"; then
            active=true
            break
        fi
    done
    if [[ $active != true ]]; then
        echo "$process does not have the Henge EGL and Vulkan drivers loaded." >&2
        exit 1
    fi
    echo "$process loaded Henge EGL and Vulkan."
done
pacman -Q folio herdr firefox
[[ $(omarchy-cmd-default-browser) == firefox.desktop ]]
[[ -z $(hyprctl configerrors) ]]
hyprctl -j monitors | jq -er '.[] | select(.name == "Henge-1") | "\(.width)x\(.height)"' > "$tmp/mode"
timeout 20 grim -o Henge-1 "$tmp/capture.png"
pixels=$(magick identify -format '%wx%h' "$tmp/capture.png")
[[ $pixels == "$(cat "$tmp/mode")" ]] || { echo "Unexpected screenshot size $pixels" >&2; exit 1; }
echo "Screen capture passed at $pixels."
timeout 45 vkcube --wsi wayland --c 100
echo "Wayland Vulkan presentation passed."

if [[ -r /dev/henge-video ]]; then
    henge-video --check
    ffmpeg -v error -f lavfi -i testsrc2=size=640x384:rate=25:duration=1 \
        -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$tmp/input.mp4"
    for codec in h264 hevc; do
        options=()
        if [[ $codec == hevc ]]; then options+=(--hevc); fi
        henge-video "${options[@]}" --height 192 "$tmp/input.mp4" "$tmp/$codec.mp4"
        ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,nb_frames \
            -of json "$tmp/$codec.mp4" | jq -e --arg codec "$codec" '.streams[0] |
            .codec_name == $codec and .width == 320 and .height == 192 and .nb_frames == "25"' >/dev/null
        ffmpeg -v error -xerror -i "$tmp/$codec.mp4" -f null -
        echo "Henge $codec transcode passed."
    done
else
    echo "Henge video device is absent. Skipping transcode."
fi
echo "Guest checks passed."
