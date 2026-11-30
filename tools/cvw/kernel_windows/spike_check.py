"""Independently profile and check the identical linked replay on Spike."""
import json
import subprocess
import sys
from build_soc import WORK, ROOT
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tools.custom_isa import spike_command
from tools.investigation.replay import boundaries, load_profile, check_output

def profile(stage):
    directory = WORK / stage
    elf = directory / "replay/rv64/replay.elf"
    workload = json.loads((directory / "replay/workload.json").read_text())
    root, entries, instructions, config = boundaries(elf, workload)
    regions = directory / "regions.txt"
    regions.write_text(config)
    prefix = directory / "spike"
    command = spike_command(stage, "profile") + [f"--profile-config={regions}", f"--profile-output={prefix}", elf]
    run = subprocess.run(command, text=True, capture_output=True, check=True)
    check_output(run.stdout, workload)
    profiles = load_profile(prefix, workload, root, entries, instructions)
    counts = {p["fixture"]:p["unit"]["instructions"]["value"] for p in profiles}
    (directory / "spike.json").write_text(json.dumps(counts, indent=2) + "\n")

if __name__ == "__main__":
    profile(sys.argv[1])
