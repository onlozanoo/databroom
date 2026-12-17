"""Regenerate docs/operations.md and the final matrix of docs/coverage.md from the code.

Usage: python tools/gen_docs.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from databroom.core import catalog, registry  # noqa: E402
from databroom.core.expr.functions import FUNCTIONS, PARSER_FUNCTIONS  # noqa: E402
from databroom.core.expr.parser import DSL_OPERATORS  # noqa: E402
from databroom.core.ops.aggregation import AGG_FUNCS  # noqa: E402
from databroom.core.ops.time_series import WINDOW_FUNCS  # noqa: E402
from databroom.core.ops.validation import CHECK_TYPES  # noqa: E402

MATRIX_START = "<!-- matrix:start -->"
MATRIX_END = "<!-- matrix:end -->"


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def operations_md() -> str:
    out = ["# Operations reference", "",
           "Generated with `python tools/gen_docs.py` from the operation registry",
           "(`src/databroom/core/registry.py`). Every operation is available in the API",
           "(`broom.<operation>(...)` or `broom.apply(\"<operation>\", ...)`), in the CLI",
           "(`databroom clean data.csv --step '<operation>={...}'`), in the GUI (*Operation catalog*",
           "panel) and in JSON pipelines (`{\"function\": ..., \"kwargs\": {...}}`).", "",
           "- **base**: operation with its own pandas and polars implementation.",
           "- **preset**: predefined configuration that expands into base operations",
           "  (same execution and same generated code as those operations).",
           "- **original**: operations from earlier versions (identifiers and parameters unchanged).",
           "- Parameters marked `*` are required. `output` (when present) stores the result as a",
           "  named dataset and leaves the current data unchanged.", ""]
    out += ["## Index", ""]
    for cat, specs in registry.by_category().items():
        names = ", ".join(f"[`{s.name}`](#{s.name})" for s in specs)
        out.append(f"- **{registry.CATEGORIES[cat]}**: {names}")
    out.append("")
    for cat, specs in registry.by_category().items():
        out += [f"## {registry.CATEGORIES[cat]}", ""]
        for spec in specs:
            kind = "preset" if spec.is_preset else ("original" if spec.legacy else "base")
            out += [f"### {spec.name}", "", f"*{kind} · {spec.kind}*" + (" · order-sensitive" if spec.order_sensitive
                                                                          else ""), "", spec.summary, ""]
            if spec.params:
                out += ["| Parameter | Kind | Default | Description |", "|---|---|---|---|"]
                for p in spec.params:
                    default = "—" if p.required else f"`{json.dumps(p.default, ensure_ascii=False)}`"
                    kind_text = p.kind + (f" ({', '.join(map(str, p.choices))})" if p.choices else "")
                    out.append(f"| `{p.name}`{'*' if p.required else ''} | {_cell(kind_text)} | {_cell(default)} "
                               f"| {_cell(p.help)} |")
                out.append("")
            if spec.is_preset:
                filled = {**spec.defaults(), **(spec.example or {})}
                try:
                    steps = registry.expand_fully(spec.name, filled)
                    out.append("Expands into: " + ", ".join(f"`{op}`" for op, _ in steps) + ".")
                    out.append("")
                except Exception:  # pragma: no cover - examples need columns at run time
                    pass
            if spec.example:
                example = json.dumps(spec.example, ensure_ascii=False)
                args = ", ".join(f"{k}={v!r}" for k, v in spec.example.items())
                out += ["```python", f"broom.{spec.name}({args})", "```", "",
                        "```bash", f"databroom clean data.csv --step '{spec.name}={example}' -o out.csv",
                        "```", ""]
    out += ["## Expression language", "",
            "Used by `filter_rows`, `derive`, `case_when`, `flag`, the `validate` rules and the presets.",
            "It is parsed against a syntax whitelist (no `eval`/`exec`): operators `+ - * / // % **`,",
            "comparisons, `and` / `or` / `not` (also `&`, `|`, `~`), `x in [..]`, `a if c else b`,",
            "columns by name, in backticks (`` `Total amount` ``) or with `col(\"...\")`.", "",
            "Semantics shared by every engine and language: a comparison with a missing value is false;",
            "division by zero gives missing (`zero_division=\"null\"`), infinity (`\"inf\"`) or an error",
            "(`\"error\"`); `%` takes the sign of the divisor; `round` rounds half to even on `x * 10**n`.", "",
            "| Function | Arguments | Description |", "|---|---|---|"]
    for name, (lo, hi, _, desc) in sorted(FUNCTIONS.items()):
        args = f"{lo}" if lo == hi else (f"{lo}+" if hi is None else f"{lo}-{hi}")
        out.append(f"| `{name}` | {args} | {_cell(desc)} |")
    for name, desc in PARSER_FUNCTIONS.items():
        out.append(f"| `{name}` | 1 | {_cell(desc)} |")
    out += ["", "**Condition DSL** (JSON, handy in the GUI and in pipelines): "
            "`{\"column\": c, \"op\": op, \"value\": v}`, `{\"column\": c, \"op\": op, \"value_column\": c2}`, "
            "`{\"all\": [...]}`, `{\"any\": [...]}`, `{\"not\": ...}`, `{\"expr\": \"...\"}`; a list means `all`. "
            "Operators: " + ", ".join(f"`{o}`" for o in DSL_OPERATORS) + ".", "",
            "## Accepted values", "",
            "- Aggregations (`aggregate`): " + ", ".join(f"`{f}`" for f in AGG_FUNCS) + ".",
            "- Window functions (`window`): " + ", ".join(f"`{f}`" for f in WINDOW_FUNCS) + ".",
            "- Validation rules (`validate`): " + ", ".join(f"`{c}`" for c in CHECK_TYPES) + ". Every rule accepts "
            "`name` and `max_failed_pct` (tolerated percentage of failures).", ""]
    return "\n".join(out)


def matrix_md() -> str:
    rows = catalog.coverage()
    out = [MATRIX_START, "",
           "Generated with `python tools/gen_docs.py` (runs every catalog example on pandas and polars and",
           "generates its code in every language). `ok`: runs / translates; `n/a`: input-output (API, CLI, GUI).", "",
           "| # | Category | Item | Status | Resolved by | pandas | polars | Broom | pandas (code) "
           "| polars (code) | R | SQL Server |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        status = {"direct": "D", "preset": "D (preset)", "composition": "C", "io": "D"}[r["resolution"]]

        def mark(v):
            return "ok" if v == "ok" else ("n/a" if str(v).startswith("n/a") else "limited")
        out.append(f"| {r['number']} | {r['category']} | {r['name']} | {status} | {_cell(r['operations'])} | "
                   + " | ".join(mark(r[k]) for k in ("pandas_engine", "polars_engine", "python", "pandas", "polars",
                                                      "r", "sql")) + " |")
    out += ["", MATRIX_END]
    return "\n".join(out)


def main():
    (ROOT / "docs" / "operations.md").write_text(operations_md() + "\n", encoding="utf-8")
    coverage = ROOT / "docs" / "coverage.md"
    text = coverage.read_text(encoding="utf-8")
    if MATRIX_START in text:
        head, rest = text.split(MATRIX_START, 1)
        tail = rest.split(MATRIX_END, 1)[1]
        text = head + matrix_md() + tail
    else:
        text = text.rstrip() + "\n\n## 3. Final coverage matrix\n\n" + matrix_md() + "\n"
    coverage.write_text(text, encoding="utf-8")
    print("docs/operations.md and docs/coverage.md updated")


if __name__ == "__main__":
    main()
