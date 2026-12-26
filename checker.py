"""Deterministic design-rule checks over generated geometry."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Sequence, TypedDict

from builder import Shape, array_size
from config import Config

EPS = 1e-9


class Finding(TypedDict):
    """Structured result for one rule check."""

    status: str  # "PASS" | "FAIL"
    rule: str
    items: list[str]
    detail: str


def check(shapes: Sequence[Shape], cfg: Config) -> list[Finding]:
    """Run all v1 rule checks and return one structured finding per rule."""
    return [
        _check_min_width(shapes, cfg),
        _check_min_spacing(shapes, cfg),
        _check_bounds(shapes, cfg),
        _check_overlap(shapes),
    ]


def _finding(rule: str, failures: list[tuple[list[str], str]], ok_detail: str) -> Finding:
    if not failures:
        return Finding(status="PASS", rule=rule, items=[], detail=ok_detail)

    items: list[str] = []
    for shape_names, _ in failures:
        items.extend(shape_names)
    detail = "; ".join(message for _, message in failures)
    return Finding(status="FAIL", rule=rule, items=items, detail=detail)


def _check_min_width(shapes: Sequence[Shape], cfg: Config) -> Finding:
    failures: list[tuple[list[str], str]] = []
    minimum = cfg.metal_width
    for shape in shapes:
        if shape["w"] < minimum - EPS or shape["h"] < minimum - EPS:
            failures.append(
                (
                    [shape["name"]],
                    f"{shape['name']} is {_fmt(shape['w'])} x {_fmt(shape['h'])} "
                    f"(minimum width {_fmt(minimum)})",
                )
            )
    return _finding(
        "min_width",
        failures,
        f"all {len(shapes)} shapes are at least {_fmt(minimum)} wide in both axes",
    )


def _check_min_spacing(shapes: Sequence[Shape], cfg: Config) -> Finding:
    failures: list[tuple[list[str], str]] = []
    minimum = cfg.min_spacing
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
                        f"{_fmt(gap)} (minimum spacing {_fmt(minimum)})",
                    )
                )

    return _finding(
        "min_spacing",
        failures,
        f"all same-layer shapes are at least {_fmt(minimum)} apart",
    )


def _check_bounds(shapes: Sequence[Shape], cfg: Config) -> Finding:
    failures: list[tuple[list[str], str]] = []
    width, height = array_size(cfg)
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
                    f"{_fmt(shape['w'])} x {_fmt(shape['h'])}) exceeds array bounds "
                    f"{_fmt(width)} x {_fmt(height)}",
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
            overlap_x = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            overlap_y = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if overlap_x > EPS and overlap_y > EPS:
                failures.append(
                    (
                        [a["name"], b["name"]],
                        f"{a['name']} overlaps {b['name']} on {layer} by "
                        f"{_fmt(overlap_x)} x {_fmt(overlap_y)}",
                    )
                )

    return _finding(
        "overlap",
        failures,
        "no same-layer shapes overlap",
    )


def _fmt(value: float) -> str:
    """Compact, stable number formatting for messages."""
    return f"{value:.4f}".rstrip("0").rstrip(".")
