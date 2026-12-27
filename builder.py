"""Deterministic parametric geometry builder."""

from __future__ import annotations

from typing import TypedDict

from config import Config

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


def build(cfg: Config) -> list[Shape]:
    """Generate bitcells, wordline straps, and per-column bitline pairs.

    Wordlines are horizontal metal1 straps named wordline_1 .. wordline_{rows},
    numbered from the top row down. Each wordline sits in a routing channel
    directly above its bitcell row, outside the bitcell footprint.
    Bitlines are vertical metal2 lines named bitline_1 / bitline_bar_1 ..:
    each column owns its own pair, with bitline on the left of its bitcells
    and bitline_bar on the right, both outside the bitcell footprint.
    """
    shapes: list[Shape] = []
    pitch_x = _column_pitch(cfg)
    pitch_y = _row_pitch(cfg)
    edge = _edge_channel(cfg)
    array_w, array_h = array_size(cfg)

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
                )
            )

    for r in range(cfg.rows):
        shapes.append(
            Shape(
                name=f"wordline_{cfg.rows - r}",
                layer=WORDLINE_LAYER,
                x=0.0,
                y=r * pitch_y + cfg.bitcell_height + cfg.min_spacing,
                w=array_w,
                h=cfg.metal_width,
            )
        )

    for c in range(cfg.cols):
        cell_x = edge + c * pitch_x
        for label, line_x in (
            ("bitline", cell_x - cfg.min_spacing - cfg.metal_width),
            ("bitline_bar", cell_x + cfg.bitcell_width + cfg.min_spacing),
        ):
            shapes.append(
                Shape(
                    name=f"{label}_{c + 1}",
                    layer=BITLINE_LAYER,
                    x=line_x,
                    y=0.0,
                    w=cfg.metal_width,
                    h=array_h,
                )
            )

    return shapes


def array_size(cfg: Config) -> tuple[float, float]:
    """Overall width and height of the generated array (bounds for all shapes)."""
    width = (
        2 * _edge_channel(cfg)
        + cfg.cols * cfg.bitcell_width
        + (cfg.cols - 1) * _channel_width(cfg)
    )
    height = cfg.rows * _row_pitch(cfg)
    return width, height


def _channel_width(cfg: Config) -> float:
    """Gap between adjacent bitcell columns: two metal2 lines + three spacings."""
    return 2 * cfg.metal_width + 3 * cfg.min_spacing


def _edge_channel(cfg: Config) -> float:
    """Outer margin: one metal2 line + a spacing on each side."""
    return cfg.metal_width + 2 * cfg.min_spacing


def _wordline_channel(cfg: Config) -> float:
    """Height above a bitcell row holding one metal1 wordline + margins."""
    return cfg.metal_width + 2 * cfg.min_spacing


def _column_pitch(cfg: Config) -> float:
    """Bitcell width plus the routing channel before the next column."""
    return cfg.bitcell_width + _channel_width(cfg)


def _row_pitch(cfg: Config) -> float:
    """Bitcell height plus the wordline channel above the row."""
    return cfg.bitcell_height + _wordline_channel(cfg)
