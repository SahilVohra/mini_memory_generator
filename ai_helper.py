"""Offline triage summary for checker findings.

v1 is intentionally deterministic and plain-text: it never calls a network
service, never overrides checker results, and requires no API keys. An optional
LLM backend could later plug in behind this same interface while keeping this
template as the fallback.
"""

from __future__ import annotations

from collections.abc import Sequence

from checker import Finding
from config import Config, Rules

_KNOB_HINTS = {
    "min_width": "increase metal_width / bitcell sizes, or relax rules.min_width",
    "min_spacing": "check builder channels against rules.min_spacing",
    "bounds": "check array bounds vs. generated pitch (builder-level issue)",
    "overlap": "check same-layer placement (builder-level issue) or increase spacing",
    "metal_over_bitcell": "move wordline/bitline straps into channels outside the bitcells (builder-level issue)",
    "max_current_per_width": "reduce wordline_current / bitline_current, increase metal_width, or adjust the layer limit in fake_current_limits.json",
}


def format_summary(cfg: Config, rules: Rules, findings: Sequence[Finding]) -> str:
    """Return a concise, human-readable triage summary of the check results."""
    failed = [finding for finding in findings if finding["status"] == "FAIL"]
    lines = ["Triage summary (offline template, no LLM call):"]

    if not failed:
        lines.append("- All rule checks passed; no parameter changes needed.")
        return "\n".join(lines)

    lines.append(f"- {len(failed)} of {len(findings)} rule checks failed.")
    for finding in failed:
        count = len(finding["items"])
        lines.append(f"- [{finding['rule']}] {count} item(s): {finding['detail']}")

    lines.append("Suggested knobs:")
    for finding in failed:
        hint = _KNOB_HINTS.get(finding["rule"], "inspect the failing rule detail")
        lines.append(f"- {finding['rule']}: {hint}.")
    lines.append(
        f"- Current values: rows={cfg.rows}, cols={cfg.cols}, "
        + f"bitcell={cfg.bitcell_width} x {cfg.bitcell_height}, "
        + f"metal_width={cfg.metal_width}, min_width={rules.min_width}, "
        + f"min_spacing={rules.min_spacing}, "
        + f"wordline_current={cfg.wordline_current}, "
        + f"bitline_current={cfg.bitline_current}."
    )
    return "\n".join(lines)
