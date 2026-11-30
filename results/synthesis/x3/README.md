# X3 synthesis: all three matched comparisons passed

X3 `20261118T060003Z-da32fed2abaa` completed on ws24 in **2 h 56 min 54 s**,
ending 2026-11-18 16:56:09 Taipei time. Strict report validation, comparisons
against B0, X1 and X2, and an independent final-DDC reload all passed.
The original worker completed despite SSH disconnections; synthesis was not
restarted. X2's checkpoint verification passed before launch. **[X4](../x4/README.md) now passes all four comparisons and independent checkpoint reload.**

| Measurement | Accepted B0 | X1 | X2 | X3 |
|---|---:|---:|---:|---:|
| Clock target | 25 ns | 25 ns | 25 ns | 25 ns |
| Cell area, library units | 4,338,801.608518 | 4,346,765.210746 | 4,354,085.574528 | **4,359,958.334325** |
| Area increase over B0 | — | +0.183544% | +0.352262% | **+0.487617%** |
| Standard cells | 1,158,119 | 1,161,011 | 1,163,536 | **1,165,174** |
| Sequential cells | 368,268 | 368,333 | 368,334 | **368,475** |
| Worst arrival, checkpoint reload | 24.868587 ns | 23.840086 ns | 23.905182 ns | **24.861601 ns** |
| Setup slack | +0.0000686646 ns | +1.02854 ns | +0.963474 ns | **+0.00702286 ns** |
| Setup/hold violating paths | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| Max-capacitance / max-transition violations | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| Unexpected blackboxes / unresolved references | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |

X3 adds **21,156.725807 area units (+0.487617%) versus B0**,
**13,193.123579 (+0.303516%) versus X1**, and
**5,872.759797 (+0.134879%) versus X2**. Relative to X2 it adds 1,638 standard
cells, including 141 sequential cells. The Xqmac8 and Xrequant modules remain
mapped, at 3,884.082718 and 7,449.468923 library area units respectively.
Post-increment support is integrated into existing controller, register-file,
datapath and LSU logic; it has no separate standalone module-area row.

X3 meets the common target with only **7.023 ps setup margin**, compared with
1.02854 ns for X1 and 0.963474 ns for X2. Its worst path starts at
`dut/ifu/genblk11.CompressedEReg/q_reg[0]` and ends at
`dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[16][63]`, with 111 logic levels.
The independent reload reports arrival 24.861601 ns and required time
24.868624 ns. The official comparisons use the original reports' four-decimal
arrival values. These are whole-core pre-layout estimates with ideal clocks,
enclosed wire loads and retained TIM-134 fanout modeling. They do not establish
physical timing closure, Fmax, or an isolated causal timing effect of the ISA change.

All **701 normalized SDC commands match B0, X1 and X2 exactly**. Tool/library/PVT,
IO/driver/load/reset constraints, compile flags, one-core resource policy, flow
hash and final electrical/timing cleanup policy match. Both 16 KiB caches and
predictor arrays use standard cells (`USE_SRAM=0`); external simulation RAM is
excluded. The 208-source configuration hash is
`2df5f8b0554a0e601cbfe966f916d01c11d884b78522c29b7c42852aa85cb45a`.
Source differences from X2 are recorded in [the result](summary.json) and match
the archived post-increment configuration. Warning codes and counts match X2.
Full constraint reports retain DC's implicit zero-leakage optimization goal;
it is not an electrical/timing limit or a measured power result.

The read-only independent review loaded and linked the final DDC, reproduced
exact area and electrical/timing closure, and confirmed unchanged constraints
and checkpoint checksum. Four explicit and three native recovery checkpoints
are recorded. The final DDC SHA-256 is
`54c37ab519e6df8ea5a4fb28da772c0215fbda6e1a885397cf6c824d35001920`.

See the [result](summary.json), [review](review.json), [attempt history](attempts.json),
[B0 comparison](comparison-b0.json), [X1 comparison](comparison-x1.json) and
[X2 comparison](comparison-x2.json). Raw reports, mapped outputs, input hashes
and independent-review evidence are in ignored
`synth/results/20261118T060003Z-da32fed2abaa/`; DDC binaries remain on ws24.

```sh
python3 tools/nthu_synth.py compare 20261117T024602Z-de7378a9bd08 20261118T060003Z-da32fed2abaa
python3 tools/nthu_synth.py compare 20261117T033243Z-36e67bbc04cd 20261118T060003Z-da32fed2abaa
python3 tools/nthu_synth.py compare 20261117T064110Z-8e2895462cf2 20261118T060003Z-da32fed2abaa
```
