"""Regression runner: pipeline over every config plus rule unit tests.

Conventions for tests/*.json:
  grid_*.json     expected to pass (exit 0)
  bad_*.json      expected to fail a rule check (exit 1)
  invalid_*.json  expected to be rejected at config load (exit 2)
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TypedDict, cast

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import run  # noqa: E402

TESTS_DIR = Path(__file__).resolve().parent
_EXPECTED = {0: "PASS", 1: "FAIL", 2: "CONFIG ERROR"}


class _Check(TypedDict):
    rule: str
    status: str


class _Summary(TypedDict):
    shape_count: int


class _Report(TypedDict):
    summary: _Summary
    checks: list[_Check]


def _expected_exit(path: Path) -> int:
    if path.name.startswith("invalid_"):
        return 2
    if path.name.startswith("bad_"):
        return 1
    return 0


def _run_case(path: Path) -> tuple[bool, str]:
    expected = _expected_exit(path)
    with tempfile.TemporaryDirectory() as tmp:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            actual = run(path, Path(tmp))

        report_file = Path(tmp) / "report.json"
        if report_file.exists():
            report = cast(
                _Report,
                json.loads(report_file.read_text(encoding="utf-8")),
            )
            failed = [c["rule"] for c in report["checks"] if c["status"] == "FAIL"]
            total = len(report["checks"])
            shapes = report["summary"]["shape_count"]
            if failed:
                info = f"{shapes} shapes, failed: {', '.join(failed)}"
            else:
                info = f"{shapes} shapes, {total}/{total} checks"
        else:
            info = "rejected before generation"

    matched = actual == expected
    return matched, f"{_EXPECTED[expected]:<12} exit {actual} (want {expected})  {info}"


def _run_unit_tests() -> bool:
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(TESTS_DIR), pattern="test_*.py"
    )
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return result.wasSuccessful()


def main() -> int:
    cases = [ROOT / "sample_config.json", *sorted(TESTS_DIR.glob("*.json"))]
    mismatches = 0

    print("Config regression cases:")
    for path in cases:
        ok, info = _run_case(path)
        print(f"  {'ok  ' if ok else 'FAIL'} {path.name:<30} {info}")
        if not ok:
            mismatches += 1
    print(f"Config cases: {len(cases) - mismatches}/{len(cases)} matched expectations")
    print()

    _ = sys.stdout.flush()
    print("Unit tests:", flush=True)
    tests_ok = _run_unit_tests()
    print(flush=True)

    passed = mismatches == 0 and tests_ok
    print(f"Regression result: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
