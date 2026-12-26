"""Pipeline entry point: config -> builder -> checker -> ai_helper."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from ai_helper import format_summary
from builder import build
from checker import check
from config import load_config

DEFAULT_CONFIG = Path(__file__).with_name("sample_config.json")


def run(config_path: Path) -> int:
    """Run the full pipeline, print a concise summary, and return an exit code."""
    try:
        cfg = load_config(config_path)
    except ValueError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    shapes = build(cfg)
    findings = check(shapes, cfg)

    layers = Counter(shape["layer"] for shape in shapes)
    print(f"Config: {cfg.rows} x {cfg.cols} bitcells, file={config_path}")
    print(
        f"Geometry: {len(shapes)} shapes "
        + ", ".join(f"{count} {layer}" for layer, count in sorted(layers.items()))
    )
    print("Checks:")
    for finding in findings:
        print(f"  [{finding['status']}] {finding['rule']}: {finding['detail']}")
    print(format_summary(cfg, findings))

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
    args = parser.parse_args(argv)
    return run(args.config)


if __name__ == "__main__":
    raise SystemExit(main())
