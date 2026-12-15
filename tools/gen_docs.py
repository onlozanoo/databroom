"""Regenerate docs/operations.md and the final matrix of docs/coverage.md from the code.

Usage: python tools/gen_docs.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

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
    out = ["# Referencia de operaciones", "",
           "Documento generado con `python tools/gen_docs.py` a partir del registro de operaciones",
           "(`databroom/core/registry.py`). Todas las operaciones están disponibles en la API",
           "(`broom.<operación>(...)` o `broom.apply(\"<operación>\", ...)`), en el CLI",
           "(`databroom clean datos.csv --step '<operación>={...}'`), en la GUI (panel *Catálogo de",
           "operaciones*) y en los pipelines JSON (`{\"function\": ..., \"kwargs\": {...}}`).", "",
           "- **base**: operación con implementación propia en pandas y polars.",
           "- **preset**: configuración predefinida que se expande en operaciones base",
           "  (misma ejecución y mismo código generado que esas operaciones).",
           "- **original**: operaciones de versiones anteriores (identificadores y parámetros sin cambios).",
           "- Parámetros con `*` son obligatorios. `output` (cuando existe) guarda el resultado como",
           "  dataset con nombre y deja los datos actuales sin cambios.", ""]
    out += ["## Índice", ""]
    for cat, specs in registry.by_category().items():
        names = ", ".join(f"[`{s.name}`](#{s.name})" for s in specs)
        out.append(f"- **{registry.CATEGORIES[cat]}**: {names}")
    out.append("")
    for cat, specs in registry.by_category().items():
        out += [f"## {registry.CATEGORIES[cat]}", ""]
        for spec in specs:
            kind = "preset" if spec.is_preset else ("original" if spec.legacy else "base")
            out += [f"### {spec.name}", "", f"*{kind} · {spec.kind}*" + (" · sensible al orden" if spec.order_sensitive
                                                                          else ""), "", spec.summary, ""]
            if spec.params:
                out += ["| Parámetro | Tipo | Por defecto | Descripción |", "|---|---|---|---|"]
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
                    out.append("Se expande en: " + ", ".join(f"`{op}`" for op, _ in steps) + ".")
                    out.append("")
                except Exception:  # pragma: no cover - examples need columns at run time
                    pass
            if spec.example:
                example = json.dumps(spec.example, ensure_ascii=False)
                args = ", ".join(f"{k}={v!r}" for k, v in spec.example.items())
                out += ["```python", f"broom.{spec.name}({args})", "```", "",
                        "```bash", f"databroom clean datos.csv --step '{spec.name}={example}' -o salida.csv",
                        "```", ""]
    out += ["## Lenguaje de expresiones", "",
            "Usado por `filter_rows`, `derive`, `case_when`, `flag`, las reglas de `validate` y los presets.",
            "Se analiza con una lista blanca de sintaxis (sin `eval`/`exec`): operadores `+ - * / // % **`,",
            "comparaciones, `and` / `or` / `not` (también `&`, `|`, `~`), `x in [..]`, `a if c else b`,",
            "columnas por nombre, entre acentos graves (`` `Monto total` ``) o con `col(\"...\")`.", "",
            "Semántica común a todos los motores y lenguajes: una comparación con un valor faltante es falsa;",
            "la división por cero da faltante (`zero_division=\"null\"`), infinito (`\"inf\"`) o error",
            "(`\"error\"`); `%` toma el signo del divisor; `round` redondea al par sobre `x * 10**n`.", "",
            "| Función | Argumentos | Descripción |", "|---|---|---|"]
    for name, (lo, hi, _, desc) in sorted(FUNCTIONS.items()):
        args = f"{lo}" if lo == hi else (f"{lo}+" if hi is None else f"{lo}-{hi}")
        out.append(f"| `{name}` | {args} | {_cell(desc)} |")
    for name, desc in PARSER_FUNCTIONS.items():
        out.append(f"| `{name}` | 1 | {_cell(desc)} |")
    out += ["", "**DSL de condiciones** (JSON, útil en la GUI y en pipelines): "
            "`{\"column\": c, \"op\": op, \"value\": v}`, `{\"column\": c, \"op\": op, \"value_column\": c2}`, "
            "`{\"all\": [...]}`, `{\"any\": [...]}`, `{\"not\": ...}`, `{\"expr\": \"...\"}`; una lista equivale a `all`. "
            "Operadores: " + ", ".join(f"`{o}`" for o in DSL_OPERATORS) + ".", "",
            "## Valores admitidos", "",
            "- Agregaciones (`aggregate`): " + ", ".join(f"`{f}`" for f in AGG_FUNCS) + ".",
            "- Funciones de ventana (`window`): " + ", ".join(f"`{f}`" for f in WINDOW_FUNCS) + ".",
            "- Reglas de validación (`validate`): " + ", ".join(f"`{c}`" for c in CHECK_TYPES) + ". Cada regla admite "
            "`name` y `max_failed_pct` (porcentaje de incumplimientos tolerado).", ""]
    return "\n".join(out)


def matrix_md() -> str:
    rows = catalog.coverage()
    out = [MATRIX_START, "",
           "Generada con `python tools/gen_docs.py` (ejecuta cada ejemplo del catálogo en pandas y polars y genera",
           "su código en cada lenguaje). `ok`: se ejecuta / se traduce; `n/a`: entrada-salida (API, CLI, GUI).", "",
           "| # | Categoría | Operación | Estado | Resuelto por | pandas | polars | Broom | pandas (código) "
           "| polars (código) | R | SQL Server |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        status = {"direct": "D", "preset": "D (preset)", "composition": "C", "io": "D"}[r["resolution"]]

        def mark(v):
            return "ok" if v == "ok" else ("n/a" if str(v).startswith("n/a") else "limitado")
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
        text = text.rstrip() + "\n\n## 3. Matriz de cobertura final\n\n" + matrix_md() + "\n"
    coverage.write_text(text, encoding="utf-8")
    print("docs/operations.md and docs/coverage.md updated")


if __name__ == "__main__":
    main()
