"""Per-layer current-density limits loaded from a JSON file in rules/."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard, cast

from builder import BITCELL_LAYER, BITLINE_LAYER, WORDLINE_LAYER

REQUIRED_LAYERS = (BITCELL_LAYER, WORDLINE_LAYER, BITLINE_LAYER)


def _is_json_object(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


@dataclass(frozen=True)
class CurrentLimits:
    """Maximum allowed current per unit width for each layout layer."""

    by_layer: dict[str, float]

    @classmethod
    def from_dict(cls, data: object) -> "CurrentLimits":
        """Build CurrentLimits from a decoded JSON object, rejecting bad input early."""
        if not _is_json_object(data):
            raise ValueError("current limits must be a JSON object")

        missing = [layer for layer in REQUIRED_LAYERS if layer not in data]
        if missing:
            raise ValueError(
                f"current limits missing required layer(s): {', '.join(missing)}"
            )

        unknown = sorted(set(data) - set(REQUIRED_LAYERS))
        if unknown:
            raise ValueError(
                f"current limits has unknown layer(s): {', '.join(unknown)}"
            )

        limits: dict[str, float] = {}
        for layer in REQUIRED_LAYERS:
            value = data[layer]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"current limit for {layer} must be a number")
            limit = float(value)
            if not math.isfinite(limit) or limit < 0:
                raise ValueError(
                    f"current limit for {layer} must be a finite number >= 0"
                )
            limits[layer] = limit
        return cls(by_layer=limits)

    def limit_for(self, layer: str) -> float:
        """Return the current-per-width limit for a validated layer."""
        return self.by_layer[layer]


def load_current_limits(path: str | Path) -> CurrentLimits:
    """Read and validate a JSON current-limits file."""
    file_path = Path(path)
    try:
        raw = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read current limits {file_path}: {exc}") from exc

    try:
        data = cast(object, json.loads(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in current limits {file_path}: {exc}") from exc

    return CurrentLimits.from_dict(data)
