"""Record allocated ELF and linked PT_LOAD identities for frozen full-model controls."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from tools.cvw.run import digest, write_json
from tools.profile_spike import Elf


def hashed(data):
    return sha256(data).hexdigest()


def identity(elf):
    sections = {name: {k: v for k, v in info.items() if k != "bytes"} | {"sha256": hashed(info["bytes"])}
                for name, info in elf.allocated().items()}
    loads = [dict(flags=flags, virtual=virt, physical=phys, filesz=fs, memsz=ms,
                  alignment=align, sha256=hashed(data)) for flags, virt, phys, fs, ms, align, data in elf.loads]
    loaded_bytes_sha256 = hashed(json.dumps([sections, loads], separators=(",", ":"), sort_keys=True).encode())
    return dict(elf_sha256=digest(elf.path), allocated_sections=sections, pt_load=loads,
                loaded_image_sha256=loaded_bytes_sha256)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original_stage2_elf", type=Path)
    p.add_argument("stage4_build", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    stage4 = ROOT / "results/experiments/post-x5/stage-4"
    original = Elf(args.original_stage2_elf)
    evidence = {"stage2_original": identity(original)}
    for tile in ("2x4", "4x2", "mixed"):
        source = args.stage4_build / "full-inputs" / tile
        elf = Elf(source / "X5.elf")
        record = identity(elf)
        if tile == "2x4" and (elf.allocated() != original.allocated() or elf.loads != original.loads):
            raise ValueError("original and frozen 2x4 execution images differ")
        software = stage4 / "receipts" / tile / "software"
        build = json.loads((software / "rv64-build.json").read_text())
        if record["elf_sha256"] != build["binary_sha256"]:
            raise ValueError("frozen ELF and software build differ")
        linkmap = args.stage4_build / tile / "rv64/a0.map"
        import gzip
        with (args.output.parent / (tile + ".map.gz")).open("xb") as stream:
            with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as gz:
                gz.write(linkmap.read_bytes())
        record.update(link_map_sha256=digest(linkmap), compiler=build["compiler"],
                      compiler_binary_sha256=build["compiler_binary_sha256"],
                      input_files={p.name: digest(p) for p in sorted(source.iterdir()) if p.is_file()},
                      build_receipt_sha256=digest(software / "rv64-build.json"))
        evidence[tile] = record
    write_json(args.output, evidence)


if __name__ == "__main__":
    main()
