"""Interactive demo entry point for running the full memory generator pipeline.

Open this file in VSCodium and press the Run button (or run ``python demo.py``):
it prompts for rows and columns, writes a config, runs every pipeline stage,
and opens the generated SVG preview in the default browser.
"""

from __future__ import annotations

import json
import webbrowser
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from config import load_config
from main import DEFAULT_CONFIG, run

_OUTPUT_ROOT = Path(__file__).with_name("outputs")
_DEFAULT_DIMENSION = 4


def prompt_positive_int(
    label: str,
    default: int,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Prompt until the user enters a positive integer (blank keeps default)."""
    while True:
        try:
            raw = input_fn(f"{label} [{default}]: ").strip()
        except EOFError:
            print()
            print(f"No input available; using default {label.lower()}={default}.")
            return default
        if not raw:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a whole number greater than 0.")
            continue
        if value <= 0:
            print("Please enter a whole number greater than 0.")
            continue
        return value


def run_demo(
    *,
    input_fn: Callable[[str], str] = input,
    open_preview: bool = True,
    out_root: Path | None = None,
    template_path: Path | None = None,
) -> int:
    """Prompt for a memory array shape, run the pipeline, and return its exit code."""
    print("Mini Memory Generator - interactive demo")
    rows = prompt_positive_int("Rows", _DEFAULT_DIMENSION, input_fn)
    cols = prompt_positive_int("Cols", _DEFAULT_DIMENSION, input_fn)

    target_dir = (out_root if out_root is not None else _OUTPUT_ROOT) / "interactive" / f"{rows}x{cols}"
    target_dir.mkdir(parents=True, exist_ok=True)

    base = load_config(template_path if template_path is not None else DEFAULT_CONFIG)
    cfg = replace(base, rows=rows, cols=cols)
    config_path = target_dir / "config.json"
    _ = config_path.write_text(
        json.dumps(asdict(cfg), indent=2) + "\n",
        encoding="utf-8",
    )
    print()
    print(f"Running pipeline for a {rows} x {cols} bitcell array...")
    print()

    exit_code = run(config_path, target_dir)
    if exit_code == 2:
        return exit_code

    svg_path = target_dir / "layout.svg"
    print(f"Interactive outputs: {target_dir}")
    if open_preview and svg_path.exists():
        opened = webbrowser.open(svg_path.resolve().as_uri())
        if opened:
            print("Opened layout.svg in your default browser.")
        else:
            print(f"Open the preview manually: {svg_path}")
    return exit_code


def main() -> int:
    try:
        return run_demo()
    except KeyboardInterrupt:
        print()
        print("Interactive demo cancelled.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
