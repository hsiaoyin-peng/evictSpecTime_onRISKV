# FS-mode RISC-V config: boot Ubuntu 24.04, switch to O3, run our attack binary
# under the real OS.  Paper Table I caches (L1 32KiB I/D, L2 256KiB, 64B line).
#
# Boot is done on a TIMING core (fast-ish, same memory mode as O3 so the switch
# is clean); we switch to O3 right before the after-boot script runs, so the
# attack binary executes out-of-order with speculation (required by the attack).
#
# The static RISC-V binary is base64-embedded into the after-boot script, so we
# don't have to modify the disk image.  Its stdout appears in the guest console
# (<outdir>/board.platform.terminal).
#
# Usage:
#   gem5.opt --outdir=<dir> attack/gem5cfg/fs_o3.py --bin=attack/bin/flush_timing
#   gem5.opt --outdir=<dir> attack/gem5cfg/fs_o3.py --bin=attack/bin/evict_time --args="0 32"
import argparse
import base64
import os

from gem5.components.boards.riscv_board import RiscvBoard
from gem5.components.cachehierarchies.classic.private_l1_private_l2_walk_cache_hierarchy import (
    PrivateL1PrivateL2WalkCacheHierarchy,
)
from gem5.components.cachehierarchies.classic.private_l1_shared_l2_walk_cache_hierarchy import (
    PrivateL1SharedL2WalkCacheHierarchy,
)
from gem5.components.memory import DualChannelDDR4_2400
from gem5.components.processors.cpu_types import CPUTypes
from gem5.components.processors.simple_switchable_processor import (
    SimpleSwitchableProcessor,
)
from gem5.isas import ISA
from gem5.resources.resource import obtain_resource
from gem5.simulate.exit_handler import (
    AfterBootExitHandler,
    ExitHandler,
    ExitHypercall,
    KernelBootedExitHandler,
)
from gem5.simulate.simulator import Simulator
from gem5.utils.override import overrides

parser = argparse.ArgumentParser(description="FS-mode RISC-V attack runner")
parser.add_argument("--bin", required=True, help="host path to static RISC-V binary")
parser.add_argument("--args", default="", help="arguments passed to the binary")
parser.add_argument(
    "--guest-path",
    default="/home/gem5/victim",
    help="where to drop the binary in-guest (must be writable+exec by the login user)",
)
parser.add_argument("--mem", default="3GiB", help="guest memory size")
parser.add_argument(
    "--cores",
    type=int,
    default=2,
    help="number of cores (this kernel image needs >=2 to boot)",
)
parser.add_argument(
    "--single",
    default="",
    choices=["", "atomic", "timing", "o3"],
    help="use one non-switchable CPU of this type (debug); empty = TIMING->O3 switchable",
)
parser.add_argument(
    "--pre",
    default="",
    help="shell command(s) to run in-guest before the binary (e.g. enable CSRs)",
)
parser.add_argument(
    "--boot-cpu",
    default="atomic",
    choices=["atomic", "timing"],
    help="starting CPU for the switchable (boot) phase; switches to O3 after boot",
)
parser.add_argument(
    "--cache",
    default="priv",
    choices=["priv", "shared"],
    help="priv = private L1+L2 per core (no shared cache); "
    "shared = private L1 + SHARED L2 (required for cross-core eviction/contention)",
)
parser.add_argument(
    "--stats-around",
    action="store_true",
    help="reset gem5 stats right before the binary and dump right after, so the "
    "stats.txt attack-window section reflects only the workload (not the boot). "
    "Uses the in-guest gem5-bridge/m5 tool.",
)
args = parser.parse_args()

_CPU = {
    "atomic": CPUTypes.ATOMIC,
    "timing": CPUTypes.TIMING,
    "o3": CPUTypes.O3,
}

# --- build the after-boot script with the binary embedded as base64 ---
with open(args.bin, "rb") as f:
    b64 = base64.b64encode(f.read()).decode()

gp = args.guest_path
binname = os.path.basename(args.bin)
# gem5-bridge (a.k.a. m5) resetstats/dumpstats around the workload, so the
# attack-window stats are isolated from the (identical) boot. Robust to the
# tool being named gem5-bridge or m5 and to it needing a path.
if args.stats_around:
    reset_stats = (
        "(gem5-bridge resetstats || m5 resetstats || /sbin/m5 resetstats) 2>/dev/null || true"
    )
    dump_stats = (
        "(gem5-bridge dumpstats || m5 dumpstats || /sbin/m5 dumpstats) 2>/dev/null || true"
    )
else:
    reset_stats = "true"
    dump_stats = "true"
after_boot = f"""#!/bin/sh
echo '===== GEM5_FS_ATTACK BEGIN ====='
echo "host-binary: {binname}"
echo "guest: $(uname -srm)  user: $(id -un)  cwd: $(pwd)"
base64 -d > {gp} <<'B64EOF'
{b64}
B64EOF
chmod +x {gp}
{args.pre}
echo "----- running {binname} {args.args} -----"
{reset_stats}
{gp} {args.args}
{dump_stats}
echo "----- exit code: $? -----"
echo '===== GEM5_FS_ATTACK END ====='
"""

# --- machine: paper Table I caches ---
if args.cache == "shared":
    cache_hierarchy = PrivateL1SharedL2WalkCacheHierarchy(
        l1d_size="32KiB", l1i_size="32KiB", l2_size="256KiB"
    )
else:
    cache_hierarchy = PrivateL1PrivateL2WalkCacheHierarchy(
        l1d_size="32KiB", l1i_size="32KiB", l2_size="256KiB"
    )
memory = DualChannelDDR4_2400(size=args.mem)
if args.single:
    from gem5.components.processors.simple_processor import SimpleProcessor

    processor = SimpleProcessor(
        cpu_type=_CPU[args.single], isa=ISA.RISCV, num_cores=args.cores, clk_freq="1GHz"
    )
else:
    processor = SimpleSwitchableProcessor(
        starting_core_type=_CPU[args.boot_cpu],
        switch_core_type=CPUTypes.O3,
        isa=ISA.RISCV,
        num_cores=args.cores,
        clk_freq="1GHz",
    )
board = RiscvBoard(
    clk_freq="1GHz",
    processor=processor,
    memory=memory,
    cache_hierarchy=cache_hierarchy,
)

# Reuse the stock 24.04 boot workload's kernel/disk/bootloader, but supply our
# own after-boot script instead of the default boot-and-exit behavior.
workload = obtain_resource("riscv-ubuntu-24.04-boot", resource_version="2.0.0")
p = workload._params
board.set_kernel_disk_workload(
    kernel=p["kernel"],
    disk_image=p["disk_image"],
    bootloader=p.get("bootloader"),
    readfile_contents=after_boot,
)


# --- exit handlers: boot, switch to O3, then run our script and stop ---
class _KernelBooted(KernelBootedExitHandler):
    @overrides(KernelBootedExitHandler)
    def _process(self, simulator: "Simulator") -> None:
        print("FS_O3: first exit -- kernel booted")

    @overrides(KernelBootedExitHandler)
    def _exit_simulation(self) -> bool:
        return False


class _SwitchToO3(AfterBootExitHandler):
    @overrides(AfterBootExitHandler)
    def _process(self, simulator: "Simulator") -> None:
        if args.single:
            print(f"FS_O3: second exit -- after_boot.sh; single {args.single} CPU, no switch")
        else:
            print("FS_O3: second exit -- after_boot.sh; switching TIMING -> O3")
            simulator.switch_processor()

    @overrides(AfterBootExitHandler)
    def _exit_simulation(self) -> bool:
        return False


class _ScriptDone(ExitHandler, hypercall=ExitHypercall.AFTER_BOOT_SCRIPT):
    @overrides(ExitHandler)
    def _process(self, simulator: "Simulator") -> None:
        print("FS_O3: third exit -- after-boot script finished; ending sim")

    @overrides(ExitHandler)
    def _exit_simulation(self) -> bool:
        return True


simulator = Simulator(board=board)
print(f"FS_O3: starting FS boot; will run {binname} {args.args} on O3 after boot")
simulator.run()
print("FS_O3: simulation finished; exit cause =", simulator.get_last_exit_event_cause())
