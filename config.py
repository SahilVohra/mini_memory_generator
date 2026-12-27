"""Input config and rules-file loading/validation for the mini memory generator."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard, cast

CONFIG_FIELDS = ("rows", "cols", "bitcell_width", "bitcell_height", "metal_width")
CONFIG_OPTIONAL_FIELDS = ("wordline_current", "bitline_current")
RULE_FIELDS = ("min_width", "min_spacing")


@dataclass(frozen=True)
class Config:
    """Array sizing parameters. All lengths are in arbitrary layout units.

    wordline_current and bitline_current are optional per-strap currents
    (arbitrary current units); they default to 0 so they never carry current.
    """

    rows: int
    cols: int
    bitcell_width: float
    bitcell_height: float
    metal_width: float
    wordline_current: float = 0.0
    bitline_current: float = 0.0

    @classmethod
    def from_dict(cls, data: object) -> "Config":
        """Build a Config from a decoded JSON object, rejecting bad input early."""
        validated = _validate_object(
            data, CONFIG_FIELDS, "config", CONFIG_OPTIONAL_FIELDS
        )
        return cls(
            rows=_positive_int(validated["rows"], "rows"),
            cols=_positive_int(validated["cols"], "cols"),
            bitcell_width=_positive_float(
                validated["bitcell_width"], "bitcell_width"
            ),
            bitcell_height=_positive_float(
                validated["bitcell_height"], "bitcell_height"
            ),
            metal_width=_positive_float(validated["metal_width"], "metal_width"),
            wordline_current=_non_negative_float(
                validated.get("wordline_current", 0.0), "wordline_current"
            ),
            bitline_current=_non_negative_float(
                validated.get("bitline_current", 0.0), "bitline_current"
            ),
        )


@dataclass(frozen=True)
class Rules:
    """Swappable geometry design rules."""

    min_width: float
    min_spacing: float

    @classmethod
    def from_dict(cls, data: object) -> "Rules":
        """Build a Rules set from a decoded JSON object, rejecting bad input early."""
        validated = _validate_object(data, RULE_FIELDS, "rules")
        return cls(
            min_width=_positive_float(validated["min_width"], "min_width"),
            min_spacing=_non_negative_float(
                validated["min_spacing"], "min_spacing"
            ),
        )


def load_config(path: str | Path) -> Config:
    """Read and validate a JSON array config file."""
    return Config.from_dict(_load_json(path, "config"))


def load_rules(path: str | Path) -> Rules:
    """Read and validate a JSON rules file."""
    return Rules.from_dict(_load_json(path, "rules"))


def _load_json(path: str | Path, kind: str) -> object:
    file_path = Path(path)
    try:
        raw = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read {kind} {file_path}: {exc}") from exc

    try:
        return cast(object, json.loads(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {kind} {file_path}: {exc}") from exc


def _is_json_object(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _validate_object(
    data: object,
    required_fields: tuple[str, ...],
    kind: str,
    optional_fields: tuple[str, ...] = (),
) -> dict[str, object]:
    if not _is_json_object(data):
        raise ValueError(f"{kind} must be a JSON object")

    missing = [name for name in required_fields if name not in data]
    if missing:
        raise ValueError(f"{kind} missing required field(s): {', '.join(missing)}")

    allowed = set(required_fields) | set(optional_fields)
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"{kind} has unknown field(s): {', '.join(unknown)}")
    return data


def _positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_float(value: object, name: str) -> float:
    number = _to_float(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be greater than 0")
    return number


def _non_negative_float(value: object, name: str) -> float:
    number = _to_float(value, name)
    if number < 0:
        raise ValueError(f"{name} must be greater than or equal to 0")
    return number


def _to_float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number
