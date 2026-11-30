# X4 synthesis: all four matched comparisons passed

X4 `20261119T003058Z-126ad3376ab5` completed on ws24 in **5 h 29 min 53 s**,
ending 2026-11-19 14:00:02 Taipei time. Strict report validation, comparisons
against B0, X1, X2 and X3, and an independent final-DDC reload all passed.
X3's independent checkpoint review passed before launch. The original worker
completed despite a foreground SSH disconnect and a later local monitoring
interruption; synthesis was not restarted. **X5 shares this X4 hardware**, so
it needs no separate hardware synthesis row.

| Measurement | Accepted B0 | X1 | X2 | X3 | X4 |
|---|---:|---:|---:|---:|---:|
| Clock target | 25 ns | 25 ns | 25 ns | 25 ns | 25 ns |
| Cell area, library units | 4,338,801.608518 | 4,346,765.210746 | 4,354,085.574528 | 4,359,958.334325 | **4,370,805.708606** |
| Area increase over B0 | — | +0.183544% | +0.352262% | +0.487617% | **+0.737625%** |
| Standard cells | 1,158,119 | 1,161,011 | 1,163,536 | 1,165,174 | **1,168,816** |
| Sequential cells | 368,268 | 368,333 | 368,334 | 368,475 | **368,993** |
| Worst arrival, checkpoint reload | 24.868587 ns | 23.840086 ns | 23.905182 ns | 24.861601 ns | **24.358149 ns** |
| Setup slack | +0.0000686646 ns | +1.02854 ns | +0.963474 ns | +0.00702286 ns | **+0.510475 ns** |
| Setup/hold violating paths | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| Max-capacitance / max-transition violations | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| Unexpected blackboxes / unresolved references | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |

| X4 compared with | Additional cell area, library units | Area increase |
|---|---:|---:|
| B0 | 32,004.100088 | +0.737625% |
| X1 | 24,040.497860 | +0.553066% |
| X2 | 16,720.134078 | +0.384010% |
| X3 | 10,847.374281 | **+0.248795%** |

Relative to X3, X4 adds **3,642 standard cells**, including **518 sequential
cells**. The mapped depthwise bank occupies 9,636.632331 library area units.
The measured X4 RTL shares one `xmac8_products` block (3,313.021153 units)
between Xqmac8 and Xdwmac8, with a separate `xqmac8_reduce` block (760.652969
units); there is no monolithic `xqmac8` instance in this configuration.
Mapped `xrequant` area is 7,470.562875 units. Netlist instance checks confirm
these blocks are integrated. Count the shared products once; the depthwise-bank
area excludes them. Whole-core area increments also include integration logic
and changes from global mapping, so individual module areas are not isolated
feature costs.

X4 meets the common target with **+0.510475 ns setup margin**. This is about
0.503452 ns more margin than X3, while X1 and X2 retain more margin than X4.
The worst register-to-register path starts at
`dut/ieu/c/BaseRdWReg/q_reg[0]` and ends at
`dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[16][63]`, with 149 logic levels.
Independent reload reports arrival 24.358149 ns and required time 24.868624 ns.
Official comparison JSON uses the original machine metrics' four-decimal
arrival values. These are whole-core pre-layout estimates with ideal clocks,
enclosed wire loads and retained TIM-134 high-fanout modeling. They do not
establish physical timing closure, Fmax or an isolated causal timing effect
of the ISA change.

All **701 normalized SDC commands match B0, X1, X2 and X3 exactly**. Tool/library/PVT,
IO/driver/load/reset constraints, compile flags, flow hash, one-core resource
policy and final electrical/timing cleanup policy match. Both 16 KiB caches
and predictor arrays use standard cells (`USE_SRAM=0`); external simulation RAM
is excluded. The 209-source measured configuration hash is
`9129b418c009d958ce61c267ddcbfaa4678188a7894b263a3cf603f8578d060e`.
Preparation verified the archived depthwise-MAC configuration. The source
changes from X3 add `xdwmac8.sv` and its controller/datapath/configuration
integration; existing post-increment support is retained.

The independent read-only review loaded and linked the final DDC, reproduced
exact area and zero electrical/timing violations, and confirmed unchanged
constraints and checkpoint checksum. Four explicit and three native recovery
checkpoints are recorded. Final DDC SHA-256:
`b28a3c71082336604c9d70bbc535163eb0c978f782736ba2da2de7a6bf06a03d`.
Full constraint reports retain DC's implicit zero-leakage optimization goal;
it is not an electrical/timing limit or a measured power result.

The original access blocker is preserved in
[the earlier preflight](preflight-20261118-blocked.json); the
[passed preflight](preflight.json) records restored `ee6455` access before launch.
The protected library was not copied, and setup/constraints were not changed.
See the [result](summary.json), [review](review.json), [attempt history](attempts.json),
[B0 comparison](comparison-b0.json), [X1 comparison](comparison-x1.json),
[X2 comparison](comparison-x2.json) and [X3 comparison](comparison-x3.json).
Raw reports, mapped outputs, input hashes and independent-review evidence are
in ignored `synth/results/20261119T003058Z-126ad3376ab5/`; DDC binaries remain on ws24.

```sh
python3 tools/nthu_synth.py compare 20261117T024602Z-de7378a9bd08 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261117T033243Z-36e67bbc04cd 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261117T064110Z-8e2895462cf2 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261118T060003Z-da32fed2abaa 20261119T003058Z-126ad3376ab5
```
