"""Pipeline entry point: config -> builder -> checker -> ai_helper -> reporter."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from ai_helper import format_summary
from builder import build
from checker import check
from config import load_config, load_rules
from reporter import write_report, write_svg

DEFAULT_CONFIG = Path(__file__).with_name("sample_config.json")
DEFAULT_RULES = Path(__file__).parent / "rules" / "fake_rules.json"
DEFAULT_OUT_DIR = Path(__file__).with_name("outputs")


def run(
    config_path: Path,
    out_dir: Path | None = None,
    rules_path: Path = DEFAULT_RULES,
) -> int:
    """Run the full pipeline, print a concise summary, and return an exit code."""
    try:
        cfg = load_config(config_path)
        rules = load_rules(rules_path)
    except ValueError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    target_dir = out_dir if out_dir is not None else DEFAULT_OUT_DIR / f"{cfg.rows}x{cfg.cols}"

    shapes = build(cfg, rules)
    findings = check(shapes, cfg, rules)

    layers = Counter(shape["layer"] for shape in shapes)
    print(f"Config: {cfg.rows} x {cfg.cols} bitcells, file={config_path}")
    print(
        f"Rules: min_width={rules.min_width}, min_spacing={rules.min_spacing}, "
        f"max_current_per_width={rules.max_current_per_width}, file={rules_path}"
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
        target_dir / "report.json", cfg, rules, shapes, findings, triage
    )
    svg_path = write_svg(target_dir / "layout.svg", cfg, rules, shapes)
    print(f"Outputs: {report_path}, {svg_path}")

    passed = all(finding["status"] == "PASS" for finding in findings)
    print(f"Result: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mini memory generator pipeline")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"path to a JSON config (default: {DEFAULT_CONFIG.name})",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES,
        help=f"path to a JSON rules file (default: {DEFAULT_RULES.relative_to(Path(__file__).parent)})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="directory for report.json and layout.svg (default: outputs/<rows>x<cols>/)",
    )
    args = parser.parse_args(argv)
    return run(args.config, args.out_dir, args.rules)


if __name__ == "__main__":
    raise SystemExit(main())
