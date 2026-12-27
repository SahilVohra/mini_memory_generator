"""Pipeline entry point: config -> builder -> checker -> ai_helper -> reporter."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import cast

from ai_helper import format_summary
from builder import build
from checker import check
from config import load_config, load_rules
from current_limits import load_current_limits
from reporter import write_report, write_svg

DEFAULT_CONFIG = Path(__file__).with_name("sample_config.json")
DEFAULT_RULES = Path(__file__).parent / "rules" / "fake_rules.json"
DEFAULT_CURRENT_LIMITS = Path(__file__).parent / "rules" / "fake_current_limits.json"
DEFAULT_OUT_DIR = Path(__file__).with_name("outputs")


def run(
    config_path: Path,
    out_dir: Path | None = None,
    rules_path: Path = DEFAULT_RULES,
    current_limits_path: Path = DEFAULT_CURRENT_LIMITS,
) -> int:
    """Run the full pipeline, print a concise summary, and return an exit code."""
    try:
        cfg = load_config(config_path)
        rules = load_rules(rules_path)
        current_limits = load_current_limits(current_limits_path)
    except ValueError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    target_dir = out_dir if out_dir is not None else DEFAULT_OUT_DIR / f"{cfg.rows}x{cfg.cols}"

    shapes = build(cfg, rules)
    findings = check(shapes, cfg, rules, current_limits)

    layers = Counter(shape["layer"] for shape in shapes)
    print(f"Config: {cfg.rows} x {cfg.cols} bitcells, file={config_path}")
    print(
        f"Rules: min_width={rules.min_width}, min_spacing={rules.min_spacing}, "
        + f"file={rules_path}"
    )
    print(
        "Current limits: "
        + ", ".join(
            f"{layer}={current_limits.limit_for(layer)}"
            for layer in current_limits.by_layer
        )
        + f", file={current_limits_path}"
    )
    print(
        f"Geometry: {len(shapes)} shapes "
        + ", ".join(f"{count} {layer}" for layer, count in sorted(layers.items()))
    )
    print("Checks:")
    for finding in findings:
        print(f"  [{finding['status']}] {finding['rule']}: {finding['detail']}")
    triage = format_summary(cfg, rules, findings)
    print(triage)

    report_path = write_report(
        target_dir / "report.json", cfg, rules, current_limits, shapes, findings, triage
    )
    svg_path = write_svg(target_dir / "layout.svg", cfg, rules, shapes)
    print(f"Outputs: {report_path}, {svg_path}")

    passed = all(finding["status"] == "PASS" for finding in findings)
    print(f"Result: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mini memory generator pipeline")
    _ = parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"path to a JSON config (default: {DEFAULT_CONFIG.name})",
    )
    _ = parser.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES,
        help=f"path to a JSON rules file (default: {DEFAULT_RULES.relative_to(Path(__file__).parent)})",
    )
    _ = parser.add_argument(
        "--current-limits",
        type=Path,
        default=DEFAULT_CURRENT_LIMITS,
        help=(
            "path to a per-layer JSON current-limits file "
            f"(default: {DEFAULT_CURRENT_LIMITS.relative_to(Path(__file__).parent)})"
        ),
    )
    _ = parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="directory for report.json and layout.svg (default: outputs/<rows>x<cols>/)",
    )
    args = parser.parse_args(argv)
    return run(
        cast(Path, args.config),
        cast(Path | None, args.out_dir),
        cast(Path, args.rules),
        cast(Path, args.current_limits),
    )


if __name__ == "__main__":
    raise SystemExit(main())
