"""Output writers: deterministic JSON report and simple SVG preview."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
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
_BITLINE_BAR_STYLE = ("#74c476", "#00441b", "4 2")
_DRAW_ORDER = {BITCELL_LAYER: 0, WORDLINE_LAYER: 1, BITLINE_LAYER: 2}
_PAD = 24.0
_MAX_CANVAS = 1600.0
_MIN_LABEL_SIZE = 8.0
_MAX_LABEL_SIZE = 11.0
_PX_PER_UNIT = 80.0
_LEGEND_H = 28.0
_LEGEND_ROW_H = 18.0
_LEGEND_BOTTOM_PAD = 8.0
_LEGEND_FONT_SIZE = 11.0
_LEGEND_CHAR_WIDTH = 6.6
_LEGEND_SWATCH = 10.0
_LEGEND_TEXT_OFFSET = 16.0
_LEGEND_SPACING = 18.0

_LegendEntry = tuple[str, str, str, str | None]


def build_report(
    cfg: Config,
    rules: Rules,
    current_limits: CurrentLimits,
    shapes: Sequence[Shape],
    findings: Sequence[Finding],
    triage: str,
) -> dict[str, object]:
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
    _ = path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def _style_for(shape: Shape) -> tuple[str, str, str | None]:
    """Return fill, stroke, and optional dash pattern for one shape."""
    if shape["layer"] == BITLINE_LAYER and shape["name"].startswith("bitline_bar_"):
        return _BITLINE_BAR_STYLE
    fill, stroke = _LAYER_STYLE.get(shape["layer"], ("#cccccc", "#666666"))
    return fill, stroke, None


def _legend_entries(shapes: Sequence[Shape]) -> list[_LegendEntry]:
    """Build legend entries for the layers and bitline roles present in the layout."""
    layers = {shape["layer"] for shape in shapes}
    entries: list[_LegendEntry] = []
    if BITCELL_LAYER in layers:
        fill, stroke = _LAYER_STYLE[BITCELL_LAYER]
        entries.append(("bitcell", fill, stroke, None))
    if WORDLINE_LAYER in layers:
        fill, stroke = _LAYER_STYLE[WORDLINE_LAYER]
        entries.append(("metal1", fill, stroke, None))
    if BITLINE_LAYER in layers:
        bitlines = [
            shape for shape in shapes if shape["layer"] == BITLINE_LAYER
        ]
        has_bitline = any(
            shape["name"].startswith("bitline_")
            and not shape["name"].startswith("bitline_bar_")
            for shape in bitlines
        )
        has_bitline_bar = any(
            shape["name"].startswith("bitline_bar_") for shape in bitlines
        )
        fill, stroke = _LAYER_STYLE[BITLINE_LAYER]
        if has_bitline:
            entries.append(("metal2 bitline", fill, stroke, None))
        if has_bitline_bar:
            fill, stroke, dash = _BITLINE_BAR_STYLE
            entries.append(("metal2 bitline_bar", fill, stroke, dash))
        if not has_bitline and not has_bitline_bar:
            entries.append(("metal2", fill, stroke, None))
    return entries


def _legend_entry_width(label: str) -> float:
    return _LEGEND_TEXT_OFFSET + len(label) * _LEGEND_CHAR_WIDTH


def _legend_row_width(row: Sequence[_LegendEntry]) -> float:
    if not row:
        return 0.0
    widths = sum(_legend_entry_width(entry[0]) for entry in row)
    return widths + _LEGEND_SPACING * (len(row) - 1)


def _wrap_legend(
    entries: Sequence[_LegendEntry], max_width: float
) -> list[list[_LegendEntry]]:
    """Pack legend entries into rows no wider than max_width when possible."""
    rows: list[list[_LegendEntry]] = []
    row: list[_LegendEntry] = []
    for entry in entries:
        entry_width = _legend_entry_width(entry[0])
        if (
            row
            and _legend_row_width(row) + _LEGEND_SPACING + entry_width > max_width
        ):
            rows.append(row)
            row = []
        row.append(entry)
    if row:
        rows.append(row)
    return rows


def render_svg(cfg: Config, rules: Rules, shapes: Sequence[Shape]) -> str:
    """Render the layout as a simple, dependency-free SVG string."""
    array_w, array_h = array_size(cfg, rules)
    scale = min(_PX_PER_UNIT, _MAX_CANVAS / max(array_w, array_h))
    metal_shapes = [shape for shape in shapes if shape["layer"] != BITCELL_LAYER]

    def label_size(shape: Shape) -> float:
        thickness = min(shape["w"], shape["h"]) * scale
        return round(
            max(_MIN_LABEL_SIZE, min(_MAX_LABEL_SIZE, thickness * 0.72)), 1
        )

    # Header strip above the array holds the rotated names of vertical metals.
    header_h = max(
        (
            len(shape["name"]) * label_size(shape) * 0.62 + 12.0
            for shape in metal_shapes
            if shape["h"] > shape["w"]
        ),
        default=0.0,
    )
    legend_entries = _legend_entries(shapes)
    array_plot_w = array_w * scale
    legend_rows = _wrap_legend(legend_entries, array_plot_w)
    legend_width = max(
        (_legend_row_width(row) for row in legend_rows), default=0.0
    )
    extra_legend_rows = max(len(legend_rows) - 1, 0)
    array_top = _PAD + header_h
    canvas_w = max(array_plot_w, legend_width) + 2 * _PAD
    canvas_h = (
        array_top
        + array_h * scale
        + _PAD
        + _LEGEND_H
        + extra_legend_rows * _LEGEND_ROW_H
    )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w:.0f}" '
            + f'height="{canvas_h:.0f}" viewBox="0 0 {canvas_w:.2f} {canvas_h:.2f}">'
        ),
        f"  <title>Mini memory layout ({cfg.rows}x{cfg.cols})</title>",
        (
            f'  <rect x="0" y="0" width="{canvas_w:.2f}" height="{canvas_h:.2f}" '
            + 'fill="#ffffff"/>'
        ),
    ]

    # Stable sort keeps generation order within each layer; larger layers draw last.
    ordered = sorted(shapes, key=lambda shape: _DRAW_ORDER.get(shape["layer"], 99))
    metal_rects: list[tuple[Shape, float, float, float, float]] = []
    for shape in ordered:
        fill, stroke, dash = _style_for(shape)
        x = _PAD + shape["x"] * scale
        y = array_top + (array_h - (shape["y"] + shape["h"])) * scale
        w = shape["w"] * scale
        h = shape["h"] * scale
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        lines.append(
            f'  <rect data-name="{escape(shape["name"])}" '
            + f'data-layer="{escape(shape["layer"])}" '
            + f'x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            + f'fill="{fill}" fill-opacity="0.75" stroke="{stroke}" '
            + f'stroke-width="1"{dash_attr}/>'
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
                + f'font-family="monospace" font-size="{size}" fill="#1f2937" '
                + f'dominant-baseline="central">{label}</text>'
            )
        else:
            label_x, label_y = x + w / 2.0, array_top - 6.0
            lines.append(
                f'  <text x="{label_x:.2f}" y="{label_y:.2f}" '
                + f'transform="rotate(-90 {label_x:.2f} {label_y:.2f})" '
                + f'font-family="monospace" font-size="{size}" fill="#1f2937" '
                + f'text-anchor="start" dominant-baseline="central">{label}</text>'
            )

    legend_y = (
        canvas_h
        - _LEGEND_BOTTOM_PAD
        - _LEGEND_SWATCH
        - extra_legend_rows * _LEGEND_ROW_H
    )
    for row_index, row in enumerate(legend_rows):
        row_y = legend_y + row_index * _LEGEND_ROW_H
        legend_x = _PAD
        for label, fill, stroke, dash in row:
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            lines.append(
                f'  <rect x="{legend_x:.2f}" y="{row_y:.2f}" '
                + f'width="{_LEGEND_SWATCH:.0f}" height="{_LEGEND_SWATCH:.0f}" '
                + f'fill="{fill}" fill-opacity="0.75" stroke="{stroke}" '
                + f'stroke-width="1"{dash_attr}/>'
            )
            lines.append(
                f'  <text x="{legend_x + _LEGEND_TEXT_OFFSET:.2f}" '
                + f'y="{row_y + _LEGEND_SWATCH:.2f}" font-family="monospace" '
                + f'font-size="{_LEGEND_FONT_SIZE:.0f}" fill="#333333">'
                + f"{escape(label)}</text>"
            )
            legend_x += _legend_entry_width(label) + _LEGEND_SPACING

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def write_svg(path: Path, cfg: Config, rules: Rules, shapes: Sequence[Shape]) -> Path:
    """Write the SVG preview, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(render_svg(cfg, rules, shapes), encoding="utf-8")
    return path
