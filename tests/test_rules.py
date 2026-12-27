"""Unit tests for checker failure paths, builder placement, and input loading."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from builder import BITCELL_LAYER, BITLINE_LAYER, WORDLINE_LAYER, Shape, array_size, build
from checker import check
from config import Config, Rules, load_config, load_rules

EPS = 1e-9


def _shape(name: str, layer: str, x: float, y: float, w: float, h: float) -> Shape:
    return Shape(name=name, layer=layer, x=x, y=y, w=w, h=h)


def _by_rule(findings: list) -> dict:
    return {finding["rule"]: finding for finding in findings}


def _overlaps(a: Shape, b: Shape) -> bool:
    overlap_x = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    overlap_y = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return overlap_x > EPS and overlap_y > EPS


class RuleFailureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = Config(
            rows=2,
            cols=2,
            bitcell_width=2.0,
            bitcell_height=1.0,
            metal_width=0.2,
        )
        self.rules = Rules(min_width=0.2, min_spacing=0.3, max_current_per_width=1.0)

    def test_min_width_failure(self) -> None:
        rules = _by_rule(
            check([_shape("thin", "metal1", 0.5, 0.5, 0.1, 0.5)], self.cfg, self.rules)
        )
        self.assertEqual(rules["min_width"]["status"], "FAIL")
        self.assertEqual(rules["min_width"]["items"], ["thin"])
        for name in ("min_spacing", "bounds", "overlap", "metal_over_bitcell"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_min_spacing_failure(self) -> None:
        shapes = [
            _shape("a", "metal1", 0.5, 0.5, 1.0, 0.2),
            _shape("b", "metal1", 1.6, 0.5, 1.0, 0.2),  # 0.1 gap < 0.3
        ]
        rules = _by_rule(check(shapes, self.cfg, self.rules))
        self.assertEqual(rules["min_spacing"]["status"], "FAIL")
        self.assertEqual(rules["min_spacing"]["items"], ["a", "b"])
        for name in ("min_width", "bounds", "overlap", "metal_over_bitcell"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_bounds_failure(self) -> None:
        width, _ = array_size(self.cfg, self.rules)
        rules = _by_rule(
            check([_shape("outside", "metal1", width, 0.5, 0.5, 0.5)], self.cfg, self.rules)
        )
        self.assertEqual(rules["bounds"]["status"], "FAIL")
        self.assertEqual(rules["bounds"]["items"], ["outside"])
        for name in ("min_width", "min_spacing", "overlap", "metal_over_bitcell"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_same_layer_overlap_failure(self) -> None:
        shapes = [
            _shape("a", "metal2", 0.5, 0.5, 1.0, 1.0),
            _shape("b", "metal2", 1.0, 0.5, 1.0, 1.0),
        ]
        rules = _by_rule(check(shapes, self.cfg, self.rules))
        self.assertEqual(rules["overlap"]["status"], "FAIL")
        self.assertEqual(rules["overlap"]["items"], ["a", "b"])
        for name in ("min_width", "min_spacing", "bounds", "metal_over_bitcell"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_metal_over_bitcell_failure(self) -> None:
        shapes = [
            _shape("cell", BITCELL_LAYER, 1.0, 1.0, 2.0, 1.0),
            _shape("wl", WORDLINE_LAYER, 0.5, 1.5, 4.0, 0.2),
        ]
        rules = _by_rule(check(shapes, self.cfg, self.rules))
        self.assertEqual(rules["metal_over_bitcell"]["status"], "FAIL")
        self.assertEqual(rules["metal_over_bitcell"]["items"], ["wl", "cell"])
        for name in ("min_width", "min_spacing", "bounds", "overlap"):
            self.assertEqual(rules[name]["status"], "PASS", name)


class BuilderPlacementTests(unittest.TestCase):
    def _inputs(self, name: str) -> tuple[Config, Rules]:
        return load_config(ROOT / name), load_rules(ROOT / "rules" / "fake_rules.json")

    def test_no_metal_inside_any_bitcell(self) -> None:
        configs = [
            "sample_config.json",
            "tests/grid_4x8.json",
            "tests/grid_16x4.json",
            "tests/grid_16x16.json",
        ]
        for name in configs:
            cfg, rules = self._inputs(name)
            shapes = build(cfg, rules)
            cells = [s for s in shapes if s["layer"] == BITCELL_LAYER]
            metals = [s for s in shapes if s["layer"] != BITCELL_LAYER]
            for metal in metals:
                for cell in cells:
                    self.assertFalse(
                        _overlaps(metal, cell),
                        f"{name}: {metal['name']} overlaps {cell['name']}",
                    )

    def test_layout_passes_all_checks(self) -> None:
        cfg, rules = self._inputs("sample_config.json")
        findings = check(build(cfg, rules), cfg, rules)
        self.assertEqual(
            [f["rule"] for f in findings],
            ["min_width", "min_spacing", "bounds", "overlap", "metal_over_bitcell"],
        )
        self.assertTrue(all(f["status"] == "PASS" for f in findings))

    def test_names_and_column_pairs(self) -> None:
        cfg, rules = self._inputs("sample_config.json")
        shapes = build(cfg, rules)
        wordlines = sorted(
            (s for s in shapes if s["layer"] == WORDLINE_LAYER),
            key=lambda s: s["y"],
            reverse=True,
        )
        self.assertEqual(
            [s["name"] for s in wordlines],
            [f"wordline_{i}" for i in range(1, cfg.rows + 1)],
        )

        bitlines = [s for s in shapes if s["layer"] == BITLINE_LAYER]
        self.assertEqual(len(bitlines), 2 * cfg.cols)
        for c in range(cfg.cols):
            cell_xs = [s["x"] for s in shapes if s["name"].endswith(f"_c{c}")]
            left = next(s for s in bitlines if s["name"] == f"bitline_{c + 1}")
            right = next(s for s in bitlines if s["name"] == f"bitline_bar_{c + 1}")
            self.assertLessEqual(left["x"] + left["w"], min(cell_xs) + EPS)
            self.assertGreaterEqual(right["x"], max(cell_xs) + cfg.bitcell_width - EPS)


class InputValidationTests(unittest.TestCase):
    VALID_CONFIG = {
        "rows": 4,
        "cols": 4,
        "bitcell_width": 2.0,
        "bitcell_height": 1.0,
        "metal_width": 0.2,
    }
    VALID_RULES = {"min_width": 0.2, "min_spacing": 0.3, "max_current_per_width": 1.0}

    def test_default_rules_file_loads(self) -> None:
        rules = load_rules(ROOT / "rules" / "fake_rules.json")
        self.assertEqual(
            rules, Rules(min_width=0.2, min_spacing=0.3, max_current_per_width=1.0)
        )

    def test_config_rejects_rule_fields(self) -> None:
        data = {**self.VALID_CONFIG, "min_spacing": 0.3}
        with self.assertRaises(ValueError) as ctx:
            Config.from_dict(data)
        self.assertIn("unknown field", str(ctx.exception))

    def test_config_rejects_zero_rows(self) -> None:
        with self.assertRaises(ValueError):
            Config.from_dict({**self.VALID_CONFIG, "rows": 0})

    def test_rules_reject_negative_spacing(self) -> None:
        with self.assertRaises(ValueError):
            Rules.from_dict({**self.VALID_RULES, "min_spacing": -0.3})

    def test_rules_reject_zero_min_width(self) -> None:
        with self.assertRaises(ValueError):
            Rules.from_dict({**self.VALID_RULES, "min_width": 0})

    def test_rules_reject_missing_field(self) -> None:
        data = dict(self.VALID_RULES)
        del data["max_current_per_width"]
        with self.assertRaises(ValueError):
            Rules.from_dict(data)


if __name__ == "__main__":
    unittest.main()
