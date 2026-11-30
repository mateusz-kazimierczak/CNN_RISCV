# ws24 Design Compiler qualification

Current qualification `20261117T024425Z-1e9292648f9a` completed and was fetched
with strict validation. It reloaded a mapped registered-adder checkpoint,
inherited its 25 ns constraints, and ran the dedicated incremental
`compile_ultra -only_design_rule` pass using DC X-2025.06 and the course
SAED32 RVT TT / 1.05 V / 25°C library.

Area remained 440.431557 library units and cell count remained 102; worst arrival
is 3.86442 ns and slack is +21.0129 ns. There are no unresolved references,
unexpected blackboxes, or electrical/timing violations. These are smoke
measurements, not CV-Wally area or physical clock-frequency results.

The electrical/timing report explicitly checks setup/hold, capacitance,
transition, fanout, cell degradation, pulse/period and connection rules.
The full constraint report is retained separately: DC's implicit zero-leakage
optimization goal is not treated as a circuit timing/electrical limit. The
worker, Tcl flow and fetcher independently reject electrical/timing violations.

The [compact record](summary.json) contains report/source hashes, inherited
checkpoint lineage, professor-script provenance, limits and tool identity.
Raw reports, netlist, SDC and logs remain in ignored
`synth/results/20261117T024425Z-1e9292648f9a/`. The current flow saves constrained,
mapped, post-DRC and final DDC/SDC snapshots. Checkpoint binaries remain on ws24.

The run uses 16 CPU hours / 24 wall hours, one core and 16 GiB virtual memory
per process. It qualifies the DRC-only continuation used for the baseline repair;
NDM generation, RTL Architect and VCS remain separate qualifications.

Historical [fresh 25 ns qualification](20261116T133638Z-1e4c93630594.json) and
[10 ns qualification](20261116T080334Z-263fda657ace.json) remain preserved.
The former proved native pre-delay checkpoint creation and normal incremental
recovery; normal incremental optimization changed sequential mapping and PPA.
The current DRC-only smoke retained the original cells and area.
