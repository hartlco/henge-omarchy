# Omarchy for Henge

An experimental ARM64 image builder for [Henge](https://github.com/hartlco/Henge).
It takes the [official Omarchy ARM64 ISO](https://github.com/omacom/omarchy/releases/tag/v4.6.3)
and produces a bootable Henge guest with Hyprland, Quickshell, Henge Helper
and a Metal graphics path. It runs independently of the Henge checkout.

**Host compatibility** — Henge boots a Linux kernel and a raw ext4 volume
directly. The ISO is a build input. In Henge for iPad, choose
**Machines → Omarchy** and download or import the ZIP that matches the
app's pinned manifest. Use henge-ngx build 272 for this 4.6.3 image.
Starting with build 254, Henge offers macOS and
Omarchy. It keeps existing Omarchy disks in `Application Support/Omarchy`
and leaves older standalone Arch disks untouched.

## Build

Use an ARM64 Linux machine or an Apple Silicon Mac with an ARM64 Docker
engine. Install Python 3.9 or later, curl and Docker. The tests also need
Make, Bash and a C++17 compiler. Allow about 6 GiB for downloads, additional
space for the output and at least 40 GiB of free space in Docker. Four
parallel build jobs work with an 8 GiB Docker VM. Lower the job count on
smaller hosts.

```sh
make test
python3 build.py --jobs 4
make verify
```

The first build downloads the inputs in [sources.json](sources.json), checks
their SHA-256 digests and builds a Debian tools image. Assembly runs offline in
a disposable Linux volume. It needs no privileged container, loop devices,
host VM disks, GitHub credentials or Henge checkout. The build does not
publish anything.

| Local output | Contents |
| --- | --- |
| `build/out/Henge-Omarchy-ARM.zip` | `Image`, `henge.dtb` and `arch.hvsparse.xz` |
| `build/out/installer.json` | Archive byte count and SHA-256, with an optional download URL |
| `build/out/packages.txt` | Installed pacman package names and versions |

Use `make fetch` to fill or check the download cache on its own. After a
full build, `python3 build.py --offline` reuses that cache and the local
`henge-omarchy:builder` image. It still checks the hashes. To prepare a
manifest for a release, pass `--url` with the direct HTTPS asset URL ending
in `/Henge-Omarchy-ARM.zip`. Publish the exact matching ZIP if you use that
manifest. Disk metadata can change between builds.

## In the guest

Henge Helper starts at the top of the desktop. It provides the Shared
folder, screenshots, clipboard actions, CPU and memory information, and
confirmed shutdown. Henge supplies the Omarchy helper at boot. Omarchy's
own bar is at the bottom.

| Action | Shortcut or command |
| --- | --- |
| Open the Omarchy menu | Super + Space |
| Browse apps | Super + Alt + Space |
| Open Foot | Super + Enter |
| Open Folio | Super + Shift + F |
| Open the default browser | Super + Shift + B |
| Check the display, desktop, helper and GPU | `henge-check` |
| Check Henge video acceleration | `henge-video --check` |
| Run a single incompatible GL application in software | `henge-software command` |

The installer contains an 8 GiB filesystem. Henge build 271 and later grow it
to 64 GiB on a sparse disk at startup. The installation keeps Omarchy's
theme system, shell, core shortcuts and a selection of applications. See
[guest/packages.txt](guest/packages.txt) for the selection. Firefox opens web
shortcuts in ordinary windows. Optional hardware tools, bundled development
environments and some upstream apps are omitted.

The local console auto-logs in as `arch` with passwordless sudo, as in Henge's
Arch image. There is no shared preset password. Idle locking and suspend are
off. Treat the guest as a local, single-user machine. Henge exposes the
attached host share at `~/Shared`. Choose a folder you want the guest to
access. The machine ID and package keyring are generated on first boot.

## Graphics

The builder compiles private copies of Hyprland and Aquamarine against the
matching Omarchy libraries. The compositor opens the local input seat and
a single `Henge-1` output. An interrupt-driven watcher follows Henge's
viewport, orientation and 1× or 2× scale.

The compositor and Qt Quick shell render using OpenGL ES through Zink,
Henge Vulkan and MoltenVK on the Apple GPU. The compositor checks for the
Henge Metal renderer during startup. Applications can use the same GPU
through Vulkan, OpenGL and OpenGL ES. Applications still decide which
rendering APIs to use. Henge's `henge-video` tool uses the Henge video
device for supported FFmpeg operations. Hardware decoding, scaling and
encoding are checked separately. For example, an encoder-only host can
use FFmpeg to decode, Metal to scale and VideoToolbox to encode. If an
encoder-only host advertises HEVC but returns an unreadable test frame,
the converter uses x265. It validates the first frame before saving.

There is no guest DRM render node for this path. Wayland clients exchange
ordinary buffers. The compositor reads back the damaged rectangle and
submits it to the host's Metal display in bounded packets. Copies and CPU
work remain, especially during full-screen movement. The output is 8-bit
SDR. Blur, shadows and compositor animations are disabled to fit the GPU
budget. The wallpaper uses logical resolution and full-screen Omarchy
overlays use up to 1.5×. Applications and both bars retain the selected
display scale.

If the GPU probe fails or the compositor exits with an error, the session
can use Henge's labwc recovery desktop. For manual recovery, create
`~/.config/henge-recovery` and reboot. Remove it and reboot to retry
Omarchy. See `~/desktop.log` for the session log.

## Updating an existing guest

Back up important work outside the guest. Run `omarchy update` in a terminal.
The guest uses Omarchy's stable ARM64 packages. The ISO pin below only affects
new installations. If the updater needs 10 GiB free, start the guest in Henge
build 271 or later and check `df -h /`. Check free space on the iPad as well.

The image leaves Omarchy's shell and web launcher unchanged. Starting with
build 272, Henge applies its iPad changes to copies in RAM and releases
the originals for pacman during updates. Two Henge pacman hooks in
`/etc/pacman.d/hooks` handle that handoff. They do nothing without the overlay.
If a local edit or an upstream change prevents a clean patch, Henge leaves
the installed files in use. The private compositor still depends on compatible
Hyprland and Aquamarine libraries. Check the desktop after an upgrade.

## Updating the installer

1. Run `make upstream` to compare the pinned ISO with the latest stable
   Omarchy release. The check compares the GitHub release checksum with the
   ISO server's checksum file.
2. Run `python3 -m builder.upstream --update` to change the ISO pin.
   Review the diff. This command only changes the Omarchy entry.
3. Match the Hyprland and Aquamarine source pins to the new ISO packages.
   Review the patches and refresh checksums when a dependency changes.
   The builder rejects incompatible compositor versions, patch failures,
   missing dependencies and invalid filesystems.
4. Build and verify a fresh image. Test it with a new machine directory
   before changing the host manifest. Also check the overlay on a disk
   upgraded from the previous release, including a reboot and `henge-check`.

The [Henge ARM image](https://github.com/hartlco/Henge/releases/tag/arch-1.0.0-2)
supplies the matching kernel, device tree, helper, GPU and video drivers,
and recovery desktop integration. Keep those components together when
updating the Henge pin. The app supplies its matching display overlay at boot.

## Verification

Run `make test` on the host. This exercises the installer format, sparse
disk integrity, package selection, release pins and the Metal display packet
writer, including clipped damage and multi-packet Retina frames.

After a build, `make verify` reopens the finished ZIP in a fresh, offline
Docker volume. It checks the manifest, sparse disk, ext4 filesystem and
installed package list. It verifies the desktop files against the Omarchy
package checksums. It compares the kernel, device tree, Henge Helper
and graphics and video drivers with the pinned Henge image. It needs the
builder image and cached Henge ZIP and leaves the output untouched.

On macOS, test the ZIP with the Swift installer from the current Henge
checkout. Run these commands from the builder repository.

```sh
make -C /path/to/Henge build/test_arch_installer
tests/import.sh /path/to/Henge/build/test_arch_installer
```

The test imports into a disposable directory. It checks for the kernel,
device tree and 8 GiB disk in `Omarchy` and fails if the installer creates
the retired `ArchLinux` directory.

Boot a fresh copy. Copy [tests/guest.sh](tests/guest.sh) into the attached
share and run `bash ~/Shared/guest.sh` in a guest terminal. This checks the
drivers loaded by Hyprland and Quickshell, GPU shader results, screen
capture, Wayland Vulkan presentation and, when the video device is
present, H.264 and HEVC transcodes.

Open [tests/webgl.html](tests/webgl.html) in guest Firefox from the share.
It renders a gradient and checks nine pixels after every resize. Rotate
the display with the launcher open, close it and check that Firefox
still shows a passing result. Firefox may report “Generic Renderer” to
web pages. Use `henge-check` in a terminal to see the actual Metal device.
Try Shared folder access, clipboard and shutdown from Henge Helper. On
the second boot, check that the machine ID is unchanged and that
`/var/lib/henge/keyring-ready` exists.

## Licensing

Builder code is distributed under [GPL-2.0](LICENSE). Upstream modifications
retain their original licenses. See [licenses](licenses/) for the Hyprland,
Aquamarine and Omarchy notices. The generated system includes third-party
packages with their own licenses. The public source tree contains build
instructions and patches. Downloaded images and generated binaries stay
under the ignored `build/` directory.
