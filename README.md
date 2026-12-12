# Evict+Spec+Time on RISC-V — gem5 Reproduction

A gem5-based reproduction and microarchitectural analysis of the cache-timing
attack from:

> **M. Khan, M. Mushtaq, R. Pacalet, L. Apvrille,**
> *"Evict+Spec+Time on RISC-V: Gem5-Based Implementation and Microarchitectural
> Analysis,"* 28th Euromicro Conference on Digital System Design (**DSD 2025**),
> Salerno, Italy. DOI [10.1109/DSD67783.2025.00045](https://doi.org/10.1109/DSD67783.2025.00045) ·
> open PDF: [HAL hal-05176064](https://hal-lirmm.ccsd.cnrs.fr/COMELEC/hal-05176064v1)

The attack recovers an AES-128 T-table key via cache-timing side channels on a
RISC-V out-of-order core, using the non-privileged Zicbom `cbo.flush` instruction
for cache-line eviction and `rdcycle` for timing. The paper itself is a *port +
analysis* of the x86 Evict+Spec+Time attack (Cheng et al., TCHES 2024); its new
contribution is doing it on RISC-V and using gem5's cycle-level simulation to
observe the microarchitectural mechanism.

---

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

---

## Paper reference: configuration, setup & methodology

### The attack in three steps (paper Fig. 1)

1. **Evict** — use `cbo.flush` to evict the targeted cache line so the victim's
   next access to it must miss.
2. **Spec** — deliberately flood out-of-order/speculative resources (reorder
   buffer, reservation stations) so the core *cannot* hide the cache-miss latency
   by overlapping it with other work. This is the key difference from classic
   Evict+Time.
3. **Time** — measure the victim's (AES) execution cycles with `rdcycle`. Fast =
   the miss was resolved early / line not accessed; slow = the miss propagated
   deep into the pipeline, meaning the target line *was* accessed.

Key recovery: monitor first-round line 0; `key_byte_MSB = plaintext_MSB XOR
monitored_line_index`, repeated across all four T-tables.

### gem5 configuration (paper Table I)

| Parameter       | Value                              |
| --------------- | ---------------------------------- |
| ISA             | RISC-V                             |
| CPU model       | **O3CPU** (out-of-order)           |
| L1 I/D-cache    | 32 KB each (split, private)        |
| L2 cache        | 256 KB (shared)                    |
| Cache line size | 64 bytes                           |
| Kernel          | `riscv-bootloader-vmlinux-5.10`    |

This cache configuration mirrors embedded RISC-V cores such as the SiFive
U54-MC, so cache-contention behavior stays close to real hardware. **O3CPU is
mandatory** — `TimingSimpleCPU` is in-order with no speculation and cannot create
the ROB/reservation-station contention the attack relies on.

### Toolchain & workflow (paper Fig. 3)

RISC-V GNU toolchain (cross-compile) + Linux image + gem5 **full-system** mode +
Python for statistical analysis. Workflow: prepare disk image → boot kernel → run
attack simulation → analyze microarchitectural components. Attack binaries are
compiled with `-march=rv64gc_zicbom` to enable the CBO cache-management
instructions, then placed into a modified Linux image.

### Analysis methodology

- **Key recovery:** Pearson correlation per key guess vs. number of ciphertexts
  (paper Fig. 4, 5).
- **Microarchitectural analysis:** compare gem5 stats for *benign* (no attack)
  vs. *attack* runs — L1/L2 misses, L2 tag accesses, ROB full/read/write, branch
  mispredictions, squashed instructions, IQ-full, memory-order violations,
  LQ-full.

### Paper's headline results

- **~10× ciphertext savings:** Evict+Spec+Time recovers the key with ~**500**
  ciphertexts vs. ~**5000** for classic Evict+Time (Fig. 4, 5).
- **Benign → attack microarchitectural deltas (paper Table II):**

  | Metric              | Benign  | Attack  | Δ       |
  | ------------------- | ------- | ------- | ------- |
  | L1 D-cache miss     | 19.4M   | 31.7M   | +63.5%  |
  | L1 I-cache miss     | 3.2M    | 11.7M   | +260%   |
  | L2 miss             | 6.0M    | 7.9M    | +32%    |
  | L2 tag access       | 413.6M  | 749.8M  | +81%    |
  | ROB full events     | 97.5K   | 2.8M    | +277900% (~2780×) |
  | ROB reads           | 609M    | 7.2B    | +1082%  |
  | ROB writes          | 581.6M  | 11.2B   | +1818%  |
  | Branch mispredict   | 2.7M    | 10.2M   | +285%   |
  | Squashed instr.     | 890K    | 9.4M    | +960%   |
  | IQ full events      | 3.4M    | 202.2M  | +5773%  |
  | Memory order viol.  | 220.7K  | 3.7M    | +1595%  |
  | LQ full events      | 2.6M    | 60.6M   | +2255%  |

- **Our result** (SE-mode Evict+Time, benign vs attack, 8192
  encryptions each, ROB=192). Absolute counts differ by orders of magnitude from
  the full-system paper runs.:

  | Metric              | Benign     | Attack     | Δ       |
  | ------------------- | ---------- | ---------- | ------- |
  | L1 D-cache miss     | 8,295      | 17,625     | +112%   |
  | L1 I-cache miss     | 708        | 673        | −5%     |
  | L2 miss             | 1,634      | 8,963      | +449%   |
  | L2 tag access       | 1,688      | 9,019      | +434%   |
  | ROB full events     | 1,134      | 229        | −80%    |
  | ROB reads           | 13,384,493 | 14,118,749 | +5%     |
  | ROB writes          | 21,420,378 | 21,451,880 | +0%     |
  | Branch mispredict   | 17,203     | 17,701     | +3%     |
  | Squashed instr.     | 9,888      | 1,894      | −81%    |
  | IQ full events      | 4,553      | 6,236      | +37%    |
  | Memory order viol.  | 18         | 26         | +44%    |
  | LQ full events      | 1,027      | 24,902     | +2324%  |

  **Interpretation.** The two groups split cleanly:
  - **Cache/load-pressure metrics agree in direction** — L1 D-cache miss, L2
    miss, L2 tag access, and LQ-full all rise sharply in both (ours even more
    steeply for L2/LQ), confirming the *Evict* + *Time* mechanism reproduces.
  - **The *Spec*-step signatures are absent in our run** — ROB-full, ROB
    reads/writes, branch mispredict, squashed instructions, and IQ-full *do not*
    rise (several fall). This is expected: our experiment 5 is **Evict+Time with
    no contention gadget**, so there is nothing driving ROB/IQ saturation or
    speculation squashes. Those rows are exactly the fingerprint the paper's
    *Spec* step adds, and reproducing them requires the contention gadget under
    real multi-context contention (FS mode, experiment 8) — see the negative
    result in *Findings*.

### FS-mode Table II — benign vs attack, cross-context + Spec gadget

This is the faithful run the SE table could not produce: full-system Ubuntu
24.04 on O3 + Table I caches, a **separate** attacker and victim on two cores,
shared T-tables, the attacker running the K=128 cross-core MSHR-contention
gadget (the *Spec* step) while the victim encrypts. Benign = same workload with
no flush and no gadget. Stats are the attack-window section only (`resetstats`
before the binary, `dumpstats` after). 400 trials each.

| Metric              | Paper benign → attack (Δ)      | Our FS benign → attack (Δ)            |
| ------------------- | ------------------------------ | ------------------------------------- |
| L1 D-cache miss     | 19.4M → 31.7M (+63%)           | 9,287,735 → 21,910,591 (+136%)        |
| L1 I-cache miss     | 3.2M → 11.7M (+266%)           | 90,041 → 99,880 (+11%)                |
| L2 miss             | 6.0M → 7.9M (+32%)             | 51,016 → 13,110,381 (257×)            |
| L2 tag access       | 413.6M → 749.8M (+81%)         | 12,760,780 → 449,025,431 (35×)        |
| ROB full events     | 97.5K → 2.8M (29×)             | 4,932 → 6,059 (+23%)                  |
| ROB reads           | 609.0M → 7.2B (12×)            | 465,929,499 → 839,048,956 (+80%)      |
| ROB writes          | 581.6M → 11.2B (19×)           | 709,319,245 → 1,194,204,659 (+68%)    |
| Branch mispredict   | 2.7M → 10.2M (+278%)           | 738,511 → 948,676 (+28%)              |
| Squashed instr.     | 890.0K → 9.4M (11×)            | 1,615,611 → 2,589,850 (+60%)          |
| IQ full events      | 3.4M → 202.2M (59×)            | 220,831 → 263,382 (+19%)              |
| Memory order viol.  | 220.7K → 3.7M (17×)            | 17,278 → 17,756 (+3%)                 |
| LQ full events      | 2.6M → 60.6M (23×)             | 1,249,205 → 17,072,379 (14×)          |

**Key difference from the SE table: every one of the 12 metrics now rises.**
With a real cross-core contention gadget, the *Spec*-step signatures that were
flat or negative in SE (ROB reads/writes +80%/+68%, squashed +60%, branch
mispredict +28%, IQ-full +19%, ROB-full +23%) all move in the paper's direction.
The cache/load-pressure group rises even more steeply than the paper (L2 miss
257×, L2 tag 35×, LQ-full 14×). The magnitudes are smaller than the paper's for
the speculation counters — our gadget is shorter and the run is 400 trials, not
the paper's full campaign — but the **direction matches on all 12**, which the
single-context SE run could not achieve.

### Comparison figures (paper Fig. 6–17 equivalents)

Each metric's attack count normalized to its own benign baseline (benign = 1.0,
log scale), paper vs our FS data side by side. The gray bar is always 1.0
(benign); the orange bar is the attack multiplier.

| L1 D-cache miss | L1 I-cache miss | L2 miss |
| :---: | :---: | :---: |
| ![L1 D-cache miss](attack/report/figs/fig06_l1d_miss.png) | ![L1 I-cache miss](attack/report/figs/fig07_l1i_miss.png) | ![L2 miss](attack/report/figs/fig08_l2_miss.png) |
| **L2 tag access** | **ROB full events** | **ROB reads** |
| ![L2 tag access](attack/report/figs/fig09_l2_tag.png) | ![ROB full events](attack/report/figs/fig10_rob_full.png) | ![ROB reads](attack/report/figs/fig11_rob_reads.png) |
| **ROB writes** | **Branch mispredict** | **Squashed instr.** |
| ![ROB writes](attack/report/figs/fig12_rob_writes.png) | ![Branch mispredict](attack/report/figs/fig13_branch_mispred.png) | ![Squashed instr.](attack/report/figs/fig14_squashed.png) |
| **IQ full events** | **Memory order viol.** | **LQ full events** |
| ![IQ full events](attack/report/figs/fig15_iq_full.png) | ![Memory order viol.](attack/report/figs/fig16_memorder.png) | ![LQ full events](attack/report/figs/fig17_lq_full.png) |

---

## Our reproduction

### Environment

- **Host:** Ubuntu, ARM64 (gem5 cross-simulates RISC-V, so an ARM host is fine).
- **gem5:** v26.0.0.0 (develop branch, commit `9d36889`), built for RISC-V.
- **Toolchain:** `gcc-riscv64-linux-gnu` (GCC 13.3), confirmed to assemble
  `cbo.flush` with `-march=rv64gc_zicbom`.
- Primary validation in **SE (syscall-emulation) mode** for fast iteration;
  **FS (full-system) mode** for the faithful paper-matching setup (in progress).

### Prerequisites

```bash
# gem5
git clone https://github.com/gem5/gem5.git
cd gem5 && git checkout 9d36889
scons build/RISCV/gem5.opt -j<N>

# RISC-V cross-toolchain (Ubuntu)
sudo apt install gcc-riscv64-linux-gnu
```

### Build the attack/victim binaries

```bash
RV=riscv64-linux-gnu-gcc
FLAGS="-O2 -static -march=rv64gc_zicbom -mabi=lp64d"

$RV $FLAGS attack/src/zicbom_test.c   -o attack/bin/zicbom_test
$RV $FLAGS attack/src/flush_timing.c  -o attack/bin/flush_timing
$RV $FLAGS attack/src/evict_time.c  attack/src/aes_core.c -o attack/bin/evict_time
$RV $FLAGS attack/src/benign.c      attack/src/aes_core.c -o attack/bin/benign
$RV $FLAGS attack/src/est_raw.c     attack/src/aes_core.c -o attack/bin/est_raw
# evict_time_raw.c, evict_spec_time*.c, aes_ttable.c build similarly
```

### Run (syscall-emulation mode)

```bash
GEM5=path/to/gem5/build/RISCV/gem5.opt

# prove cbo.flush executes; measure hit/miss timing
$GEM5 attack/gem5cfg/se_o3.py attack/bin/flush_timing

# Evict+Time key-nibble recovery  (args: target_line trials)
$GEM5 attack/gem5cfg/se_o3.py attack/bin/evict_time 0 32

# tunable microarch config (expose ROB/IQ/LQ/SQ)
$GEM5 attack/gem5cfg/se_o3_tunable.py --cmd=attack/bin/evict_time \
      --opt="0 32" --rob=192 --iq=64 --lq=32 --sq=32
```

### Experiments we ran

| # | Experiment | Source / config | Result (`attack/results/`) |
|---|-----------|-----------------|----------------------------|
| 1 | **`cbo.flush` support check** — does gem5 v26 execute Zicbom flush in SE/O3 without trapping? | `zicbom_test.c` | **Yes**, executes cleanly, no decoder patch needed. `zicbom_test/` |
| 2 | **Hit/miss timing histogram & threshold** | `flush_timing.c` | HIT ≈ 23 cyc, MISS ≈ 57 cyc (+34 cyc eviction signal); **threshold ≈ 40**. `flush_timing/` |
| 3 | **AES-128 T-table victim KAT** | `aes_core.c/.h`, `aes_ttable.c` | FIPS-197 known-answer test **PASS**. `aes_kat/` |
| 4 | **Evict+Time baseline key recovery** | `evict_time.c` + `aes_core.c` | Correct key nibble recovered (16 slowest plaintexts → correct high-nibble). `evict_time_L0.*`, `et_rob192.*` |
| 5 | **Benign vs. attack microarch table** | `benign.c` vs `evict_time` (8192 enc each, ROB=192) | L1D miss +112%, L2 misses 5×, LQ-full 24×; ROB-full/squash/branch-mispredict do **not** rise (those are the *Spec*-step signature, absent without a contention gadget). `microarch_table.json`, `benign_rob192.*`, `et_rob192.*` |
| 6 | **Data-efficiency curve** (recovery vs. # ciphertexts) | `evict_time_raw.c` + host bootstrap | ≥95% recovery at ~512 ciphertexts; saturates instantly because SE mode is noiseless. `efficiency_curve.json` |
| 7 | **Contention-gadget attempts (Spec step)** | `evict_spec_time.c`, `evict_spec_time2.c`, `est_raw.c`, tunable ROB/IQ/LQ | **Negative result** (see below). `espec*`, `raw_K*`, `et_rob16.*`, `noise_efficiency.json` |
| 8 | **Full-system mode boot + binary injection** (faithful paper setup) | `fs_o3.py`, `riscv-ubuntu-24.04`, O3 + Table I caches | ✅ Boots Linux 6.8.12/Ubuntu 24.04, injects+runs a static binary as user `gem5`, switches to O3, clean exit. `fs_boot/` |
| 9 | **FS user-mode primitive probe** | `fs_probe.c` | ✅ `rdtime`/`cbo.flush/clean/inval` **OK**; `rdcycle`/`rdinstret` **ILLEGAL**. `fs_probe/` |
| 10 | **FS PMU / rdcycle enablement** | `fs_perf_probe.c` | ✅ Finding: **no PMU** (`perf_event_open` EINVAL, `MHPM Count:0`) → must time with `rdtime`. `fs_perfprobe/` |
| 11 | **FS rdtime timing + ATOMIC→O3 switch** | `fs_flush_rdtime.c` | ✅ HIT 1.38 / MISS 6.84 ticks (**5-tick signal**); switch works. `fs_rdtime/` |
| 12 | **FS Evict+Time baseline** | `fs_evict_time.c` (rdtime) | ✅ In-line bias **+1.26%** (correct direction, weak — matches OoO premise). `fs_evict/` |
| 13 | **FS Evict+Spec+Time, single-process gadget** | `fs_evict_spec_time.c` (MSHR, K=128) | ⚠️ Negative: **+0.54%** (worse); in-thread contention variance buries signal. `fs_est/` |
| 14 | **FS cross-context attack** (separate attacker+victim, 2 cores, shared tables) | `fs_xctx.c` | ✅ **Cross-context key recovery works**: Δ=**+4.14%**, all 16 collision bytes rank 1–20/256. Cross-core `cbo.flush` is coherent in classic mode (no Ruby rebuild needed). `fs_xctx_xcore/` |

See **`attack/EXPERIMENTS.md`** for the full per-experiment log (results for
successes; issue → solution → next action → expected result for failures/blocks).

### Findings so far

- `cbo.flush` **executes** in gem5 SE mode under O3 (no trap); eviction confirmed.
- The AES-128 T-table victim passes the FIPS-197 KAT.
- The Evict+Time baseline recovers the correct key nibble.
- **Negative result (documented limitation):** the paper's ~10× data-efficiency
  gain of Evict+Spec+Time does **not** reproduce in deterministic single-thread
  SE mode. In clean SE there is no fixed external noise floor for the larger
  *Spec* signal to beat, and any in-thread contention adds its own per-trial
  variance that outweighs the modest mean-signal gain. The faithful path to the
  10× requires **full-system mode** with real cross-context contention and system
  noise (in progress), or real hardware as in Cheng 2024 (x86).

See `attack/report/index.html` for the visual report and `resource/` for the
detailed study notes.

---

## Note on the paper PDF

`resource/*.pdf` is the copyrighted published paper and is **git-ignored** by
default. Do not redistribute it unless you have the right to. The study-notes
`.md` is original work and is included.
