/* fs_probe.c -- characterize which RISC-V user-mode instructions the real
 * Linux kernel permits.  Installs a SIGILL handler so a trapping instruction
 * is reported (ILLEGAL) instead of killing the process; we can then test every
 * primitive the attack needs in a single run.
 *
 * Build: riscv64-linux-gnu-gcc -O0 -static -march=rv64gc_zicbom -mabi=lp64d \
 *            attack/src/fs_probe.c -o attack/bin/fs_probe
 */
#include <stdio.h>
#include <signal.h>
#include <setjmp.h>
#include <string.h>

static sigjmp_buf jb;
static volatile int trapped;

static void sigill(int sig) { (void)sig; trapped = 1; siglongjmp(jb, 1); }

#define TRY(label, stmt)                                   \
    do {                                                   \
        trapped = 0;                                       \
        if (sigsetjmp(jb, 1) == 0) {                       \
            stmt;                                          \
            printf("  %-28s OK\n", label);                 \
        } else {                                           \
            printf("  %-28s ILLEGAL (SIGILL)\n", label);   \
        }                                                  \
        fflush(stdout);                                    \
    } while (0)

int main(void) {
    signal(SIGILL, sigill);
    unsigned long v = 0;
    char buf[128];
    memset(buf, 0, sizeof buf);
    void *p = buf + 64;

    printf("FS_PROBE: testing user-mode RISC-V primitives\n");
    fflush(stdout);

    TRY("rdcycle",   __asm__ volatile("rdcycle   %0" : "=r"(v)));
    TRY("rdtime",    __asm__ volatile("rdtime    %0" : "=r"(v)));
    TRY("rdinstret", __asm__ volatile("rdinstret %0" : "=r"(v)));
    TRY("csrr cycle(0xc00)", __asm__ volatile("csrr %0, 0xc00" : "=r"(v)));
    TRY("cbo.flush", __asm__ volatile("cbo.flush 0(%0)" :: "r"(p) : "memory"));
    TRY("cbo.clean", __asm__ volatile("cbo.clean 0(%0)" :: "r"(p) : "memory"));
    TRY("cbo.inval", __asm__ volatile("cbo.inval 0(%0)" :: "r"(p) : "memory"));

    printf("FS_PROBE: done (last rdcycle sample = %lu)\n", v);
    fflush(stdout);
    return 0;
}
