"""Exercise the final-matrix evidence gates with real archived receipt controls."""

from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import matrix_collect as matrix


class MatrixEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = matrix.combined_profile()
        cls.areas = matrix.qualified_areas()
        cls.original = matrix.ORIGINAL / "full-rtl/layer-k16-l0-a01"
        cls.controls = matrix.index([r for r in matrix.csv_rows(matrix.HIST / "stage-9/scheduled_cache_matrix.csv")
                                     if int(r["dcache_kib"]) in matrix.CAPACITIES],
                                    ("dcache_kib", "added_wait_cycles"), matrix.POINTS)

    def test_missing_and_duplicate_cells(self):
        row = {"cap": 8, "wait": 0}
        with self.assertRaisesRegex(ValueError, "missing"):
            matrix.index([row], ("cap", "wait"), {(8, 0), (16, 0)})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            matrix.index([row, dict(row)], ("cap", "wait"), {(8, 0)})

    def test_wrong_reference_for_32_kib(self):
        scheduled = matrix.frozen_profile(matrix.HIST / "stage-6")
        geometry = self.areas[32]["geometry"]["elaborated"]
        expected = self.controls[32, 0]
        matrix.check_control(32, 0, expected, scheduled, geometry)
        with patch.object(matrix, "control_runs", return_value=matrix.control_runs(8, 0)):
            with self.assertRaisesRegex(ValueError, "wrong scheduled control"):
                matrix.check_control(32, 0, expected, scheduled, geometry)

    def test_area_rejects_wrong_geometry_identity(self):
        proof = matrix.read(matrix.HIST / "stage-8/inputs/X4-d32k-w4-l64.json")
        with self.assertRaisesRegex(ValueError, "mismatched qualified geometry"):
            matrix.matched_area(32, proof, self.areas[16])

    def test_mismatched_elf(self):
        with TemporaryDirectory() as directory:
            attempt = Path(directory) / self.original.name
            shutil.copytree(self.original, attempt)
            path = attempt / "runs/run.json"
            run = matrix.read(path)
            run["elf_sha256"] = matrix.SCHEDULED_ELF
            matrix.write_json(path, run)
            with self.assertRaisesRegex(ValueError, "full workload identity"):
                matrix.check_attempt(attempt, 16, 0, self.areas[16], self.profile)

    def test_mismatched_counters(self):
        with TemporaryDirectory() as directory:
            attempt = Path(directory) / self.original.name
            shutil.copytree(self.original, attempt)
            path = attempt / "runs/custom-metrics.json"
            metrics = matrix.read(path)
            metrics["xqmac8"] = "1"
            matrix.write_json(path, metrics)
            with self.assertRaisesRegex(ValueError, "custom/bank mismatches"):
                matrix.check_attempt(attempt, 16, 0, self.areas[16], self.profile)

    def test_repeat_payload_mismatch(self):
        published = matrix.ORIGINAL / "full-rtl/layer-k16-l0-a02"
        matrix.check_repeat(self.original, published)
        with TemporaryDirectory() as directory:
            attempt = Path(directory) / published.name
            shutil.copytree(published, attempt)
            with (attempt / "runs/events.json").open("ab") as file:
                file.write(b" ")
            with self.assertRaisesRegex(ValueError, "repeat differs"):
                matrix.check_repeat(self.original, attempt)


if __name__ == "__main__":
    unittest.main()
