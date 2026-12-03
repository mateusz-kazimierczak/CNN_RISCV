# Reproducing Stages 9–12

Use the integrated branch descended from `f9c2838b18057de7ecc3115cc936f947c96136f1`. The compiler uses two explicit option files for the final experiment. The Stage 10 file supplies the residual-kernel policy. The Stage 11 file adds the two macro blocks. The Stage 4 and Stage 6 pointwise register tiles and schedules remain the inputs to both.

[Stage 9 cache sweep](stage-9-reproduction.md) · [Stage 10 residual kernels](stage-10-reproduction.md) · [Stage 11 locality](stage-11-reproduction.md) · [Stage 12 directed hardware probes](stage-12.md) · [Deferred Synopsys jobs](stages-9-12-deferred-synthesis.md)

## Build the combined policy

Configure the pinned toolchain, cached oracle, native and profile Spike and retained Stage 6 replay hardware as in the Stage 6 procedure. Link the Stage 6 `layer` build as `build/experiments/post-x5/stage-11/control`. Commands below run from the integrated worktree.

```sh
screen() {
    uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt \
        python -m tools.cvw.post_x5.stage11.screen "$@"
}
w=build/experiments/post-x5/final
e=results/experiments/post-x5
screen generate combined --macros "$e/stage-11/selection.json" \
    --residual "$e/stage-10/selected_residual_policy.json"
screen profile combined
screen export combined --export "$w/exports/combined"
```

## Run the timed configurations

Use a new private project on WSL and the retained Stage 7 and Stage 9 simulator families. The command checks the boundary instrumentation and exact per-ELF Spike retirements. Synthesis joins use the previously qualified 25 ns 8 and 16 KiB area results.

```sh
s=tools/cvw/post_x5/stage7
f=tools/cvw/post_x5/final_round
host=mateu@100.120.151.72
target=/home/mat/code/arch_project-post-x5-final-reproduction
python3 "$s/remote.py" "$host" "$target/runner" "$s/build.py" "$s/full.py" "$f/run.sh"
python3 "$s/remote.py" "$host" "$target/exports/combined" \
    "$w/exports/combined"/{X5.elf,expected-output.bin,contract.json,capture.json,units.txt,units.json}
```

From the private project directory on WSL, run `bash runner/run.sh`. It executes the scheduled capacity/wait cells in sequence, including an independent repeat of the zero-wait 16 KiB run. The original run used `/home/mat/code/arch_project-post-x5-final-a01`. Once the repeat and all nominal cells have passed, fetch the compact receipts.

```sh
python3 -m tools.cvw.post_x5.final_round.collect --fetch "$host" "$target" \
    --software "$w/exports/combined" --output "$w/reproduced-evidence"
```

This command also checks that all 64 operator windows and the full target output agree with the exact executable's independent capture. The first and second 16 KiB zero-wait runs must match byte-for-byte across full events, custom counts and the 1,000 output bytes. To recheck the published table and operator deltas, use the default local evidence paths.

```sh
python3 -m tools.cvw.post_x5.final_round.collect
python3 -m tools.cvw.post_x5.final_round.operators
uv run --offline --python 3.12 --with matplotlib==3.10.8 python -m tools.cvw.post_x5.final_round.plots
```

## Verify two additional reference-valid inputs

On the Mac with the qualified Stage 6 full RTL control and private paths available, run:

```sh
bash tools/cvw/post_x5/final_round/alternate.sh
python3 -m tools.cvw.post_x5.final_round.alternate \
    --output build/experiments/post-x5/final/reproduced-evidence
```

The setup relinks only the stimulus harness, replacing the canonical seed with `42` and `0xDEADBEEF` independently. For each case it checks the reference oracle, the ordinary Spike output and two matching manual profiles on the exact alternate ELF before running the complete RTL inference. Alternate-input receipts are correctness measurements. The timed table uses canonical seed 1.
