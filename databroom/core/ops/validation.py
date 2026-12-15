# databroom/core/ops/validation.py
"""
Validation: evaluate the data without changing it (unless asked to).

``validate`` runs a list of checks and returns, depending on ``mode``:

- ``flag``: the data plus one boolean column per check (True = passes) and,
  for ``compare`` checks, the discrepancy (``<flag>_diff``);
- ``failures``: only the rows that fail at least one check (with the flags);
- ``summary``: one row per check (and group): rows evaluated, failures,
  percentage, passed (respecting ``max_failed_pct``), sum / max of the
  absolute discrepancies.

With ``output="name"`` the result is stored as a named dataset and the data
is left unchanged, so it can feed later steps (joins, filters, reports).

``reconcile`` compares the current data with another dataset by keys.
"""

from typing import Any, Dict, List, Optional

from databroom.core import engine as _engine
from databroom.core import expr
from databroom.core.backends.common import DTYPE_CATEGORIES
from databroom.core.expr.unparse import condition_text, literal_text, quote_column
from databroom.core.ops._common import backend, check_new_names, column_category, require_columns
from databroom.core.registry import VALIDATION, OperationError, Param, operation

CHECK_TYPES = ("not_null", "completeness", "unique", "in_set", "range", "regex", "dtype", "rule",
               "temporal_order", "monotonic", "compare", "referential")
PER_COLUMN = ("not_null", "completeness", "in_set", "range", "regex", "dtype")
SPECIAL = ("unique", "referential", "monotonic")

_ALLOWED_KEYS = {
    "not_null": {"columns", "column"},
    "completeness": {"columns", "column", "threshold"},
    "unique": {"columns"},
    "in_set": {"columns", "column", "values", "allow_null"},
    "range": {"columns", "column", "min", "max", "inclusive", "allow_null"},
    "regex": {"columns", "column", "pattern", "full", "allow_null"},
    "dtype": {"columns", "column", "expected"},
    "rule": {"expr"},
    "temporal_order": {"start", "end", "strict", "allow_null"},
    "monotonic": {"column", "group_by", "order_by", "strict", "decreasing"},
    "compare": {"a", "b", "tolerance", "relative"},
    "referential": {"columns", "other", "other_columns"},
}


def _cols(spec, df) -> List[str]:
    cols = spec.get("columns", spec.get("column"))
    if cols is None:
        raise OperationError(f"check '{spec['type']}' needs 'column' or 'columns'")
    cols = [cols] if isinstance(cols, str) else list(cols)
    require_columns(df, cols, f"check '{spec['type']}'")
    return cols


def _nullable(text: str, column: str, allow_null: bool) -> str:
    return f"({text}) or is_null({quote_column(column)})" if allow_null else f"({text})"


def plan_checks(df, checks, prefix: str = "chk_", datasets: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Validate the check specs and turn them into flag plans (expressions or special checks)."""
    if not isinstance(checks, list) or not checks:
        raise OperationError("checks must be a non-empty list of {'type': ..., ...}")
    plans = []
    for index, spec in enumerate(checks):
        if not isinstance(spec, dict) or spec.get("type") not in CHECK_TYPES:
            raise OperationError(f"Check #{index + 1} needs a 'type' among {CHECK_TYPES}: {spec!r}")
        ctype = spec["type"]
        allowed = _ALLOWED_KEYS[ctype] | {"type", "name", "max_failed_pct"}
        unknown = set(spec) - allowed
        if unknown:
            raise OperationError(f"Unknown keys {sorted(unknown)} for check '{ctype}'")
        max_pct = float(spec.get("max_failed_pct", 0.0))
        if not 0 <= max_pct <= 100:
            raise OperationError("max_failed_pct must be between 0 and 100")
        base = {"type": ctype, "max_failed_pct": max_pct}

        if ctype in PER_COLUMN:
            cols = _cols(spec, df)
            for col in cols:
                plan = dict(base, name=spec.get("name") if len(cols) == 1 and spec.get("name") else f"{ctype}_{col}",
                            columns=col)
                q = quote_column(col)
                if ctype == "not_null":
                    plan["expr"] = f"not_null({q})"
                elif ctype == "completeness":
                    threshold = float(spec.get("threshold", 1.0))
                    if not 0 <= threshold <= 1:
                        raise OperationError("completeness threshold must be between 0 and 1")
                    plan["expr"] = f"not_null({q})"
                    plan["max_failed_pct"] = round((1 - threshold) * 100, 10)
                elif ctype == "in_set":
                    values = spec.get("values")
                    if not isinstance(values, list) or not values or any(v is None for v in values):
                        raise OperationError("in_set needs a non-empty 'values' list without nulls")
                    plan["expr"] = _nullable(f"isin({q}, {[v for v in values]!r})", col, spec.get("allow_null", True))
                elif ctype == "range":
                    lo, hi = spec.get("min"), spec.get("max")
                    if lo is None and hi is None:
                        raise OperationError("range needs 'min' and/or 'max'")
                    inclusive = spec.get("inclusive", "both")
                    if inclusive not in ("both", "neither", "left", "right"):
                        raise OperationError("inclusive must be both, neither, left or right")
                    parts = []
                    if lo is not None:
                        lo_text = literal_text(lo) if not isinstance(lo, dict) else _value(lo)
                        parts.append(f"{q} {'>=' if inclusive in ('both', 'left') else '>'} {lo_text}")
                    if hi is not None:
                        hi_text = literal_text(hi) if not isinstance(hi, dict) else _value(hi)
                        parts.append(f"{q} {'<=' if inclusive in ('both', 'right') else '<'} {hi_text}")
                    plan["expr"] = _nullable(" and ".join(parts), col, spec.get("allow_null", True))
                elif ctype == "regex":
                    pattern = spec.get("pattern")
                    if not isinstance(pattern, str):
                        raise OperationError("regex needs a 'pattern'")
                    if spec.get("full", True):
                        pattern = f"^(?:{pattern})$"
                    plan["expr"] = _nullable(f"matches({q}, {pattern!r})", col, spec.get("allow_null", True))
                elif ctype == "dtype":
                    expected = spec.get("expected")
                    if expected not in DTYPE_CATEGORIES:
                        raise OperationError(f"dtype check needs 'expected' among {DTYPE_CATEGORIES}")
                    actual = column_category(df, col)
                    ok = actual in ("integer", "float") if expected == "numeric" else actual == expected
                    plan["expr"] = "True" if ok else "False"
                    plan["actual"] = actual
                plans.append(plan)
            continue

        plan = dict(base, name=spec.get("name") or f"{ctype}_{index + 1}")
        if ctype == "rule":
            if "expr" not in spec:
                raise OperationError("rule needs 'expr' (expression or condition DSL)")
            node = expr.parse_condition(spec["expr"])
            expr.check_columns(node, df, what=f"rule '{plan['name']}'")
            plan.update(columns=", ".join(expr.columns_used(node)), expr=condition_text(spec["expr"]))
        elif ctype == "temporal_order":
            start, end = spec.get("start"), spec.get("end")
            require_columns(df, [start, end], "temporal_order")
            op = "<" if spec.get("strict") else "<="
            text = f"{quote_column(start)} {op} {quote_column(end)}"
            if spec.get("allow_null", True):
                text = f"({text}) or is_null({quote_column(start)}) or is_null({quote_column(end)})"
            plan.update(columns=f"{start}, {end}", expr=text)
        elif ctype == "compare":
            a, b = spec.get("a"), spec.get("b")
            require_columns(df, [a, b], "compare")
            tol = float(spec.get("tolerance", 0.0))
            if tol < 0:
                raise OperationError("tolerance must be >= 0")
            qa, qb = quote_column(a), quote_column(b)
            numeric = {"integer", "float"}
            if column_category(df, a) in numeric and column_category(df, b) in numeric:
                limit = f"{literal_text(tol)} * abs({qb})" if spec.get("relative") else literal_text(tol)
                text = f"(is_null({qa}) and is_null({qb})) or abs({qa} - {qb}) <= {limit}"
                plan["magnitude_expr"] = f"{qa} - {qb}"
            else:
                if spec.get("tolerance") or spec.get("relative"):
                    raise OperationError("tolerance only applies to numeric columns")
                text = f"(is_null({qa}) and is_null({qb})) or {qa} == {qb}"
            plan.update(columns=f"{a}, {b}", expr=text)
        elif ctype == "unique":
            cols = _cols(spec, df)
            plan.update(columns=", ".join(cols), special={"kind": "unique", "columns": cols})
        elif ctype == "monotonic":
            col = spec.get("column")
            require_columns(df, [col] + list(spec.get("group_by") or []) + list(spec.get("order_by") or []),
                            "monotonic")
            plan.update(columns=col, special={"kind": "monotonic", "column": col,
                                              "group_by": list(spec.get("group_by") or []) or None,
                                              "order_by": list(spec.get("order_by") or []) or None,
                                              "strict": bool(spec.get("strict", False)),
                                              "decreasing": bool(spec.get("decreasing", False))})
        elif ctype == "referential":
            cols = _cols(spec, df)
            other = spec.get("other")
            other_cols = list(spec.get("other_columns") or cols)
            if len(other_cols) != len(cols):
                raise OperationError("other_columns must have the same length as columns")
            if datasets is not None:
                if other not in datasets:
                    raise OperationError(f"Dataset '{other}' is not registered")
                require_columns(datasets[other], other_cols, f"referential check against '{other}'")
            plan.update(columns=", ".join(cols), special={"kind": "referential", "columns": cols, "other": other,
                                                          "other_columns": other_cols})
        plans.append(plan)

    names = [p["name"] for p in plans]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise OperationError(f"Duplicated check names {dup}; set 'name' on the checks")
    for p in plans:
        p["flag"] = f"{prefix}{p['name']}"
        p["magnitude"] = f"{p['flag']}_diff" if p.get("magnitude_expr") else None
    new_names = [p["flag"] for p in plans] + [p["magnitude"] for p in plans if p["magnitude"]]
    check_new_names(_engine.columns(df), new_names, "validate")
    return plans


def _value(spec):
    from databroom.core.expr.unparse import value_text
    return value_text(spec)


def flags_frame(df, plans, datasets=None):
    """The data plus one boolean column per check (and the discrepancies)."""
    frame = df
    impl = backend(df, "validation")
    for plan in plans:
        special = plan.get("special")
        if special is None:
            frame = expr.with_column(frame, plan["flag"], expr.parse_expression(plan["expr"]))
            frame = _as_bool(frame, plan["flag"])
        else:
            if special["kind"] == "unique":
                values = impl.unique_flag(df, special["columns"])
            elif special["kind"] == "monotonic":
                values = impl.monotonic_flag(df, special["column"], special["group_by"], special["order_by"],
                                             special["strict"], special["decreasing"])
            else:
                values = impl.referential_flag(df, special["columns"], datasets[special["other"]],
                                               special["other_columns"])
            frame = _add_series(frame, plan["flag"], values)
        if plan.get("magnitude_expr"):
            frame = expr.with_column(frame, plan["magnitude"], expr.parse_expression(plan["magnitude_expr"]))
    return frame


def _as_bool(frame, name):
    if _engine.is_polars(frame):
        import polars as pl
        return frame.with_columns(pl.col(name).cast(pl.Boolean).fill_null(False))
    from databroom.core.expr.pandas_funcs import db_bool
    result = frame.copy()
    result[name] = db_bool(result[name])
    return result


def _add_series(frame, name, values):
    if _engine.is_polars(frame):
        return frame.with_columns(values.alias(name))
    result = frame.copy()
    result[name] = values.to_numpy()
    return result


def _failures(frame, plans):
    condition = " and ".join(quote_column(p["flag"]) for p in plans)
    return expr.filter_rows(frame, expr.parse_expression(condition), keep=False)


def _refs(params):
    return sorted({c.get("other") for c in params.get("checks") or []
                   if isinstance(c, dict) and c.get("type") == "referential" and c.get("other")})


def _resolve_validate(df, checks, mode="flag", group_by=None, prefix="chk_", _datasets=None, **_):
    plans = plan_checks(df, checks, prefix, _datasets)
    return {"plans": plans}


@operation(
    category="validation",
    kind=VALIDATION,
    supports_output=True,
    dataset_refs=_refs,
    resolve=_resolve_validate,
    params=[
        Param("checks", "list", help="Lista de reglas {'type': ..., ...}; tipos: " + ", ".join(CHECK_TYPES)),
        Param("mode", choices=("flag", "failures", "summary"), default="flag",
              help="flag: indicador por fila; failures: filas que incumplen; summary: estadísticas por regla"),
        Param("group_by", "columns", default=None, help="Desagregar el resumen por estas variables"),
        Param("prefix", "str", default="chk_", help="Prefijo de las columnas indicadoras"),
    ],
    example={"checks": [{"type": "unique", "columns": ["loan_id"]},
                        {"type": "not_null", "columns": ["balance", "rate"]},
                        {"type": "range", "column": "rate", "min": 0, "max": 1},
                        {"type": "compare", "a": "pd_model", "b": "pd_recalc", "tolerance": 1e-6}],
             "mode": "summary", "output": "validation_report"},
)
def validate(df, checks, mode="flag", group_by=None, prefix="chk_", _datasets=None):
    """Evaluate data-quality and consistency rules (uniqueness, completeness, domains, formats, ...)."""
    plans = plan_checks(df, checks, prefix, _datasets)
    if group_by:
        require_columns(df, group_by, "validate group_by")
        if mode != "summary":
            raise OperationError("group_by only applies to mode='summary'")
    frame = flags_frame(df, plans, _datasets)
    if mode == "flag":
        return frame
    if mode == "failures":
        return _failures(frame, plans)
    return backend(df, "validation").summary(frame, group_by, plans)


# ---------------------------------------------------------------------------
# reconcile
# ---------------------------------------------------------------------------

def _reconcile_plan(df, other, keys, right_keys, compare):
    from databroom.core.ops.integration import _keys
    left_keys, right_keys = _keys(df, other, keys if not right_keys else None, keys if right_keys else None,
                                  right_keys, "inner")
    impl = backend(df, "multi")
    for frame, k, label in ((df, left_keys, "the current data"), (other, right_keys, "the other dataset")):
        n = impl.duplicated_keys(frame, k)
        if n:
            raise OperationError(f"reconcile needs unique keys: {n} rows of {label} share a key {k}")
    if compare is None:
        compare = [c for c in _engine.columns(df) if c in _engine.columns(other) and c not in left_keys
                   and c not in right_keys]
    missing = [c for c in compare if c not in _engine.columns(df) or c not in _engine.columns(other)]
    if missing:
        raise OperationError(f"Columns to compare must exist in both datasets: {missing}")
    numeric = {"integer", "float"}
    for c in compare:
        a, b = column_category(df, c), column_category(other, c)
        if a != b and not (a in numeric and b in numeric):
            raise OperationError(f"Column '{c}' has different types ({a} vs {b}); convert them first")
    return left_keys, right_keys, list(compare)


def _reconcile_summary(detail, compare, numeric_cols, impl, multi):
    key_plans = [
        {"name": "keys_in_right", "type": "reconcile_keys", "columns": "_status", "flag": "__in_right",
         "magnitude": None, "max_failed_pct": 0.0},
        {"name": "keys_in_left", "type": "reconcile_keys", "columns": "_status", "flag": "__in_left",
         "magnitude": None, "max_failed_pct": 0.0},
    ]
    frame = expr.with_column(detail, "__in_right", expr.parse_expression("_status != 'left_only'"))
    frame = expr.with_column(frame, "__in_left", expr.parse_expression("_status != 'right_only'"))
    parts = [impl.summary(frame, None, key_plans)]
    if compare:
        both = expr.filter_rows(detail, expr.parse_expression("_status == 'both'"))
        plans = [{"name": f"match_{c}", "type": "reconcile_values", "columns": c, "flag": f"{c}_match",
                  "magnitude": f"{c}_diff" if c in numeric_cols else None, "max_failed_pct": 0.0}
                 for c in compare]
        parts.append(impl.summary(both, None, plans))
    from databroom.core.backends.pandas.validation import SUMMARY_COLUMNS
    return multi.concat(parts, ["keys", "values"][:len(parts)], "vertical", list(SUMMARY_COLUMNS), None, {})


@operation(
    category="validation",
    kind=VALIDATION,
    supports_output=True,
    params=[
        Param("other", "dataset", help="Dataset con el que se concilia"),
        Param("keys", "columns", must_exist=True, help="Llaves (mismos nombres en ambos, salvo right_keys)"),
        Param("right_keys", "columns", default=None, must_exist=False, help="Llaves del otro dataset si difieren"),
        Param("compare", "columns", default=None, must_exist=False,
              help="Columnas a comparar (por defecto, las comunes)"),
        Param("tolerance", "float", default=0.0, min=0, help="Diferencia absoluta tolerada (numéricas)"),
        Param("relative", "bool", default=False, help="Tolerancia relativa al valor del otro dataset"),
        Param("mode", choices=("detail", "mismatches", "summary"), default="detail"),
    ],
    resolve=lambda df, other, keys, right_keys=None, compare=None, **p: {
        "compare": _reconcile_plan(df, other, keys, right_keys, compare)[2],
        "numeric": [c for c in _reconcile_plan(df, other, keys, right_keys, compare)[2]
                    if column_category(df, c) in ("integer", "float") and column_category(other, c) in ("integer", "float")],
        "other": {"columns": [str(c) for c in _engine.columns(other)], "dtypes": [str(t) for t in other.dtypes]}},
    example={"other": "system_b", "keys": ["account"], "compare": ["balance"], "tolerance": 0.01,
             "mode": "summary", "output": "reconciliation"},
)
def reconcile(df, other, keys, right_keys=None, compare=None, tolerance=0.0, relative=False, mode="detail"):
    """Reconcile records with another source by keys: presence on each side and value differences."""
    other = _engine.convert(other, _engine.detect_backend(df))
    left_keys, rkeys, compare = _reconcile_plan(df, other, keys, right_keys, compare)
    impl = backend(df, "validation")
    detail = impl.reconcile(df, other, left_keys, rkeys, compare, tolerance, relative)
    if mode == "detail":
        return detail
    if mode == "mismatches":
        return expr.filter_rows(detail, expr.parse_expression("not _match"))
    numeric = [c for c in compare if f"{c}_diff" in _engine.columns(detail)]
    return _reconcile_summary(detail, compare, numeric, impl, backend(df, "multi"))
