#ifndef AES_CORE_H
#define AES_CORE_H
#include <stdint.h>
void aes_gen_tables(void);
void aes_key_expand(const uint8_t key[16], uint32_t rk[44]);
void aes_encrypt(const uint8_t in[16], uint8_t out[16], const uint32_t rk[44]);
uint32_t *aes_te0_base(void);   /* base address of Te0 for the attacker to flush */
void aes_encrypt_mitigated(const uint8_t in[16], uint8_t out[16],const uint32_t rk[44]);
#endif
