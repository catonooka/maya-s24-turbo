// bw.c: a STREAM-like triad/copy bandwidth test (OpenMP).  usage: bw [MB_PER_ARRAY] [seconds]
// The 3955WX has 8 DDR4-3200 channels (204 GB/s on paper); the engine's CPU lane reads 147 GB of experts at ~70 GB/s.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <omp.h>
#include <sys/mman.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }

int main(int argc, char **argv) {
    size_t mb = argc > 1 ? atol(argv[1]) : 512, n = mb * 1024 * 1024 / sizeof(double);
    double secs = argc > 2 ? atof(argv[2]) : 3.0;
    size_t bytes = n * sizeof(double);
    double *a = aligned_alloc(2 << 20, bytes), *b = aligned_alloc(2 << 20, bytes), *c = aligned_alloc(2 << 20, bytes);
    if (getenv("THP")) { madvise(a, bytes, MADV_HUGEPAGE); madvise(b, bytes, MADV_HUGEPAGE); madvise(c, bytes, MADV_HUGEPAGE); }
    if (!a || !b || !c) return 2;
    for (size_t i = 0; i < n; i++) a[i] = 1.5, b[i] = 2.5, c[i] = 0.0;
    setvbuf(stdout, NULL, _IOLBF, 0);
    const char *what[] = {"copy (read+write)", "scale (read+write)", "triad (2 read+write)", "sum (read only)"};
    for (int k = 0; k < 4; k++) {
        double t0 = now(), best = 0, dt; long it = 0; double acc = 0;
        do {
            if (k == 0) {
#pragma omp parallel for schedule(static)
                for (size_t i = 0; i < n; i++) c[i] = a[i];
                dt = 2.0 * n * 8;
            } else if (k == 1) {
#pragma omp parallel for schedule(static)
                for (size_t i = 0; i < n; i++) b[i] = 3.0 * a[i];
                dt = 2.0 * n * 8;
            } else if (k == 2) {
#pragma omp parallel for schedule(static)
                for (size_t i = 0; i < n; i++) c[i] = a[i] + 3.0 * b[i];
                dt = 3.0 * n * 8;
            } else {
#pragma omp parallel for schedule(static) reduction(+:acc)
                for (size_t i = 0; i < n; i++) acc += a[i];
                dt = 1.0 * n * 8;
            }
            it++;
            double el = now() - t0, gbs = dt / el / 1e9 * it;
            if (gbs > best) best = gbs;
            dt = 0;  // (the per-iteration bytes are counted above through it)
        } while (now() - t0 < secs);
        (void)acc;
        printf("%-22s %7.1f GB/s  (%ld passes of %zu MB, %d threads)\n", what[k], best, it, mb, omp_get_max_threads());
    }
    return 0;
}
