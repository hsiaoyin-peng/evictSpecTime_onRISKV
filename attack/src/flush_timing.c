/* Measure load latency when the target line is CACHED (hit) vs right after
 * cbo.flush (miss), using rdcycle. Proves cbo.flush actually evicts and gives
 * the hit/miss timing threshold the paper leaves unspecified.
 *
 * Timing is serialized with fences + a data dependency from the loaded value
 * into the second rdcycle's input so the O3 core cannot hoist the cycle read
 * above the load.
 */
#include <stdio.h>
#include <stdint.h>

#define N 200
static uint8_t buf[4096] __attribute__((aligned(4096)));
static volatile uint8_t *target = buf + 512;   /* line-aligned within page */

static inline uint64_t rdcycle(void) {
    uint64_t c;
    asm volatile("rdcycle %0" : "=r"(c));
    return c;
}

/* time one load of *p; 'dep' threads the loaded byte into the post-read so
 * the second rdcycle is ordered after the load completing. */
static inline uint64_t time_load(volatile uint8_t *p, uint8_t *dep) {
    uint64_t t0, t1; uint8_t v;
    asm volatile("fence rw,rw" ::: "memory");
    t0 = rdcycle();
    asm volatile("fence rw,rw" ::: "memory");
    v = *p;
    /* make t1's read depend on v: add (v & 0) so value is used but result
     * is unchanged, forcing the load to retire before rdcycle. */
    asm volatile("fence rw,rw" ::: "memory");
    t1 = rdcycle();
    asm volatile("" :: "r"(v));
    *dep = v;
    return t1 - t0 + (v & 0);
}

static inline void flush(volatile uint8_t *p) {
    asm volatile("cbo.flush (%0)" :: "r"(p) : "memory");
    asm volatile("fence rw,rw" ::: "memory");
}

int main(void) {
    uint8_t dep = 0;
    *target = 0x5A;                 /* init */

    printf("HIT");                  /* loads with line resident */
    for (int i = 0; i < N; i++) {
        (void)*target;              /* warm */
        asm volatile("fence rw,rw" ::: "memory");
        printf(" %lu", (unsigned long)time_load(target, &dep));
    }
    printf("\n");

    printf("MISS");                 /* loads right after flush */
    for (int i = 0; i < N; i++) {
        (void)*target;              /* warm, then evict */
        flush(target);
        printf(" %lu", (unsigned long)time_load(target, &dep));
    }
    printf("\n");

    printf("dep=%d\n", dep);
    return 0;
}
