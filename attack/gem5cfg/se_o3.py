# SE-mode RISC-V O3 config matching the paper's Table I.
# Usage: build/RISCV/gem5.opt attack/gem5cfg/se_o3.py <binary> [args...]
#
# Uses the gem5 standard library (current develop). Cache sizes:
#   L1 I/D = 32KiB each (private), L2 = 256KiB (shared), line = 64B.
import sys
from gem5.isas import ISA
from gem5.components.boards.simple_board import SimpleBoard
from gem5.components.cachehierarchies.classic.private_l1_private_l2_cache_hierarchy import (
    PrivateL1PrivateL2CacheHierarchy,
)
from gem5.components.memory import SingleChannelDDR3_1600
from gem5.components.processors.simple_processor import SimpleProcessor
from gem5.components.processors.cpu_types import CPUTypes
from gem5.resources.resource import BinaryResource
from gem5.simulate.simulator import Simulator

if len(sys.argv) < 2:
    raise SystemExit("usage: se_o3.py <binary> [args...]")

binary_path = sys.argv[1]
binary_args = sys.argv[2:]

cache = PrivateL1PrivateL2CacheHierarchy(
    l1d_size="32KiB", l1i_size="32KiB", l2_size="256KiB"
)
memory = SingleChannelDDR3_1600(size="512MiB")
processor = SimpleProcessor(
    cpu_type=CPUTypes.O3, isa=ISA.RISCV, num_cores=1, clk_freq="1GHz"
)

board = SimpleBoard(
    clk_freq="1GHz", processor=processor, memory=memory, cache_hierarchy=cache
)

board.set_se_binary_workload(
    BinaryResource(local_path=binary_path),
    arguments=binary_args,
)

sim = Simulator(board=board)
print("GEM5_SE_O3: starting simulation of", binary_path)
sim.run()
print("GEM5_SE_O3: exit reason =", sim.get_last_exit_event_cause())
