"""Input configuration for the mini memory generator (v1, stdlib only)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "rows",
    "cols",
    "bitcell_width",
    "bitcell_height",
    "metal_width",
    "min_spacing",
)


@dataclass(frozen=True)
class Config:
    """Validated generator parameters. All lengths are in arbitrary layout units."""

    rows: int
    cols: int
    bitcell_width: float
    bitcell_height: float
    metal_width: float
    min_spacing: float

    @classmethod
    def from_dict(cls, data: Any) -> "Config":
        """Build a Config from a decoded JSON object, rejecting bad input early."""
        if not isinstance(data, dict):
            raise ValueError("config must be a JSON object")

        missing = [name for name in REQUIRED_FIELDS if name not in data]
        if missing:
            raise ValueError(f"missing required field(s): {', '.join(missing)}")

        unknown = sorted(set(data) - set(REQUIRED_FIELDS))
        if unknown:
            raise ValueError(f"unknown field(s): {', '.join(unknown)}")

        return cls(
            rows=_positive_int(data["rows"], "rows"),
            cols=_positive_int(data["cols"], "cols"),
            bitcell_width=_positive_float(data["bitcell_width"], "bitcell_width"),
            bitcell_height=_positive_float(data["bitcell_height"], "bitcell_height"),
            metal_width=_positive_float(data["metal_width"], "metal_width"),
            min_spacing=_non_negative_float(data["min_spacing"], "min_spacing"),
        )


def load_config(path: str | Path) -> Config:
    """Read and validate a JSON config file."""
    config_path = Path(path)
    try:
        raw = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read config {config_path}: {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {config_path}: {exc}") from exc

    return Config.from_dict(data)


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_float(value: Any, name: str) -> float:
    number = _to_float(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be greater than 0")
    return number


def _non_negative_float(value: Any, name: str) -> float:
    number = _to_float(value, name)
    if number < 0:
        raise ValueError(f"{name} must be greater than or equal to 0")
    return number


def _to_float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number
