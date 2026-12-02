"""Exercise historical identity and rejection paths without running full RTL."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from tools.cvw.post_x5.stage5.collect import OUT, checked_run, historical_geometry, read


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "runs"
        shutil.copytree(historical_geometry(8) / "runs", self.root)
        self.identities = read(OUT / "software_identities.json")

    def verify(self):
        return checked_run(8, "2x4", self.root, "Stage 2", self.identities)

    def edit(self, name, change):
        path = self.root / name
        data = read(path)
        change(data)
        path.write_text(json.dumps(data))

    def test_historical_cell(self):
        self.assertEqual(self.verify()[1]["total"]["cycles"], 246523716)

    def test_wrong_directed_geometry(self):
        with self.assertRaises(ValueError):
            checked_run(32, "2x4", self.root, "Stage 2", self.identities)

    def test_wrong_contract(self):
        self.edit("run.json", lambda r: r["workload"].update(output_address="8057f064"))
        with self.assertRaisesRegex(ValueError, "contract"):
            self.verify()

    def test_wrong_loaded_program(self):
        self.identities["2x4"]["loaded_image_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "executable image"):
            self.verify()

    def test_wrong_raw_custom_count(self):
        self.edit("bank-metrics.json", lambda r: r.update(xdwget0="0"))
        with self.assertRaisesRegex(ValueError, "custom buckets"):
            self.verify()

    def test_wrong_oracle(self):
        (self.root / "output.bin").write_bytes(bytes(1000))
        with self.assertRaisesRegex(ValueError, "oracle"):
            self.verify()

    def test_incomplete_run(self):
        self.edit("run.json", lambda r: r.update(status="RUNNING"))
        with self.assertRaisesRegex(ValueError, "status"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
