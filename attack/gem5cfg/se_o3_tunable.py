# Classic-memory SE config, RISC-V O3, with tunable ROB/IQ/LQ/SQ so we can
# emulate resource contention (the "Spec" step) and read the paper's
# microarchitectural counters from stats.txt.
#
# Caches match the paper Table I: L1 I/D 32KiB each, L2 256KiB, 64B line.
#
# Usage:
#   gem5.opt se_o3_tunable.py --cmd=<bin> [--opt="a b c"]
#       [--rob=192 --iq=64 --lq=32 --sq=32]
import argparse, m5
from m5.objects import (
    System, SrcClockDomain, VoltageDomain, AddrRange, Process, Root,
    SystemXBar, L2XBar, Cache, MemCtrl, DDR3_1600_8x8, RiscvO3CPU, IQUnit,
)

ap = argparse.ArgumentParser()
ap.add_argument("--cmd", required=True)
ap.add_argument("--opt", default="")
ap.add_argument("--rob", type=int, default=192)
ap.add_argument("--iq",  type=int, default=64)
ap.add_argument("--lq",  type=int, default=32)
ap.add_argument("--sq",  type=int, default=32)
args = ap.parse_args()

class L1I(Cache):
    size="32kB"; assoc=4; tag_latency=2; data_latency=2; response_latency=2
    mshrs=4; tgts_per_mshr=20
class L1D(Cache):
    size="32kB"; assoc=8; tag_latency=2; data_latency=2; response_latency=2
    mshrs=4; tgts_per_mshr=20
class L2(Cache):
    size="256kB"; assoc=8; tag_latency=20; data_latency=20; response_latency=20
    mshrs=20; tgts_per_mshr=12

system = System()
system.clk_domain = SrcClockDomain(clock="1GHz",
                                   voltage_domain=VoltageDomain())
system.mem_mode = "timing"
system.mem_ranges = [AddrRange("512MiB")]
system.cache_line_size = 64

cpu = RiscvO3CPU()
cpu.numROBEntries = args.rob
cpu.LQEntries = args.lq
cpu.SQEntries = args.sq
cpu.instQueues = [IQUnit(numEntries=args.iq)]
system.cpu = cpu

# L1s private to the core
cpu.icache = L1I(); cpu.dcache = L1D()
cpu.icache.cpu_side = cpu.icache_port
cpu.dcache.cpu_side = cpu.dcache_port

# L2 bus
system.l2bus = L2XBar()
cpu.icache.mem_side = system.l2bus.cpu_side_ports
cpu.dcache.mem_side = system.l2bus.cpu_side_ports
system.l2 = L2()
system.l2.cpu_side = system.l2bus.mem_side_ports

# membus + mem ctrl
system.membus = SystemXBar()
system.l2.mem_side = system.membus.cpu_side_ports
cpu.createInterruptController()
system.mem_ctrl = MemCtrl()
system.mem_ctrl.dram = DDR3_1600_8x8()
system.mem_ctrl.dram.range = system.mem_ranges[0]
system.mem_ctrl.port = system.membus.mem_side_ports
system.system_port = system.membus.cpu_side_ports

# workload
proc = Process()
proc.cmd = [args.cmd] + (args.opt.split() if args.opt else [])
cpu.workload = proc
cpu.createThreads()
system.workload = m5.objects.SEWorkload.init_compatible(args.cmd)

root = Root(full_system=False, system=system)
m5.instantiate()
print("TUNABLE_O3 rob=%d iq=%d lq=%d sq=%d cmd=%s" %
      (args.rob,args.iq,args.lq,args.sq,proc.cmd))
exit_event = m5.simulate()
print("exit reason =", exit_event.getCause())
