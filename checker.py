"""Deterministic design-rule checks over generated geometry."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from itertools import combinations
from typing import TypedDict

from builder import BITCELL_LAYER, Shape, array_size
from config import Config, Rules
from current_limits import CurrentLimits

EPS = 1e-9


class Finding(TypedDict):
    """Structured result for one rule check."""

    status: str  # "PASS" | "FAIL"
    rule: str
    items: list[str]
    detail: str


def check(
    shapes: Sequence[Shape],
    cfg: Config,
    rules: Rules,
    current_limits: CurrentLimits,
) -> list[Finding]:
    """Run all v1 rule checks and return one structured finding per rule."""
    return [
        _check_min_width(shapes, rules),
        _check_min_spacing(shapes, rules),
        _check_bounds(shapes, cfg, rules),
        _check_overlap(shapes),
        _check_metal_over_bitcell(shapes),
        _check_max_current_per_width(shapes, current_limits),
    ]


def _finding(rule: str, failures: list[tuple[list[str], str]], ok_detail: str) -> Finding:
    if not failures:
        return Finding(status="PASS", rule=rule, items=[], detail=ok_detail)

    items: list[str] = []
    for shape_names, _ in failures:
        items.extend(shape_names)
    detail = "; ".join(message for _, message in failures)
    return Finding(status="FAIL", rule=rule, items=items, detail=detail)


def _check_min_width(shapes: Sequence[Shape], rules: Rules) -> Finding:
    failures: list[tuple[list[str], str]] = []
    minimum = rules.min_width
    for shape in shapes:
        if shape["w"] < minimum - EPS or shape["h"] < minimum - EPS:
            failures.append(
                (
                    [shape["name"]],
                    f"{shape['name']} is {_fmt(shape['w'])} x {_fmt(shape['h'])} "
                    + f"(minimum width {_fmt(minimum)})",
                )
            )
    return _finding(
        "min_width",
        failures,
        f"all {len(shapes)} shapes are at least {_fmt(minimum)} wide in both axes",
    )


def _check_min_spacing(shapes: Sequence[Shape], rules: Rules) -> Finding:
    failures: list[tuple[list[str], str]] = []
    minimum = rules.min_spacing
    by_layer: dict[str, list[Shape]] = defaultdict(list)
    for shape in shapes:
        by_layer[shape["layer"]].append(shape)

    for layer_shapes in by_layer.values():
        for a, b in combinations(layer_shapes, 2):
            gap_x = max(a["x"] - (b["x"] + b["w"]), b["x"] - (a["x"] + a["w"]))
            gap_y = max(a["y"] - (b["y"] + b["h"]), b["y"] - (a["y"] + a["h"]))
            if gap_x < -EPS and gap_y < -EPS:
                continue  # same-layer overlap is reported by _check_overlap
            gap = max(gap_x, gap_y, 0.0)
            if gap < minimum - EPS:
                failures.append(
                    (
                        [a["name"], b["name"]],
                        f"{a['name']} to {b['name']} on {a['layer']} is "
                        + f"{_fmt(gap)} (minimum spacing {_fmt(minimum)})",
                    )
                )

    return _finding(
        "min_spacing",
        failures,
        f"all same-layer shapes are at least {_fmt(minimum)} apart",
    )


def _check_bounds(shapes: Sequence[Shape], cfg: Config, rules: Rules) -> Finding:
    failures: list[tuple[list[str], str]] = []
    width, height = array_size(cfg, rules)
    for shape in shapes:
        inside = (
            shape["x"] >= -EPS
            and shape["y"] >= -EPS
            and shape["x"] + shape["w"] <= width + EPS
            and shape["y"] + shape["h"] <= height + EPS
        )
        if not inside:
            failures.append(
                (
                    [shape["name"]],
                    f"{shape['name']} ({_fmt(shape['x'])}, {_fmt(shape['y'])}, "
                    + f"{_fmt(shape['w'])} x {_fmt(shape['h'])}) exceeds array bounds "
                    + f"{_fmt(width)} x {_fmt(height)}",
                )
            )
    return _finding(
        "bounds",
        failures,
        f"all {len(shapes)} shapes lie within the {_fmt(width)} x {_fmt(height)} array",
    )


def _check_overlap(shapes: Sequence[Shape]) -> Finding:
    failures: list[tuple[list[str], str]] = []
    by_layer: dict[str, list[Shape]] = defaultdict(list)
    for shape in shapes:
        by_layer[shape["layer"]].append(shape)

    for layer, layer_shapes in by_layer.items():
        for a, b in combinations(layer_shapes, 2):
            overlap_x, overlap_y = _rect_overlap(a, b)
            if overlap_x > EPS and overlap_y > EPS:
                failures.append(
                    (
                        [a["name"], b["name"]],
                        f"{a['name']} overlaps {b['name']} on {layer} by "
                        + f"{_fmt(overlap_x)} x {_fmt(overlap_y)}",
                    )
                )

    return _finding(
        "overlap",
        failures,
        "no same-layer shapes overlap",
    )


def _check_metal_over_bitcell(shapes: Sequence[Shape]) -> Finding:
    failures: list[tuple[list[str], str]] = []
    bitcells = [shape for shape in shapes if shape["layer"] == BITCELL_LAYER]
    metals = [shape for shape in shapes if shape["layer"] != BITCELL_LAYER]
    for metal in metals:
        for cell in bitcells:
            overlap_x, overlap_y = _rect_overlap(metal, cell)
            if overlap_x > EPS and overlap_y > EPS:
                failures.append(
                    (
                        [metal["name"], cell["name"]],
                        f"{metal['name']} overlaps {cell['name']} by "
                        + f"{_fmt(overlap_x)} x {_fmt(overlap_y)}",
                    )
                )
    return _finding(
        "metal_over_bitcell",
        failures,
        "no metal lies inside any bitcell footprint",
    )


def _check_max_current_per_width(
    shapes: Sequence[Shape], current_limits: CurrentLimits
) -> Finding:
    failures: list[tuple[list[str], str]] = []
    carrying = 0
    for shape in shapes:
        current = shape["current"]
        if current <= EPS:
            continue
        carrying += 1
        limit = current_limits.limit_for(shape["layer"])
        width = min(shape["w"], shape["h"])
        density = current / width
        if density > limit + EPS:
            failures.append(
                (
                    [shape["name"]],
                    f"{shape['name']} on {shape['layer']} carries {_fmt(current)} "
                    + f"over width {_fmt(width)} ({_fmt(density)} per width, "
                    + f"layer limit {_fmt(limit)})",
                )
            )
    return _finding(
        "max_current_per_width",
        failures,
        f"{carrying} current-carrying shape(s) within per-layer current limits",
    )


def _rect_overlap(a: Shape, b: Shape) -> tuple[float, float]:
    """Width and height of the intersection of two axis-aligned rectangles."""
    overlap_x = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    overlap_y = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return overlap_x, overlap_y


def _fmt(value: float) -> str:
    """Compact, stable number formatting for messages."""
    return f"{value:.4f}".rstrip("0").rstrip(".")
