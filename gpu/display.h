/* Henge's Linux display ABI. Match host devices/wayland_metal.m.
 * All register offsets below are expressed in 32-bit words. */
#pragma once
#include <fcntl.h>
#include <stdint.h>
#include <sys/mman.h>
#include <unistd.h>

#define HENGE_MAGIC 0x484d0001u
#define HENGE_PRESENT (1u << 31)
#define HENGE_RETINA (1u << 31)
#define HENGE_UPLOAD (8u << 20)
enum { SUBMIT = 0, VIEWPORT = 12, OUTPUT = 13, SCALED_VIEWPORT = 14 };
enum { OPAQUE = 2, COPY_PIXEL = 4, SWAP_RB = 8 };

struct HengeDraw {
    uint32_t x, y, w, h, offset, flags, color, alpha;
};
struct HengePacket {
    uint32_t count, reserved[3];
    struct HengeDraw draws[256];
};

static inline volatile uint32_t *henge_regs(int fd) {
    void *p = mmap(NULL, sysconf(_SC_PAGESIZE), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED)
        return NULL;
    volatile uint32_t *regs = (volatile uint32_t *)p;
    if (regs[SUBMIT] == HENGE_MAGIC)
        return regs;
    munmap(p, sysconf(_SC_PAGESIZE));
    return NULL;
}

static inline int henge_dimensions(uint32_t w, uint32_t h, uint32_t scale) {
    return w >= 320 && h >= 320 && w <= 2048 * scale && h <= 2048 * scale &&
           w * h <= 1920 * 1080 * scale * scale;
}
