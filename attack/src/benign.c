/* Evict+Time baseline on AES-128 first round (byte 0 -> Te0).
 *
 * For each value of plaintext byte p[0] (0..255), average the total AES
 * encryption time over TRIALS random fillings of the other 15 bytes, while
 * a fixed target Te0 cache line is flushed (cbo.flush) before every call.
 *
 * Expectation: the 16 values of p[0] for which (p[0]^k[0]) lands in the
 * flushed line should show a timing bias -> reveals the high nibble of k[0].
 * On a pure O3 core the bias may be weak (OoO hides the miss); that weakness
 * is exactly what the later Spec/contention step amplifies.
 *
 * argv: [target_line (0..15)] [trials]
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "aes_core.h"

static inline uint64_t rdcycle(void){ uint64_t c; asm volatile("rdcycle %0":"=r"(c)); return c; }
static inline void flush(volatile void*p){
    asm volatile("cbo.flush (%0)"::"r"(p):"memory");
    asm volatile("fence rw,rw":::"memory");
}

static uint64_t rng;
static inline uint64_t xs(void){ rng^=rng<<13; rng^=rng>>7; rng^=rng<<17; return rng; }

/* the known test key; k[0]=0x00 so the true answer is high-nibble(k0)=0x0 */
static const uint8_t KEY[16]={0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,
                              0x08,0x09,0x0a,0x0b,0x0c,0x0d,0x0e,0x0f};

int main(int argc,char**argv){
    int target_line = (argc>1)? atoi(argv[1]) : 0;
    int trials      = (argc>2)? atoi(argv[2]) : 32;
    rng = 0x12345678abcdefULL;

    aes_gen_tables();
    uint32_t rk[44]; aes_key_expand(KEY,rk);
    uint8_t *te0 = (uint8_t*)aes_te0_base();
    volatile void *tgt = te0 + target_line*64;   /* flushed line */

    printf("BENIGN_RUN target_line=%d trials=%d k0=0x%02x\n",
           target_line,trials,KEY[0]);

    uint8_t pt[16],ct[16];
    for(int p0=0;p0<256;p0++){
        uint64_t acc=0;
        for(int t=0;t<trials;t++){
            for(int i=1;i<16;i++) pt[i]=(uint8_t)xs();
            pt[0]=(uint8_t)p0;
            /* benign: no eviction */
            asm volatile("fence rw,rw":::"memory");
            uint64_t c0=rdcycle();
            asm volatile("fence rw,rw":::"memory");
            aes_encrypt(pt,ct,rk);
            asm volatile("fence rw,rw":::"memory");
            uint64_t c1=rdcycle();
            acc += (c1-c0) + (ct[0]&0);   /* keep ct live */
        }
        printf("%d %llu\n", p0, (unsigned long long)(acc/trials));
    }
    printf("DONE\n");
    return 0;
}
