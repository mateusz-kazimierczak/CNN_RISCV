# CAD runs needed for the final submission

The assignment requires CV-Wally cycle/CPI/speedup evidence, maximum frequency
**or critical path**, and area estimated with DC or RTL Architect and SAED32/28
libraries. It recommends speedup/area. Packed MAC and requantization are required;
post-increment and the depthwise bank supply additional architecture work.

This plan uses the [course setup](../synth/README.md) on ws24 and retains the
already measured RV64IMC processor. It does not require replacing that processor
with the tutorial example or implementing another model/ISA extension.

## Fixed experimental contract

- CV-Wally `712ee9719467e9e9987cebd55926ae8e01b08770`, clean source plus verified
  project extension patches.
- Real `wallypipelinedcore` including 16 KiB four-way I/D caches, 64-byte lines,
  unchanged `USE_SRAM=0`; external simulation RAM excluded.
- SAED32 RVT TT / 1.05 V / 25°C; one identical library and hardware boundary.
- DC X-2025.06, `compile_ultra -no_seq_output_inversion -no_boundary_optimization`,
  followed by incremental `-only_design_rule` cleanup, `MAXOPT=0`, one tool
  thread. No retiming in the primary comparison. Require zero electrical/timing
  violations; preserve the full report of power/area optimization goals separately.
- Revised common target 25 ns, 0.1 ns uncertainty, 1 ns I/O delays, professor's
  DFF driver/load and reset false path. These are declared assumptions.
- Report standard-cell cache area explicitly. Switching to SRAM macros is a
  separate experiment requiring wrapper equivalence and new simulation evidence.
- Retain DC TIM-134 high-fanout-cap warnings as a timing-model limitation;
  other timing warnings/errors fail validation.
- Archive inputs/hashes, tool banner, PVT/library report, commands, all warnings,
  check reports, mapped netlist, constraints, area, ten timing paths and cell counts.

## Run matrix and priority

| Order | Tool / run | Minimum coverage | Deliverable / acceptance |
|---|---|---|---|
| 1 | DC smoke | Registered 32-bit adder | Updated production runner loads the course DB, maps, passes checks and fetches valid metrics |
| 2 | DC baseline | B0 core, also used by A0/B1 software | Baseline mapped area, critical path, timing slack, netlist, hierarchy/cell breakdown |
| 3 | DC ISA progression | X1, X2, X3, X4 cores, one at a time | Incremental and cumulative area/timing overhead with matched assumptions |
| 4 | RTL simulation (existing Verilator, or qualified VCS) | One microbenchmark, pointwise and depthwise operators, software/X1/X2 as applicable | Clean measured kernel windows; instructions/output, cycles/output, exact outputs and custom counts |
| 5 | Evidence/report generation | Existing full-model A0/B1/X1–X5 cycles + new synthesis | CPI, cycle speedup, area overhead, critical paths, speedup/cost and remaining bottlenecks |
| 6 | RTL Architect full, supplementary | First B0, then X4 | Physical-estimation cross-check using the same core/cache/constraints; keep separate from DC results |
| 7 | Timing sweep, conditional | Only cores needing it or an explicitly selected frequency study | Re-synthesize matched clock targets; document timing feasibility instead of claiming target frequency as Fmax |

The minimum new hardware-cost campaign is **one smoke + five core syntheses**.
There is no separate B1 core: it is the same hardware as A0/B0. There is no X5
core: archived evidence verifies that X5 reused the exact X4 RTL simulator and
configuration. D1 is a software control, not another hardware build.

RTL Architect, SRAM-NDM creation, VCS migration and power measurements are not
all required to meet the assignment. Prioritize the required DC results and
missing operator measurements. A successful DC synthesis does not qualify
RTL Architect, ICC2 Library Manager, or VCS licenses.

The initial 10 ns baseline was killed during optimization after roughly
4 hours 46 minutes, with 8.49 ns of negative slack in the last unfinished
progress row. The new 25 ns (40 MHz target) cohort adds margin and uses
16 CPU hours per process / 24 wall hours, still one CPU and 16 GiB virtual
memory per process. These are bounded retry assumptions, not frequency results.
The native pre-delay checkpoint plus constrained/mapped/post-DRC/final DDC snapshots protect
completed work; see the [recovery commands](../synth/README.md#checkpoint-and-recovery).

The accepted B0 result is DRC-only continuation `20261117T024602Z-de7378a9bd08`,
which repaired all 54 capacitance violations from original mapping
`20261116T134041Z-6f1fc4c1f4f8`. Cell area is 4,338,801.608518 library units
(+0.000685%), worst arrival is 24.868587 ns, and electrical/timing violations
are zero. All 701 SDC commands are unchanged. An independent final-DDC reload
reproduced closure, area and timing. Setup margin is essentially zero; this is
a pre-layout estimate, not physical Fmax. The repair took 8 min 48 s after the
original 3 h 32 min 15 s mapping run. Course-library access is restored and smoke
`20261117T024425Z-1e9292648f9a` passed. See the
[baseline review](../results/synthesis/baseline/README.md) and
[repair status](../results/synthesis/baseline/repair-status.json).
X1 `20261117T033243Z-36e67bbc04cd` completed in 2 h 23 min 2 s. Its complete
setup and all 701 SDC commands match accepted B0. Cell area is 4,346,765.210746
library units (+0.183544%); worst arrival is 23.8401 ns and slack is +1.02854 ns.
Electrical/timing violations are zero. The mapped Xqmac8 module is present.
Strict report validation, baseline comparison and independent final-DDC reload
all passed. The original read-only review had completed despite the connection
loss; fetched outputs now confirm closure, unchanged area and all 701 SDC commands.
See the [X1 review](../results/synthesis/x1/README.md).

X2 `20261117T064110Z-8e2895462cf2` completed after X1 checkpoint verification was
confirmed. Its matched comparisons passed: area 4,354,085.574528 library units,
+0.352262% versus B0 and +0.168409% versus X1; arrival 23.9052 ns and slack
+0.963474 ns at 25 ns. Electrical/timing violations are zero, and both extension
blocks are mapped. All 701 SDC commands match. Independent X2 checkpoint reload
and linking passed after library access was restored; exact area, timing,
electrical closure and unchanged final checksum were confirmed.
See the [X2 comparison](../results/synthesis/x2/README.md).
X3 `20261118T060003Z-da32fed2abaa` completed in 2 h 56 min 54 s with the same
setup and all 701 SDC commands as B0, X1 and X2. All three comparisons and the
independent checkpoint reload passed. Area is 4,359,958.334325 library units:
+0.487617% over B0, +0.303516% over X1 and +0.134879% over X2. Arrival is
24.861601 ns, with only +0.00702286 ns slack and zero electrical/timing
violations. Its 208-source configuration matches archived post-increment RTL
evidence. See the [X3 comparison](../results/synthesis/x3/README.md).
X4 `20261119T003058Z-126ad3376ab5` completed in 5 h 29 min 53 s. All four
comparisons and independent checkpoint reload passed. Area is 4,370,805.708606
library units: +0.737625% over B0, +0.553066% over X1, +0.384010% over X2 and
+0.248795% over X3. Arrival is 24.358149 ns with +0.510475 ns slack and zero
electrical/timing violations. All 701 SDC commands match the four references.
The expected shared products, Xqmac8 reduction, Xrequant and depthwise bank are
mapped. See the [X4 comparison](../results/synthesis/x4/README.md).

## 1. Validate the updated runner

From the Mac repository root:

```sh
python3 -m unittest discover -s synth/tests -v
python3 tools/nthu_synth.py doctor
python3 tools/nthu_synth.py submit --config synth/configs/smoke.json
python3 tools/nthu_synth.py fetch <printed-smoke-id>
```

The smoke must have `state=SUCCEEDED`, positive area/cell count, constrained
numerical timing, zero unexpected blackboxes, clean design/timing/library reports
and a mapped netlist/SDC, plus zero electrical/timing violations. Use the newly
fetched ID for the core launch gate.
Earlier manual smoke evidence proves access/license/mapping but is not a
substitute for qualifying the updated collector.

## 2. Freeze and inspect all hardware inputs

```sh
python3 tools/cvw/prepare_synth.py --stage all
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json --dry-run
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_x1.json --dry-run
```

Preparation verifies each measured configuration and modified synthesizable RTL
hash. It also checks that ordinary base ISA/cache parameters agree. Review the
stage manifests and `build/cvw/cad/<stage>/source-identity.json`. The provided
scripts remain unchanged; adaptation hashes are retained in native workspaces.

## 3. Review the completed DC cohort

B0 is accepted as `20261117T024602Z-de7378a9bd08`; X1, X2, X3 and X4 have
passed their matched comparisons and independent checkpoint reviews. The
primary DC cohort is complete. X5 uses the exact X4 hardware. Review saved
results without relaunching:

```sh
python3 tools/nthu_synth.py compare 20261117T024602Z-de7378a9bd08 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261117T033243Z-36e67bbc04cd 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261117T064110Z-8e2895462cf2 20261119T003058Z-126ad3376ab5
python3 tools/nthu_synth.py compare 20261118T060003Z-da32fed2abaa 20261119T003058Z-126ad3376ab5
```

For subsequent CAD studies, keep foreground sessions open; inspect `status`
and `logs` after a disconnect.
Do not launch an automatic sweep or discard failed jobs. In particular, watch
for unmapped memories, library warnings, combinational MAC/requant paths,
post-increment register-file/forwarding overhead and depthwise bank state.

Use `compare <baseline-id> <stage-id>` for cumulative area overhead. Use adjacent
core IDs for incremental cost. Save both; report absolute cell area as well as
percentages. B0/B1 software results share the baseline hardware row, and X4/X5
share the final hardware row.

If an initial target misses timing, retain the failed-target result. Select a
feasible common period and rerun the primary cohort consistently, or label
separate timing-study cohorts. Do not mix different constraints in an area table.

## 4. Operator-level cycle measurements

The targeted B1, X1 and X2 runs for K=16 and K=320 dots, pointwise node 4, and depthwise node 8 are complete. All outputs passed and all 12 RTL instruction counts matched Spike. See the [verified kernel results](../results/cvw/kernel-windows/README.md). The following describes the original measurement plan, including optional additional node coverage.

Existing full-model simulations already supply authoritative cycle counts/CPI
for A0, B1 and X1–X5. They do not need commercial VCS reruns merely to replace
the simulator name. Existing replay programs, however, report total test-program
cycles including setup/checks, so they are insufficient for cycles/output.

Instrument entry/return commit windows in the existing real-core replay harness:

- Dot-product microbenchmark (short and long reductions).
- Pointwise nodes 4 and 58 (short and long channel reductions).
- Depthwise operator(s), including the border case; isolate X1 → X2 requant effects.
- B1 → X1 → X2 on identical input data and boundaries; later-stage operator
  measurements can strengthen extension analysis but are secondary.

Exclude setup, poisoning, oracle checks and printing. Count pipeline stalls
inside the kernel window. Divide by the operator output tensor element count,
not the 1,000 classifier outputs. Check all output bytes and custom retirements.
Keep these isolated-kernel results distinct from full inference and cache state.

If VCS is chosen, first qualify its executable/license and the professor's hello
flow, then port the existing pinned testbench/HTIF monitor without changing the
ELFs or measurement boundary. This qualification is additional work, not a
prerequisite for accepting the existing Verilator evidence.

## 5. Build the final performance/cost table

Rows: A0, B1, X1, X2, X3, X4, X5. Columns:

- Instructions, cycles, CPI, cycle ratio against A0 and B1.
- Hardware identity and mapped core area; adjacent/cumulative area overhead.
- Target period, worst path/critical-path description, slack and memory treatment.
- Code size, memory instructions/MAC and custom-op utilization from existing data.
- Supported speedup/area comparison and the next measured bottleneck.

At a shared feasible clock, cycle speedup is `C_base / C_stage`. If comparing
separately established operating frequencies, elapsed-time speedup is
`(C_base / C_stage) * (f_stage / f_base)`. Normalize area as `A_stage / A_base`
and report `speedup / normalized_area`. Never derive Fmax by taking the inverse
of a target period or an I/O-inclusive path arrival. Critical-path evidence is
sufficient under the assignment; post-layout signoff is not required.

X3's archived cycle saving is only 2.41% versus X2, so its extra write port and
forwarding need an explicit cost discussion. X4's main cycle comparison includes
D1 software correction; do not assign D1 invented cycles or attribute the whole
X3→X4 change solely to the bank ISA. X5 improves software at unchanged hardware.

## 6. Supplementary RTL Architect physical estimation

Generated native workspaces use the professor's scripts, with the common project
constraints and measured core configuration. Transfer only project workspace
sources; technology DB/LEF/NDM data must remain on the department server.

On the Mac:

```sh
tar -C build/cvw/cad -czf build/cad-workspaces.tar.gz B0 X1 X2 X3 X4
ssh nthu-ee-ws24 'mkdir -p ~/synthesis_jobs/professor-workspaces; tar -xzf - -C ~/synthesis_jobs/professor-workspaces' < build/cad-workspaces.tar.gz
```

On ws24, using tcsh:

```tcsh
cd ~/synthesis_jobs/professor-workspaces/B0
setenv WALLY "$cwd"
source synthDC/environment.csh
cd synthDC
make stdcellndm
make rtlarch OUTPUTDIR=runs/b0-rtlarch-01
```

Inspect the standard-cell NDM build's workspace check and generated timing views.
For X4, reuse this NDM rather than rebuilding it:

```tcsh
cd ~/synthesis_jobs/professor-workspaces/X4
setenv WALLY "$cwd"
setenv CAD_STDCELL_NDM ~/synthesis_jobs/professor-workspaces/B0/synthDC/lib/ndm/saed32rvt.ndm
source synthDC/environment.csh
cd synthDC
make rtlarch OUTPUTDIR=runs/x4-rtlarch-01
```

The native `make dc TECH=saed32psyn` path is a further optional topographical
comparison. Physical flows need their own qualification and report inspection;
completion messages alone are not validated final measurements. Do not compare
DC and RTL Architect area as if they were one homogeneous measurement cohort.
No SRAM NDM is needed for the primary core configuration. A separate macro-based
study requires functional SRAM wrapper validation before joining any cycle claims.

## Completion criteria

The CAD portion is complete when the five comparable core rows have validated
mapped area and critical-path/timing evidence; the remaining normalized operator
metrics are measured; and a traceable performance/cost table can answer the
instructor's five report questions. Preserve raw evidence and add compact
summaries/figures to the repository. The final 6–8 page report and presentation
then explain the implementation and tradeoffs; they do not require new models,
extra ISA features or an FPGA demonstration.
