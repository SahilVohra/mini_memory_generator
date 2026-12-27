# Mini Memory Generator (v1)

A small, deterministic Python prototype that turns a bitcell array config, a
swappable geometry rules file, and a per-layer current-limits file into layout
geometry, rule-check results, a JSON report, and an SVG preview. Standard
library only; no external dependencies.

## Status

**v1 is complete.**

- Deterministic pipeline: config validation → geometry builder → rule check →
  JSON report + SVG preview.
- Swappable geometry rules and per-layer current limits.
- Regression suite passing: **10/10 config cases** and **34/34 unit tests**.
- Interactive demo entry point (`demo.py`) prompts for rows and columns, runs the
  full pipeline, and opens the SVG preview.
- Static type check clean across all Python files.
- Fully offline: no network calls or API keys required.
- Generated `outputs/` are local artifacts and are not tracked by Git.

## Quick start

```bash
.venv/bin/python main.py
```

By default this reads `sample_config.json`, `rules/fake_rules.json`, and
`rules/fake_current_limits.json`, then writes `outputs/4x4/report.json` and
`outputs/4x4/layout.svg`.

Other useful commands:

```bash
# Run a different array config
.venv/bin/python main.py --config tests/grid_4x8.json

# Use a different rules file
.venv/bin/python main.py --rules rules/fake_rules.json

# Use a different per-layer current-limits file
.venv/bin/python main.py --current-limits rules/fake_current_limits.json

# Override the output directory (default: outputs/<rows>x<cols>/)
.venv/bin/python main.py --config tests/grid_16x4.json --out-dir outputs/my_run

# Run the full regression suite (configs + unit tests)
.venv/bin/python tests/run_all.py

# Interactive demo: prompts for rows/cols, runs pipeline, opens SVG
.venv/bin/python demo.py
```

In VSCodium, open `demo.py` and press the **Run Python File** play button to
launch the same interactive demo.

Exit codes from `main.py`: `0` = all checks PASS, `1` = at least one rule
check FAIL, `2` = invalid config, rules, or current-limits file.

## Pipeline

```
config.json + rules.json + current_limits.json  ->  config.py / current_limits.py (load + validate)
                         ->  builder.py (deterministic geometry)
                         ->  checker.py (rule checks)
                         ->  reporter.py (report.json + layout.svg)
```

Each module has one job and a plain data contract, so parts can be swapped or
tested independently.

| Module | Role |
|---|---|
| `config.py` | Loads and validates array `Config` and geometry `Rules` objects. |
| `current_limits.py` | Loads and validates per-layer `CurrentLimits`. |
| `builder.py` | Builds `Shape` dicts (`name`, `layer`, `x`, `y`, `w`, `h`, `current`). |
| `checker.py` | Runs deterministic checks; returns `Finding` dicts (`status`, `rule`, `items`, `detail`). |
| `reporter.py` | Writes `report.json` and the SVG preview. |
| `main.py` | CLI entry point that runs the pipeline. |

## Inputs

### Array config (`sample_config.json`)

```json
{
  "rows": 4,
  "cols": 4,
  "bitcell_width": 2.0,
  "bitcell_height": 1.0,
  "metal_width": 0.2,
  "wordline_current": 0.0,
  "bitline_current": 0.0
}
```

| Field | Meaning | Validation |
|---|---|---|
| `rows`, `cols` | Number of bitcell rows and columns. | Positive integers. |
| `bitcell_width`, `bitcell_height` | Size of one bitcell. | Finite numbers > 0. |
| `metal_width` | Width of every wordline/bitline strap. | Finite number > 0. |
| `wordline_current` | Optional current carried by each wordline strap. | Finite number >= 0; defaults to 0. |
| `bitline_current` | Optional current carried by each bitline / bitline_bar. | Finite number >= 0; defaults to 0. |

Unknown or missing required fields are rejected. Rule limits do **not** belong
here. Currents are in arbitrary current units; bitcells always carry 0.

### Geometry rules (`rules/fake_rules.json`)

```json
{
  "min_width": 0.2,
  "min_spacing": 0.3
}
```

| Field | Meaning | Validation |
|---|---|---|
| `min_width` | Minimum width/height allowed for any shape. | Finite number > 0. |
| `min_spacing` | Minimum same-layer spacing; also sizes routing channels. | Finite number >= 0. |

Because the builder sizes its channels from `min_spacing`, changing this file
can also change the generated layout.

### Current limits (`rules/fake_current_limits.json`)

```json
{
  "bitcell": 0.0,
  "metal1": 1.0,
  "metal2": 1.5
}
```

Per-layer maximum current per unit width, enforced by `max_current_per_width`
using `current / min(width, height)` for each current-carrying strap. All three
layers are required; each limit must be a finite number >= 0. `bitcell` is 0
because bitcells carry no current. Use `--current-limits <path>` to swap in a
different limits file. Current limits are intentionally not part of
`config.py`.

## Generated layout

- **Bitcells** (`bitcell` layer, blue): `rows x cols` grid named `bitcell_r{r}_c{c}`.
- **Wordlines** (`metal1`, orange): one per row, named `wordline_1` at the top
  through `wordline_{rows}` at the bottom. Each sits in a horizontal routing
  channel above its row, outside the bitcell footprint.
- **Bitlines** (`metal2`, green): each column owns its own pair, placed outside
  the bitcells — `bitline_N` on the left of column N and `bitline_bar_N` on the
  right, both numbered from 1. No two columns share a line.
- **No metal inside any bitcell footprint**: wordline and bitline straps live
  only in routing channels around the cells.
- **Current**: every shape has a `current` field. Wordlines use
  `wordline_current`, bitlines and bitline_bars use `bitline_current`, and
  bitcells use 0.

Array size formula (with spacing `s`, metal width `m`):
- column width = `bitcell_width + 2*m + 3*s`
- row pitch = `bitcell_height + m + 2*s`
- total width = `2*(m + 2*s) + cols*bitcell_width + (cols-1)*(2*m + 3*s)`
- total height = `rows * (bitcell_height + m + 2*s)`

## Rule checks

| Rule | Checks |
|---|---|
| `min_width` | Every shape has width and height >= `rules.min_width`. |
| `min_spacing` | Same-layer shapes are at least `rules.min_spacing` apart (touching counts as 0). |
| `bounds` | Every shape lies inside the computed array bounds. |
| `overlap` | No two same-layer shapes overlap. Cross-layer crossings (wordline over bitline) are allowed. |
| `metal_over_bitcell` | No `metal1`/`metal2` shape overlaps any bitcell footprint. |
| `max_current_per_width` | For each shape with `current > 0`, `current / min(width, height)` must be <= the limit for that shape's layer from `fake_current_limits.json`. |

The builder derives channels from the rules, so layouts it generates pass
`min_spacing`, `bounds`, `overlap`, and `metal_over_bitcell` by construction.
They can fail `min_width` if bitcells or metal are smaller than `min_width`,
and `max_current_per_width` if the configured strap currents are too high for
`metal_width`. Synthetic unit tests cover the failure path of every rule.

## Outputs

By default each run writes to `outputs/<rows>x<cols>/` (generated locally and
ignored by Git):

- **`report.json`** — `status`, `config`, `rules`, `current_limits`, `summary`
  (shape count and per-layer counts), `geometry` (each shape including
  `current`), and `checks`.
- **`layout.svg`** — a vector preview: one `<rect>` per shape with
  `data-name` / `data-layer` attributes matching `report.json`, layer colors,
  metal names as labels, and a legend. `bitline` and `bitline_bar` straps have
  separate legend entries, with dashed outlines for `bitline_bar`. It is a
  human-viewable diagram, not an EDA layout file (no GDSII/OASIS).

Open the preview with `open outputs/4x4/layout.svg`. Labels keep a minimum
font size, and the legend wraps into extra rows when needed so the canvas
always hugs the array width; large arrays are scaled to fit, so zoom in to
read labels.

## Regression tests

```bash
.venv/bin/python tests/run_all.py      # config cases + unit tests
.venv/bin/python -m unittest discover -s tests -p "test_*.py"   # unit tests only
```

`tests/run_all.py` runs `sample_config.json` and every `tests/*.json` in a
temporary output directory, compares exit codes to filename conventions, then
runs the unit tests:

- `grid_*.json` — expected to PASS (exit 0)
- `bad_*.json` — expected rule FAIL (exit 1), e.g. `tests/bad_width.json` and `tests/bad_current.json`
- `invalid_*.json` — expected config error (exit 2), e.g. `tests/invalid_rule_in_config.json`

Regression configs include the sample plus small/degenerate and extreme arrays
(`grid_1x1.json`, `grid_4x8.json`, `grid_16x4.json`, `grid_16x16.json`,
`grid_4x32.json`, and `grid_64x4.json`).

`tests/test_rules.py` covers each rule's failure path with synthetic shapes,
builder invariants across all valid configs (including no metal over bitcells),
SVG structure and readability checks, config/rules/current-limits validation,
and pipeline overrides for alternate rules and current-limits files. To add a
regression config, drop a `grid_*.json` file into `tests/` and rerun
`tests/run_all.py`.

## Project layout

```text
mini_memory_generator/
├── builder.py
├── checker.py
├── config.py
├── current_limits.py
├── demo.py                      (interactive run: prompts for rows/cols)
├── main.py
├── reporter.py
├── rules/
│   ├── fake_current_limits.json
│   └── fake_rules.json
├── tests/
│   ├── run_all.py
│   ├── test_rules.py
│   ├── grid_1x1.json / grid_4x8.json / grid_4x32.json
│   ├── grid_16x4.json / grid_16x16.json / grid_64x4.json
│   ├── bad_width.json
│   ├── bad_current.json
│   └── invalid_rule_in_config.json
├── outputs/                     (generated locally; ignored by Git)
│   └── 1x1/ 4x4/ 4x8/ 4x32/ 16x4/ 16x16/ 64x4/   (report.json + layout.svg)
├── sample_config.json
└── mini-memory-generator-plan.md
```

## v1 scope and limits

- No real PDK decks, GDSII/OASIS export, SPICE/EM simulation, or multi-bank
  architecture.
- Current checking is a simple per-strap density limit (uniform current on the
  whole wordline/bitline; bitcells carry none). There is no IR-drop or
  per-bit current distribution model yet.
- Wordlines run over the full array width, so they cross bitlines on different
  layers; this is intentional and permitted by the layer-aware overlap check.
