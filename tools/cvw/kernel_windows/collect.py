"""Join verified RTL windows to independent Spike retirements and workload inputs."""
import csv
import json
import shutil
import subprocess
from pathlib import Path
from build_soc import ROOT, WORK, OVERLAYS
from workload import digest

def collect(stage):
    directory = WORK / stage
    run = json.loads((directory / "measurement.json").read_text())
    counts = json.loads((directory / "spike.json").read_text())
    if len(run["rows"]) != 4 or len(counts) != 4:
        raise ValueError("incomplete workload")
    with (directory / "spike.events.csv").open() as stream:
        events = [e for e in csv.DictReader(stream) if e["kind"] == "operator"]
    fixtures = json.loads((directory / "replay/workload.json").read_text())["fixtures"]
    for row, event, fixture in zip(run["rows"], events, fixtures, strict=True):
        if (int(event["return_pc"]) != int(run["return_pc"], 16)
            or int(event["entry"]) != int(run["entry_pc"][fixture["symbol"]], 16)):
            raise ValueError("Spike and RTL measurement boundaries differ")
        if row["instructions"] != int(counts[row["fixture"]]):
            raise ValueError(f"Spike and RTL counts differ for {stage}/{row['fixture']}")
    overlay, config = OVERLAYS[stage]
    tree = ROOT / "build/cvw" / overlay
    historical = ROOT / "results/cvw" / ("baseline" if stage == "B1" else "full-custom")
    integration = json.loads((historical / "summary.json").read_text())["runs"][stage]["integration"]
    inputs = {p:h for p,h in integration.get("files_sha256", {}).items()
              if p.startswith(("src/","config/"))}
    inputs[f"config/arch_project_{config}/config.vh"] = integration["config_sha256"]
    for path, checksum in inputs.items():
        if digest(tree / path) != checksum:
            raise ValueError(f"changed hardware input {stage}/{path}")
    reference = ROOT / ".deps/cvw"
    revision = subprocess.check_output(["git", "-C", reference, "rev-parse", "HEAD"], text=True).strip()
    if revision != integration["wally_revision"] or subprocess.check_output(["git","-C",reference,"diff","HEAD","--","src","config/shared"]):
        raise ValueError("upstream RTL differs from the measured revision")
    # Compare all instantiated source candidates, including upstream modules outside the extension.
    for path in [tree/"src/cvw.sv", *(tree/"src").glob("*/*.sv"), *(tree/"src").glob("*/*/*.sv"),
                 *(tree/"config/shared").glob("*.vh")]:
        relative = str(path.relative_to(tree))
        if relative not in inputs and digest(path) != digest(reference/relative):
            raise ValueError(f"unexpected source difference in {relative}")
    run.update(config_sha256=integration["config_sha256"], wally_revision=revision,
               spike_counts_verified=True,
               production_build_manifest_sha256=digest(directory/"replay/build_evidence/manifest.json"))
    return run

def main():
    runs = {stage:collect(stage) for stage in OVERLAYS}
    for rows in zip(*(run["rows"] for run in runs.values()), strict=True):
        for key in ["inputs_sha256","output_sha256","outputs"]:
            if any(r[key] != rows[0][key] for r in rows):
                raise ValueError("cross-stage fixture mismatch")
    result = dict(runs=runs, verilator=subprocess.check_output(["verilator","--version"],text=True).strip(),
                  monitor_sha256=digest(Path(__file__).with_name("kernel_window_tb.sv")),
                  scope="Kernel entry commit inclusive to caller return-site commit exclusive; one baseline fixture per node and two reduction lengths.")
    output = ROOT / "results/cvw/kernel-windows"
    output.mkdir(parents=True, exist_ok=True)
    for stage in runs:
        shutil.copyfile(WORK / stage / "measurement.log", output / f"{stage}-rtl.log")
        shutil.copyfile(WORK / stage / "spike.events.csv", output / f"{stage}-spike.events.csv")
    (output/"summary.json").write_text(json.dumps(result,indent=2)+"\n")

if __name__ == "__main__":
    main()
