"""Opt-in Stage 10 experiments on the remaining X5 operator families."""
import math
from .ir import ModelError


DEPTHWISE = {
    "D1": (1, 1, 1), "D2": (2, 1, 1), "D3w": (0, 4, 1), "D3d": (0, 8, 1),
    "D4": (0, 1, 4), "D5": (2, 8, 4), "D5s": (2, 8, 1),
}
STEM = {"stem-loads": 1, "stem-pair": 2}
PACKED_FC = "packed-fc"


def validate(model, policies):
    for n, name in policies.items():
        if model.kernels.configuration != "X5" or not 0 <= n < len(model.graph.nodes):
            raise ModelError(f"unsupported residual policy node {n}")
        k = model.kernels.nodes[n]
        if name in DEPTHWISE and k.implementation.startswith("rv64imc/depthwise_"):
            from .depthwise import BANK
            if BANK in k.choices:
                pos = model.memory.tensors[model.graph.nodes[n].outputs[0]]
                width = DEPTHWISE[name][1]
                if k.geometry.output_shape[-1] % 8 == 0 and math.gcd(model.memory.arena_alignment, pos.offset) % width == 0:
                    continue
        if name in STEM and k.implementation == "rv64imc/stem_rgb_xqmac8/int8":
            continue
        if (name == PACKED_FC and k.implementation == "project/fully_connected/int8"
                and k.geometry.reduction_depth % 8 == 0
                and dict(k.scalar_parameters)["filter_zero_point"] == 0
                and k.requantization_backend == "xrequant_v1"):
            continue
        raise ModelError(f"unsupported residual policy {n}:{name} for {k.implementation}")


def corrected_fc(model, node):
    count = model.kernels.nodes[node.index].geometry.reduction_depth
    weights = model.graph.constant_values(node.input("weights"))
    bias_id = node.input("bias")
    bias = model.graph.constant_values(bias_id) if bias_id is not None else [0] * (len(weights) // count)
    offset = model.prepared.nodes[node.index].input_offsets[0]
    corrected = []
    for c, b in enumerate(bias):
        row = weights[c*count:(c+1)*count]
        v = b + offset * sum(row)
        lo = v + sum(min(-128*w, 127*w) for w in row)
        hi = v + sum(max(-128*w, 127*w) for w in row)
        if not -(1<<31) <= lo <= v <= hi < (1<<31):
            raise ModelError("packed fully-connected INT32 prefix bound failed")
        corrected.append(v)
    return ", ".join(str(x) for x in corrected)
