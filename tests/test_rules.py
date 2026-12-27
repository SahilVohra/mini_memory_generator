"""Unit tests for checker failure paths, builder placement, SVG preview, and input loading."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict, cast
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from builder import BITCELL_LAYER, BITLINE_LAYER, WORDLINE_LAYER, Shape, array_size, build
from checker import Finding, check
from config import Config, Rules, load_config, load_rules
from current_limits import CurrentLimits, load_current_limits
from demo import run_demo
from main import run
from reporter import render_svg

EPS = 1e-9


class _ReportCheck(TypedDict):
    rule: str
    status: str


class _Report(TypedDict):
    rules: dict[str, float]
    current_limits: dict[str, float]
    checks: list[_ReportCheck]


_RULE_CFG = Config(
    rows=2,
    cols=2,
    bitcell_width=2.0,
    bitcell_height=1.0,
    metal_width=0.2,
)
_RULE_RULES = Rules(min_width=0.2, min_spacing=0.3)
_RULE_LIMITS = CurrentLimits(
    by_layer={"bitcell": 0.0, "metal1": 1.0, "metal2": 1.5}
)


def _shape(
    name: str, layer: str, x: float, y: float, w: float, h: float, current: float = 0.0
) -> Shape:
    return Shape(name=name, layer=layer, x=x, y=y, w=w, h=h, current=current)


def _by_rule(findings: Sequence[Finding]) -> dict[str, Finding]:
    return {finding["rule"]: finding for finding in findings}


def _overlaps(a: Shape, b: Shape) -> bool:
    overlap_x = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    overlap_y = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return overlap_x > EPS and overlap_y > EPS


class RuleFailureTests(unittest.TestCase):
    def test_min_width_failure(self) -> None:
        rules = _by_rule(
            check(
                [_shape("thin", "metal1", 0.5, 0.5, 0.1, 0.5)],
                _RULE_CFG,
                _RULE_RULES,
                _RULE_LIMITS,
            )
        )
        self.assertEqual(rules["min_width"]["status"], "FAIL")
        self.assertEqual(rules["min_width"]["items"], ["thin"])
        for name in (
            "min_spacing",
            "bounds",
            "overlap",
            "metal_over_bitcell",
            "max_current_per_width",
        ):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_min_spacing_failure(self) -> None:
        shapes = [
            _shape("a", "metal1", 0.5, 0.5, 1.0, 0.2),
            _shape("b", "metal1", 1.6, 0.5, 1.0, 0.2),  # 0.1 gap < 0.3
        ]
        rules = _by_rule(check(shapes, _RULE_CFG, _RULE_RULES, _RULE_LIMITS))
        self.assertEqual(rules["min_spacing"]["status"], "FAIL")
        self.assertEqual(rules["min_spacing"]["items"], ["a", "b"])
        for name in (
            "min_width",
            "bounds",
            "overlap",
            "metal_over_bitcell",
            "max_current_per_width",
        ):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_bounds_failure(self) -> None:
        width, _ = array_size(_RULE_CFG, _RULE_RULES)
        rules = _by_rule(
            check(
                [_shape("outside", "metal1", width, 0.5, 0.5, 0.5)],
                _RULE_CFG,
                _RULE_RULES,
                _RULE_LIMITS,
            )
        )
        self.assertEqual(rules["bounds"]["status"], "FAIL")
        self.assertEqual(rules["bounds"]["items"], ["outside"])
        for name in (
            "min_width",
            "min_spacing",
            "overlap",
            "metal_over_bitcell",
            "max_current_per_width",
        ):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_same_layer_overlap_failure(self) -> None:
        shapes = [
            _shape("a", "metal2", 0.5, 0.5, 1.0, 1.0),
            _shape("b", "metal2", 1.0, 0.5, 1.0, 1.0),
        ]
        rules = _by_rule(check(shapes, _RULE_CFG, _RULE_RULES, _RULE_LIMITS))
        self.assertEqual(rules["overlap"]["status"], "FAIL")
        self.assertEqual(rules["overlap"]["items"], ["a", "b"])
        for name in (
            "min_width",
            "min_spacing",
            "bounds",
            "metal_over_bitcell",
            "max_current_per_width",
        ):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_metal_over_bitcell_failure(self) -> None:
        shapes = [
            _shape("cell", BITCELL_LAYER, 1.0, 1.0, 2.0, 1.0),
            _shape("wl", WORDLINE_LAYER, 0.5, 1.5, 4.0, 0.2),
        ]
        rules = _by_rule(check(shapes, _RULE_CFG, _RULE_RULES, _RULE_LIMITS))
        self.assertEqual(rules["metal_over_bitcell"]["status"], "FAIL")
        self.assertEqual(rules["metal_over_bitcell"]["items"], ["wl", "cell"])
        for name in ("min_width", "min_spacing", "bounds", "overlap", "max_current_per_width"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_max_current_per_width_failure(self) -> None:
        shapes = [
            _shape("wl", "metal1", 0.5, 0.5, 4.0, 0.2, current=0.5),  # 2.5 per width > 1.0
            _shape("bl", "metal2", 3.0, 0.5, 0.2, 2.0, current=0.2),  # 1.0 == limit
        ]
        rules = _by_rule(check(shapes, _RULE_CFG, _RULE_RULES, _RULE_LIMITS))
        self.assertEqual(rules["max_current_per_width"]["status"], "FAIL")
        self.assertEqual(rules["max_current_per_width"]["items"], ["wl"])
        for name in ("min_width", "min_spacing", "bounds", "overlap", "metal_over_bitcell"):
            self.assertEqual(rules[name]["status"], "PASS", name)

    def test_current_limit_is_per_layer(self) -> None:
        shapes = [
            _shape("wl", "metal1", 0.5, 0.5, 4.0, 0.2, current=0.24),  # 1.2 > 1.0
            _shape("bl", "metal2", 3.0, 0.5, 0.2, 2.0, current=0.24),  # 1.2 <= 1.5
        ]
        rules = _by_rule(check(shapes, _RULE_CFG, _RULE_RULES, _RULE_LIMITS))
        self.assertEqual(rules["max_current_per_width"]["status"], "FAIL")
        self.assertEqual(rules["max_current_per_width"]["items"], ["wl"])


class BuilderPlacementTests(unittest.TestCase):
    def _inputs(self, name: str) -> tuple[Config, Rules, CurrentLimits]:
        return (
            load_config(ROOT / name),
            load_rules(ROOT / "rules" / "fake_rules.json"),
            load_current_limits(ROOT / "rules" / "fake_current_limits.json"),
        )

    def test_no_metal_inside_any_bitcell(self) -> None:
        configs = [
            "sample_config.json",
            "tests/grid_1x1.json",
            "tests/grid_4x32.json",
            "tests/grid_4x8.json",
            "tests/grid_16x4.json",
            "tests/grid_16x16.json",
            "tests/grid_64x4.json",
        ]
        for name in configs:
            cfg, rules, _ = self._inputs(name)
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
        cfg, rules, limits = self._inputs("sample_config.json")
        findings = check(build(cfg, rules), cfg, rules, limits)
        self.assertEqual(
            [f["rule"] for f in findings],
            [
                "min_width",
                "min_spacing",
                "bounds",
                "overlap",
                "metal_over_bitcell",
                "max_current_per_width",
            ],
        )
        self.assertTrue(all(f["status"] == "PASS" for f in findings))

    def test_currents_assigned_from_config(self) -> None:
        cfg = Config(
            rows=2,
            cols=2,
            bitcell_width=2.0,
            bitcell_height=1.0,
            metal_width=0.2,
            wordline_current=0.2,
            bitline_current=0.1,
        )
        rules = Rules(min_width=0.2, min_spacing=0.3)
        limits = CurrentLimits(
            by_layer={"bitcell": 0.0, "metal1": 1.0, "metal2": 1.5}
        )
        shapes = build(cfg, rules)
        currents = {s["name"]: s["current"] for s in shapes}
        self.assertEqual(currents["wordline_1"], 0.2)
        self.assertEqual(currents["bitline_1"], 0.1)
        self.assertEqual(currents["bitline_bar_1"], 0.1)
        self.assertEqual(currents["bitcell_r0_c0"], 0.0)
        findings = _by_rule(check(shapes, cfg, rules, limits))
        self.assertEqual(findings["max_current_per_width"]["status"], "PASS")

    def test_names_and_column_pairs(self) -> None:
        cfg, rules, _ = self._inputs("sample_config.json")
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


class SvgPreviewTests(unittest.TestCase):
    @staticmethod
    def _render(rows: int, cols: int) -> tuple[str, list[Shape]]:
        cfg = Config(
            rows=rows,
            cols=cols,
            bitcell_width=2.0,
            bitcell_height=1.0,
            metal_width=0.2,
        )
        rules = Rules(min_width=0.2, min_spacing=0.3)
        shapes = build(cfg, rules)
        return render_svg(cfg, rules, shapes), shapes

    def test_svg_marks_bitlines_and_legend(self) -> None:
        svg, shapes = self._render(2, 2)
        root = ElementTree.fromstring(svg)
        elements = list(root.iter())
        rects = [el for el in elements if el.tag.endswith("}rect")]
        shape_rects = [el for el in rects if "data-name" in el.attrib]
        self.assertEqual(len(shape_rects), len(shapes))
        by_name = {el.attrib["data-name"]: el for el in shape_rects}
        self.assertEqual(set(by_name), {shape["name"] for shape in shapes})
        for name, rect in by_name.items():
            if name.startswith("bitline_bar_"):
                self.assertIn("stroke-dasharray", rect.attrib)
            elif name.startswith("bitline_"):
                self.assertNotIn("stroke-dasharray", rect.attrib)

        texts = [el for el in elements if el.tag.endswith("}text")]
        labels = {el.text for el in texts}
        self.assertIn("metal2 bitline", labels)
        self.assertIn("metal2 bitline_bar", labels)
        self.assertIn("bitline_bar_1", labels)
        font_sizes = [float(el.attrib["font-size"]) for el in texts]
        self.assertGreaterEqual(min(font_sizes), 8.0)

    def test_large_svg_scales_and_keeps_legend_readable(self) -> None:
        svg, _ = self._render(64, 4)
        root = ElementTree.fromstring(svg)
        width = float(root.attrib["width"])
        height = float(root.attrib["height"])
        texts = [el for el in root.iter() if el.tag.endswith("}text")]
        legend_labels = ("metal2 bitline", "metal2 bitline_bar")
        legend_nodes: dict[str, ElementTree.Element] = {}
        for node in texts:
            if node.text is not None and node.text in legend_labels:
                legend_nodes[node.text] = node
        self.assertEqual(set(legend_nodes), set(legend_labels))
        for label, node in legend_nodes.items():
            self.assertLessEqual(
                float(node.attrib["x"]) + len(label) * 6.6, width
            )
            self.assertLessEqual(float(node.attrib["y"]), height)
        legend_rows = {float(node.attrib["y"]) for node in legend_nodes.values()}
        self.assertGreater(len(legend_rows), 1)
        for node in texts:
            self.assertGreaterEqual(float(node.attrib["font-size"]), 8.0)

    def test_canvas_hugs_array_width(self) -> None:
        for rows, cols in ((1, 1), (16, 4), (64, 4)):
            with self.subTest(rows=rows, cols=cols):
                svg, _ = self._render(rows, cols)
                root = ElementTree.fromstring(svg)
                view_w = float(root.attrib["viewBox"].split()[2])
                shape_rects = [
                    el
                    for el in root.iter()
                    if el.tag.endswith("}rect") and "data-name" in el.attrib
                ]
                left = min(float(el.attrib["x"]) for el in shape_rects)
                right = max(
                    float(el.attrib["x"]) + float(el.attrib["width"])
                    for el in shape_rects
                )
                self.assertAlmostEqual(left, 24.0, places=2)
                self.assertAlmostEqual(view_w - right, 24.0, places=2)


class InputValidationTests(unittest.TestCase):
    VALID_CONFIG: dict[str, int | float] = {
        "rows": 4,
        "cols": 4,
        "bitcell_width": 2.0,
        "bitcell_height": 1.0,
        "metal_width": 0.2,
    }
    VALID_RULES: dict[str, float] = {"min_width": 0.2, "min_spacing": 0.3}
    VALID_LIMITS: dict[str, float] = {"bitcell": 0.0, "metal1": 1.0, "metal2": 1.5}

    def test_default_rules_file_loads(self) -> None:
        rules = load_rules(ROOT / "rules" / "fake_rules.json")
        self.assertEqual(rules, Rules(min_width=0.2, min_spacing=0.3))

    def test_default_current_limits_file_loads(self) -> None:
        limits = load_current_limits(ROOT / "rules" / "fake_current_limits.json")
        self.assertEqual(
            limits.by_layer, {"bitcell": 0.0, "metal1": 1.0, "metal2": 1.5}
        )

    def test_config_rejects_rule_fields(self) -> None:
        data = {**self.VALID_CONFIG, "min_spacing": 0.3}
        with self.assertRaises(ValueError) as ctx:
            _ = Config.from_dict(data)
        self.assertIn("unknown field", str(ctx.exception))

    def test_config_rejects_zero_rows(self) -> None:
        with self.assertRaises(ValueError):
            _ = Config.from_dict({**self.VALID_CONFIG, "rows": 0})

    def test_rules_reject_negative_spacing(self) -> None:
        with self.assertRaises(ValueError):
            _ = Rules.from_dict({**self.VALID_RULES, "min_spacing": -0.3})

    def test_rules_reject_zero_min_width(self) -> None:
        with self.assertRaises(ValueError):
            _ = Rules.from_dict({**self.VALID_RULES, "min_width": 0})

    def test_rules_reject_current_limit_field(self) -> None:
        with self.assertRaises(ValueError):
            _ = Rules.from_dict({**self.VALID_RULES, "max_current_per_width": 1.0})

    def test_current_limits_reject_negative_limit(self) -> None:
        with self.assertRaises(ValueError):
            _ = CurrentLimits.from_dict({**self.VALID_LIMITS, "metal1": -1.0})

    def test_current_limits_reject_missing_layer(self) -> None:
        with self.assertRaises(ValueError):
            _ = CurrentLimits.from_dict({"metal1": 1.0, "metal2": 1.5})

    def test_current_limits_reject_unknown_layer(self) -> None:
        with self.assertRaises(ValueError):
            _ = CurrentLimits.from_dict({**self.VALID_LIMITS, "metal3": 1.0})

    def test_config_currents_default_to_zero(self) -> None:
        cfg = Config.from_dict(self.VALID_CONFIG)
        self.assertEqual((cfg.wordline_current, cfg.bitline_current), (0.0, 0.0))

    def test_config_accepts_currents(self) -> None:
        cfg = Config.from_dict(
            {**self.VALID_CONFIG, "wordline_current": 0.4, "bitline_current": 0.2}
        )
        self.assertEqual((cfg.wordline_current, cfg.bitline_current), (0.4, 0.2))

    def test_config_rejects_negative_current(self) -> None:
        with self.assertRaises(ValueError):
            _ = Config.from_dict({**self.VALID_CONFIG, "wordline_current": -0.1})


class InteractiveDemoTests(unittest.TestCase):
    def test_demo_prompts_rejects_bad_input_and_runs_pipeline(self) -> None:
        answers = iter(["abc", "0", "2", "3"])

        def fake_input(_prompt: str) -> str:
            return next(answers)

        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                code = run_demo(
                    input_fn=fake_input,
                    open_preview=False,
                    out_root=out_root,
                )
            self.assertEqual(code, 0)
            target = out_root / "interactive" / "2x3"
            self.assertEqual(load_config(target / "config.json").rows, 2)
            self.assertEqual(load_config(target / "config.json").cols, 3)
            self.assertTrue((target / "layout.svg").exists())
            report = cast(
                _Report,
                json.loads((target / "report.json").read_text(encoding="utf-8")),
            )
            self.assertTrue(all(c["status"] == "PASS" for c in report["checks"]))

    def test_demo_defaults_work_without_interactive_input(self) -> None:
        def eof_input(_prompt: str) -> str:
            raise EOFError

        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                code = run_demo(
                    input_fn=eof_input,
                    open_preview=False,
                    out_root=out_root,
                )
            self.assertEqual(code, 0)
            target = out_root / "interactive" / "4x4"
            self.assertEqual(load_config(target / "config.json").rows, 4)
            self.assertEqual(load_config(target / "config.json").cols, 4)
            self.assertTrue((target / "layout.svg").exists())


class PipelineInputTests(unittest.TestCase):
    DEFAULT_RULES: Path = ROOT / "rules" / "fake_rules.json"
    DEFAULT_LIMITS: Path = ROOT / "rules" / "fake_current_limits.json"

    def _run_pipeline(
        self,
        config: Path,
        out_dir: Path,
        *,
        rules: Path | None = None,
        limits: Path | None = None,
    ) -> tuple[int, _Report | None, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = run(
                config,
                out_dir,
                rules_path=rules or self.DEFAULT_RULES,
                current_limits_path=limits or self.DEFAULT_LIMITS,
            )
        report_path = out_dir / "report.json"
        report = (
            cast(_Report, json.loads(report_path.read_text(encoding="utf-8")))
            if report_path.exists()
            else None
        )
        return code, report, stderr.getvalue()

    def test_custom_rules_are_applied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rules = tmp_path / "strict_rules.json"
            _ = rules.write_text(
                json.dumps({"min_width": 0.25, "min_spacing": 0.3}),
                encoding="utf-8",
            )
            code, report, _ = self._run_pipeline(
                ROOT / "sample_config.json", tmp_path / "out", rules=rules
            )
            self.assertEqual(code, 1)
            self.assertIsNotNone(report)
            assert report is not None
            self.assertEqual(report["rules"], {"min_width": 0.25, "min_spacing": 0.3})
            failed = [c["rule"] for c in report["checks"] if c["status"] == "FAIL"]
            self.assertEqual(failed, ["min_width"])

    def test_custom_current_limits_can_pass_bad_current(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            limits = tmp_path / "loose_limits.json"
            _ = limits.write_text(
                json.dumps({"bitcell": 0.0, "metal1": 10.0, "metal2": 10.0}),
                encoding="utf-8",
            )
            code, report, _ = self._run_pipeline(
                ROOT / "tests" / "bad_current.json", tmp_path / "out", limits=limits
            )
            self.assertEqual(code, 0)
            self.assertIsNotNone(report)
            assert report is not None
            self.assertEqual(
                report["current_limits"],
                {"bitcell": 0.0, "metal1": 10.0, "metal2": 10.0},
            )
            self.assertTrue(all(c["status"] == "PASS" for c in report["checks"]))

    def test_invalid_rules_file_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            rules = tmp_path / "bad_rules.json"
            _ = rules.write_text(json.dumps({"min_width": 0.2}), encoding="utf-8")
            code, report, err = self._run_pipeline(
                ROOT / "sample_config.json", tmp_path / "out", rules=rules
            )
            self.assertEqual(code, 2)
            self.assertIsNone(report)
            self.assertIn("min_spacing", err)

    def test_invalid_current_limits_file_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            limits = tmp_path / "bad_limits.json"
            _ = limits.write_text(
                json.dumps({"bitcell": 0.0, "metal1": 1.0}), encoding="utf-8"
            )
            code, report, err = self._run_pipeline(
                ROOT / "sample_config.json", tmp_path / "out", limits=limits
            )
            self.assertEqual(code, 2)
            self.assertIsNone(report)
            self.assertIn("metal2", err)

    def test_missing_input_files_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            missing = tmp_path / "missing.json"
            for kwargs in ({"rules": missing}, {"limits": missing}):
                with self.subTest(**kwargs):
                    code, report, err = self._run_pipeline(
                        ROOT / "sample_config.json", tmp_path / "out", **kwargs
                    )
                    self.assertEqual(code, 2)
                    self.assertIsNone(report)
                    self.assertIn("cannot read", err)


if __name__ == "__main__":
    _ = unittest.main()
