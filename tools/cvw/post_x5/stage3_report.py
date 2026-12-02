"""Verify collected Stage 3 receipts and export the ablation tables and figure."""

import argparse
from collections import defaultdict
import csv
from fractions import Fraction
from pathlib import Path
import shutil
import struct
from hashlib import sha256

from tools.cvw.post_x5.stage3_run import HARDWARE, SIMS, digest, read, require, write

ROOT = Path(__file__).resolve().parents[3]
LABELS = ("X3", "D1", "X4")
PARTITION = ("retire_busy", "no_retire_lsu_only", "no_retire_ifu_only",
             "no_retire_ifu_lsu", "no_retire_other_global", "no_retire_decode_wait",
             "no_retire_flush", "no_retire_residual")


def table(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def audit_kernel_plan(export, audit, output):
    changes = {}
    plans = {label: read(export / label / "kernel_plan.json") for label in LABELS}
    for before, after in zip(LABELS, LABELS[1:]):
        diffs = []
        old, new = plans[before], plans[after]
        require([x["node"] for x in old["nodes"]] == [x["node"] for x in new["nodes"]], "plan order")
        for a, b in zip(old["nodes"], new["nodes"]):
            if a == b:
                continue
            require(a["kind"] == b["kind"] == "DEPTHWISE_CONV_2D", "unexpected control change")
            changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
            require(changed == (["choices", "memory"] if after == "D1" else ["choices", "reduction_backend"]),
                    "unexpected depthwise plan change")
            diffs.append(dict(node=a["node"], kind=a["kind"], changed=changed,
                              choices_added=sorted(set(b["choices"]) - set(a["choices"])),
                              choices_removed=sorted(set(a["choices"]) - set(b["choices"])),
                              reduction_backend=[a["reduction_backend"], b["reduction_backend"]],
                              memory_changes=sorted(k for k in a["memory"].keys() | b["memory"].keys()
                                                    if a["memory"].get(k) != b["memory"].get(k))))
        require(len(diffs) == 16, "expected sixteen depthwise operators")
        ga, gb = (audit[k]["generation_artifacts"] for k in (before, after))
        changes[f"{before}_to_{after}"] = dict(
            nodes=diffs, unchanged_nodes=len(old["nodes"])-len(diffs),
            unchanged_artifacts=sorted(k for k in ga if ga[k] == gb[k]),
            changed_artifacts=sorted(k for k in ga if ga[k] != gb[k]))
    write(output / "kernel_plan_audit.json", changes)


def loaded_segments(elf):
    blob = elf.read_bytes()
    require(blob[:6] == b"\x7fELF\x02\x01", "expected little-endian ELF64")
    table_offset = struct.unpack_from("<Q", blob, 32)[0]
    stride, entries = struct.unpack_from("<HH", blob, 54)
    segments = []
    for index in range(entries):
        kind, flags, offset, vaddr, paddr, size, memsize, align = struct.unpack_from(
            "<IIQQQQQQ", blob, table_offset + stride*index)
        if kind != 1:
            continue
        require(offset+size <= len(blob) and memsize >= size, "invalid loaded segment")
        segments.append(dict(vaddr=hex(vaddr), paddr=hex(paddr), file_bytes=size, memory_bytes=memsize,
                             flags=flags, alignment=align, file_content_sha256=sha256(blob[offset:offset+size]).hexdigest()))
    require(segments, "no loadable segments")
    return dict(elf_sha256=sha256(blob).hexdigest(), segments=segments)


def family(implementation):
    key = implementation.split("/")[1]
    if key.startswith("depthwise"):
        return "depthwise"
    if key.startswith("pointwise"):
        return "pointwise"
    return key


def verify_and_collect(attempt, export, output, stage1):
    manifest = read(attempt / "run_manifest.json")
    require(manifest["status"] == "PASS" and manifest["d1_repeat_exact"], "suite incomplete")
    require(set(manifest["jobs"]) == set(HARDWARE) and all(
        row["status"] == "PASS" for row in manifest["jobs"].values()), "job incomplete")
    contract = read(export / "d1_contract.json")
    audit = read(export / "capture_verification.json")
    totals, unit_rows, families = {}, [], []
    for file in ("d1_contract.json", "capture_verification.json"):
        shutil.copyfile(export / file, output / file)
    for label, hw in HARDWARE.items():
        software = label.removesuffix("-repeat")
        source = attempt / "runs" / label
        receipt, events = read(source / "run.json"), read(source / "events.json")
        original = read(stage1 / "receipts" / hw / "run.json")
        original_events = read(stage1 / "receipts" / hw / "events.json")
        require(original["events_sha256"] == digest(stage1 / "receipts" / hw / "events.json"), "prior event identity")
        local = manifest.get("series") == "macos_per_mnemonic"
        require(receipt["configuration"] == software and original["simulator_sha256"] == SIMS[hw], "workload/hardware label")
        if local:
            mnemonic = read(source / "mnemonic-verification.json")
            require(mnemonic["status"] == "PASS" and mnemonic["exact_rtl_retirements"] == audit[software]["custom_mnemonics"]
                    and mnemonic["simulator_sha256"] == receipt["simulator_sha256"]
                    and mnemonic["original_simulator_sha256"] == SIMS[hw], "per-mnemonic diagnostic proof")
        else:
            require(receipt["integration"] == original["integration"], "integration differs")
        require(receipt["status"] == original["status"] == "PASS" and receipt["simulator_sha256"]
                == receipt["expected_simulator_sha256"] == manifest["simulator_sha256"][hw], "hardware executable mismatch")
        require(receipt["workload"] == contract[software] and receipt["contract_sha256"] == digest(export / "d1_contract.json")
                and digest(export / software / f"{software}.elf") == receipt["elf_sha256"] == contract[software]["elf_sha256"],
                "workload identity")
        require(digest(source / "events.json") == receipt["events_sha256"] and receipt["output_bytes_compared"] == 1000
                and (source / "output.bin").read_bytes() == (export / software / "expected-output.bin").read_bytes()
                and digest(source / "output.bin") == contract["expected_output_sha256"], "counter or output verification")
        require(receipt["metrics"]["custom_instructions"] == contract[software]["custom_instructions"], "custom retirements")
        actual_ops = read(source / "custom-metrics.json")
        if hw == "X4":
            actual_ops.update(read(source / "bank-metrics.json"))
        require(actual_ops == contract[software]["custom_instructions"], "raw custom retirement counts")
        log = (source / "simulation.log").read_text()
        require("SUCCESS! All tests ran without failures." in log and receipt["workload"]["pass_text"] in log and
                "PROJECT saved 1000 output bytes" in log and "Unexpected trap" not in log, "incomplete or trapped test")
        line = next(row for row in log.splitlines() if row.startswith("output_hex="))
        require(bytes.fromhex(line.split("=", 1)[1]) == (source / "output.bin").read_bytes(), "application output mismatch")
        total = events["total"]
        raw = read(source / "metrics.json")
        require(total["cycles"] == int(raw["cycles"]) and total["instructions"] == int(raw["instructions"])
                == int(contract[software]["expected_instructions"]), "mismatched counter windows")
        require(total["cycles"] == sum(total[key] for key in PARTITION) and total["instructions"] == total["retire_busy"],
                "nonconserving full-window cycle partition")
        require(events["geometry"] == original_events["geometry"], "geometry drift")
        if software in ("X3", "X4"):
            require({k:total[k] for k in original_events["total"]} == original_events["total"], "matched control changed Stage 1 counters")
        elif label == "D1-repeat":
            for file in ("output.bin", "metrics.json", "custom-metrics.json", "events.json"):
                require(digest(source / file) == digest(attempt / "runs/D1" / file), "repeat differs")
        maps = read(export / software / "units.json")
        require(len(maps) == len(events["units"]) == 64, "incomplete execution-unit coverage")
        require(receipt["profile_units_sha256"] == digest(export / software / "units.txt") ==
                audit[software]["operator_map_sha256"], "operator map mismatch")
        saved = output / "receipts" / label
        saved.mkdir(parents=True, exist_ok=True)
        for path in source.iterdir():
            if path.is_file():
                shutil.copyfile(path, saved / path.name)
        if label == "D1-repeat":
            continue
        rows = defaultdict(lambda: {k:0 for k in total})
        for unit, counters in zip(maps, events["units"]):
            require(unit["spike_instructions"] == counters["instructions"] and
                    counters["cycles"] == sum(counters[k] for k in PARTITION), "unit counters invalid")
            group = family(unit["implementation"])
            unit_rows.append(dict(checkpoint=software, symbol=unit["symbol"], nodes=" ".join(map(str,unit["nodes"])),
                                  family=group, **counters))
            for k, n in counters.items():
                rows[group][k] += n
        residual = {k:total[k] - sum(row[k] for row in rows.values()) for k in total}
        require(all(n >= 0 for n in residual.values()), "overlapping unit windows")
        rows["invocation_overhead"] = residual
        families.extend(dict(checkpoint=software, family=k, **v) for k,v in rows.items())
        totals[software] = dict(checkpoint=software, hardware=hw, **total, cpi=total["cycles"]/total["instructions"],
                                **{k:int(v) for k,v in actual_ops.items() if k not in total},
                                verified_output_bytes=receipt["output_bytes_compared"], elf_sha256=receipt["elf_sha256"],
                                simulator_sha256=receipt["simulator_sha256"], output_sha256=receipt["output_sha256"])
        for k in contract["X4"]["custom_instructions"]:
            totals[software].setdefault(k,0)
        dest = output / "operator_maps"
        dest.mkdir(exist_ok=True)
        shutil.copyfile(export / software / "units.json", dest / f"{software}.json")
    table(output / "d1_ablation.csv", [totals[k] for k in LABELS])
    table(output / "operator_counters.csv", unit_rows)
    table(output / "operator_families.csv", families)
    audit_kernel_plan(export, audit, output)
    write(output / "loaded_segments.json", {l:loaded_segments(export/l/f"{l}.elf") for l in LABELS})
    shutil.copyfile(attempt / "run_manifest.json", output / "run_manifest.json")
    return totals


def steps(totals, output):
    rows = []
    combined = totals["X3"]["cycles"] - totals["X4"]["cycles"]
    for a,b in (("X3","D1"),("D1","X4"),("X3","X4")):
        x,y = totals[a],totals[b]
        row = dict(reference=a,candidate=b)
        for metric in ("cycles","instructions"):
            n,m = x[metric],y[metric]
            row.update({f"reference_{metric}":n, f"candidate_{metric}":m, f"{metric}_saved":n-m,
                        f"{metric}_reduction_fraction":(n-m)/n, f"{metric}_ratio":n/m})
        row["share_of_x3_to_x4_cycles_saved"] = row["cycles_saved"]/combined
        rows.append(row)
    table(output / "stepwise_savings.csv",rows)
    pairs = [Fraction(r["reference_cycles"], r["candidate_cycles"]) for r in rows]
    require(pairs[0]*pairs[1] == pairs[2], "speedup product")
    write(output / "speedup_identity.json", dict(factors=[str(v) for v in pairs[:2]],
          product=str(pairs[0]*pairs[1]), direct=str(pairs[2]), equal=True))
    return rows


def plot(rows, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size":9,"pdf.fonttype":42,"svg.fonttype":"none","axes.spines.top":False,
                         "axes.spines.right":False,"svg.hashsalt":"stage3-d1-ablation"})
    fig, ax = plt.subplots(figsize=(6.5,3.35), layout="constrained")
    fractions = [0,1]
    for i,(metric,color) in enumerate([("cycles","#185a7d"),("instructions","#d47a34")]):
        positions = [v+(i-0.5)*0.30 for v in fractions]
        heights = [r[f"{metric}_saved"]/1e6 for r in rows[:2]]
        bars = ax.bar(positions, heights, 0.27, label=metric.capitalize(), color=color)
        ax.bar_label(bars, labels=[f"{v:.2f} M" for v in heights], padding=3, fontsize=8)
    ax.set_xticks(fractions,["X3 → D1\nBorder-exact correction","D1 → X4\nPacked depthwise kernels"])
    ax.set_ylabel("Reduction (millions)")
    ax.set_ylim(0,max(max(r["instructions_saved"],r["cycles_saved"]) for r in rows[:2])/1e6*1.22)
    ax.grid(axis="y",alpha=.22,linewidth=.65)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left",frameon=False)
    for ext in ("pdf","svg","png"):
        metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {"Date": None} if ext == "svg" else {}
        fig.savefig(output / f"stepwise-savings.{ext}", dpi=240, metadata=metadata)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("attempt","export","stage1","output"):
        p.add_argument(key,type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    totals = verify_and_collect(a.attempt,a.export,a.output,a.stage1)
    plot(steps(totals,a.output),a.output)


if __name__ == "__main__":
    main()
