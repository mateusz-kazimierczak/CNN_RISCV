#!/bin/bash
# WSL. Use original verified RAM-simulator families and private complete runs.
set -euo pipefail
project="$PWD"
nine=/home/mat/code/arch_project-post-x5-s9-20261203-a01
seven=/home/mat/code/arch_project-post-x5-s7-20261202-a01
for point in 16:0:a01 16:0:a02 8:0:a01 16:20:a01 8:20:a01; do
  IFS=: read -r k delay suffix <<< "$point"
  qualified="$nine"
  if [ "$k" = 16 ]; then qualified="$seven"; fi
  name="layer-k$k-l$delay-$suffix"
  echo "$name START"
  python3 -u runner/full.py "$project" layer "$k" "$delay" "$name" "$qualified/proofs-a02" \
    --bridge "$project/exports/combined" --qualified-project "$qualified"
  python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["attempt"],r["cycles"],r["status"])' \
    "attempts/$name/validation.json"
done
