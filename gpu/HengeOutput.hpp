// Hyprland's normal GLES path renders to a Zink texture on the Apple GPU.
// The guest has no DRM render node or DMA-BUF export. Read only the dirty
// area into Henge's UIO packet, then let Metal update its persistent texture.
#pragma once

#include <algorithm>
#include <atomic>
#include <stdexcept>
#include "display.h"

namespace Henge {
    static_assert(sizeof(HengePacket) == 8208);
    class Display {
        volatile uint32_t *regs;
        HengePacket *packet;
        uint32_t mode = 0;
      public:
        // Take ownership of fd. Tests use an ordinary, file-backed mapping.
        explicit Display(int fd = open("/dev/henge-metal", O_RDWR | O_CLOEXEC)) {
            if (fd < 0)
                throw std::runtime_error("Cannot open Henge Metal display");
            regs = henge_regs(fd);
            if (!regs) {
                close(fd);
                throw std::runtime_error("Incompatible Henge Metal display");
            }
            const auto page = sysconf(_SC_PAGESIZE);
            void *upload = mmap(nullptr, HENGE_UPLOAD, PROT_READ | PROT_WRITE, MAP_SHARED, fd, page);
            close(fd);
            if (upload == MAP_FAILED) {
                munmap((void *)regs, page);
                throw std::runtime_error("Cannot map Henge Metal upload buffer");
            }
            packet = static_cast<HengePacket *>(upload);
        }
        Display(const Display&) = delete;
        Display& operator=(const Display&) = delete;
        ~Display() {
            munmap(packet, HENGE_UPLOAD);
            munmap((void *)regs, sysconf(_SC_PAGESIZE));
        }

        void present(uint32_t width, uint32_t height, CRegion &damage) {
            if (!henge_dimensions(width, height, 2))
                throw std::runtime_error("Unsupported Henge output size");
            uint32_t next = (width << 16) | height;
            uint32_t x = 0, y = 0, right = width, bottom = height;
            if (next != mode) {
                regs[OUTPUT] = next;
                if (regs[OUTPUT] != next)
                    throw std::runtime_error("Henge rejected the output size");
                mode = next;
            } else {
                if (damage.empty())
                    return;
                const auto box = damage.getExtents();
                x = std::clamp<int>(box.x, 0, width);
                y = std::clamp<int>(box.y, 0, height);
                right = std::clamp<int>(box.x + box.w, 0, width);
                bottom = std::clamp<int>(box.y + box.h, 0, height);
                if (right <= x || bottom <= y)
                    return;
            }

            // Large Retina updates span packets. Present once, at the end.
            constexpr uint32_t offset = sizeof(HengePacket);
            const uint32_t w = right - x, rows = (HENGE_UPLOAD - offset) / (w * 4);
            glPixelStorei(GL_PACK_ALIGNMENT, 4);
            for (; y < bottom;) {
                const uint32_t h = std::min(bottom - y, rows);
                packet->count = 1;
                packet->draws[0] = {x, y, w, h, offset, OPAQUE | COPY_PIXEL | SWAP_RB, 0, 255};
                glReadPixels(x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, packet + 1);
                y += h;
                std::atomic_thread_fence(std::memory_order_release);
                regs[SUBMIT] = (offset + 4 * w * h) | (y == bottom ? HENGE_PRESENT : 0);
                std::atomic_thread_fence(std::memory_order_seq_cst);
            }
        }
    };
}
