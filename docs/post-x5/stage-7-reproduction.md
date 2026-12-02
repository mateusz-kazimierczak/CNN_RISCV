# Reproduce Stage 7 memory-latency measurements

Stage 7 starts from `f189906926d1acc5fccc17016f5647647634f4c3`. The fixture/runner implementation used for the WSL experiments is committed as `531baad`. The output directory is `results/experiments/post-x5/stage-7`. Compiled simulators, the model ELFs and regenerated linker maps stay in private build directories.

## Verify the published receipts

Use Python 3.10 or newer for receipt checks and Matplotlib 3.7 or newer for the export plots. Run these commands from the repository root after collecting the complete cohort.

```sh
s=tools/cvw/post_x5/stage7
python3 "$s/verify.py"
python3 "$s/test_verify.py"
python3 "$s/collect.py"
python3 "$s/report.py"
uv run --offline --python 3.12 --with matplotlib python "$s/plots.py"
python3 "$s/manifest.py" --peer-reviewed
(cd results/experiments/post-x5/stage-7 && shasum -a 256 -c SHA256SUMS)
```

`verify.py` opens every compressed beat trace, checks the actual request/completion edges and bus values, and decodes each complete eight-beat burst. It compares each full-model run to its archived software and hardware, checks all 64 linked units against the repeated Spike capture, and checks the oracle, clean application/testbench exit, cycle partition and custom-form counts. `collect.py` keeps the independent repeat separate and checks event identity before building the nominal CSVs. Missing cells have empty measurements.

## Verify the exact software independently

The Mac archive provides the original B1 and X5 production ELFs and their repeated, content-addressed Spike captures. The Stage 4 archive provides the frozen mixed ELF and its repeated capture. The workflow regenerates each link map from preserved object files and compares every allocated ELF section and every loaded segment between the relink and the actual tested ELF. Historical software identity, raw capture hashes, link-map hashes, the ISA screen, compiler hashes and exact retired opcode counts are in `workloads.json`.

```sh
s=tools/cvw/post_x5/stage7
w=build/experiments/post-x5/stage-7
a=$(cd ../arch_project && pwd)
s4=$(cd ../arch_project-stage4 && pwd)
mkdir -p .deps "$w"
ln -s "$a/.deps/xpack-riscv" .deps/xpack-riscv  # fresh stage worktree
python3 "$s/identities.py" "$a" "$s4"
bin="$a/.deps/xpack-riscv/bin/riscv-none-elf-objdump"
python3 "$s/prepare_units.py" B1 "$a/build/cvw/inputs/B1.elf" "$bin" "$w/units/B1"
python3 "$s/prepare_units.py" X5 "$a/build/cvw/x5-inputs/X5.elf" "$bin" "$w/units/X5"
```

The unchanged B1 application and exact original X5 are used for their independent cohorts. The default Stage 1 B1 counter record contains only its invocation. Stage 7 derives its 64 unit call sites from the same B1 ELF and verifies their linked JAL encodings, return sites and repeated Spike instruction counts. B1's complete historical invocation record can consequently be matched while publishing fresh operator data.

## WSL build and protocol proof

The measured project was `/home/mat/code/arch_project-post-x5-s7-20261202-a01` on the authorized 24-CPU WSL host. Choose an unused directory for reproduction. The runner uses the retained Stage 1 a05 hardware, Stage 2 a01 64 KiB overlay and Stage 4 mixed inputs named in `build.py`. It reads the original Stage 1 or Stage 2 tools as appropriate so the archived hardware-source hashes keep their original meaning. The historical source trees must be accessible unchanged. A local copy of the stage tooling is installed in each new namespace. These commands reproduce the successful pipeline with simpler directory labels.

```sh
# Mac
r=/home/mat/code/arch_project-post-x5-s7-reproduction
host=mateu@100.120.151.72
s=tools/cvw/post_x5/stage7
w=build/experiments/post-x5/stage-7
python3 "$s/remote.py" "$host" "$r/runner" "$s"/{build.py,fixtures.py,full.py,supervisor.py,ram_bus.svh}
python3 "$s/remote.py" "$host" "$r/units/B1" "$w/units/B1"/{capture.json,units.txt,units.json}
python3 "$s/remote.py" "$host" "$r/units/X5" "$w/units/X5"/{capture.json,units.txt,units.json}
```

Run the following in Ubuntu-22.04 on WSL within the global resource allocation. `build.py` starts one four-job Verilator build at a time. Each hardware label receives a new build tree. `fixtures.py` compiles the scalar assembly on the zero-delay configuration and copies exactly that ELF to each subsequent delay. The traces cover startup through clean target completion. Invocation counters cover only the Stage 1 commit window.

```sh
r=/home/mat/code/arch_project-post-x5-s7-reproduction
cd "$r"
cp -a /home/mat/code/arch_project-post-x5-s1-20261202-a05/.deps .
python3 runner/build.py "$PWD" > builds.log 2>&1
for hw in X5-k16 X5-k64 B1-k16; do
  for delay in 0 10 20 5; do
    key=$hw-l$delay
    python3 runner/fixtures.py "$PWD" "$key" "$PWD/proofs-a02"
  done
done
python3 runner/supervisor.py "$PWD" "$PWD/proofs-a02" "$PWD/runner/full.py"
```

The five exact runner and probe source files from commit `531baad` are retained in `measured-runner-sources.tar.gz`. Their individual digests match the WSL host inventory. Extract that archive to use the byte-for-byte original independent-cohort scripts. The actual build and fixture passes overlapped across completed hardware labels. The project used `runner-r3` for hardware builds, `runner-fixtures-a02` for accepted directed fixtures, `runner-full-a01` for full-model attempts and `runner-queue-a02` for the four-slot supervisor. Each invocation receives a private copy of its overlay and ELF to isolate Wally's testlist, disposable ELF sidecars and output files. Positive-delay admission requires the four directed delay proofs for that hardware and a fresh, byte-identical complete zero-delay event record for the 16 KiB mixed reference. The original 50-billion-cycle target watchdog remains. The host timeout is 12 hours per attempt for the long B1 and larger-cache simulations. Cache state initializes normally from reset and proceeds in native execution order.

The supervisor uses at most four simultaneous full simulations in its namespace. Include other stages when allocating host resources. A fresh attempt must use a new name. The existing zero baseline proof must be available when running a single positive-delay attempt.

```sh
python3 runner/full.py "$PWD" mixed 16 20 mixed-k16-l20-repeat-new "$PWD/proofs-a02"
```

Collect only the compact accepted artifacts on the Mac. The transport validates a strict list of requested paths and refuses to replace a retained file with different contents.

```sh
python3 "$s/fetch.py" "$host" "$r" hardware {X5-k16,X5-k64,B1-k16}-l{0,5,10,20}
python3 "$s/fetch.py" "$host" "$r" runs {B1-k16,original-k16,mixed-k16,mixed-k64}-l{0,5,10,20}-a01 mixed-k16-l20-a02
```

For a distinct Section 9 candidate, `full.py --qualified-project /path/to/qualified-stage7 --bridge /path/to/export` accepts a Stage 4-compatible input directory with its own ELF, ordinary and repeated Spike evidence, contract and linked 64-unit map. A new geometry requires a separately qualified build/fixture family. Keep integration measurements in an independent integration namespace as directed by the orchestrator.

The integration driver `tools/cvw/post_x5/stage7/bridge.py` additionally binds the provided Stage 5/6 zero receipt, the reviewed ELF digest and capture ID. On a nominal zero cell, `--equivalence STAGE7_CONTROL_RUNS STOCK_CONTROL_RUNS` reuses the upstream measurement after checking the byte-for-byte zero observer equivalence on an exact matched control at the same geometry. Without that option it measures a fresh zero and compares the complete events with the upstream result. Nonzero cells reference that zero attempt using `--zero-attempt`. An additional `--repeat-of` compares raw invocation, 64-unit events, output and custom/bank counters. This adapter was first exercised on the frozen 16 KiB mixed control.
