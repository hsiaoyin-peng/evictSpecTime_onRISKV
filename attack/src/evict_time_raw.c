/* Like evict_time, but prints every per-trial timing sample so the host can
 * bootstrap success-rate vs. number-of-ciphertexts without re-running gem5.
 * argv: [target_line] [trials]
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
static const uint8_t KEY[16]={0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
int main(int argc,char**argv){
    int target_line=(argc>1)?atoi(argv[1]):0;
    int trials=(argc>2)?atoi(argv[2]):128;
    rng=0x12345678abcdefULL;
    aes_gen_tables(); uint32_t rk[44]; aes_key_expand(KEY,rk);
    uint8_t*te0=(uint8_t*)aes_te0_base();
    volatile void*tgt=te0+target_line*64;
    printf("RAW target_line=%d trials=%d k0=0x%02x\n",target_line,trials,KEY[0]);
    uint8_t pt[16],ct[16];
    for(int p0=0;p0<256;p0++){
        printf("%d",p0);
        for(int t=0;t<trials;t++){
            for(int i=1;i<16;i++) pt[i]=(uint8_t)xs();
            pt[0]=(uint8_t)p0;
            flush(tgt);
            asm volatile("fence rw,rw":::"memory");
            uint64_t c0=rdcycle(); asm volatile("fence rw,rw":::"memory");
            aes_encrypt(pt,ct,rk);
            asm volatile("fence rw,rw":::"memory");
            uint64_t c1=rdcycle();
            printf(" %llu",(unsigned long long)((c1-c0)+(ct[0]&0)));
        }
        printf("\n");
    }
    printf("DONE\n"); return 0;
}
