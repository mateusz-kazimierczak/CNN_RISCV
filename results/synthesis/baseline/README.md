# CV-Wally baseline: capacitance repair verified

B0 repair `20261117T024602Z-de7378a9bd08` completed with **zero electrical/timing
violations**, using the original final checkpoint and unchanged constraints.
Strict fetch validation passed. An independent read-only reload reproduced
area, timing and zero violations, and confirmed the final DDC was unchanged.
The repair took **8 min 48 s** after the original **3 h 32 min 15 s** mapping run.
X1 completed with +0.183544% cell area and positive timing margin at the same
target; its independent checkpoint reload is verified. X2's matched reports
also pass at +0.352262% area over B0, with independent checkpoint verification
complete. X3 passes all three comparisons and independent checkpoint review at
+0.487617% area over B0; [X4](../x4/README.md) now passes all four comparisons and independent checkpoint reload. See the
[X1 comparison](../x1/README.md), [X2 comparison](../x2/README.md) and
[X3 comparison](../x3/README.md).

| Measurement | Original B0 | Repaired B0 |
|---|---:|---:|
| Clock target | 25 ns | 25 ns |
| Total mapped cell area, library units | 4,338,771.873672 | 4,338,801.608518 |
| Standard cells | 1,158,114 | 1,158,119 |
| Sequential cells | 368,268 | 368,268 |
| Maximum-capacitance violations | 54 | **0** |
| Maximum-transition violations | 0 | **0** |
| Setup violating paths / TNS | 0 / 0 ns | **0 / 0 ns** |
| Worst arrival | 24.868587 ns | 24.868587 ns |
| Setup slack | +0.0000686646 ns | +0.0000686646 ns |
| Unexpected blackboxes / unresolved references | 0 / 0 | 0 / 0 |

DC resized drivers and adjusted buffering in a dedicated incremental
`-only_design_rule` pass, adding a net five standard cells. Cell area increased
by **29.734846 library units (0.000685%)**. One DFF was upsized from X1 to X2;
the sequential-cell count and RTL/configuration inputs are unchanged.

All **701 normalized SDC commands** match across the original baseline,
repaired netlist and independently reloaded final checkpoint. No clock, IO,
reset exception, driver/load or library limit was relaxed. The current flow
uses the same final cleanup policy and mandatory electrical/timing gate for
future configurations; the complete constraint report is also retained.

The critical register-to-register path remains
`dut/ieu/c/RdMReg/q_reg[1]` →
`dut/priv.priv/csr/counters/HPMCOUNTER_REGW_reg[16][63]`, through forwarding,
datapath and CSR counter logic. Setup margin is essentially zero. Timing uses
ideal clocks and an enclosed wire-load model; TIM-134 models one high-fanout
net using fanout 1000. This is a clean **pre-layout estimate**, not physical
signoff or a measured maximum operating frequency.

The unfiltered constraint report retains DC's implicit `max_leakage_power=0`
optimization goal and its violation. It is not an electrical/timing limit or a
claimed power result. The closure report explicitly covers timing,
capacitance, transition, fanout, cell degradation, pulse/period and connection
rules; all are clean.

Both 16 KiB caches and predictor arrays retain unchanged `USE_SRAM=0`
standard-cell mapping; external simulation RAM is excluded. I-cache, D-cache
and target predictor account for about 38.4%, 38.4% and 18.6% of total cell
area. Another 91 intrinsic constant cells are excluded from the standard-cell
count above.

The bounded run used one core, 16 CPU hours / 24 wall hours and 16 GiB virtual
memory per process. The final netlist/SDC, reports and checkpoint hashes are
archived; DDC binaries stay on ws24. Qualified checkpoint smoke
`20261117T024425Z-1e9292648f9a` passed, as did all 37 offline checks.

See the [reviewed result](summary.json), [closure review](review.json),
[repair status](repair-status.json), [attempt history](attempts.json),
[original 54-violation result](20261116T134041Z-6f1fc4c1f4f8.json),
[original violation details](20261116T134041Z-6f1fc4c1f4f8-review.json) and
[reproduction command](../../../synth/README.md#repair-a-mapped-baseline-without-repeating-mapping).
Raw repaired reports and read-only review evidence are in ignored
`synth/results/20261117T024602Z-de7378a9bd08/`. The earlier failed access check
and overbroad power-goal gate remain in the attempt history.

## Previous 10 ns attempts

The active setup is now the professor's ws24/SAED32 environment. A production
runner smoke on 2026-11-16 successfully loaded the course RVT TT / 1.05 V / 25°C
library and mapped a registered adder using DC X-2025.06 `compile_ultra`.
See the [qualified smoke record](../ws24-smoke/summary.json),
[setup](../../../synth/README.md) and [remaining CAD runs](../../../docs/final-cad-plan.md).

This resolves the earlier startup/library-access blocker. It does **not** supply
core area or critical-path results. The first baseline attempt reached elaboration/linking and passed the design
check, then stopped before mapping because the wrapper rejected the TIM-134
high-fanout timing-model warning. The warning policy has been corrected without
changing RTL or constraints. The qualified retry was killed after 4 hours
46 minutes during optimization (exit 137). The configured four-hour CPU limit
is a likely cause, but the log does not identify the killer. No final mapped
netlist or final area/timing reports were produced. See the [failed result](20261116T080612Z-94281294d8f2.json)
and [attempts](attempts.json).

The last optimizer progress row showed roughly 8.49 ns of negative slack at the
10 ns target. It is an unfinished diagnostic, not an accepted timing or area
measurement. The new retry adds checkpointing, relaxes the common clock target
and raises the runtime budget. Raw failed-run evidence is preserved under
`synth/results/20261116T080612Z-94281294d8f2/`.

## Prepared measurement cohort

Five manifests cover B0/B1 hardware and X1–X4; X5 reuses X4 hardware. Preparation
checks the configuration and modified synthesizable source hashes against the
recorded full-model RTL simulations. The baseline header remains
`492989e18ecf6cd27aaed40f3f0ac0153c9dd41a2c336f9740c801e3cfdf4a21`.

The synthesis boundary is `wallypipelinedcorewrapper` with both 16 KiB caches and
unchanged `USE_SRAM=0`, excluding external behavioral simulation RAM. Cache arrays
map to standard cells. All stages share one library/corner, clock/IO constraints,
input driver/output load, reset exception and mapping settings.

```sh
python3 tools/cvw/prepare_synth.py --stage all
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json --dry-run
```

The validated production-runner smoke ID is `20261117T024425Z-1e9292648f9a`.
Its fetched raw evidence remains in ignored `synth/results/<id>/`. A core run
requires this matching fetched smoke plus the explicit `--allow-full-core` flag.

## Historical ws25 failure

The former ws25 smoke `20261018T070704Z-71a7d2bf0c54` failed before mapping with
`Fatal: Design Compiler is not enabled. (DCSH-1)`. Its original
[status record](status.json) and ignored raw logs remain historical evidence.
That setup used a different DC release/library corner and is retired for new
jobs; do not mix it with the ws24 measurement cohort.
