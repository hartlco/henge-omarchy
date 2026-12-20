// Run the actual Henge presenter against a file-backed UIO mapping. Only
// GL and the Hyprland damage type are stubbed. No Apple hardware is needed.
#include "../gpu/display.h"
#include <cassert>
#include <cstdio>
#include <vector>

struct CRegion {
    int x, y, w, h;
    bool empty() const { return w == 0 || h == 0; }
    CRegion getExtents() const { return *this; }
};
enum { GL_PACK_ALIGNMENT, GL_RGBA, GL_UNSIGNED_BYTE };
static std::vector<HengeDraw> transfers;
static volatile uint32_t *registers;
static int alignment;

static void glPixelStorei(int key, int value) {
    assert(key == GL_PACK_ALIGNMENT);
    alignment = value;
}

static void glReadPixels(uint32_t x, uint32_t y, uint32_t w, uint32_t h,
                         int type, int format, void *pixels) {
    assert(type == GL_RGBA && format == GL_UNSIGNED_BYTE && alignment == 4);
    const auto packet = static_cast<HengePacket *>(pixels) - 1;
    const auto draw = packet->draws[0];
    assert(packet->count == 1 && draw.x == x && draw.y == y && draw.w == w && draw.h == h);
    assert(draw.offset == sizeof(HengePacket) && h && w);
    assert(draw.offset + 4ULL * w * h <= HENGE_UPLOAD);
    assert(draw.flags == (OPAQUE | COPY_PIXEL | SWAP_RB) && draw.alpha == 255);
    if (!transfers.empty()) {
        // Every intermediate packet must upload without presenting.
        const auto prev = transfers.back();
        assert(registers[SUBMIT] == prev.offset + 4 * prev.w * prev.h);
        assert(y == prev.y + prev.h);
    }
    transfers.push_back(draw);
}

#include "../gpu/HengeOutput.hpp"

int main() {
    auto backing = std::tmpfile();
    assert(backing);
    int fd = fileno(backing);
    const auto page = sysconf(_SC_PAGESIZE);
    assert(ftruncate(fd, page + HENGE_UPLOAD) == 0);
    int wrong = dup(fd);
    try {
        Henge::Display invalid(wrong);
        assert(false);
    } catch (const std::runtime_error&) {
        assert(fcntl(wrong, F_GETFD) == -1);
    }
    const uint32_t magic = HENGE_MAGIC;
    assert(pwrite(fd, &magic, sizeof(magic), 0) == sizeof(magic));
    registers = henge_regs(fd);
    assert(registers);
    Henge::Display display(dup(fd));
    auto check = [&](uint32_t w, uint32_t h, CRegion damage, CRegion expected, size_t count) {
        transfers.clear();
        registers[SUBMIT] = 0;
        display.present(w, h, damage);
        assert(registers[OUTPUT] == ((w << 16) | h));
        assert(transfers.size() == count);
        if (!count) {
            assert(registers[SUBMIT] == 0);
            return;
        }
        assert(transfers.front().y == unsigned(expected.y));
        for (auto &t : transfers) {
            assert(t.x == unsigned(expected.x) && t.w == unsigned(expected.w));
        }
        auto last = transfers.back();
        assert(last.y + last.h == unsigned(expected.y + expected.h));
        assert(registers[SUBMIT] == (HENGE_PRESENT | (last.offset + 4 * last.w * last.h)));
    };
    check(1210, 834, {}, {0, 0, 1210, 834}, 1);
    check(1210, 834, {}, {}, 0);
    check(1210, 834, {-8, 44, 20, 50}, {0, 44, 12, 50}, 1);
    check(1210, 834, {1200, 825, 40, 30}, {1200, 825, 10, 9}, 1);
    check(1210, 834, {-300, -400, 40, 30}, {}, 0);
    check(2752, 2064, {0, 0, 1, 1}, {0, 0, 2752, 2064}, 3);
    check(2752, 2064, {16, 200, 2000, 1400}, {16, 200, 2000, 1400}, 2);
    check(2064, 2752, {}, {0, 0, 2064, 2752}, 3);
    check(4096, 2025, {}, {0, 0, 4096, 2025}, 4);
    assert(!henge_dimensions(4097, 320, 2));
    assert(!henge_dimensions(2048, 2048, 1));
    assert(!henge_dimensions(320, 319, 1));
    try {
        CRegion empty{};
        display.present(4096, 2026, empty);
        assert(false);
    } catch (const std::runtime_error&) {
        assert(registers[OUTPUT] == ((4096U << 16) | 2025));
    }
    munmap((void *)registers, page);
    std::fclose(backing);
    std::puts("Henge Metal packet and damage tests passed");
}
