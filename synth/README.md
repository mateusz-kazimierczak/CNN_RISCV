# Course CAD workflow on ws24

The active setup follows the instructor-provided files in `cad_scripts/`:

- SSH: `bigbird.ee.nthu.edu.tw:11922` → `ws24:22`, account `u115123101`.
- CentOS 7; account must belong to `ee6455`.
- Design Compiler **X-2025.06**, using `08-synthesis.csh 2025.06`.
- RTL Architect **2022.12-sp6**, using `08-rtl_arch.csh 2022.12-sp6`.
- SAED32: `/usr/cadtool/ee6455/SAED32_EDK`.
- Standard cells: RVT, **TT / 1.05 V / 25°C**, `saed32rvt_tt1p05v25c.db`.
- Library Compiler: `/usr/cadtool/cad/synopsys/lc/2018.06`.

The earlier ws25/DC-2020.09/demo-library setup is retired for new jobs. Its job
manifests and results remain historical evidence; they are not rewritten.
The [CAD run plan](../docs/final-cad-plan.md) defines the measurements still needed.

## Local configuration and access

`tools/nthu_synth.py` uses local Python 3.9+ and standard-library modules. Site
settings are in ignored `synth/configs/nthu.local.json`; the example supplies
current paths but leaves permission attestations false. Existing local settings
have been migrated to ws24, with a backup under ignored `build/cad-setup-backups/`.
No passwords or private keys belong in these files.

The Mac SSH config has `nthu-ee-bigbird` and `nthu-ee-ws24` aliases. New job
commands enforce batch authentication and trusted host keys on both hops.
Foreground execution is the default: keep the controlling connection open.
Detached/scheduler modes remain explicit alternatives for sites that authorize them.

```sh
ssh nthu-ee-ws24
# On the workstation: groups must include ee6455.
# Back on the Mac, from the project root:
python3 tools/nthu_synth.py doctor
python3 -m unittest discover -s synth/tests -v
```

Doctor checks SSH, group membership, DC version, course-library readability,
remote utilities, and RTL Architect/physical-library paths. Finding an executable
or a readable library does not prove successful compilation or a tool license.

## Automated Design Compiler flow

The adapter in `synth/tcl/run_dc.tcl` uses the professor's standard-cell selection,
DesignWare library, DFF input driver/output load, fanout limit, reset exception,
constant-net buffering and `MAXOPT=0` compile-ultra options. The original supplied
scripts are packaged verbatim under each job's `scripts/professor/` and hashed.
They remain unchanged in `cad_scripts/`.

Deliberate adaptations:

- Explicit ordered RTL/header manifests, rather than collecting unrelated files.
- Job-local caches, temporary files, SVF, logs and outputs.
- Common project constraints: 25 ns target, 0.1 ns uncertainty, 1 ns input/output
  delays, `DRIVE=FLOP`, reset false path, `MAXOPT=0`, one CPU core.
- Generic arithmetic is checked for blackboxes **after** mapping. Built-in
  constant pseudo-cells are distinguished from unresolved hardware modules.
- DC 2025.06 mapped area comes from `report_area`; the old design `area` attribute
  is unavailable. Library reporting targets the SAED32 library, not synthetic SLDBs.
- The timing gate retains TIM-134 fanout-model warnings as a documented
  pre-layout approximation; every other timing warning/error remains fatal.
- A zero tool exit is insufficient: the worker requires successful checks,
  numerical area/timing, cell counts, mapped Verilog/SDC and a completion marker.
- New jobs run a final incremental design-rule-only pass, prioritize electrical
  rules, and require the electrical/timing constraint report to contain no
  violations. The full report also retains optimization goals, including DC's
  implicit zero-leakage goal, which is not an electrical/timing limit.
  Clock, IO and library limits are not relaxed. The worker and
  fetcher both enforce closure; historical runs retain their original status.

Run the tiny registered-adder smoke first:

```sh
python3 tools/nthu_synth.py submit --config synth/configs/smoke.json --dry-run
python3 tools/nthu_synth.py submit --config synth/configs/smoke.json
# Substitute the printed job ID:
python3 tools/nthu_synth.py fetch <smoke-job-id>
```

A matching successful **fetched** smoke is required for a core launch. Each job
is isolated under `~/synthesis_jobs/<job-id>/`; fetch writes ignored
`synth/results/<job-id>/`. `status`, `logs` and `fetch` use the routing saved in
that job's manifest, so historical jobs retain their original host information.
After an interrupted connection inspect the saved job before any retry. Do not
remove `.active` until its recorded owner is confirmed no longer running.

## Checkpoint and recovery

DC X-2025.06 writes `CHECKPOINT_PRE_DELAY.ddc` before delay optimization,
inside each job’s `checkpoints/automatic/`. The flow enables the documented
`compile_checkpoint_phases` switch. This version prints an obsolete/ignored
diagnostic, but live A/B smoke runs created the checkpoint only with the switch
enabled. The production flow therefore verifies actual snapshot creation.
Explicit atomic DDC/SDC snapshots
are also saved at `00-constrained`, `10-mapped`, `15-drc`, and `20-final`. Their sizes and
SHA-256 values are recorded in `reports/checkpoints.tsv`. Successful new jobs
must contain all four explicit checkpoint records (historical jobs require their
original three). A snapshot is a recovery
artifact, not an accepted final area/timing measurement.

Large checkpoint binaries stay on ws24; normal `fetch` retrieves reports and
checkpoint metadata without transferring all DDC files. List/hash them with:

```sh
python3 tools/nthu_synth.py checkpoints <source-job-id>
```

A terminal source job can be resumed into a **new** isolated job:

```sh
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json \
  --allow-full-core --smoke-job <qualified-smoke-id> \
  --resume-job <source-job-id> --resume-checkpoint checkpoints/10-mapped.ddc
```

The tool requires identical input hashes, tool/library/PVT, constraints, scope,
mapping settings and flow. It copies the DDC on the server and checks its hash.
Mapped snapshots use incremental optimization; constrained/generic snapshots
restart mapping. Native intermediate snapshots must pass `read_ddc`/link checks
on resume; a file left incomplete by a kill is not automatically accepted.
A resumed run is an incremental continuation, not a promise of an identical
netlist or PPA result; the smoke recovery test remapped sequential cells.
Resume lineage is retained in fetched summaries and flagged in comparisons.
Use a consistent final optimization policy for the primary comparison cohort.
For a resume dry-run, run `checkpoints` first to cache the metadata locally.

### Repair a mapped baseline without repeating mapping

`--drc-only` is an explicit repair migration. It allows the cleanup flow/policy
to change while requiring identical RTL/header hashes, tool/library/PVT, clock,
IO constraints, hardware scope and original mapping settings. The source DDC's
actual constraints are inherited without `reset_design`. The repair skips full
compilation and runs:

```tcl
set_cost_priority -design_rules
compile_ultra -incremental -only_design_rule -no_seq_output_inversion -no_boundary_optimization
```

Qualify the current flow with a fresh successful smoke, then run:

```sh
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json \
  --allow-full-core --smoke-job <new-qualified-smoke-id> \
  --resume-job 20261116T134041Z-6f1fc4c1f4f8 \
  --resume-checkpoint checkpoints/20-final.ddc --drc-only
python3 tools/nthu_synth.py fetch <repair-job-id>
```

Accept the repair only after electrical/timing constraints are clean, numeric timing remains
valid, final area is reviewed, and the design/link/blackbox checks pass. The
original baseline and repair lineage remain archived. Fresh X1–X4 jobs use the
same final cleanup policy and closure gate.

Course-library access was restored on 2026-11-17 after a temporary membership
failure. Updated checkpoint-based smoke `20261117T024425Z-1e9292648f9a` passed;
the B0 DRC-only continuation is `20261117T024602Z-de7378a9bd08`. See the
[repair status](../results/synthesis/baseline/repair-status.json): the continuation
and independent final-DDC reload passed with zero electrical/timing violations,
unchanged SDC commands, and a 0.000685% cell-area increase. The baseline review
is complete. X1 also passed strict reports and baseline comparison at +0.183544%
area with 1.02854 ns slack, and its independent final-DDC reload is verified.
X2's reports and both comparisons also pass at +0.352262% area over B0 and
+0.168409% over X1. Its independent DDC reload, linking and electrical/timing
checks pass; all 701 SDC commands and the final checksum are unchanged.
X3 also passes all three matched comparisons and independent checkpoint reload:
+0.487617% area over B0, +0.303516% over X1 and +0.134879% over X2, with
zero electrical/timing violations and only +0.00702286 ns slack. X4 also passes
all four matched comparisons and independent checkpoint reload: +0.737625%
area over B0, +0.553066% over X1, +0.384010% over X2 and +0.248795% over X3,
with +0.510475 ns slack and zero electrical/timing violations. All 701 SDC
commands match across the five cores. The primary DC cohort is complete;
X5 shares X4 hardware. See the [X4 comparison](../results/synthesis/x4/README.md)
and [X3 comparison](../results/synthesis/x3/README.md).
See the [X1 review](../results/synthesis/x1/README.md) and
[X2 comparison](../results/synthesis/x2/README.md).

## Exact measured core inputs

```sh
python3 tools/cvw/prepare_synth.py --stage all
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json --dry-run
```

Preparation creates separate owned overlays, checks the pinned clean CV-Wally
revision, verifies each header and modified synthesizable source against the
recorded full-model simulation, and freezes explicit input copies. Outputs are
`synth/configs/cv_wally_{b0,x1,x2,x3,x4}.json` and `build/cvw/cad/<stage>/`.
All ordinary base ISA/cache parameters must agree across stages.

Five hardware builds cover all accepted software checkpoints:

| Hardware | Workloads using it |
|---|---|
| B0 | LiteRT A0 (historically B0), optimized B1 |
| X1 | Packed MAC |
| X2 | Packed MAC + requantization |
| X3 | X2 + post-increment |
| X4 | X3 + depthwise bank; also X5 packed-stem software |

The boundary is `wallypipelinedcorewrapper`, with both 16 KiB caches and the
measured `USE_SRAM=0`. The external 128 MiB simulation RAM and testbench are
excluded. Cache arrays therefore map to standard cells. The tutorial's
`syn_sram_rv64gc_noAtomic` is a bring-up example, not the project baseline; it
also inherits disabled multiply/divide. Its configuration can be generated with
`make deriv` in CV-Wally; it does not require a separate instructor file.

Core launches are intentional, sequential operations. The current task prepares
and validates the setup; it does not launch the five core measurements.

```sh
python3 tools/nthu_synth.py submit --config synth/configs/cv_wally_b0.json \
  --allow-full-core --smoke-job <smoke-job-id>
python3 tools/nthu_synth.py fetch <baseline-job-id>
# Repeat for x1, x2, x3 and x4 after reviewing each result.
python3 tools/nthu_synth.py compare <baseline-job-id> <x1-job-id>
```

## Native professor flows and RTL Architect

Every frozen `build/cvw/cad/<stage>/` is also a native professor-flow workspace.
It contains the provided DC/RTL Architect/NDM scripts and a small Makefile. Only
necessary adaptations are made in generated copies: UTF-8 wrapper handling,
shared project timing assumptions, package-first deduplicated source order,
job-local DC cache, checked entry point and an optional `CAD_STDCELL_NDM` path.
`synthDC/professor-provenance.json` records both provided and adapted hashes.

On ws24, after transferring a workspace, set `WALLY` to that workspace root and
source `synthDC/environment.csh`, then enter `synthDC/`:

```tcsh
setenv WALLY "$cwd"
source synthDC/environment.csh
cd synthDC
make stdcellndm
make rtlarch OUTPUTDIR=runs/baseline-rtlarch-01
# Optional DC physical-estimation counterpart:
make dc TECH=saed32psyn OUTPUTDIR=runs/baseline-dc-topo-01
```

These native physical flows have **not yet been qualified on a project core**.
The NDM must pass its workspace checks; inspect reports and warnings, not only
an output directory or completion message. `RTLARCH_MODE=full` is fixed for final
area/timing. Reuse one server-side standard-cell NDM across stages by exporting
`CAD_STDCELL_NDM`; no SRAM NDM is needed for the primary `USE_SRAM=0` comparison.
DB/LEF/NDM technology data stays on the server and is never packaged or fetched.

## Interpretation and resource bounds

DC area is pre-placement cell area in library units. Timing is a constrained
pre-layout path; arrival includes I/O delay where applicable. A target period
is not measured Fmax, and `1/arrival` is not a valid general Fmax calculation.
The report may meet the assignment using critical-path evidence instead.
The 25 ns target is a new comparison cohort: the previous 10 ns baseline was
killed during optimization and still showed 8.49 ns negative slack in its last
unfinished progress row. That diagnostic motivates margin; it is not measured Fmax.

Comparison rejects mismatched tools, libraries/PVT, mapping options, drivers,
constraints, scope, blackbox policy, flow and professor-source hashes. The same
boundary/cache configuration is additionally checked during preparation.
Report core area and memory treatment explicitly; do not substitute unit-only
area or the tutorial's trimmed core for the measured processor.

Automated jobs use one core, nice 10, a 24-hour wall limit, 16 CPU hours per process,
16 GiB virtual memory per process, disabled core dumps and a per-user job lock.
Project-controlled writes stay below the physical home. This is workflow
containment, not an OS sandbox for arbitrary proprietary-tool behavior.
