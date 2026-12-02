#!/usr/bin/env bash
# Run from the frozen source checkout; project was provisioned by setup.sh.
set -euo pipefail
host=${1:?SSH host} project=${2:?newly provisioned Stage 5 project}
[[ "$project" =~ ^/[a-zA-Z0-9/_-]+$ ]]
sshargs=(-o BatchMode=yes -o LogLevel=ERROR -T "$host")
remote="wsl.exe -d Ubuntu-22.04 --exec"
tar -czf - -C tools/cvw/post_x5/stage5 worker.py repeat_control.py host_identity.py | ssh "${sshargs[@]}" "$remote tar xzf - -C $project"
tar -czf - -C tools profile_spike.py | ssh "${sshargs[@]}" "$remote tar xzf - -C $project"
ssh "${sshargs[@]}" "$remote mkdir $project/refs"
tar -czf - -C results/experiments/post-x5 stage-2/receipts stage-4/full-rtl | ssh "${sshargs[@]}" "$remote tar xzf - -C $project/refs"
