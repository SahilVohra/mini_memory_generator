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
    """Generate bitcells, wordline straps, and bitline straps from a valid config."""
    shapes: list[Shape] = []
    pitch_x = cfg.bitcell_width + cfg.min_spacing
    pitch_y = cfg.bitcell_height + cfg.min_spacing
    array_w, array_h = array_size(cfg)

    for r in range(cfg.rows):
        for c in range(cfg.cols):
            shapes.append(
                Shape(
                    name=f"bitcell_r{r}_c{c}",
                    layer=BITCELL_LAYER,
                    x=c * pitch_x,
                    y=r * pitch_y,
                    w=cfg.bitcell_width,
                    h=cfg.bitcell_height,
                )
            )

    for r in range(cfg.rows):
        shapes.append(
            Shape(
                name=f"wordline_r{r}",
                layer=WORDLINE_LAYER,
                x=0.0,
                y=r * pitch_y + (cfg.bitcell_height - cfg.metal_width) / 2,
                w=array_w,
                h=cfg.metal_width,
            )
        )

    for c in range(cfg.cols):
        shapes.append(
            Shape(
                name=f"bitline_c{c}",
                layer=BITLINE_LAYER,
                x=c * pitch_x + (cfg.bitcell_width - cfg.metal_width) / 2,
                y=0.0,
                w=cfg.metal_width,
                h=array_h,
            )
        )

    return shapes


def array_size(cfg: Config) -> tuple[float, float]:
    """Overall width and height of the generated array (bounds for all shapes)."""
    pitch_x = cfg.bitcell_width + cfg.min_spacing
    pitch_y = cfg.bitcell_height + cfg.min_spacing
    width = cfg.cols * pitch_x - cfg.min_spacing
    height = cfg.rows * pitch_y - cfg.min_spacing
    return width, height
