"""Regression checks for rejecting plausible-looking but unmatched Stage 7 receipts."""

import gzip
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from build import digest, read, save
import verify


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "original-k16-l0-a01"
        original = verify.OUT / "receipts" / self.path.name
        shutil.copytree(original, self.path)
        self.programs = read(verify.OUT / "workloads.json")

    def test_oracle_byte(self):
        file = self.path / "runs/output.bin"
        data = bytearray(file.read_bytes())
        data[999] ^= 1
        file.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "workload identity"):
            verify.verify_run(self.path, self.programs)

    def test_wrong_unit_even_with_updated_payload_digests(self):
        file = self.path / "runs/events.json"
        events = read(file)
        a, b = events["units"][:2]
        for k in ["cycles", "instructions", "retire_busy"]:
            a[k] += 1
            b[k] -= 1
        save(file, events)
        for target in [
            self.path / "validation.json",
            self.path / "status.json",
            self.path / "runs/run.json",
        ]:
            r = read(target)
            r["events_sha256"] = digest(file)
            save(target, r)
        with self.assertRaisesRegex(ValueError, "unit Spike retirements"):
            verify.verify_run(self.path, self.programs)

    def test_wrong_hardware(self):
        file = self.path / "runs/run.json"
        r = read(file)
        r["simulator_sha256"] = "0" * 64
        save(file, r)
        with self.assertRaisesRegex(ValueError, "hardware identity"):
            verify.verify_run(self.path, self.programs)

    def test_negative_exit(self):
        file = self.path / "runs/simulation.log"
        file.write_text(
            file.read_text().replace(
                "SUCCESS! All tests ran without failures.", "failed"
            )
        )
        with self.assertRaisesRegex(ValueError, "application"):
            verify.verify_run(self.path, self.programs)


class FixtureTests(unittest.TestCase):
    def test_bad_wait_even_with_updated_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ["fixture_sources", "hardware"]:
                (root / folder).symlink_to(
                    verify.OUT / folder, target_is_directory=True
                )
            (root / "fixtures").mkdir()
            ref = "X5-k16-l0"
            key = "X5-k16-l10"
            (root / "fixtures" / ref).symlink_to(
                verify.OUT / "fixtures" / ref, target_is_directory=True
            )
            shutil.copytree(verify.OUT / "fixtures" / key, root / "fixtures" / key)
            case = root / "fixtures" / key / "cache-cold"
            trace = case / "beats.csv.gz"
            lines = (
                gzip.decompress(trace.read_bytes()).decode().splitlines(keepends=True)
            )
            cols = lines[1].split(",")
            cols[1] = str(int(cols[1]) - 1)
            lines[1] = ",".join(cols)
            raw = "".join(lines).encode()
            trace.write_bytes(gzip.compress(raw, mtime=0))
            proof = read(case / "fixture.json")
            proof["trace_sha256"] = sha256(raw).hexdigest()
            save(case / "fixture.json", proof)
            q = read(case.parent / "qualification.json")
            q["cases"]["cache-cold"] = proof
            save(case.parent / "qualification.json", q)
            with patch.object(verify, "OUT", root), self.assertRaisesRegex(
                ValueError, "RAM first response"
            ):
                verify.verify_fixture_set("X5", 16, 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
