# Reproducing Stage 6

Use the frozen integrated revision `f189906926d1acc5fccc17016f5647647634f4c3` plus this branch. The measured host was macOS arm64. The ordinary and profiling Spike binaries, their X5 extensions, and the cached TFLite oracle are independent prerequisites. The emulator release, simulator digests and hardware source inventory are in each RTL receipt. The historical working directory is `build/experiments/post-x5/stage-6`. Use a fresh isolated checkout or separate attempt names on rerun.

The Mac preparation used the original Stage 4 build at `/Users/mateusz/Documents/code/Repos/arch_project-stage4/build/experiments/post-x5/stage-4`. The complete verified mixed build, complete-operator replay simulator, original mixed and global contracts, and qualified Stage 4 local full-model hardware must exist there. The paired full-model captures and operator activation oracle are required. The Stage 4 reproduction instructions describe producing these prerequisites. [Stage 4 reproduction](stage-4-reproduction.md)

Use the pinned xPack RV64IMC toolchain and existing custom-extension libraries under `build/{xqmac8,xrequant,xpostinc,xdwmac8}/{ordinary,profile}`. Keep the generated full-model hardware overlay in the stage-local APFS clone. The hardware clone uses its original symlinks to the pinned Wally source and Verilator installation. Record the initial replay screen before preparing the all-node runs. The following commands can run serially. The observed experiment allowed at most two simulation processes across full RTL, replay RTL and Spike.

```sh
st4=/Users/mateusz/Documents/code/Repos/arch_project-stage4/build/experiments/post-x5/stage-4
s=tools/cvw/post_x5/stage6
v=tools/cvw/post_x5/stage4_validation
w=build/experiments/post-x5/stage-6
e=results/experiments/post-x5/stage-6
py() { uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt python "$@"; }
sh "$s/setup.sh" "$st4"
python3 "$v/run_full.py" "$w/full" mixed mixed-s0-a01 --local-build
python3 "$s/full.py" collect S0=mixed-s0-a01
cmp "$w/full/attempts/mixed-s0-a01/runs/events.json" \
    results/experiments/post-x5/stage-4/full-rtl/local-mixed-a01/runs/events.json
py "$s/study.py" prepare S0
python3 "$s/study.py" measure S0
```

For exact source provenance, the S1/S2 generator and kernel are committed at `3b32b7c`. The S3/S4 generator and kernel are at `998922d`. Run each pair from its own cohort revision, or restore those three frozen source files (`compiler/cli.py`, `compiler/emit_cpp.py`, `kernels/xpostinc/pointwise_schedule.h`) into a disposable experimental worktree while retaining the current study scripts. For example, `git restore --source=3b32b7c -- compiler/cli.py compiler/emit_cpp.py kernels/xpostinc/pointwise_schedule.h` restores the first pair's exact generation sources there. A provenance check deliberately rejects changes to generator and kernel files between generation, native verification and seed-42 Spike. On a fresh installation, generate the startup fixture with `python3 tools/xqmac8/accumulator_test.py`. The setup above copies the byte-identical startup from the measured Stage 4 build.

```sh
# Use S1 S2, then S3 S4 after changing to their recorded generator sources.
for label in S1 S2; do
    py "$s/study.py" generate "$label"
    for kind in native capture sanitized; do
        for action in build compare; do
            py tools/build_a0.py "$action" --kind "$kind" --generated-dir "$w/$label"
        done
    done
    py "$s/directed.py" "$label"
    py "$s/study.py" verify "$label"
    py "$s/study.py" prepare "$label"
    python3 "$s/study.py" measure "$label"
done
```

The second pair uses the same loop with `S3 S4`. All replay executables run the ordinary Spike oracle and two independent PC-histogram profiles before the RTL step. Each batch appends node 8 to exercise the existing depthwise bank decoder. Test fixtures give ordinary and profiling Spike one complete invocation, and run their native counterparts under ASan/UBSan.

```sh
# Use the final Stage 6 code for collection and final policy generation.
python3 "$s/advance.py"
for label in S0 S4 S3; do
    py "$s/study.py" prepare "$label" --batch remaining
    python3 "$s/study.py" measure "$label" --batch remaining
done
python3 "$s/full.py" export S3 S4
py "$s/finish.py"
python3 "$s/full.py" software S1 S2 S3 S4
python3 "$s/dependencies.py" S0 S1 S2 S3 S4 layer
/opt/anaconda3/envs/cnn-lob/bin/python "$s/plots.py"
python3 "$s/check.py"
# After running the regression commands below, seal the collected evidence.
python3 "$s/manifest.py"
```

The finalist supervisor freezes replay decisions, measures the best global schedule, generates and verifies the distinct layer policy if one exists, measures it and repeats the best full-inference result. The new Stage 4-format export is written to `$w/full/inputs/<policy>`. Each run uses its own ELF, 64 linked unit boundaries, linked output address, oracle and independent Spike retirements. The full-model validator also reconstructs the precise post-increment mnemonic from the executable. Debug paths affect whole-file hashes on rebuild. Compare every allocated section and every PT_LOAD segment before declaring an executable image equivalent or reusing expected counts.

The regression commands run against the final source. The control builds regenerate the original 2×4 and mixed source and compare their complete allocated images to the Stage 4 input ELFs. These controls have fresh build paths and their own whole-file identities.

```sh
echo '{}' > "$w/no-overrides.json"
py "$s/study.py" generate default-control --tile 2x4 --policy "$w/no-overrides.json"
py "$s/study.py" generate mixed-control --policy "$w/no-overrides.json"
PYTHONPATH=tests/compiler:. py -m unittest -v test_spatial_pointwise test_pointwise_blocking \
    test_xqmac8 test_accumulator_register test_weight_alignment test_xpostinc test_xrequant \
    test_xrequant_optimization test_quantization test_project_runtime test_load_schedule
PYTHONPATH=tests/compiler:. py -m unittest -v test_x5_spatial4 test_stem_packed test_xdwmac8
python3 tools/xqmac8/accumulator_test.py
(cd "$e" && shasum -a 256 -c SHA256SUMS)
```

Each complete replay operator covers its selected real activation, quantized output, and valid buffer guards. The two Stage 6 batches deliberately keep identical order within the scheduling cohort. Comparing an individual Stage 6 replay cycle count against a Stage 4 replay batch would change preceding cache history. The full-inference measurements always retain the original startup and invocation boundaries.
