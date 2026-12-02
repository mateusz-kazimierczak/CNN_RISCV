"""The opt-in four-pixel X5 policy roundtrips and preserves other nodes."""

import json
from pathlib import Path
import unittest

from compiler.execution_plan import reference_work
from compiler.frontend import import_model
from compiler.ir import ModelError
from compiler.kernel_plan import KernelPlan, pointwise_pixels, select_kernels
from compiler.quantization import prepare_graph
from compiler.xpostinc import expected_counts

ROOT = Path(__file__).resolve().parents[2]


class X5Spatial4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = import_model(ROOT / "models/efficientnet-lite0-int8.tflite")
        cls.prepared = prepare_graph(cls.graph)
        hardware = json.loads((ROOT / "experiments/hardware.json").read_text())
        by_id = {}
        for step in hardware["stages"]:
            opts = dict(by_id.get(step["parent"], hardware["base_options"]))
            opts.update(step["options"])
            by_id[step["id"]] = opts
        cls.options = by_id["X5"]
        cls.options["depthwise_kernels"] = tuple(cls.options["depthwise_kernels"])
        inline = json.loads((ROOT / hardware["software_manifest"]).read_text())[
            "inline_nodes"
        ]
        cls.options["requantization_overrides"] = {
            n: "inline-nonpositive" for n in inline
        }

    def plan(self, **options):
        return select_kernels(
            self.graph, self.prepared, "X5", **(self.options | options)
        )

    def test_mixed_policy_roundtrip_and_tail_counts(self):
        baseline = self.plan()
        selected = self.plan(pointwise_tiles={4: (4, 2), 58: (4, 2)})
        self.assertEqual(
            KernelPlan.from_json(selected.to_json(), self.graph, self.prepared),
            selected,
        )
        for normal, tested in zip(baseline.nodes, selected.nodes):
            if tested.node not in (4, 58):
                self.assertEqual(normal, tested)
                continue
            self.assertEqual(pointwise_pixels(tested), 4)
            self.assertEqual(normal.memory.inputs, tested.memory.inputs)
            shape = tested.geometry.output_shape
            spatial = shape[1] * shape[2]
            four, remainder = divmod(spatial, 4)
            loads = (
                (four + remainder // 2 + remainder % 2)
                * (shape[3] // 2)
                * (tested.geometry.input_shape[3] // 8)
                * 2
            )
            expected = expected_counts(
                tested, reference_work(self.graph, self.graph.nodes[tested.node])
            )
            self.assertEqual(
                expected, {"load": loads, "store": (spatial % 2) * shape[3]}
            )

    def test_illegal_requests_remain_rejected(self):
        for overrides in (
            dict(pointwise_tiles={4: (4, 4)}),
            dict(pointwise_tiles={8: (4, 2)}),
            dict(pointwise_pixels=4, pointwise_block=4),
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ModelError):
                self.plan(**overrides)
