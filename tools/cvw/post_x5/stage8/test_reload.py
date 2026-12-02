"""Guard the final-DDC stage/path distinction exposed by live cohort review."""
import unittest

from .reload import final_checkpoint


class FinalCheckpointTests(unittest.TestCase):
    def test_fetched_checkpoint_uses_stage_key_and_verifies_path(self):
        digest = "a" * 64
        item = {"path": "checkpoints/20-final.ddc", "bytes": 40960, "sha256": digest}
        self.assertEqual(final_checkpoint({"checkpoints": {"20-final": item}}), digest)
        for change in (
            {"path": "checkpoints/10-mapped.ddc"},
            {"bytes": 0},
            {"sha256": "not-a-digest"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                final_checkpoint({"checkpoints": {"20-final": item | change}})

    def test_rejects_only_a_filename_key(self):
        with self.assertRaises(KeyError):
            final_checkpoint({"checkpoints": {"checkpoints/20-final.ddc": {}}})
