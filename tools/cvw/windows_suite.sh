#!/usr/bin/env bash
# The Windows-owned wsl.exe process remains alive until the suite exits.
set -euo pipefail
project=$(cd "$(dirname "$0")/../.." && pwd)
cd "$project"
label=${1:?A fresh run label is required}
suite=${2:-baseline}
[[ $label =~ ^[A-Za-z0-9_.-]+$ ]] || exit 2
if [[ $suite == post-x5-stage1 ]]; then
  attempt="build/experiments/post-x5/stage-1/$label"
  mkdir -p "$(dirname "$attempt")"
  mkdir "$attempt"
  exec > "$attempt/supervisor.log" 2>&1
  retry="build/experiments/post-x5/stage-1/retry.json"
  if [[ -f $retry ]]; then
    exec python3 -m tools.cvw.post_x5.stage1 "$attempt" --retry "$retry"
  fi
  exec python3 -m tools.cvw.post_x5.stage1 "$attempt"
fi
if [[ $suite == post-x5-stage2 ]]; then
  attempt="build/experiments/post-x5/stage-2/$label"
  mkdir -p "$(dirname "$attempt")"
  mkdir "$attempt"
  exec > "$attempt/supervisor.log" 2>&1
  exec python3 -m tools.cvw.post_x5.stage2 "$attempt"
fi
[[ $suite == baseline || $suite == custom || $suite == postinc || $suite == dwmac || $suite == x5 ]] || exit 2
mkdir -p build/cvw/runs
exec > "build/cvw/runs/windows-$label.log" 2>&1
export CVW_RUN_LABEL="$label"
if [[ $suite == x5 ]]; then
  bash tools/cvw/run_x5_suite.sh
elif [[ $suite == dwmac ]]; then
  bash tools/cvw/run_dwmac_suite.sh
elif [[ $suite == postinc ]]; then
  bash tools/cvw/run_postinc_suite.sh
elif [[ $suite == custom ]]; then
  bash tools/cvw/run_custom_suite.sh
else
  bash tools/cvw/run_suite.sh
fi
