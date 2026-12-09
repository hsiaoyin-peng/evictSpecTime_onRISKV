# Evict+Spec+Time on RISC-V — gem5 Reproduction

A gem5-based reproduction and microarchitectural analysis of the cache-timing
attack from **Khan et al., "Evict+Spec+Time on RISC-V: Gem5-Based Implementation
and Microarchitectural Analysis," DSD 2025.**

The attack recovers an AES-128 T-table key via cache-timing side channels on a
RISC-V out-of-order core, using the Zicbom `cbo.flush` instruction for cache-line
eviction and `rdcycle` for timing.

## Repository layout

```
attack/
  src/        attack + victim C sources (cross-compiled to RISC-V)
  gem5cfg/    gem5 configuration scripts (SE-mode O3, Table I caches)
  results/    experimental data (timing histograms, stats, JSON for charts)
  report/     published visual report (index.html)
resource/
  *.md        paper study notes & reproduction guide
  *.pdf       the paper (NOT committed — see note below)
```

> **gem5 itself is not vendored here** (it is a multi-GB upstream tree with its
> own git history). See *Prerequisites*.

## Prerequisites

- **gem5** v26.0.0.0 (develop branch, commit `9d36889`), built for RISC-V:
  ```bash
  git clone https://github.com/gem5/gem5.git
  cd gem5 && git checkout 9d36889
  scons build/RISCV/gem5.opt -j<N>
  ```
- **RISC-V cross-toolchain** (Ubuntu): `sudo apt install gcc-riscv64-linux-gnu`
  (GCC 13.3; confirmed to assemble `cbo.flush` with `-march=rv64gc_zicbom`).

## Build the attack/victim binaries

```bash
RV=riscv64-linux-gnu-gcc
FLAGS="-O2 -static -march=rv64gc_zicbom -mabi=lp64d"

$RV $FLAGS attack/src/zicbom_test.c   -o attack/bin/zicbom_test
$RV $FLAGS attack/src/flush_timing.c  -o attack/bin/flush_timing
$RV $FLAGS attack/src/evict_time.c  attack/src/aes_core.c -o attack/bin/evict_time
$RV $FLAGS attack/src/benign.c      attack/src/aes_core.c -o attack/bin/benign
$RV $FLAGS attack/src/est_raw.c     attack/src/aes_core.c -o attack/bin/est_raw
# (evict_time_raw.c, evict_spec_time*.c, aes_ttable.c similarly)
```

## Run (syscall-emulation mode)

```bash
GEM5=path/to/gem5/build/RISCV/gem5.opt

# prove cbo.flush executes, measure hit/miss timing
$GEM5 attack/gem5cfg/se_o3.py attack/bin/flush_timing

# Evict+Time key-nibble recovery (target_line, trials)
$GEM5 attack/gem5cfg/se_o3.py attack/bin/evict_time 0 32

# tunable microarch config (expose ROB/IQ/LQ/SQ)
$GEM5 attack/gem5cfg/se_o3_tunable.py --cmd=attack/bin/evict_time \
      --opt="0 32" --rob=192 --iq=64 --lq=32 --sq=32
```

## Status / findings

- `cbo.flush` executes in gem5 SE mode under O3 (no trap); eviction confirmed
  (HIT ≈ 23 cyc, MISS ≈ 57 cyc; threshold ≈ 40).
- AES-128 T-table victim passes the FIPS-197 known-answer test.
- Evict+Time baseline recovers the correct key nibble.
- The paper's ~10× data-efficiency gain of Evict+Spec+Time does **not** reproduce
  in deterministic single-thread SE mode (documented limitation); the faithful
  path requires full-system mode with real cross-context contention and system
  noise. (In progress.)

See `attack/report/index.html` for the visual report and `resource/` for the
detailed study notes.

## Note on the paper PDF

`resource/*.pdf` is the copyrighted published paper and is **git-ignored** by
default. Do not redistribute it unless you have the right to. The study-notes
`.md` is original work and is included.
