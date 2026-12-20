// Private Aquamarine allocator. The matching Hyprland renderer allocates
// the actual texture for each slot on Metal. These are never DMA-BUFs.
#pragma once

#include <aquamarine/backend/Backend.hpp>

namespace Aquamarine {
    using Hyprutils::Memory::CSharedPointer;
    using Hyprutils::Memory::CWeakPointer;

    class CHengeBuffer final : public IBuffer {
      public:
        explicit CHengeBuffer(const SAllocatorBufferParams& params) : format(params.format) {
            size = params.size;
            if (format == DRM_FORMAT_INVALID)
                format = DRM_FORMAT_XRGB8888;
        }
        ~CHengeBuffer() override { events.destroy.emit(); }
        eBufferCapability caps() override { return BUFFER_CAPABILITY_NONE; }
        eBufferType type() override { return BUFFER_TYPE_MISC; }
        void update(const Hyprutils::Math::CRegion&) override {}
        bool isSynchronous() override { return true; }
        bool good() override {
            return size.x > 0 && size.y > 0 && size.x <= 4096 && size.y <= 4096 &&
                   size.x * size.y <= 4 * 1920 * 1080;
        }
        // Swapchain asks for the fourcc even for non-DMA buffers.
        SDMABUFAttrs dmabuf() override {
            return {.success = false, .size = size, .format = format, .planes = 0};
        }
      private:
        uint32_t format;
    };

    class CHengeAllocator final : public IAllocator {
      public:
        explicit CHengeAllocator(CWeakPointer<CBackend> owner) : backend(owner) {}
        CSharedPointer<IBuffer> acquire(const SAllocatorBufferParams& params, CSharedPointer<CSwapchain>) override {
            CSharedPointer<IBuffer> buf(new CHengeBuffer(params));
            if (!buf->good())
                return nullptr;
            return buf;
        }
        CSharedPointer<CBackend> getBackend() override { return backend.lock(); }
        int drmFD() override { return -1; }
        eAllocatorType type() override { return AQ_ALLOCATOR_TYPE_HENGE; }
      private:
        CWeakPointer<CBackend> backend;
    };
}
