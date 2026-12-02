#!/bin/sh
# Run once, from the fresh Stage 6 worktree. INPUT is the Stage 4 build directory.
set -eu
original=${1:?pass the absolute Stage 4 build directory}
here="$PWD/build/experiments/post-x5/stage-6"
[ ! -e "$here/full" ]
mkdir -p "$here/full/attempts/baseline-a01" "$here/full/inputs" "$PWD/build/xqmac8/acc64-tests"
# cp -cR uses APFS copy-on-write. The runner checks the matched Verilator
# version and preflight simulator identity before admitting the software run.
cp -cR "$original/local-fallback/hardware" "$here/full/"
cp -cR "$original/full-inputs/mixed" "$here/full/inputs/"
cp "$original/local-fallback/attempts/baseline-a01/validation.json" "$here/full/attempts/baseline-a01/"
cp "$original/../../../../build/xqmac8/acc64-tests/start.S" "$PWD/build/xqmac8/acc64-tests/"
ln -s "$original/mixed" "$here/S0"
ln -s "$original/soc" "$here/soc"
python3 - "$here" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1]); frozen=pathlib.Path('results/experiments/post-x5/stage-4/full-rtl/local-mixed-a01')
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
r=json.loads((frozen/'runs/run.json').read_text())
for name in ('contract.json','units.txt','units.json','capture.json'):
    if sha(p/'full/inputs/mixed'/name) != sha(frozen/'inputs'/name):
        raise ValueError(name)
if sha(p/'full/inputs/mixed/X5.elf') != r['elf_sha256'] or sha(p/'full/hardware/overlay/sim/verilator/wkdir/arch_project_xdwmac8_testbench/Vtestbench') != r['simulator_sha256']:
    raise ValueError('frozen software/hardware changed')
PY
