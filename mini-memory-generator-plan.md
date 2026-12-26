# Mini Memory Generator — Project Plan

## 1. Goal

Build a small, working **mini memory generator** using open-source/made-up rules (no foundry PDK required) to practice **systems thinking** and **AI-assisted automation**.

* Keep geometry and pass/fail checks **strictly deterministic** in Python.
* Keep **AI optional** and limited to summarizing failures and suggesting parameter tweaks.
* Aim for a finished, explainable prototype rather than a full commercial compiler.

---

## 2. Project Folder Layout

```text
mini_memory_gen/
├── rules/
│   └── fake_rules.json          # spacing, min width, max current limits
├── tests/
│   ├── tiny_4x4.json
│   ├── wide_4x32.json
│   ├── tall_64x4.json
│   └── bad_spacing.json
├── src/
│   ├── config.py                # loads & validates input shapes
│   ├── builder.py               # generates boxes (bitcells, straps, wires)
│   ├── checker.py               # spacing, overlap, simple current checks
│   ├── ai_helper.py             # summarizes failures & suggests knobs
│   └── main.py                  # orchestrates the pipeline + saves outputs
├── outputs/                     # JSON report + simple SVG preview
└── README.md
```

---

## 3. Role of Each Module (Systems Thinking)

Think of the project as **swappable boxes** with clear handoffs:

* **`config.py` (Input):** Loads and validates JSON/YAML configs and rule files (rejects bad inputs early, e.g., `rows <= 0`).
* **`builder.py` (Generator):** Places bitcell blocks, wordlines, bitlines, and power straps on a grid.
* **`checker.py` (Rule Engine):** Runs deterministic checks (spacing, overlap, basic current/width limits) and outputs `PASS`/`FAIL` items.
* **`main.py` (Orchestrator):** Runs the full pipeline in order (`config` → `builder` → `checker` → `outputs` → `ai_helper`) via one command.
* **`ai_helper.py` (Translator / Optional AI Layer):** Takes *only* the failed checks + small config and writes a plain-English summary with 1–2 knobs to try next. Includes a template fallback if no API key is configured. **Never overrides `checker.py`.**

### Why This Design Works

* **Swappable parts:** Change `fake_rules.json` without rewriting `builder.py` or `checker.py`.
* **Clear contracts:** When something breaks, you know immediately which module owns the bug.
* **Regression habit:** Run all cases in `tests/` after every code change to catch regressions early.

---

## 4. Data Contracts

Keep each structure small and easy to inspect by eye:

* **Input config:** `rows`, `cols`, `mux`, `metal_pitch`, `vdd_width`
* **Rules file:** `min_spacing`, `min_width`, `max_current_per_width`
* **Layout output (`list[dict]`):** `name`, `layer`, `x`, `y`, `w`, `h`, `current`
* **Check report (`list[dict]`):** `status` (`PASS`/`FAIL`), `rule`, `items`, `detail`

---

## 5. Tools & Libraries Needed

* **Python 3.10+** with a local virtual environment (`.venv`).
* **Core v1:** Standard library only (`json`, `dataclasses`, `pathlib`).
* **Optional preview:** Simple `<svg>` string output (or `matplotlib` / `svgwrite`).
* **Optional AI step:** Any LLM API key (or local model) isolated inside `ai_helper.py`.
* **Testing:** `pytest` (or a simple loop script over `tests/*.json`).

---

## 6. Build Order

1. **Rules + Config:** Load JSON and reject invalid inputs early.
2. **Builder:** Generate a simple grid of bitcell blocks + wordline/bitline straps.
3. **Checker:** Add 2–3 deterministic checks (overlap, spacing, wire current limit).
4. **Reporter + SVG:** Print a pass/fail table and save a visual SVG preview in `outputs/`.
5. **AI Helper:** Feed only failed checks + config to draft a short explanation and parameter suggestions.
6. **Regression runner:** Run all configs in `tests/` and print a one-line summary per case.

---

## 7. What to Skip for v1

* Real GDSII binary parsers
* Full PDK rule decks
* Transistor-level SPICE/EM simulation
* Multi-bank compiler architecture

*(Mention these in interviews as natural v2 extensions where real EDA tools would plug in.)*

---

## 8. How to Frame It in the Interview

> *"The last round pointed out that I should build up my AI and automation skills—and I agreed. While waiting for this call, I built a small working tool to practice thinking in systems, and here's what I learned from it."*