"""Per-node Stage 6 scheduling is opt-in and accepts only supported X5 tiles."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from compiler.cli import main
from tools.hardware_experiments import flags, stages

ROOT = Path(__file__).resolve().parents[2]


class PointwiseScheduleTests(unittest.TestCase):
    def generate(self, output, *extra):
        args = [
            "generate",
            str(ROOT / "models/efficientnet-lite0-int8.tflite"),
            "--config",
            "X5",
            "--output-dir",
            str(output),
            *flags(stages()[-1]),
            *extra,
        ]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            return main(args)

    def test_default_and_selected_node(self):
        with tempfile.TemporaryDirectory() as temp:
            control, trial = Path(temp) / "control", Path(temp) / "trial"
            self.assertEqual(self.generate(control), 0)
            self.assertEqual(self.generate(trial, "--pointwise-schedule", "7:S4"), 0)
            self.assertNotIn("pointwise_schedule.h", (control / "model.cc").read_text())
            self.assertEqual(
                (trial / "model.cc")
                .read_text()
                .count("arch_project::ScheduledPointwise2<"),
                1,
            )
            self.assertEqual(
                json.loads((trial / "manifest.json").read_text())[
                    "pointwise_schedules"
                ],
                {"7": "S4"},
            )
            for name in ("kernel_plan.json", "memory_plan.json", "constants.cc"):
                self.assertEqual(
                    (control / name).read_bytes(), (trial / name).read_bytes()
                )

    def test_invalid_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            for options in [
                ("--pointwise-schedule", "4:S5"),
                ("--pointwise-schedule", "8:S1"),
                ("--pointwise-schedule", "7:S1", "--pointwise-schedule", "7:S2"),
                ("--pointwise-schedule", "-1:S2"),
                ("--pointwise-schedule", "four:S2"),
            ]:
                with self.subTest(options=options):
                    # Use = to distinguish signed values from option names in argparse.
                    args = [
                        f"{options[i]}={options[i+1]}"
                        for i in range(0, len(options), 2)
                    ]
                    self.assertEqual(self.generate(Path(temp) / "invalid", *args), 1)
