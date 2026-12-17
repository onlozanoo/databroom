# databroom/core/ops/transformation.py
"""
Transformation: derived variables through the expression engine, conditional
classification, indicators and the financial / mathematical presets built on
them.

Every formula-based preset (ratios, adjustment factors, discounting, limits,
math functions, conditional classification, bins, flags) expands into
``derive``, so they share one implementation in pandas, polars and every
generated language.
"""

import math

from databroom.core import engine as _engine
from databroom.core import expr
from databroom.core.expr.evaluate import ZERO_DIVISION_POLICIES
from databroom.core.expr.unparse import condition_text, literal_text, quote_column, value_text
from databroom.core.ops._common import backend, check_new_names
from databroom.core.registry import OperationError, Param, operation, preset


def _check_expressions(value):
    if not isinstance(value, dict) or not value:
        raise ValueError("expressions must be a non-empty object {new_column: expression}")
    for alias, text in value.items():
        if not isinstance(alias, str) or not alias.strip():
            raise ValueError("column names must be non-empty strings")
        expr.validate_expression(text)
    return value


@operation(
    category="transformation",
    row_local=True,
    params=[
        Param("expressions", "mapping", validator=_check_expressions,
              help="{column: expression}; each expression may use the columns created before it"),
        Param("zero_division", choices=ZERO_DIVISION_POLICIES, default="null",
              help="Division by zero: null (missing), inf (IEEE) or error"),
    ],
    example={"expressions": {"margin": "(revenue - cost) / revenue", "big": "revenue > 1000"}},
)
def derive(df, expressions, zero_division="null"):
    """Create or replace variables from expressions (arithmetic, math, dates, text, conditions)."""
    known = []
    nodes = []
    for alias, text in expressions.items():
        node = expr.parse_expression(text)
        expr.check_columns(node, df, extra=known, what=f"expression for '{alias}'")
        nodes.append((alias, node))
        known.append(alias)
    result = df
    for alias, node in nodes:
        result = expr.with_column(result, alias, node, zero_division)
    return result


def _one_hot_plan(df, columns, prefix=None, separator="_", drop_first=False):
    impl = backend(df, "table")
    cats, names = {}, {}
    for col in columns:
        values = impl.categories(df[col] if _engine.is_pandas(df) else df.get_column(col))
        if drop_first:
            values = values[1:]
        if isinstance(prefix, dict):
            pre = prefix.get(col, col)
        elif isinstance(prefix, str):
            if len(columns) > 1:
                raise OperationError("prefix as text only works with one column; use {column: prefix}")
            pre = prefix
        else:
            pre = col
        cats[col] = values
        names[col] = [f"{pre}{separator}{_label(v)}" for v in values]
    remaining = [c for c in _engine.columns(df) if c not in columns]
    check_new_names(remaining, [n for col in columns for n in names[col]], "one_hot")
    return cats, names


def _label(value) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(value)
    return str(value)


def _resolve_one_hot(df, columns, prefix=None, separator="_", drop_first=False, dtype="int"):
    cats, names = _one_hot_plan(df, columns, prefix, separator, drop_first)
    return {"categories": {c: [_json(v) for v in cats[c]] for c in columns}, "names": names}


def _json(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


@operation(
    category="transformation",
    params=[
        Param("columns", "columns"),
        Param("prefix", "any", default=None, help="Prefix (text or {column: prefix}); the column name by default"),
        Param("separator", "str", default="_"),
        Param("drop_first", "bool", default=False),
        Param("dtype", choices=("int", "bool"), default="int"),
    ],
    resolve=_resolve_one_hot,
    example={"columns": ["segment"], "prefix": "seg"},
)
def one_hot(df, columns, prefix=None, separator="_", drop_first=False, dtype="int"):
    """Indicator (dummy) variables: one 0/1 column per category (sorted); the source column is dropped."""
    cats, names = _one_hot_plan(df, columns, prefix, separator, drop_first)
    return backend(df, "table").one_hot(df, columns, cats, names, dtype)


# ---------------------------------------------------------------------------
# Presets (all expand into derive)
# ---------------------------------------------------------------------------

def operand(value) -> str:
    """Preset operand: column name (str), number, {"column": ...} or {"expr": ...}."""
    if isinstance(value, str):
        return quote_column(value)
    if isinstance(value, bool):
        raise OperationError(f"{value!r} is not a valid numeric operand")
    if isinstance(value, (int, float)):
        return literal_text(value)
    return value_text(value)


def _derive(alias, text, zero_division="null"):
    return [("derive", {"expressions": {alias: text}, "zero_division": zero_division})]


def _expand_case_when(p):
    rules = p["rules"]
    if not isinstance(rules, list) or not rules:
        raise OperationError("rules must be a non-empty list of {'when': condition, 'then': value}")
    text = value_text(p["default"]) if p["default"] is not None else "None"
    for rule in reversed(rules):
        if not isinstance(rule, dict) or "when" not in rule or "then" not in rule:
            raise OperationError("each rule needs 'when' and 'then'")
        text = f"if_else({condition_text(rule['when'])}, {value_text(rule['then'])}, {text})"
    return _derive(p["alias"], text)


preset(
    "case_when",
    category="transformation",
    row_local=True,
    summary="Conditional classification: first matching rule wins (np.select / CASE WHEN)",
    params=[
        Param("alias", "new_column"),
        Param("rules", "list", help="[{'when': condition, 'then': value | {'column': c} | {'expr': e}}, ...]"),
        Param("default", "any", default=None, help="Value when no rule matches (missing if omitted)"),
    ],
    expand=_expand_case_when,
    example={"alias": "risk", "rules": [{"when": "score < 500", "then": "high"},
                                        {"when": "score < 700", "then": "medium"}], "default": "low"},
)


preset(
    "flag",
    category="transformation",
    row_local=True,
    summary="Indicator variable: 1 when the condition holds, 0 otherwise",
    params=[
        Param("where", "condition", validator=expr.validate_condition),
        Param("alias", "new_column"),
        Param("true_value", "any", default=1),
        Param("false_value", "any", default=0),
    ],
    expand=lambda p: _derive(p["alias"], f"if_else({condition_text(p['where'])}, "
                                         f"{value_text(p['true_value'])}, {value_text(p['false_value'])})"),
    example={"where": "days_past_due >= 90", "alias": "default_flag"},
)


def _expand_bins(p):
    edges = p["edges"]
    if not isinstance(edges, list) or len(edges) < 2 or not all(
            isinstance(e, (int, float)) and not isinstance(e, bool) for e in edges):
        raise OperationError("edges must be a list of at least two numbers")
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise OperationError("edges must be strictly increasing")
    labels = p["labels"]
    n = len(edges) - 1
    if labels is None:
        def fmt(v):
            return str(int(v)) if float(v).is_integer() else str(v)
        if p["right"]:
            labels = [f"({fmt(a)}, {fmt(b)}]" for a, b in zip(edges, edges[1:])]
            if p["include_lowest"]:
                labels[0] = "[" + labels[0][1:]
        else:
            labels = [f"[{fmt(a)}, {fmt(b)})" for a, b in zip(edges, edges[1:])]
            if p["include_lowest"]:
                labels[-1] = labels[-1][:-1] + "]"
    if len(labels) != n:
        raise OperationError(f"labels must have {n} items (one per interval)")
    col = quote_column(p["column"])
    rules = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        if p["right"]:
            low = ">=" if (p["include_lowest"] and i == 0) else ">"
            cond = f"({col} {low} {literal_text(a)}) and ({col} <= {literal_text(b)})"
        else:
            high = "<=" if (p["include_lowest"] and i == n - 1) else "<"
            cond = f"({col} >= {literal_text(a)}) and ({col} {high} {literal_text(b)})"
        rules.append({"when": cond, "then": labels[i]})
    return _expand_case_when({"alias": p["alias"] or f"{p['column']}_bin", "rules": rules, "default": None})


preset(
    "bin_values",
    category="transformation",
    row_local=True,
    summary="Classify a numeric variable into intervals (pd.cut); values outside the edges are missing",
    params=[
        Param("column", "column"),
        Param("edges", "list", help="Increasing edges, e.g. [0, 30, 60, 90]"),
        Param("labels", "list", default=None),
        Param("alias", "new_column", default=None),
        Param("right", "bool", default=True, help="Right-closed intervals (a, b]"),
        Param("include_lowest", "bool", default=True),
    ],
    expand=_expand_bins,
    example={"column": "days_past_due", "edges": [0, 30, 60, 90, 9999], "labels": ["0-30", "31-60", "61-90", "90+"]},
)


preset(
    "ratio",
    category="transformation",
    row_local=True,
    summary="Ratios, rates and proportions: numerator / denominator * scale (zero divisor -> missing)",
    params=[
        Param("numerator", "any", help="Column (text) or number"),
        Param("denominator", "any", help="Column (text) or number"),
        Param("alias", "new_column"),
        Param("scale", "float", default=1.0, help="Multiplier, e.g. 100 for percentages"),
        Param("zero_division", choices=ZERO_DIVISION_POLICIES, default="null"),
    ],
    expand=lambda p: _derive(
        p["alias"],
        f"{operand(p['numerator'])} / {operand(p['denominator'])}"
        + (f" * {literal_text(p['scale'])}" if p["scale"] != 1.0 else ""),
        p["zero_division"]),
    example={"numerator": "defaults", "denominator": "accounts", "alias": "default_rate", "scale": 100},
)


preset(
    "apply_factor",
    category="transformation",
    row_local=True,
    summary="Adjustment factors: multiply (or divide) a magnitude by a coefficient or a factor column",
    params=[
        Param("column", "column"),
        Param("factor", "any", help="Number or name of the column with the factor"),
        Param("alias", "new_column", default=None),
        Param("operation", choices=("multiply", "divide"), default="multiply"),
    ],
    expand=lambda p: _derive(
        p["alias"] or p["column"],
        f"{quote_column(p['column'])} {'*' if p['operation'] == 'multiply' else '/'} {operand(p['factor'])}"),
    example={"column": "exposure", "factor": "ccf", "alias": "ead"},
)


def _expand_discount(p):
    amount, rate, periods = operand(p["amount"]), operand(p["rate"]), operand(p["periods"])
    if p["method"] == "continuous":
        text = f"{amount} * exp(-({rate}) * ({periods}))"
    else:
        text = f"{amount} / (1 + {rate}) ** ({periods})"
    return _derive(p["alias"], text)


preset(
    "discount_cashflow",
    category="transformation",
    row_local=True,
    summary="Present value of future flows: amount / (1 + rate) ** periods (or continuous exp(-rate * t))",
    params=[
        Param("amount", "any", help="Column or number"),
        Param("rate", "any", help="Rate per period: column or number (0.05 = 5 %)"),
        Param("periods", "any", help="Number of periods: column or number"),
        Param("alias", "new_column"),
        Param("method", choices=("periodic", "continuous"), default="periodic"),
    ],
    expand=_expand_discount,
    example={"amount": "recovery", "rate": 0.12, "periods": "years_to_recovery", "alias": "pv_recovery"},
)


def _expand_clip(p):
    if p["lower"] is None and p["upper"] is None:
        raise OperationError("clip_values needs lower and/or upper")
    lower = "None" if p["lower"] is None else operand(p["lower"])
    upper = "None" if p["upper"] is None else operand(p["upper"])
    return _derive(p["alias"] or p["column"], f"clip({quote_column(p['column'])}, {lower}, {upper})")


preset(
    "clip_values",
    category="transformation",
    row_local=True,
    summary="Limits and restrictions: cap values to [lower, upper]",
    params=[
        Param("column", "column"),
        Param("lower", "any", default=None, help="Number or column (no limit if omitted)"),
        Param("upper", "any", default=None, help="Number or column (no limit if omitted)"),
        Param("alias", "new_column", default=None),
    ],
    expand=lambda p: _expand_clip(p),
    example={"column": "pd", "lower": 0.0003, "upper": 1.0},
)


MATH_FUNCTIONS = ("ceil", "floor", "round", "abs", "sqrt", "log", "log10", "exp", "power")


def _expand_math(p):
    col = quote_column(p["column"])
    fn = p["function"]
    if fn == "round":
        text = f"round({col}, {int(p['digits'])})"
    elif fn == "power":
        if p["exponent"] is None or not math.isfinite(float(p["exponent"])):
            raise OperationError("power needs a finite exponent")
        text = f"power({col}, {literal_text(p['exponent'])})"
    else:
        text = f"{fn}({col})"
    return _derive(p["alias"] or p["column"], text)


preset(
    "math_transform",
    category="transformation",
    row_local=True,
    summary="Mathematical functions: ceil, floor, round, abs, sqrt, log, log10, exp, power",
    params=[
        Param("column", "column"),
        Param("function", choices=MATH_FUNCTIONS),
        Param("alias", "new_column", default=None),
        Param("digits", "int", default=0, help="Decimals for round"),
        Param("exponent", "float", default=None, help="Exponent for power"),
    ],
    expand=_expand_math,
    example={"column": "months", "function": "ceil", "alias": "months_up"},
)
