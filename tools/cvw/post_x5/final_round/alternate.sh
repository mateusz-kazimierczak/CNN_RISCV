#!/bin/bash
# Mac, after the combined timed configurations reach a terminal state.
set -euo pipefail
work="$PWD/build/experiments/post-x5/final"
generated="$PWD/build/experiments/post-x5/stage-11/combined"
project="$work/alternate"
source="$(cd ../arch_project-stage6 && pwd)/build/experiments/post-x5/stage-6/full"
mkdir -p "$project/attempts/baseline-a01" "$project/inputs"
cp -cR "$source/hardware" "$project/"
cp "$source/attempts/baseline-a01/validation.json" "$project/attempts/baseline-a01/"
for label in random_42 random_deadbeef; do
  uv run --offline --python 3.12 --with-requirements tools/compiler/requirements.txt python \
      -m tools.cvw.post_x5.stage10.extra_input "$generated" "$work/exports/combined" "$label" "$project/inputs/$label"
  python3 tools/cvw/post_x5/stage4_validation/run_full.py "$project" "$label" "$label-a01" --local-build
done
