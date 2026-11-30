# X1 synthesis: matched baseline comparison passed

X1 `20261117T033243Z-36e67bbc04cd` completed on ws24 in **2 h 23 min 2 s**,
ending 2026-11-17 13:54:58 Taipei time. The worker, Tcl and fetcher accepted
complete mapped outputs with zero electrical/timing violations. The production
comparison tool confirmed identical setup to accepted B0
`20261117T024602Z-de7378a9bd08`. The [X2 comparison](../x2/README.md) now also
passes matched reports; the [X3 comparison](../x3/README.md) and its independent
checkpoint reload also pass. [X4](../x4/README.md) now passes all four comparisons and independent checkpoint reload.

| Measurement | Accepted B0 | X1 |
|---|---:|---:|
| Clock target | 25 ns | 25 ns |
| Cell area, library units | 4,338,801.608518 | 4,346,765.210746 |
| Area overhead | — | **+7,963.602228 / +0.183544%** |
| Standard cells | 1,158,119 | 1,161,011 |
| Sequential cells | 368,268 | 368,333 |
| Worst arrival | 24.868587 ns | 23.8401 ns |
| Setup slack | +0.0000686646 ns | **+1.02854 ns** |
| Setup/hold violating paths | 0 / 0 | 0 / 0 |
| Max-capacitance / max-transition violations | 0 / 0 | 0 / 0 |
| Unexpected blackboxes / unresolved references | 0 / 0 | 0 / 0 |

X1 adds 2,892 standard cells and 65 sequential cells. The mapped `xqmac8` module
is present with 3,812.922395 library area units. That unit area is part of the
whole-core delta; other integration logic and global mapping changes contribute
to the remaining difference. Both cores include unchanged 16 KiB I/D caches
and predictor arrays mapped to standard cells (`USE_SRAM=0`), excluding external
simulation RAM.

X1's worst reported path starts at `dut/ieu/c/RdMReg/q_reg[0]` and ends at
`dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[16][63]`, with 157 logic levels
versus B0's 191. The approximately 1.0285 ns arrival improvement is an
observation of whole-core resynthesis, not a measured Fmax improvement or an
isolated causal effect of adding Xqmac8. Timing remains a pre-layout wire-load
estimate with ideal clocks and the retained TIM-134 high-fanout approximation.

All **701 normalized SDC commands match B0 exactly**. Tool/library/PVT, clock,
uncertainty, IO/driver/load/reset assumptions, compiler flags, hardware boundary
and final cleanup policy match. The 207-source X1 configuration matches archived
RTL evidence; the intended changes add `xqmac8.sv` and its controller/datapath,
register-file and configuration integration. B0's accepted record is a DRC-only
continuation, while X1 is a fresh compile with the same final cleanup policy;
the comparator retains that lineage.

Warning counts reflect fresh elaboration in X1 versus B0's repair-only run.
Warning classes match B0's combined history, with additional signed-conversion
messages in the extension integration. Compiler, constant/unconnected-port lint
and writer warnings remain archived. Full constraint reports retain DC's implicit
zero-leakage optimization goal; it is not an electrical/timing limit or a power claim.

An independent read-only final-DDC reload **passed**. The existing review had
finished successfully despite the SSH disconnect. Its fetched outputs reproduced
area, timing and zero electrical/timing violations; all 701 SDC commands match
B0 and the final DDC checksum is unchanged. The high-precision worst arrival is
23.840086 ns, with required time 24.868624 ns. The original synthesis also
continued through an earlier connection drop without being restarted.

See the [result](summary.json), [baseline comparison](comparison.json),
[attempt history](attempts.json), [earlier access preflight](preflight-20261117T031616Z.json)
and [accepted baseline](../baseline/README.md). Raw reports/netlist/SDC and input
hashes are in ignored `synth/results/20261117T033243Z-36e67bbc04cd/`; DDC binaries
remain on ws24.

```sh
python3 tools/nthu_synth.py status 20261117T033243Z-36e67bbc04cd
python3 tools/nthu_synth.py compare 20261117T024602Z-de7378a9bd08 20261117T033243Z-36e67bbc04cd
```
