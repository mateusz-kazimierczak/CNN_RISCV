"""Count single-consumer pointwise weight groups implied by the linked tile policy."""

import argparse
import json
from pathlib import Path
from math import prod


def bound(plan, tiles):
    rows = []
    for key, tile in sorted(tiles.items(), key=lambda item: int(item[0])):
        node = int(key)
        geometry = plan["nodes"][node]["geometry"]
        inputs = geometry["input_shape"][-1]
        pixels = prod(geometry["output_shape"][:-1])
        outputs = geometry["output_shape"][-1]
        tile_pixels, _tile_channels = (int(value) for value in tile.split("x"))
        tail = pixels % tile_pixels
        if inputs % 8 or tile_pixels not in (2,4):
            raise ValueError("expected padded packed reduction with Stage 6 tiles")
        # A two-pixel cleanup reuses every weight. An odd pixel visits
        # each output channel once and consumes one packed weight per group.
        rows.append({
            "node": node, "tile": tile, "pixels": pixels,
            "single_pixel_tail": bool(tail % 2),
            "single_consumer_tail_weight_groups": (tail % 2) * outputs * (inputs // 8),
        })
    return {
        "complete_tile_single_consumer_operands": 0,
        "upper_bound_tail_weight_loads": sum(r["single_consumer_tail_weight_groups"] for r in rows),
        "full_pointwise_rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel_plan", type=Path)
    parser.add_argument("schedule_selection", type=Path)
    args = parser.parse_args()
    print(json.dumps(bound(json.loads(args.kernel_plan.read_text()),
                           json.loads(args.schedule_selection.read_text())["tiles_by_node"]),
                     indent=2))
