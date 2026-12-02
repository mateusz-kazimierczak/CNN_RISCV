# Reproducing Stage 5

The campaign fixes source revision `f189906926d1acc5fccc17016f5647647634f4c3`, three Stage 4 software exports and the pinned Stage 2 WSL simulators. The scripts below live in `tools/cvw/post_x5/stage5`. The full linked programs, simulators and generated sources are retained in the original build environments. Compact run receipts, link maps, inputs, hashes and validation results are under `results/experiments/post-x5/stage-5`.

## Environment and inputs

Run the local commands from a Stage 5 checkout. The recorded experiment used the existing authorized Windows SSH endpoint and its Ubuntu-22.04 WSL distribution. Set the host appropriately. All writes go to a new Stage 5 project or this checkout. Use a new project path for a second execution. Existing attempts and results are immutable.

```bash
scripts=tools/cvw/post_x5/stage5
out=results/experiments/post-x5/stage-5
host=mateu@100.120.151.72
s2=/home/mat/code/arch_project-post-x5-s2-20261202-a01
s4=/home/mat/code/arch_project-post-x5-s4-full-20261202
project=/home/mat/code/arch_project-post-x5-s5-joint-a01
wsl='wsl.exe -d Ubuntu-22.04 --exec'
ssh -o BatchMode=yes -T "$host" "$wsl bash -s -- $project $s2 $s4" < "$scripts/setup.sh"
bash "$scripts/upload.sh" "$host" "$project"
ssh -o BatchMode=yes -T "$host" "$wsl python3 $project/host_identity.py $project $s4/hardware/overlay $project/host_identity.json"
```

The setup copies Stage 2's archived runner, overlay and compiled simulator. Each full run has its own writable overlay and ELF directory. The `.deps` symlinks and inherited Wally source symlinks read pinned assets. The identity checker follows those symlinks and checks all 233 source/configuration files against the actual Stage 4 overlay. Every other capacity changes only the active configuration file. The Stage 2 generator proves the active config text differs only in D-cache way capacity. Hardware/monitor hashes and the simulator digest are checked before every launch. The recorded versions, allocated ELF sections, all PT_LOAD bytes/addresses/permissions, compiler identities and linked maps are in `host_identity.json`, `software_identities.json` and `*.map.gz`.

## Full-model measurements

Run this command under a persistent authorized SSH session. The supervisor runs each eviction, dirty writeback, cross-line boundary and coherent-output check, including negative cases, before releasing its geometry. The fresh mixed full model at 16 KiB must reproduce the complete committed Stage 4 counter file byte for byte. Each candidate then runs from its frozen per-ELF map. The queue admits two full simulations and a single four-job fixture build at most. It repeats the fastest new cell and primary near ties. The final helper checks the same rule against all twelve required cells and runs any further historic near-tie controls.

```bash
ssh -o BatchMode=yes -T "$host" "$wsl bash -s -- $project" <<'SH'
set -eu
cd "$1"
test ! -e matrix.log
python3 -u worker.py "$PWD" matrix >matrix.log 2>&1
python3 repeat_control.py "$PWD" >all-cells-repeat.json
SH
```

The recorded successful worker log is `matrix-a02.log`. The first 16 KiB fixture attempt required the whole linked fixture ELF digest to match an assembly from a different path. The preserved rejection and both ELF digests identify that difference. The replacement gate compares every allocated section and loaded segment to the hash-bound historical fixture and requires the same case results, exact event bytes and canonical 1,000-byte fixture output. The full-inference ELFs are copied byte for byte for the hardware comparisons.

```bash
# Inspect progress without starting another job.
ssh -o BatchMode=yes -T "$host" "$wsl bash -s -- $project" <<'SH'
cd "$1"
for f in attempts/*/status.json; do cat "$f"; done
SH
```

## Local validation and regeneration

For a new campaign, create a new evidence directory rather than overwriting accepted evidence. The collector expects that directory beneath the repository so that paths in receipts remain repository-relative. Supply the original linked binaries and maps. The recorded Mac project paths were adjacent `arch_project` and `arch_project-stage4` worktrees.

```bash
fresh=build/experiments/post-x5/stage-5/reproduction
mkdir -p "$fresh"
bash "$scripts/fetch.sh" "$host" "$project" "$fresh/remote"
ssh -o BatchMode=yes -T "$host" "$wsl cat $project/host_identity.json" > "$fresh/host_identity.json"
python3 "$scripts/identity.py" ../arch_project/build/cvw/x5-inputs/X5.elf \
    ../arch_project-stage4/build/experiments/post-x5/stage-4 "$fresh/software_identities.json"
python3 "$scripts/collect.py" --root "$fresh"
uv run --python 3.12 --with matplotlib python "$scripts/plots.py" "$fresh"
```

For the checked-in cohort, run the collector and figures against `$out`. Then run `python3 "$scripts/report.py"` to regenerate the stage report and schema/manifest from the verified tables. For an integrity-only check, run `(cd "$out" && shasum -a 256 -c SHA256SUMS)`. The simulation runner validates full output bytes against the oracle, independent Spike total/custom retirement counts and the linked 64-window map. The collector independently checks scope, exact per-unit retirements, counter partitions, bus completions, the same-ELF comparisons, elaborated geometry, retained rows and repeat identity. Event windows started at committed M-stage invocation entry, inclusive, and ended at the caller return commit, exclusive.

With a private pinned copy of Wally at `.deps/cvw`, run the existing regressions and Stage 5 rejection checks.

```bash
python3 -m unittest -v tools.cvw.test_full_custom tools.cvw.xqmac8.test_overlay \
  tools.cvw.xrequant.test_overlay tools.cvw.xpostinc.test_overlay tools.cvw.xdwmac8.test_overlay
python3 -m unittest -v tools.cvw.post_x5.stage5.test_collect
```
