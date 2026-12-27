"""Deterministic parametric geometry builder."""

from __future__ import annotations

from typing import TypedDict

from config import Config, Rules

BITCELL_LAYER = "bitcell"
WORDLINE_LAYER = "metal1"
BITLINE_LAYER = "metal2"


class Shape(TypedDict):
    """One axis-aligned rectangle on a named layer."""

    name: str
    layer: str
    x: float
    y: float
    w: float
    h: float
    current: float


def build(cfg: Config, rules: Rules) -> list[Shape]:
    """Generate bitcells, wordline straps, and per-column bitline pairs.

    Wordlines are horizontal metal1 straps named wordline_1 .. wordline_{rows},
    numbered from the top row down. Each wordline sits in a routing channel
    directly above its bitcell row, outside the bitcell footprint.
    Bitlines are vertical metal2 lines named bitline_1 / bitline_bar_1 ..:
    each column owns its own pair, with bitline on the left of its bitcells
    and bitline_bar on the right, both outside the bitcell footprint.
    Channel widths come from the rules file, not the array config.
    Bitcells carry no current; wordlines use cfg.wordline_current and
    bitlines use cfg.bitline_current.
    """
    shapes: list[Shape] = []
    pitch_x = _column_pitch(cfg, rules)
    pitch_y = _row_pitch(cfg, rules)
    edge = _edge_channel(cfg, rules)
    array_w, array_h = array_size(cfg, rules)

    for r in range(cfg.rows):
        for c in range(cfg.cols):
            shapes.append(
                Shape(
                    name=f"bitcell_r{r}_c{c}",
                    layer=BITCELL_LAYER,
                    x=edge + c * pitch_x,
                    y=r * pitch_y,
                    w=cfg.bitcell_width,
                    h=cfg.bitcell_height,
                    current=0.0,
                )
            )

    for r in range(cfg.rows):
        shapes.append(
            Shape(
                name=f"wordline_{cfg.rows - r}",
                layer=WORDLINE_LAYER,
                x=0.0,
                y=r * pitch_y + cfg.bitcell_height + rules.min_spacing,
                w=array_w,
                h=cfg.metal_width,
                current=cfg.wordline_current,
            )
        )

    for c in range(cfg.cols):
        cell_x = edge + c * pitch_x
        for label, line_x in (
            ("bitline", cell_x - rules.min_spacing - cfg.metal_width),
            ("bitline_bar", cell_x + cfg.bitcell_width + rules.min_spacing),
        ):
            shapes.append(
                Shape(
                    name=f"{label}_{c + 1}",
                    layer=BITLINE_LAYER,
                    x=line_x,
                    y=0.0,
                    w=cfg.metal_width,
                    h=array_h,
                    current=cfg.bitline_current,
                )
            )

    return shapes


def array_size(cfg: Config, rules: Rules) -> tuple[float, float]:
    """Overall width and height of the generated array (bounds for all shapes)."""
    width = (
        2 * _edge_channel(cfg, rules)
        + cfg.cols * cfg.bitcell_width
        + (cfg.cols - 1) * _channel_width(cfg, rules)
    )
    height = cfg.rows * _row_pitch(cfg, rules)
    return width, height


def _channel_width(cfg: Config, rules: Rules) -> float:
    """Gap between adjacent bitcell columns: two metal2 lines + three spacings."""
    return 2 * cfg.metal_width + 3 * rules.min_spacing


def _edge_channel(cfg: Config, rules: Rules) -> float:
    """Outer margin: one metal2 line + a spacing on each side."""
    return cfg.metal_width + 2 * rules.min_spacing


def _wordline_channel(cfg: Config, rules: Rules) -> float:
    """Height above a bitcell row holding one metal1 wordline + margins."""
    return cfg.metal_width + 2 * rules.min_spacing


def _column_pitch(cfg: Config, rules: Rules) -> float:
    """Bitcell width plus the routing channel before the next column."""
    return cfg.bitcell_width + _channel_width(cfg, rules)


def _row_pitch(cfg: Config, rules: Rules) -> float:
    """Bitcell height plus the wordline channel above the row."""
    return cfg.bitcell_height + _wordline_channel(cfg, rules)
