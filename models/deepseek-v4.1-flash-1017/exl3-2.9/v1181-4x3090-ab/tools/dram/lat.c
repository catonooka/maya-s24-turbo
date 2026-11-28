// lat.c: pointer-chase memory latency (ns a hop).  usage: lat [MB] [threads]
// One random permutation of a MB-sized array a thread, each thread its own chain: the DRAM's unloaded latency
// (Zen 3 DDR4-3200 at FCLK 1600 1:1 reads ~85-95 ns; FCLK 1200 / 2:1 ~105-120 ns).
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <omp.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }

static uint64_t rng(uint64_t *s) { *s ^= *s << 13; *s ^= *s >> 7; *s ^= *s << 17; return *s; }

int main(int argc, char **argv) {
    size_t mb = argc > 1 ? atol(argv[1]) : 256, nt = argc > 2 ? atol(argv[2]) : 1;
    size_t n = mb * 1024 * 1024 / 8;                 // entries a chain
    uint64_t **idx = malloc(nt * sizeof(uint64_t *));
    for (size_t t = 0; t < nt; t++) {
        idx[t] = malloc(n * 8);
        uint64_t s = 0x9E3779B97F4A7C15ull ^ (t + 1);
        for (size_t i = 0; i < n; i++) idx[t][i] = i;
        for (size_t i = n - 1; i > 0; i--) {         // Fisher-Yates: a permutation = one chain over the array
            size_t j = rng(&s) % (i + 1);
            uint64_t tmp = idx[t][i]; idx[t][i] = idx[t][j]; idx[t][j] = tmp;
        }
    }
    size_t hops = n * 4;
    uint64_t *sum = malloc(nt * 8);
    double best = 1e9;
    for (int rep = 0; rep < 3; rep++) {
        double t0 = now();
#pragma omp parallel for num_threads((int)nt) schedule(static)
        for (size_t t = 0; t < nt; t++) {
            uint64_t p = 0;
            for (size_t i = 0; i < hops; i++) p = idx[t][p];
            if (p == 0xdeadbeefcafef00dull) fprintf(stderr, "x");   // keeps the chain observable
            sum[t] = p;
        }
        double ns = (now() - t0) / hops * 1e9;
        if (ns < best) best = ns;
    }
    printf("%zu MB a chain, %zu threads: %.1f ns a hop (single-thread figure when 1); ends %llx\n", mb, nt, best, (unsigned long long)sum[0]);
    return 0;
}
