/* fs_flush_rdtime.c -- measure cache HIT vs flushed-MISS load latency in FS
 * mode using rdtime (the only user-accessible timer; ~10ns/tick at 100MHz).
 * Determines whether rdtime resolution is enough to see the eviction signal
 * under an O3 core.  Prints a small histogram summary.
 *
 * Build: riscv64-linux-gnu-gcc -O2 -static -march=rv64gc_zicbom -mabi=lp64d \
 *            attack/src/fs_flush_rdtime.c -o attack/bin/fs_flush_rdtime
 */
#include <stdio.h>

static inline unsigned long rdtime(void) {
    unsigned long t;
    __asm__ volatile("rdtime %0" : "=r"(t));
    return t;
}

#define N 256
static volatile unsigned char buf[4096] __attribute__((aligned(4096)));

int main(void) {
    volatile unsigned char *p = &buf[1024]; /* one line */
    unsigned long hit[N], miss[N], ovh[N];
    unsigned char sink = 0;

    for (int i = 0; i < N; i++) {
        unsigned long a, b;

        /* timer overhead: two back-to-back rdtime */
        a = rdtime(); b = rdtime(); ovh[i] = b - a;

        /* HIT: prime then time a load */
        sink ^= *p;
        a = rdtime(); sink ^= *p; b = rdtime(); hit[i] = b - a;

        /* MISS: flush then time the load */
        __asm__ volatile("cbo.flush 0(%0)" :: "r"(p) : "memory");
        a = rdtime(); sink ^= *p; b = rdtime(); miss[i] = b - a;
    }

    /* summarize: mean and simple distribution */
    unsigned long so = 0, sh = 0, sm = 0;
    unsigned long hmax = 0, mmax = 0;
    for (int i = 0; i < N; i++) {
        so += ovh[i]; sh += hit[i]; sm += miss[i];
        if (hit[i] > hmax) hmax = hit[i];
        if (miss[i] > mmax) mmax = miss[i];
    }
    printf("FS_RDTIME: N=%d  (ticks; timer ~10ns each)\n", N);
    printf("  rdtime overhead: mean=%lu.%02lu\n", so / N, (so * 100 / N) % 100);
    printf("  HIT  load dt:    mean=%lu.%02lu  max=%lu\n",
           sh / N, (sh * 100 / N) % 100, hmax);
    printf("  MISS load dt:    mean=%lu.%02lu  max=%lu\n",
           sm / N, (sm * 100 / N) % 100, mmax);
    printf("  signal (MISS-HIT) mean ticks = %ld\n",
           (long)(sm / N) - (long)(sh / N));
    printf("FS_RDTIME: done (sink=%u)\n", sink);
    return 0;
}
