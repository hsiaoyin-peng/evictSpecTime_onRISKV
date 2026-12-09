/* Minimal gem5 SE-mode test: does the O3/Timing decoder execute cbo.flush,
 * or trap on it? Prints a marker before and after the flush so we can tell
 * from gem5 stdout whether we reached the instruction and survived it. */
#include <stdio.h>

static char target[64] __attribute__((aligned(64))) = {1};

int main(void) {
    volatile char sink;
    sink = target[0];                 /* touch line -> likely cached */
    printf("BEFORE_CBO\n");
    fflush(stdout);
    asm volatile("cbo.flush (%0)" :: "r"(target) : "memory");
    printf("AFTER_CBO sink=%d\n", (int)sink);
    fflush(stdout);
    return 0;
}
