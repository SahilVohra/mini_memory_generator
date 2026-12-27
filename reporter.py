"""Output writers: deterministic JSON report and simple SVG preview."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any, Sequence
from xml.sax.saxutils import escape

from builder import BITCELL_LAYER, BITLINE_LAYER, WORDLINE_LAYER, Shape, array_size
from checker import Finding
from config import Config, Rules
from current_limits import CurrentLimits

_LAYER_STYLE = {
    BITCELL_LAYER: ("#9ecae1", "#3182bd"),
    WORDLINE_LAYER: ("#fdae6b", "#d94801"),
    BITLINE_LAYER: ("#a1d99b", "#238b45"),
}
_DRAW_ORDER = {BITCELL_LAYER: 0, WORDLINE_LAYER: 1, BITLINE_LAYER: 2}
_PAD = 24.0
_MAX_CANVAS = 900.0
_LEGEND_H = 28.0
_PX_PER_UNIT = 80.0


def build_report(
    cfg: Config,
    rules: Rules,
    current_limits: CurrentLimits,
    shapes: Sequence[Shape],
    findings: Sequence[Finding],
    triage: str,
) -> dict[str, Any]:
    """Assemble the JSON-serializable report for one pipeline run."""
    passed = all(finding["status"] == "PASS" for finding in findings)
    layer_counts = Counter(shape["layer"] for shape in shapes)
    return {
        "status": "PASS" if passed else "FAIL",
        "config": asdict(cfg),
        "rules": asdict(rules),
        "current_limits": dict(current_limits.by_layer),
        "summary": {
            "shape_count": len(shapes),
            "layers": dict(sorted(layer_counts.items())),
        },
        "geometry": [dict(shape) for shape in shapes],
        "checks": [dict(finding) for finding in findings],
        "triage": triage,
    }


def write_report(
    path: Path,
    cfg: Config,
    rules: Rules,
    current_limits: CurrentLimits,
    shapes: Sequence[Shape],
    findings: Sequence[Finding],
    triage: str,
) -> Path:
    """Write the JSON report, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(cfg, rules, current_limits, shapes, findings, triage)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def render_svg(cfg: Config, rules: Rules, shapes: Sequence[Shape]) -> str:
    """Render the layout as a simple, dependency-free SVG string."""
    array_w, array_h = array_size(cfg, rules)
    scale = min(_PX_PER_UNIT, _MAX_CANVAS / max(array_w, array_h))
    metal_shapes = [shape for shape in shapes if shape["layer"] != BITCELL_LAYER]

    def label_size(shape: Shape) -> float:
        thickness = min(shape["w"], shape["h"]) * scale
        return round(max(6.0, min(10.0, thickness * 0.72)), 1)

    # Header strip above the array holds the rotated names of vertical metals.
    header_h = max(
        (
            len(shape["name"]) * label_size(shape) * 0.62 + 12.0
            for shape in metal_shapes
            if shape["h"] > shape["w"]
        ),
        default=0.0,
    )
    canvas_w = array_w * scale + 2 * _PAD
    array_top = _PAD + header_h
    canvas_h = array_top + array_h * scale + _PAD + _LEGEND_H

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w:.0f}" '
            f'height="{canvas_h:.0f}" viewBox="0 0 {canvas_w:.2f} {canvas_h:.2f}">'
        ),
        f"  <title>Mini memory layout ({cfg.rows}x{cfg.cols})</title>",
        (
            f'  <rect x="0" y="0" width="{canvas_w:.2f}" height="{canvas_h:.2f}" '
            'fill="#ffffff"/>'
        ),
    ]

    # Stable sort keeps generation order within each layer; larger layers draw last.
    ordered = sorted(shapes, key=lambda shape: _DRAW_ORDER.get(shape["layer"], 99))
    metal_rects: list[tuple[Shape, float, float, float, float]] = []
    for shape in ordered:
        fill, stroke = _LAYER_STYLE.get(shape["layer"], ("#cccccc", "#666666"))
        x = _PAD + shape["x"] * scale
        y = array_top + (array_h - (shape["y"] + shape["h"])) * scale
        w = shape["w"] * scale
        h = shape["h"] * scale
        lines.append(
            f'  <rect data-name="{escape(shape["name"])}" '
            f'data-layer="{escape(shape["layer"])}" '
            f'x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'fill="{fill}" fill-opacity="0.75" stroke="{stroke}" stroke-width="1"/>'
        )
        if shape["layer"] != BITCELL_LAYER:
            metal_rects.append((shape, x, y, w, h))

    # Label each metal strap on top of all shapes so names stay legible:
    # horizontal names sit inside their bar, vertical names in the header strip.
    for shape, x, y, w, h in metal_rects:
        label = escape(shape["name"])
        size = label_size(shape)
        if w >= h:
            label_x, label_y = x + 5.0, y + h / 2.0
            lines.append(
                f'  <text x="{label_x:.2f}" y="{label_y:.2f}" '
                f'font-family="monospace" font-size="{size}" fill="#1f2937" '
                f'dominant-baseline="central">{label}</text>'
            )
        else:
            label_x, label_y = x + w / 2.0, array_top - 6.0
            lines.append(
                f'  <text x="{label_x:.2f}" y="{label_y:.2f}" '
                f'transform="rotate(-90 {label_x:.2f} {label_y:.2f})" '
                f'font-family="monospace" font-size="{size}" fill="#1f2937" '
                f'text-anchor="start" dominant-baseline="central">{label}</text>'
            )

    legend_y = canvas_h - 18.0
    for index, layer in enumerate(sorted({shape["layer"] for shape in shapes})):
        fill, stroke = _LAYER_STYLE.get(layer, ("#cccccc", "#666666"))
        legend_x = _PAD + index * 110.0
        lines.append(
            f'  <rect x="{legend_x:.2f}" y="{legend_y:.2f}" width="10" height="10" '
            f'fill="{fill}" fill-opacity="0.75" stroke="{stroke}" stroke-width="1"/>'
        )
        lines.append(
            f'  <text x="{legend_x + 16:.2f}" y="{legend_y + 10:.2f}" '
            f'font-family="monospace" font-size="11" fill="#333333">{escape(layer)}</text>'
        )

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def write_svg(path: Path, cfg: Config, rules: Rules, shapes: Sequence[Shape]) -> Path:
    """Write the SVG preview, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_svg(cfg, rules, shapes), encoding="utf-8")
    return path
