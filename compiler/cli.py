"""Import, validate and inspect the fixed model; inference generation is gated."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .ir import ModelError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("import", "validate", "inspect", "generate", "plan-memory"):
        command = commands.add_parser(
            name,
            help=f"{name} the frozen TFLite model",
        )
        command.add_argument("model", type=Path, help="input TFLite file")
        if name in ("import", "generate"):
            command.add_argument(
                "--output-dir",
                type=Path,
                default=None if name == "generate" else Path("build/compiler/import"),
            )
            if name == "generate":
                command.add_argument(
                    "--runtime",
                    choices=(
                        "reference",
                        "project-numerics",
                        "project-kernels",
                        "standalone",
                    ),
                    default=None,
                )
                command.add_argument(
                    "--config",
                    choices=("A0", "B1", "X1", "X2", "X3", "X4", "X5"),
                    default="A0",
                )
                command.add_argument(
                    "--depthwise-zero-point", choices=("none", "regions"), default=None
                )
                command.add_argument(
                    "--xpostinc-depthwise",
                    choices=("all", "selected", "none"),
                    default=None,
                    help="X3: measured post-increment depthwise selection (default all)",
                )
                command.add_argument(
                    "--xqmac8-weight-alignment",
                    type=int,
                    choices=(4, 8),
                    default=None,
                    help="X1: packed weight alignment guarantee; 4 preserves the original layout contract",
                )
                command.add_argument(
                    "--xqmac8-accumulator-bits",
                    type=int,
                    choices=(32, 64),
                    default=None,
                    help="X1: accumulator register storage; ISA arithmetic remains wrapping INT32",
                )
                command.add_argument(
                    "--xrequant-depthwise-outlining",
                    choices=("none", "selected"),
                    default=None,
                    help="X2: outline the measured depthwise pixel geometry families",
                )
                command.add_argument(
                    "--xrequant-add-register-bits",
                    type=int,
                    choices=(32, 64),
                    default=None,
                    help="X2: ADD register storage; arithmetic remains in the proven INT32 domain",
                )
                command.add_argument(
                    "--requantization",
                    choices=("generic", "nonpositive", "inline-nonpositive"),
                    default=None,
                    help="B1: proven nonpositive-shift software scaling policy",
                )
                command.add_argument(
                    "--requantization-inline-nodes",
                    type=int,
                    nargs="+",
                    default=None,
                    help="B1: explicit node IDs overriding the scaling policy with inline-nonpositive",
                )
                command.add_argument("--prepared-ir", type=Path)
                command.add_argument("--memory-plan", type=Path)
                command.add_argument("--kernel-plan", type=Path)
                command.add_argument(
                    "--pointwise-block",
                    type=int,
                    choices=(1, 2, 4),
                    default=None,
                    help="B1: output channels per scalar dot8 block (default 1)",
                )
                command.add_argument(
                    "--pointwise-pixels",
                    type=int,
                    choices=(1, 2, 4),
                    default=None,
                    help="pixels per pointwise tile (X5 also supports 4 pixels × 2 channels)",
                )
                command.add_argument(
                    "--residual-policy", type=Path,
                    help="opt-in X5 node-to-policy JSON for residual kernel experiments",
                )
                command.add_argument(
                    "--pointwise-macros", type=Path,
                    help="opt-in scheduled X5 node-to-[pixel,channel] macro-block JSON",
                )
                command.add_argument(
                    "--pointwise-schedule", action="append", default=[],
                    metavar="NODE:SCHEDULE",
                    help="opt-in X5 load/MAC ordering for a 2x4 or 4x2 node (S1 through S4)",
                )
                command.add_argument(
                    "--pointwise-tile",
                    action="append",
                    default=None,
                    metavar="NODE:PIXELS:CHANNELS",
                    help="B1: explicit per-node pointwise tile; repeat for multiple nodes",
                )
                command.add_argument(
                    "--depthwise-kernels",
                    type=int,
                    nargs="+",
                    choices=(3, 5),
                    default=None,
                    help="B1: specialize selected depthwise filter sizes",
                )
                command.add_argument(
                    "--stem-unroll",
                    action="store_const",
                    const=True,
                    default=None,
                    help="B1: enable function-local GCC loop unrolling for the RGB stem",
                )
        elif name == "plan-memory":
            command.add_argument(
                "--output-dir", type=Path, default=Path("build/compiler/memory")
            )
            command.add_argument("--prepared-ir", type=Path)
            command.add_argument("--workspace-budget-bytes", type=int)
            command.add_argument("--rodata-budget-bytes", type=int)
            command.add_argument("--stack-reserve-bytes", type=int)
            command.add_argument("--arena-alignment", type=int, default=16)
            command.add_argument("--copy-reshape", action="store_true")
            command.add_argument("--preserve-inputs", action="store_true")
    args = parser.parse_args(argv)
    if (
        args.command == "generate"
        and args.config in ("X1", "X2", "X3", "X4", "X5")
        and args.kernel_plan is None
    ):
        # Accepted software B1, with only the reduction backend changed.
        defaults = dict(
            runtime="standalone",
            requantization="nonpositive",
            stem_unroll=True,
            depthwise_kernels=[3, 5],
            pointwise_block=2,
            pointwise_pixels=2,
            requantization_inline_nodes=[
                1,
                2,
                3,
                4,
                5,
                6,
                7,
                8,
                9,
                11,
                12,
                14,
                15,
                18,
                19,
                20,
                21,
                22,
                25,
                26,
                29,
                41,
                44,
                48,
                52,
            ],
        )
        if args.config in ("X2", "X3", "X4", "X5"):
            defaults.update(
                pointwise_block=4, xqmac8_weight_alignment=8, xqmac8_accumulator_bits=64
            )
        if args.config in ("X3", "X4", "X5"):
            defaults.update(
                xrequant_depthwise_outlining="selected", xrequant_add_register_bits=64
            )
        if args.config in ("X4", "X5"):
            defaults.update(
                depthwise_zero_point="regions", xpostinc_depthwise="selected"
            )
        for key, value in defaults.items():
            if getattr(args, key) is None:
                setattr(args, key, value)
    if args.command == "generate" and args.depthwise_kernels is not None:
        args.depthwise_kernels.sort()
    if args.command == "generate" and args.output_dir is None:
        args.output_dir = Path("build/compiler") / args.config
    try:
        from .export import export_graph, node_table
        from .frontend import import_model
        from .validation import validate_project_model

        graph = import_model(args.model)
        audit = (
            Path(__file__).resolve().parents[1]
            / "models/efficientnet-lite0-int8.audit.json"
        )
        validate_project_model(graph, json.loads(audit.read_text()))
        if args.command == "generate":
            from .project_runtime import runtime_mode
            from .xrequant import optimization_options
            from .xpostinc import depthwise_policy
            from .depthwise import zero_policy
            from .requantization import requantization_mode, requantization_overrides
            from .emit_cpp import emit_cpp
            from .kernel_plan import (
                KernelPlan,
                select_kernels,
                uses_stem_unroll,
                selected_depthwise_kernels,
                validate_pointwise_request,
                xqmac8_weight_alignment,
                xqmac8_accumulator_bits,
            )
            from .lowering import lower_graph
            from .memory_plan import MemoryPlan
            from .quantization import PreparedGraph, prepare_graph

            prepared = (
                prepare_graph(graph)
                if args.prepared_ir is None
                else PreparedGraph.from_json(args.prepared_ir.read_text(), graph)
            )
            quant_overrides = None
            tiles = None
            if args.pointwise_tile is not None:
                tiles = {}
                for text in args.pointwise_tile:
                    try:
                        node, pixels, channels = map(int, text.split(":"))
                    except ValueError as error:
                        raise ModelError(
                            "pointwise tile must be NODE:PIXELS:CHANNELS"
                        ) from error
                    if node in tiles:
                        raise ModelError("duplicate pointwise tile node")
                    tiles[node] = (pixels, channels)
            if args.requantization_inline_nodes is not None:
                if len(set(args.requantization_inline_nodes)) != len(
                    args.requantization_inline_nodes
                ):
                    raise ModelError("duplicate requantization inline node")
                quant_overrides = {
                    n: "inline-nonpositive" for n in args.requantization_inline_nodes
                }
            kernels = (
                select_kernels(
                    graph,
                    prepared,
                    args.config,
                    depthwise_zero_point=args.depthwise_zero_point or "none",
                    xpostinc_depthwise=args.xpostinc_depthwise or "all",
                    xrequant_depthwise_outlining=args.xrequant_depthwise_outlining
                    or "none",
                    xrequant_add_register_bits=32
                    if args.xrequant_add_register_bits is None
                    else args.xrequant_add_register_bits,
                    xqmac8_weight_alignment=(
                        4
                        if args.xqmac8_weight_alignment is None
                        else args.xqmac8_weight_alignment
                    ),
                    xqmac8_accumulator_bits=(
                        32
                        if args.xqmac8_accumulator_bits is None
                        else args.xqmac8_accumulator_bits
                    ),
                    runtime=args.runtime or "reference",
                    requantization=args.requantization or "generic",
                    requantization_overrides=quant_overrides,
                    stem_unroll=bool(args.stem_unroll),
                    depthwise_kernels=tuple(args.depthwise_kernels or ()),
                    pointwise_block=(
                        1 if args.pointwise_block is None else args.pointwise_block
                    ),
                    pointwise_pixels=(
                        1 if args.pointwise_pixels is None else args.pointwise_pixels
                    ),
                    pointwise_tiles=tiles,
                )
                if args.kernel_plan is None
                else KernelPlan.from_json(args.kernel_plan.read_text(), graph, prepared)
            )
            if (
                args.depthwise_zero_point is not None
                and args.depthwise_zero_point != zero_policy(kernels.nodes)
            ):
                raise ModelError(
                    "supplied kernel plan differs from --depthwise-zero-point"
                )
            if (
                args.xpostinc_depthwise is not None
                and args.xpostinc_depthwise != depthwise_policy(kernels.nodes)
            ):
                raise ModelError(
                    "supplied kernel plan differs from --xpostinc-depthwise"
                )
            for name in ("xrequant_depthwise_outlining", "xrequant_add_register_bits"):
                requested = getattr(args, name)
                if (
                    requested is not None
                    and requested != optimization_options(kernels.nodes)[name]
                ):
                    raise ModelError(
                        f"supplied kernel plan differs from --{name.replace('_', '-')}"
                    )
            if (
                args.xqmac8_accumulator_bits is not None
                and args.xqmac8_accumulator_bits != xqmac8_accumulator_bits(kernels)
            ):
                raise ModelError(
                    "supplied kernel plan differs from --xqmac8-accumulator-bits"
                )
            if args.runtime is not None and args.runtime != runtime_mode(kernels):
                raise ModelError("supplied kernel plan differs from --runtime")
            if (
                args.xqmac8_weight_alignment is not None
                and args.xqmac8_weight_alignment != xqmac8_weight_alignment(kernels)
            ):
                raise ModelError(
                    "supplied kernel plan differs from --xqmac8-weight-alignment"
                )
            if (
                args.requantization is not None
                and args.requantization != requantization_mode(kernels)
            ):
                raise ModelError("supplied kernel plan differs from --requantization")
            if kernels.configuration != args.config:
                raise ModelError(
                    "supplied kernel plan configuration differs from --config"
                )
            if (
                quant_overrides is not None
                and quant_overrides != requantization_overrides(kernels)
            ):
                raise ModelError(
                    "supplied kernel plan differs from --requantization-inline-nodes"
                )
            if args.stem_unroll is not None and args.stem_unroll != uses_stem_unroll(
                kernels
            ):
                raise ModelError("supplied kernel plan differs from --stem-unroll")
            if args.depthwise_kernels is not None and tuple(
                args.depthwise_kernels
            ) != selected_depthwise_kernels(kernels):
                raise ModelError(
                    "supplied kernel plan differs from --depthwise-kernels"
                )
            validate_pointwise_request(
                kernels,
                graph,
                prepared,
                block=args.pointwise_block,
                pixels=args.pointwise_pixels,
                tiles=tiles,
            )
            memory = (
                None
                if args.memory_plan is None
                else MemoryPlan.from_json(
                    args.memory_plan.read_text(),
                    graph,
                    prepared,
                    kernels.memory_contracts,
                )
            )
            schedules = {}
            for option in args.pointwise_schedule:
                try:
                    node, schedule = option.split(":")
                    node = int(node)
                except ValueError as error:
                    raise ModelError("pointwise schedule must be NODE:SCHEDULE") from error
                if node in schedules:
                    raise ModelError("duplicate pointwise schedule node")
                schedules[node] = schedule
            residual = None
            if args.residual_policy is not None:
                try:
                    raw = json.loads(args.residual_policy.read_text())
                    residual = {int(node): policy for node, policy in raw.items()}
                    if len(residual) != len(raw) or any(not isinstance(v, str) for v in residual.values()):
                        raise ValueError("ambiguous node or non-string policy")
                except (OSError, ValueError, AttributeError) as error:
                    raise ModelError("residual policy must be a JSON node-to-policy object") from error
            macros = None
            if args.pointwise_macros is not None:
                try:
                    raw = json.loads(args.pointwise_macros.read_text())
                    macros = {int(node): shape for node, shape in raw.items()}
                    if len(macros) != len(raw):
                        raise ValueError("duplicate node")
                except (OSError, ValueError, AttributeError) as error:
                    raise ModelError("pointwise macros must be a JSON node-to-shape object") from error
            manifest = emit_cpp(
                lower_graph(graph, prepared, memory, kernels=kernels), args.output_dir,
                pointwise_schedules=schedules, residual_policies=residual,
                pointwise_macros=macros,
            )
            print(
                f"Generated {kernels.configuration} model ({len(graph.nodes)} nodes): {args.output_dir.resolve()}"
            )
            print(f"model_cc_sha256={manifest['artifacts']['model.cc']}")
        elif args.command == "plan-memory":
            from .kernel_plan import reference_memory_contracts
            from .memory_export import export_memory
            from .memory_plan import MemoryOptions, plan_memory
            from .quantization import PreparedGraph, prepare_graph

            prepared = (
                prepare_graph(graph)
                if args.prepared_ir is None
                else PreparedGraph.from_json(args.prepared_ir.read_text(), graph)
            )
            contracts = reference_memory_contracts(graph)
            options = MemoryOptions(
                arena_alignment=args.arena_alignment,
                allow_reshape_views=not args.copy_reshape,
                preserve_inputs=args.preserve_inputs,
                workspace_budget_bytes=args.workspace_budget_bytes,
                rodata_budget_bytes=args.rodata_budget_bytes,
                stack_reserve_bytes=args.stack_reserve_bytes,
            )
            plan = plan_memory(graph, prepared, contracts, options)
            export_memory(graph, prepared, contracts, plan, args.output_dir)
            print(
                f"Static memory plan: PASS ({plan.arena_bytes:,} workspace bytes; {plan.rodata_bytes:,} read-only layout bytes)"
            )
            print(f"memory_plan_sha256={plan.sha256}")
            for warning in plan.summary["warnings"]:
                print(f"Note: {warning}")
        elif args.command == "inspect":
            print(node_table(graph), end="")
        elif args.command == "import":
            manifest = export_graph(graph, args.output_dir)
            print(
                f"Imported {len(graph.nodes)} nodes / {len(graph.tensors)} tensors to {args.output_dir.resolve()}"
            )
            print(f"graph_ir_sha256={manifest['artifacts']['graph_ir.json']}")
        else:
            print(
                f"Model validation: PASS ({len(graph.nodes)} nodes, {len(graph.tensors)} tensors, 1 subgraph)"
            )
            print(f"model_sha256={graph.model_sha256}")
        return 0
    except (
        OSError,
        ModelError,
        KeyError,
        json.JSONDecodeError,
        subprocess.SubprocessError,
    ) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1
