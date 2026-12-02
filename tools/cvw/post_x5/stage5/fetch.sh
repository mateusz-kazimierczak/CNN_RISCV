#!/usr/bin/env bash
# Fetch compact, immutable receipts only after the supervisor exits.
set -euo pipefail
host=${1:?SSH host} project=${2:?Stage 5 project} destination=${3:?new local evidence folder}
[[ "$project" =~ ^/[a-zA-Z0-9/_-]+$ ]]
mkdir "$destination"
ssh -o BatchMode=yes -o LogLevel=ERROR -T "$host" "wsl.exe -d Ubuntu-22.04 --exec bash -s -- $project" <<'REMOTE' | tar xzf - -C "$destination"
set -euo pipefail
cd "$1"
shopt -s nullglob
files=(matrix*.log all-cells-repeat.json attempts/*/status.json attempts/*/runs attempts/*/inputs/{capture.json,contract.json,units.json,units.txt} fixtures/*.S fixtures/*.log fixtures/*/{accepted.json,verification.json,events.json,correct-output.bin,*.log})
for path in rejected/*; do
    for file in "$path"/*.log "$path"/*.py "$path"/*/{events.json,verification.json}; do files+=("$file"); done
done
tar czf - "${files[@]}"
REMOTE
