# Reproducing the D1 ablation

Run from the Stage 3 worktree. The archive repository must contain the ignored, original compiler captures under `build/profiling/compiler/<capture-id>` and the Stage 1 source tarballs. The Stage 3 exporter uses the repository's pinned xPack tools under `.deps/xpack-riscv`. The example assumes a sibling checkout named `arch_project`. Use a fresh directory or label at every run.

```sh
archive=$(cd ../arch_project && pwd)
stage=build/experiments/post-x5/stage-3
mkdir -p "$stage"
# Set up .deps/xpack-riscv from the original pinned installation if needed.
python3 -m tools.cvw.post_x5.stage3_export "$archive" "$stage/export-fresh"
```

The exporter checks all captured files and the build snapshot, parses the two byte-identical retirement captures, independently decodes executed custom instructions and the caller/return/output addresses, and writes an input package with the original ELFs. It also checks the X3 and X4 exports against their retained workload contracts. The D1 application's compiled pass banner says X3. The D1 contract records both the D1 capture and hardware label X3.

## Matched per-mnemonic series on macOS

The local workflow uses Homebrew Verilator 5.046, `gmake`, the macOS command-line build tools, the pinned Wally checkout and original xPack binutils. It rebuilds the historical observer from the Stage 1 source tarball for each hardware configuration and compares the integration manifest to the corresponding Stage 1 receipt. Its only design-file change is to add eleven committed post-increment opcode/funct3 counters to the original testbench include. The historical custom monitor still rejects reserved encodings. Every run gets private files and a copy of the digest-bound simulator. Two full simulations can run at once, with three build jobs.

```sh
bash tools/cvw/post_x5/stage3_local.sh "$archive" "$stage/export-fresh" "$stage/diagnostic-fresh"
python3 tools/cvw/post_x5/stage3_collect_local.py "$stage/diagnostic-fresh" "$stage/verified-fresh" \
  "$archive/results/experiments/post-x5/stage-1"
uv run --offline --with matplotlib python -m tools.cvw.post_x5.stage3_report \
  "$stage/verified-fresh" "$stage/export-fresh" "$archive/results/experiments/post-x5/stage-1" \
  "$stage/reported-fresh"
```

Use the following cross-check after collecting and reporting the WSL series. This checks the complete original event set at the invocation and each operator against the supplementary RTL run, then stores per-mnemonic receipts alongside the WSL output.

```sh
python3 tools/cvw/post_x5/stage3_crosscheck.py "$stage/verified-fresh" "$stage/reported-wsl"
```

The report generator outputs the per-checkpoint and per-operator tables, exact speedup identity, source-difference audit and the PNG, PDF and SVG figure. Per-operator windows follow linked JAL targets and independently verified Spike return addresses. For each event the family table reports the difference between the full invocation and the 64 unit sums as invocation overhead. The full-model collector verifies all historical Stage 1 event totals for both matched controls, complete output, command and source identities, per-unit Spike retirements, all 22 custom instruction forms, and the complete D1 repeat.

## Original WSL simulator

These commands run on the existing Ubuntu-22.04 WSL host. Upload the verified local export directory to `$project/export`, and copy `stage3_run.py` and `stage3_setup.sh` into `$project/tools/cvw/post_x5/`. Keep both accepted Stage 1 projects available on the same filesystem. From WSL run the following commands, where `$project` is the absolute path of a fresh Stage 3 project.

```sh
bash "$project/tools/cvw/post_x5/stage3_setup.sh" "$project" \
  /home/mat/code/arch_project-post-x5-s1-20261202-a06 \
  /home/mat/code/arch_project-post-x5-s1-20261202-a05 \
  stage1-20261202-a06 stage1-20261202-a05
python3 "$project/tools/cvw/post_x5/stage3_run.py" "$project" \
  "$project/build/experiments/post-x5/stage-3/stage3-fresh"
```

The Windows PowerShell helper `stage3_launch.ps1 -Project <absolute-WSL-project> -Label <fresh-label>` launches the same supervisor under a Windows-owned WSL process. The original WSL observer distinguishes post-increment load and store opcode classes. The diagnostic above separates the load and store width/signedness forms. Copy the WSL attempt's `runs/` and `run_manifest.json` back before using `stage3_report`. For a collector-only failure with complete passing D1 RTL receipts, `--recover-d1 <earlier-attempt>` retains the earlier raw measurements and repeats their verification before the controls run. Both attempt directories remain available for auditing.
