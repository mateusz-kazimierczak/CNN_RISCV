# Targeted CV-Wally kernel measurements

All 12 windows passed on the pinned RV64IMC Wally SoC in Verilator 5.046. Each executable checked both complete operator outputs, both INT32 dot results and arena guards. A separate Spike profile of each linked ELF matched the RTL entry PC, return PC and retired instruction count for every fixture. Expected input and output hashes matched across B1, X1 and X2.

| Kernel | Outputs | B1 cycles/output | X1 cycles/output | X2 cycles/output | B1 instructions/output | X1 instructions/output | X2 instructions/output |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dot, K=16 | 1 | 272 | 43 | 41 | 230 | 36 | 36 |
| Dot, K=320 | 1 | 3,996 | 449 | 451 | 3,878 | 302 | 302 |
| Pointwise node 4 | 1,204,224 | 80.439 | 30.094 | 10.279 | 78.149 | 26.831 | 8.682 |
| Depthwise node 8 | 451,584 | 91.296 | 90.364 | 68.942 | 84.927 | 84.927 | 62.009 |

Pointwise node 4 gained 2.67× in cycles from B1 to X1 and a further 2.93× from X1 to X2. X1 and X2 each retired 2,408,448 packed MAC instructions. X2 also retired 1,204,224 requantizations. Depthwise node 8 retired zero packed MACs and identical instruction counts on B1 and X1. X2 retired 451,584 requantizations and took 1.31× fewer cycles than X1. These comparisons include the compiler changes in each accepted stage.

The short and long dots each produce one INT32 sum. B1 uses the existing scalar routine with overflow checks. X1 and X2 use offline bias correction and respectively two and forty packed MAC instructions for K=16 and K=320. Both retire identical instruction counts with zero requantizations. Their measured latencies differ by two cycles in opposite directions across the two lengths.

## Measurement boundary and inputs

One baseline oracle input was selected for each complete node, including border processing at node 8. Each executable ran node 4, node 8, K=16 and K=320 in that order after one reset. The replay driver restores inputs, poisons outputs and checks the reference bytes outside the kernel window. The monitor counts cycles from the first committed kernel instruction through the cycle before the caller's return site commits, including pipeline stalls. Cache and predictor state evolve through the replay. The measurements describe this fixture order and input. The input and output digest for each row, exact integer totals, custom retirements and linked addresses are in [summary.json](summary.json).

## Reproduce

Use the local pinned toolchain, the existing CV-Wally overlays, the baseline compiler oracle and the accepted profiling snapshots. From the repository root, select a fresh work directory. The collector writes the validated result and RTL and Spike logs under this results directory.

```sh
export CVW_KERNEL_WORK="$(mktemp -d "$PWD/build/cvw/kernel-windows-XXXXXX")"
for stage in B1 X1 X2; do
  .deps/tflm-python/bin/python tools/cvw/kernel_windows/build_soc.py "$stage" &&
  .deps/tflm-python/bin/python tools/cvw/kernel_windows/workload.py "$stage" &&
  .deps/tflm-python/bin/python tools/cvw/kernel_windows/spike_check.py "$stage" &&
  .deps/tflm-python/bin/python tools/cvw/kernel_windows/measure.py "$stage" || exit 1
done
.deps/tflm-python/bin/python tools/cvw/kernel_windows/collect.py
```
