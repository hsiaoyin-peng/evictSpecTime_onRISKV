# Experiment Log — Evict+Spec+Time on RISC-V (gem5)

Chronological log of every experiment, with concrete results for the ones that
succeeded and **issue → solution → next action → expected result** for the ones
that failed or are blocked. Results directories are under `attack/results/`.

Two phases:
- **SE mode** (syscall-emulation): fast, deterministic, noiseless. Quantitative
  key-recovery and data-efficiency results. Summary table in `../README.md`.
- **FS mode** (full-system, Ubuntu 24.04 / Linux 6.8.12 on O3 + Table I caches):
  faithful path to the paper's cross-context setup and the only place the ~10×
  can legitimately appear. Detailed below — this is the active work.

Key config: `attack/gem5cfg/fs_o3.py` boots the stock `riscv-ubuntu-24.04-boot`
workload on an ATOMIC/TIMING core, injects a static RISC-V binary by base64 into
the after-boot `m5 readfile` script, switches to **O3** right before the binary
runs, and captures stdout in `<outdir>/board.platform.terminal`. Options:
`--cores` (≥2 required to boot), `--boot-cpu` (atomic|timing), `--cache`
(priv = private L1+L2 per core; shared = private L1 + shared L2).

---

## SE mode (summary — see README table for full detail)

| # | Experiment | Status | Result |
|---|-----------|--------|--------|
| S1 | `cbo.flush` executes in gem5 SE/O3 (`zicbom_test.c`) | ✅ | Executes, no decoder patch needed. |
| S2 | Hit/miss timing threshold (`flush_timing.c`) | ✅ | HIT ≈ 23 cyc, MISS ≈ 57 cyc, threshold ≈ 40. |
| S3 | AES-128 T-table victim KAT (`aes_core.c`) | ✅ | FIPS-197 known-answer PASS. |
| S4 | Evict+Time key recovery (`evict_time.c`) | ✅ | Correct key high-nibble recovered. |
| S5 | Benign vs attack microarch table | ✅ | L1D miss +112%, L2 5×, LQ-full 24×; ROB/squash/branch flat (Spec signature absent w/o gadget). |
| S6 | Data-efficiency curve (`evict_time_raw.c`) | ✅ | ≥95% recovery at ~512 ciphertexts (SE is noiseless). |
| S7 | Contention-gadget attempts (`evict_spec_time*.c`, `est_raw.c`) | ⚠️ Negative | MSHR gadget amplifies raw signal ~1.3× but is **less** data-efficient in single-thread SE; in-thread contention adds its own variance. |

**SE conclusion:** the paper's ~10× needs realistic noise + a *separate* attacker
and victim — which SE structurally cannot provide. Motivates FS mode.

---

## FS mode (this phase)

### F1 — Full-system boot (Stage 1) ✅
**Goal:** boot RISC-V Ubuntu 24.04 to steady state under gem5.
**Result:** OpenSBI v1.3.1 → Linux 6.8.12 → Ubuntu 24.04, auto-login as user
`gem5`. Boots cleanly. `results/fs_boot/`.

### F2 — Binary injection pipeline (Stage 2) ✅
**Goal:** run our own static RISC-V binary under the real OS without disk-image
surgery, then exit cleanly.
**Result:** base64-embed the ELF into the after-boot script, `base64 -d` it in
guest, `chmod +x`, run, capture stdout, clean 3-handler exit (kernel-booted →
switch-to-O3 → script-done). Works end-to-end.
**Issues hit & fixed along the way:**
- *Single-core kernel panic* → the 6.8.12 image needs **≥2 HARTs**; `--cores`
  default set to 2.
- *`/root/victim` Permission denied (exit 126)* → after-boot script runs as user
  `gem5`; changed `--guest-path` default to `/home/gem5/victim`.
- *Empty logs / instant exit on background launch* → `nohup … &` inside a
  backgrounded command tears down the process group; launch without `nohup/&`.

### F3 — User-mode primitive probe (`fs_probe.c`) ✅ (finding)
**Goal:** determine which attack primitives the real kernel permits in user mode.
**Result:**
- `rdtime` → **OK**
- `cbo.flush` / `cbo.clean` / `cbo.inval` → **OK** (Zicbom usable from userspace)
- `rdcycle` / `rdinstret` / `csrr 0xc00` → **ILLEGAL (SIGILL)**
`results/fs_probe/`.

### F4 — perf_event cycle-counter probe (`fs_perf_probe.c`) ✅ (finding)
**Goal:** can `rdcycle` be enabled via `perf_event_open(CPU_CYCLES)+mmap` (the
RISC-V 6.x user-access path)?
**Result:** `perf_event_open` fails **EINVAL** — this gem5 RISC-V config has
**no PMU** (OpenSBI: `MHPM Count: 0`). So `rdcycle` is unavailable to userspace
and cannot be enabled without root or a gem5 rebuild. `results/fs_perfprobe/`.
**Consequence:** FS-mode timing must use `rdtime` (the only user-legal timer).

### F5 — rdtime resolution + ATOMIC→O3 switch (`fs_flush_rdtime.c`) ✅
**Goal:** (a) does the switchable ATOMIC→O3 boot work; (b) is `rdtime` fine
enough to see the eviction signal under O3?
**Result:**
- ATOMIC→O3 switch validated (binary runs out-of-order on O3 after boot).
- `rdtime` overhead (back-to-back) = **0.78** ticks; **HIT load = 1.38**,
  flushed **MISS load = 6.84**, **signal = 5 ticks**. Clean separation well above
  the noise floor. `results/fs_rdtime/`.
**Conclusion:** FS attack can be built entirely on `rdtime` + `cbo.flush` — no
PMU, no `rdcycle`, no root required.

### F6 — FS Evict+Time baseline (`fs_evict_time.c`, trials=800, priv-L2) ✅
**Goal:** port Evict+Time to the FS `rdtime` timer and attempt key recovery
under the real OS.
**Result:** in-line group (p0∈0..15, colliding with flushed Te0 line 0) mean
**25103** vs rest **24790** → **Δ = +1.26%**, correct direction (collisions
slower). But noisy: p0=1,13,14 rank among slowest (3rd/7th/8th of 256), while
p0=0 is the single fastest outlier. Real but weak — cannot read the key nibble
from it alone. `results/fs_evict/`.
**Interpretation:** exactly the paper's premise — Evict+Time is ineffective on an
out-of-order core because OoO/speculation hides the single-access miss.

### F7 — FS Evict+Spec+Time, single-process MSHR gadget (`fs_evict_spec_time.c`, K=128, trials=800) ⚠️ Negative
**Goal:** test whether the MSHR-contention gadget amplifies the bias under FS.
**Result:** in-line Δ = **+0.54%** — *worse* than the +1.26% baseline. The
gadget's own ~75,000-tick latency (K=128 miss loads) dominates and varies,
burying the per-byte signal; collision bytes scattered (p0=10,1 at top but most
at the bottom). `results/fs_est/`.
**Interpretation:** confirms the SE negative result now under the real OS —
**in-thread** contention adds its own variance and does not help. The paper's
amplification requires a *separate* attacker and victim with genuine cross-core
contention, not one process contending with itself.

### F8 — FS cross-context attack (`fs_xctx.c`) — IN PROGRESS / partially blocked
**Goal (the headline):** the experiment SE could never run — a **separate**
attacker and victim process, pinned to different cores, sharing the AES T-tables
through one physical mapping (`MAP_SHARED|MAP_ANONYMOUS` across `fork`). Attacker
flushes a shared Te0 line (real cross-core eviction); victim self-times its
encryption with `rdtime`. Spec step (K>0): attacker runs an MSHR flood on its own
core *while* the victim encrypts → genuine cross-core L2 contention.

Sub-runs and what each showed:

| run | config | result | meaning |
|-----|--------|--------|---------|
| F8a | baseline, priv-L2, K=0 (`fs_xctx_base/`) | flat **2.000** ticks, all 256 p0 identical | no signal |
| F8b | baseline, shared-L2, K=0 (`fs_xctx_sharedL2_base/`) | flat **2.000** ticks | shared L2 didn't help |
| F8c | victim self-flush, shared-L2 (`fs_xctx_vflush/`) | flat **2.000** ticks | ruled out cross-core as the cause |
| F8d | victim self-flush, priv-L2 (`fs_xctx_vflush_priv/`) | flat **2.000** ticks | ruled out cache hierarchy |
| F8e | victim self-flush, priv-L2, **fixed binary** (`fs_xctx_vf2/`) | **~25 ticks, Δ=+1.82%**, p0=0,2 top outliers, `vsink` live | ✅ harness validated |

**Issue #1 (FAILED → FIXED): flat 2-tick measurement.**
- *Symptom:* every p0 measured exactly 2 `rdtime` ticks with zero variance,
  independent of any flush — across both hierarchies and even when the victim
  flushed its *own* line.
- *Root cause:* **compiler dead-code elimination.** In `fs_xctx.c`, `encrypt()`
  is a `static` function in the same translation unit; at `-O2` it is inlined,
  and its only consumer was `(ct[0]&0)` — always zero. The compiler proved the
  AES output dead and eliminated almost the whole computation, so the timed
  region was nearly empty. (The single-process harnesses were immune because
  they call `aes_encrypt` from a *separate* TU — `aes_core.c` — which cannot be
  DCE'd without LTO. So F6/F7 results remain valid.)
- *Solution:* mark `encrypt` `__attribute__((noinline))` and fold the full
  ciphertext into a shared `vsink` the parent reads. After the fix, F8e shows
  ~25 ticks with real variance and a live `vsink` — the two-process measurement
  path is sound.

**Issue #2 (OPEN): cross-core `cbo.flush` coherence.**
- *Observation:* F8e validated the harness only with the victim flushing its
  **own** line (same-core eviction). The genuine cross-core case — attacker on
  core 0 flushes, victim on core 1 reads, no victim self-flush — has **not** yet
  been retested with the fixed binary.
- *Architectural concern:* the default stdlib `PrivateL1PrivateL2` hierarchy has
  **no shared cache level** (private L1+L2 per core; only DRAM is shared), and
  `cbo.flush` uses `[CLEAN, INVALIDATE, DST_POC]`. It is unproven whether gem5's
  **classic** cache model snoop-invalidates another core's private-L1 copy on a
  CMO, i.e. whether `cbo.flush` behaves like x86 `clflush` (globally coherent).
  If it does not, a line the victim keeps hot in its private L1 is never evicted
  by the attacker, and cross-core Evict+Time cannot work in classic mode.

**Next actions (F8):**
1. **Re-run the genuine cross-core test with the fixed binary** —
   `fs_o3.py --cache=priv --cores=2 --bin=attack/bin/fs_xctx --args="0 600 0"`
   (attacker flushes, victim does *not* self-flush).
   - *Expected if cross-core flush works:* a clear in-line-vs-rest Δ on collision
     bytes (bimodal ~2 vs ~22 ticks), comparable to or better than F6's +1.26%,
     because the separate contexts remove the attacker's own code from the
     victim's timed window. → then run the Spec variant (K>0, `--cache=shared`)
     for the headline 10× comparison.
   - *Expected if still flat:* confirms classic-cache `cbo.flush` is not
     cross-core coherent → escalate to action 2.
2. **(If needed) Ruby MESI_Two_Level rebuild.** Build gem5 with a directory-based
   MESI protocol (private L1 + inclusive shared L2): `scons
   build/RISCV_MESI_Two_Level/gem5.opt PROTOCOL=MESI_Two_Level` (~30–60 min) and
   port `fs_o3.py` to the Ruby hierarchy. MESI models real cross-core coherence,
   so flushing/evicting the inclusive shared L2 back-invalidates the victim's L1.
   - *Expected:* faithful cross-core eviction and contention; the setting in
     which the paper's ~10× Evict+Spec+Time advantage can legitimately appear.

---

## Status summary

- ✅ Working: SE key recovery + efficiency (S1–S6); FS boot/injection (F1–F2);
  FS primitive & timing characterization (F3–F5); FS Evict+Time baseline (F6);
  FS cross-context measurement harness (F8e).
- ⚠️ Negative (documented): in-thread contention gadget, both SE (S7) and FS (F7).
- 🔧 Open: cross-core `cbo.flush` coherence (F8 Issue #2) — next test decides
  whether a Ruby MESI rebuild is required for the headline cross-context 10×.
