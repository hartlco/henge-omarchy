/* Translate Henge's UIO resize interrupt to a Hyprland monitor rule.
 * With no changes the watcher sleeps in poll(), including at 2x scale. */
#include "display.h"
#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/pidfd.h>
#include <string.h>

int main(int argc, char **argv) {
    const int watch = argc == 2 && !strcmp(argv[1], "--watch");
    if (argc != 1 && !watch)
        return 2;
    int fd = open("/dev/henge-metal", O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return 1;
    volatile uint32_t *regs = henge_regs(fd);
    if (!regs)
        return 1;
    // Stop reading resize events as soon as the compositor exits. A stale
    // watcher must not steal UIO interrupts from a recovery session.
    struct pollfd fds[2] = {{.fd = fd, .events = POLLIN}, {.fd = -1, .events = POLLIN}};
    if (watch) {
        const char *pid = getenv("HENGE_COMPOSITOR_PID");
        if (!pid)
            return 2;
        char *end;
        long value = strtol(pid, &end, 10);
        if (*end || value <= 1 || value > INT_MAX)
            return 2;
        fds[1].fd = pidfd_open((pid_t)value, 0);
        if (fds[1].fd == -1)
            return 1;
    }
    uint32_t last = 0;
    for (;;) {
        int reg = SCALED_VIEWPORT;
        uint32_t mode = regs[reg];
        if (!mode) {
            reg = VIEWPORT;
            mode = regs[reg];
        }
        uint32_t width = (mode & ~HENGE_RETINA) >> 16;
        uint32_t height = mode & 65535;
        uint32_t scale = mode & HENGE_RETINA ? 2 : 1;
        if (!henge_dimensions(width, height, 1))
            return 1;
        if (mode != last) {
            printf("%u %u %u\n", width * scale, height * scale, scale);
            if (fflush(stdout))
                return 1;
            last = mode;
        }
        if (!watch)
            return 0;
        // A newer viewport written since our read keeps the interrupt high.
        regs[reg] = mode;
        uint32_t enable = 1, events;
        if (write(fd, &enable, sizeof enable) != sizeof enable)
            return 1;
        int ready;
        do {
            ready = poll(fds, 2, -1);
        } while (ready < 0 && errno == EINTR);
        if (ready < 0)
            return 1;
        if (fds[1].revents)
            return 0;
        if (!(fds[0].revents & POLLIN))
            return 1;
        ssize_t n;
        do {
            n = read(fd, &events, sizeof events);
        } while (n < 0 && errno == EINTR);
        if (n != sizeof events)
            return 1;
    }
}
