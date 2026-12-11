/* fs_perf_probe.c -- test whether rdcycle becomes legal in user mode once we
 * open+mmap a perf_event cycle counter (the RISC-V 6.x user-access model).
 *
 * Phase 1: rdcycle before any perf event  (expected ILLEGAL).
 * Phase 2: perf_event_open(CPU_CYCLES) + mmap, inspect cap_user_rdpmc, then
 *          rdcycle again  (hoped-for OK).  Also read the counter via read().
 *
 * Build: riscv64-linux-gnu-gcc -O0 -static -march=rv64gc_zicbom -mabi=lp64d \
 *            attack/src/fs_perf_probe.c -o attack/bin/fs_perf_probe
 */
#include <stdio.h>
#include <signal.h>
#include <setjmp.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <linux/perf_event.h>

static sigjmp_buf jb;
static volatile int trapped;
static void sigill(int s) { (void)s; trapped = 1; siglongjmp(jb, 1); }

static unsigned long try_rdcycle(int *ok) {
    unsigned long v = 0;
    if (sigsetjmp(jb, 1) == 0) {
        __asm__ volatile("rdcycle %0" : "=r"(v));
        *ok = 1;
    } else {
        *ok = 0;
    }
    return v;
}

int main(void) {
    signal(SIGILL, sigill);
    int ok;
    unsigned long v;

    printf("FS_PERF_PROBE: start\n");
    v = try_rdcycle(&ok);
    printf("  phase1 rdcycle (no perf event): %s\n", ok ? "OK" : "ILLEGAL");
    fflush(stdout);

    struct perf_event_attr pe;
    memset(&pe, 0, sizeof(pe));
    pe.type = PERF_TYPE_HARDWARE;
    pe.size = sizeof(pe);
    pe.config = PERF_COUNT_HW_CPU_CYCLES;
    pe.disabled = 0;
    pe.exclude_kernel = 1;
    pe.exclude_hv = 1;

    long fd = syscall(__NR_perf_event_open, &pe, 0, -1, -1, 0);
    if (fd < 0) {
        printf("  perf_event_open FAILED (errno=%d); cannot enable rdcycle\n", errno);
        printf("FS_PERF_PROBE: done\n");
        return 0;
    }
    printf("  perf_event_open OK (fd=%ld)\n", fd);

    long pgsz = sysconf(_SC_PAGESIZE);
    void *mm = mmap(NULL, pgsz, PROT_READ, MAP_SHARED, fd, 0);
    if (mm == MAP_FAILED) {
        printf("  mmap FAILED\n");
    } else {
        struct perf_event_mmap_page *pc = (struct perf_event_mmap_page *)mm;
        printf("  mmap OK: cap_user_rdpmc=%u cap_user_time=%u index=%u\n",
               pc->cap_user_rdpmc, pc->cap_user_time, pc->index);
    }
    fflush(stdout);

    v = try_rdcycle(&ok);
    printf("  phase2 rdcycle (perf mapped): %s  sample=%lu\n",
           ok ? "OK" : "ILLEGAL", v);

    long long cnt = 0;
    if (read((int)fd, &cnt, sizeof(cnt)) == sizeof(cnt))
        printf("  read() counter = %lld cycles\n", cnt);

    printf("FS_PERF_PROBE: done\n");
    fflush(stdout);
    return 0;
}
