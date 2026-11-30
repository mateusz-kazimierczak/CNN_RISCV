# X2 synthesis: both matched comparisons passed

X1's independent checkpoint reload was confirmed **before** X2 was launched.
X2 `20261117T064110Z-8e2895462cf2` then completed on ws24 in **6 h 20 min 41 s**,
ending 2026-11-17 21:01:35 Taipei time. The worker, Tcl flow and fetcher accepted
complete mapped outputs with zero electrical/timing violations. Both production
comparisons passed. [X3](../x3/README.md) now passes all three comparisons and
independent checkpoint reload. **[X4](../x4/README.md) now passes all four comparisons and independent checkpoint reload.**

| Measurement | Accepted B0 | X1 | X2 |
|---|---:|---:|---:|
| Clock target | 25 ns | 25 ns | 25 ns |
| Cell area, library units | 4,338,801.608518 | 4,346,765.210746 | **4,354,085.574528** |
| Area increase over B0 | — | +0.183544% | **+0.352262%** |
| Area increase over X1 | — | — | **+0.168409%** |
| Standard cells | 1,158,119 | 1,161,011 | 1,163,536 |
| Sequential cells | 368,268 | 368,333 | 368,334 |
| Worst arrival | 24.868587 ns | 23.840086 ns | **23.9052 ns** |
| Setup slack | +0.0000686646 ns | +1.02854 ns | **+0.963474 ns** |
| Setup/hold violating paths | 0 / 0 | 0 / 0 | **0 / 0** |
| Max-capacitance / max-transition violations | 0 / 0 | 0 / 0 | **0 / 0** |
| Unexpected blackboxes / unresolved references | 0 / 0 | 0 / 0 | **0 / 0** |

X2 costs 15,283.966010 more library area units than B0 and 7,320.363782 more
than X1. It adds 2,525 standard cells and one sequential cell relative to X1.
Mapped `xrequant` area is 7,439.811450 units and mapped `xqmac8` area is
3,859.176605 units. Standalone unit area is not the entire whole-core increment:
integration and whole-design mapping changes also contribute, so the observed
increment can be slightly smaller than the new unit alone.

X2's critical register-to-register path starts at
`dut/ieu/c/controlregW/q_reg[1]` and ends at
`dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[16][63]`, with 153 logic levels.
The reported arrival is about 0.0651 ns later than X1 and 0.9634 ns earlier than
B0. All three meet the same target. These are separate whole-core pre-layout
estimates with ideal clocks, enclosed wire loads and retained TIM-134 fanout
modeling, not measured physical Fmax or isolated feature timing effects.

All **701 normalized SDC commands match B0 and X1 exactly**. Tool/library/PVT,
clock, uncertainty, IO/driver/load/reset constraints, hardware boundary, compiler
flags, flow hash and final cleanup policy match. Both 16 KiB caches and predictor
arrays retain standard-cell mapping (`USE_SRAM=0`); external simulation RAM is
excluded. The 208-source X2 inputs match the archived measured configuration.
The intended differences add `xrequant.sv` and its datapath/controller/privileged
integration. Xqmac8 remains present, and no unexpected blackboxes were accepted.

Warning classes match X1; three additional signed-conversion messages are
retained. Counts against B0 also reflect its repair-only history versus fresh
X1/X2 elaboration. Full reports preserve DC's implicit zero-leakage optimization
goal; it is not treated as an electrical/timing limit or a claimed power result.

## Independent checkpoint review: passed

The read-only retry passed after `ee6455` library access was restored. It loaded
and linked the final DDC with no unexpected blackboxes or unmapped cells,
reproduced exact area and zero electrical/timing violations, and confirmed all
701 SDC commands match B0 and X1. The final DDC checksum is unchanged.
High-precision timing is 23.905182 ns arrival and 24.868656 ns required time,
consistent with +0.963474 ns slack. The earlier access-failed review and its logs
remain archived separately. The [X3 comparison](../x3/README.md) passes using the same setup;
[X4](../x4/README.md) now passes all four comparisons and independent checkpoint reload.

See the [result](summary.json), [B0 comparison](comparison-b0.json),
[X1 comparison](comparison-x1.json), [review](review.json),
[attempt history](attempts.json), [B0 review](../baseline/README.md) and
[X1 review](../x1/README.md). Raw mapped outputs, reports, input hashes and the
separate failed verification evidence are in ignored
`synth/results/20261117T064110Z-8e2895462cf2/`. DDC binaries stay on ws24.

```sh
python3 tools/nthu_synth.py compare 20261117T024602Z-de7378a9bd08 20261117T064110Z-8e2895462cf2
python3 tools/nthu_synth.py compare 20261117T033243Z-36e67bbc04cd 20261117T064110Z-8e2895462cf2
```
