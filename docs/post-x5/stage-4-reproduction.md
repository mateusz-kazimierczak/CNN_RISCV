# Reproducing Stage 4

Use a fresh experimental worktree, pinned xPack RV64 bare-metal toolchain, the verified native and profiling Spike binaries/extensions, pinned Wally, Verilator 5.046, the full oracle capture and the accepted X5 ELF. The project’s standard compiler setup supplies these dependencies. The local runs used macOS arm64 and the original WSL X5 simulator supplied the independent full-model repeats. Large build artifacts live in `build/experiments/post-x5/stage-4/`. Compact evidence lives in `results/experiments/post-x5/stage-4/`. The starting project revision was `0d947879305e94d10a9d38e1b6269173d3202de6`. [Run manifest](../../results/experiments/post-x5/stage-4/run_manifest.json) · [Per-job states](../../results/experiments/post-x5/stage-4/run_index.json)

Run the following from the clean isolated checkout using clean output directories. The archived receipt labels below reproduce the collector’s historical batch names. Use new attempt directories for any failed jobs. Batches within a single RTL run are sequential. The original experiment admitted at most two replay processes concurrently. Preserve the Phase A comparison and its control before evaluating new kernels.

```sh
stage=tools/cvw/post_x5/stage4
validation=tools/cvw/post_x5/stage4_validation
work=build/experiments/post-x5/stage-4
results="$PWD/$work/new-evidence"
export SALT_STAGE4_RESULTS="$results"
py() { uv run --python 3.12 --with-requirements tools/compiler/requirements.txt python "$@"; }
python3 "$stage/soc.py"

for tile in 2x4 1x2 1x4 2x2 4x2; do
    py "$stage/software.py" generate "$tile"
    py "$stage/software.py" verify "$tile"
    python3 "$stage/replay.py" prepare "$tile" --batch initial-a02
    python3 "$stage/replay.py" measure "$tile" --batch initial-a02
    python3 "$stage/replay.py" prepare "$tile" --batch remaining-a01 --nodes \
      3 6 7 11 13 16 18 20 21 25 27 29 31 34 36 38 40 43 45 47 49 51 53 55
    python3 "$stage/replay.py" measure "$tile" --batch remaining-a01
done
python3 "$stage/replay.py" measure 2x4 --batch initial-a02 --attempt repeat-a01
python3 "$stage/collect.py"
py "$stage/software.py" generate mixed --selection "$results/tile_selection.json"
py "$stage/software.py" verify mixed
```

The generator derives every base option from `experiments/hardware.json`, including the inherited inline-requantization node list. The collector verifies cross-tile inputs, outputs and MACs and writes the policy. The phase-B prototype is already implemented on this branch. Its Phase A flag combinations regenerate byte-identical 2×4 code. Machine build paths and debug sections affect whole ELF and manifest digests. Compare full allocated sections and each PT_LOAD address, flags, size and bytes before asserting executable-image equivalence. Linked per-node PCs come from each measured ELF and can change across variants. The archived raw Spike PC histograms, complete RTL logs/events and original invocation arguments are under each tile/batch receipt.

Each `software.py verify` executes all host builds and differential comparisons, a second seed-42 target, ordinary Spike and two independent capture profiles. The project’s original build context must have the canonical oracle under `build/compiler/oracle/` and linked extension libraries under `build/{xqmac8,xrequant,xpostinc,xdwmac8}/{ordinary,profile}/`, together with their hash-verified build dependencies. The replay runner includes the bank control after the requested nodes so that the original whole-ELF static audit also exercises Xdwmac8. Both 1×1 rejection and the failed, earlier pointwise-only audit are preserved in the run index. [Directed and regression commands](../../results/experiments/post-x5/stage-4/tests/index.json)

Export the three full-model inputs without modifying the frozen X5 contract. Each export carries its own verified ELF, output address and linked invocation/unit boundaries, Spike counts and expected output.

```sh
for variant in 2x4 4x2 mixed; do
    python3 "$validation/export_full.py" "$work/$variant" "$work/full-inputs/$variant"
done
```

The matched macOS fallback can be reproduced with the original Stage 1 checkout containing the preserved source handoff and local X5 preflight overlay. Set `STAGE1_ORIGINAL` to that checkout. The local runner uses a verified baseline inside its attempt directory to admit the next variants. Use the original Stage 1 X5 receipt as the comparison reference.

```sh
full="$PWD/$work/local-reproduction"
inputs="$PWD/$work/full-inputs"
baseline="$STAGE1_ORIGINAL/results/experiments/post-x5/stage-1/receipts/X5"
bash "$validation/setup_local_full.sh" "$full" "$STAGE1_ORIGINAL" "$inputs" \
    "$PWD/.deps/xpack-riscv" "$(brew --prefix verilator)"
python3 "$validation/run_full.py" "$full" 2x4 baseline-a01 --local-build
python3 "$validation/verify_receipt.py" "$full/attempts/baseline-a01" "$baseline" "$inputs/2x4" 2x4 --local
for variant in 4x2 mixed; do
    python3 "$validation/run_full.py" "$full" "$variant" "$variant-a01" --local-build
    python3 "$validation/verify_receipt.py" "$full/attempts/$variant-a01" "$baseline" "$inputs/$variant" "$variant" --local
done
```

For Linux, `setup_full.sh` copies the existing Stage 1 X5 simulator, pinned dependencies and receipt into an isolated stage-local hardware directory. Use `run_full.py` and `verify_receipt.py` without their macOS switches. The Windows-owned WSL deployment helper provides separate setup, upload, launch, status and collect operations with independently selected project and attempt labels. It reads the original Stage 1 a05 evidence. [WSL helper](../../tools/cvw/post_x5/stage4_validation/remote_full.py)

For a new run, build the comparison and figures from its verified attempts.

```sh
python3 "$stage/full_results.py" "$full/attempts/baseline-a01" \
    "$full/attempts/4x2-a01" "$full/attempts/mixed-a01"
python3 "$stage/evidence.py" "$STAGE1_ORIGINAL"
uv run --python 3.12 --with matplotlib python "$stage/plots.py"
```

The checked-in full comparison uses the accepted macOS receipts. The cross-host comparison separately verifies the archived WSL output for every row. Use the original working directories and paths to regenerate the archived comparison, or run the checksum command alone to verify the committed compact evidence.

```sh
unset SALT_STAGE4_RESULTS
results=results/experiments/post-x5/stage-4
python3 "$stage/full_results.py" "$results/full-rtl/local-baseline-a02" \
    "$results/full-rtl/local-global-a01" "$results/full-rtl/local-mixed-a01"
python3 "$stage/evidence.py" "$STAGE1_ORIGINAL"
uv run --python 3.12 --with matplotlib python "$stage/plots.py"
(cd "$results" && shasum -a 256 -c SHA256SUMS)
```
