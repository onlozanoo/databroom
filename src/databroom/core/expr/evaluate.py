# databroom/core/expr/evaluate.py
"""
Evaluation of the IR on pandas (interpreted with ``pandas_funcs``) and polars
(compiled to ``pl.Expr`` with ``polars_funcs``).

The structure mirrors :mod:`databroom.core.expr.printers` one to one: every
node maps to the same helper in the engine and in the generated code.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import polars as pl

from databroom.core import engine as _engine
from databroom.core.expr import pandas_funcs as pdf
from databroom.core.expr import polars_funcs as plf
from databroom.core.expr.nodes import BinOp, BoolOp, Cmp, Col, Func, ListLit, Lit, Node, Unary

ZERO_DIVISION_POLICIES = ("null", "inf", "error")

ARITH_HELPERS = {"/": "db_div", "//": "db_floordiv", "%": "db_mod", "**": "db_pow"}


def _check_policy(policy: str) -> None:
    if policy not in ZERO_DIVISION_POLICIES:
        raise ValueError(f"zero_division must be one of {ZERO_DIVISION_POLICIES}")


# ---------------------------------------------------------------------------
# pandas
# ---------------------------------------------------------------------------

def _pandas_literal(value: Any) -> Any:
    if isinstance(value, (_dt.date, _dt.datetime)):
        return pd.Timestamp(value)
    return value


def evaluate_pandas(node: Node, df: pd.DataFrame, zero_division: str = "null"):
    """Evaluate on a pandas DataFrame. Returns a Series aligned with df (or a scalar)."""
    _check_policy(zero_division)

    def ev(n: Node):
        if isinstance(n, Col):
            return df[n.name]
        if isinstance(n, Lit):
            return _pandas_literal(n.value)
        if isinstance(n, ListLit):
            return [_pandas_literal(v) for v in n.values]
        if isinstance(n, BinOp):
            a, b = ev(n.left), ev(n.right)
            if n.op in ARITH_HELPERS:
                helper = getattr(pdf, ARITH_HELPERS[n.op])
                return helper(a, b) if n.op == "**" else helper(a, b, zero_division)
            if n.op == "+":
                return a + b
            if n.op == "-":
                return a - b
            return a * b
        if isinstance(n, Unary):
            value = ev(n.operand)
            return pdf.db_not(value) if n.op == "not" else -value
        if isinstance(n, Cmp):
            return pdf.db_cmp(ev(n.left), n.op, ev(n.right))
        if isinstance(n, BoolOp):
            helper = pdf.db_and if n.op == "and" else pdf.db_or
            return helper(*[ev(o) for o in n.operands])
        if isinstance(n, Func):
            return getattr(pdf, f"db_{n.name}")(*[ev(a) for a in n.args])
        raise TypeError(f"Unknown node {n!r}")

    return ev(node)


def pandas_column(node: Node, df: pd.DataFrame, zero_division: str = "null") -> pd.Series:
    """Evaluate and broadcast scalars to a Series aligned with df."""
    value = evaluate_pandas(node, df, zero_division)
    if isinstance(value, pd.Series):
        return value
    return pd.Series([value] * len(df), index=df.index, dtype="object" if value is None else None)


# ---------------------------------------------------------------------------
# polars
# ---------------------------------------------------------------------------

def _is_float(dtype) -> bool:
    try:
        return dtype.is_float()
    except AttributeError:  # dtype given as a string (code generation)
        return str(dtype).lower().startswith("float")


def _polars_literal(value: Any):
    return pl.lit(value)


def compile_polars(node: Node, schema: Dict[str, Any], zero_division: str = "null"
                   ) -> Tuple[pl.Expr, List[pl.Expr]]:
    """
    Compile to a polars expression.

    Returns ``(expr, divisors)``; with ``zero_division='error'`` the divisors
    must be checked with :func:`check_divisors_polars` before evaluation.
    """
    _check_policy(zero_division)
    divisors: List[pl.Expr] = []

    def cp(n: Node):
        if isinstance(n, Col):
            expr = pl.col(n.name)
            return expr.fill_nan(None) if _is_float(schema.get(n.name)) else expr
        if isinstance(n, Lit):
            return _polars_literal(n.value)
        if isinstance(n, ListLit):
            return list(n.values)
        if isinstance(n, BinOp):
            a, b = cp(n.left), cp(n.right)
            if n.op in ARITH_HELPERS:
                if n.op in ("/", "//", "%"):
                    divisors.append(b)
                helper = getattr(plf, ARITH_HELPERS[n.op])
                return helper(a, b) if n.op == "**" else helper(a, b, zero_division)
            if n.op == "+":
                return a + b
            if n.op == "-":
                return a - b
            return a * b
        if isinstance(n, Unary):
            value = cp(n.operand)
            return plf.db_not(value) if n.op == "not" else -value
        if isinstance(n, Cmp):
            return plf.db_cmp(cp(n.left), n.op, cp(n.right))
        if isinstance(n, BoolOp):
            helper = plf.db_and if n.op == "and" else plf.db_or
            return helper(*[cp(o) for o in n.operands])
        if isinstance(n, Func):
            args = [cp(a) for a in n.args]
            if n.name in ("clip",):
                # lo / hi literals: pass plain values (None skips a bound)
                args = [args[0]] + [_plain(a, n.args[i + 1]) for i, a in enumerate(args[1:])]
            elif n.name in ("contains", "startswith", "endswith", "matches", "add_days",
                            "add_months", "round", "format_date"):
                args = [args[0]] + [n.args[i + 1].value for i in range(len(args) - 1)]
            return getattr(plf, f"db_{n.name}")(*args)
        raise TypeError(f"Unknown node {n!r}")

    expr = cp(node)
    if not isinstance(expr, pl.Expr):
        expr = pl.lit(expr)
    return expr, (divisors if zero_division == "error" else [])


def _plain(compiled, node: Node):
    if isinstance(node, Lit):
        return node.value
    return compiled


def check_divisors_polars(df: pl.DataFrame, divisors: List[pl.Expr]) -> None:
    for divisor in divisors:
        if df.height and df.select((divisor.cast(pl.Float64) == 0).any()).item():
            raise ZeroDivisionError("division by zero in expression (zero_division='error')")


# ---------------------------------------------------------------------------
# Engine-agnostic entry points
# ---------------------------------------------------------------------------

def check_columns(node: Node, df, extra: Optional[List[str]] = None, what: str = "expression") -> None:
    from databroom.core.expr.nodes import columns_used

    available = set(_engine.columns(df)) | set(extra or [])
    missing = [c for c in columns_used(node) if c not in available]
    if missing:
        raise ValueError(f"Columns not found in {what}: {missing}")


def with_column(df, name: str, node: Node, zero_division: str = "null"):
    """Return df with ``name`` set to the expression value (added or replaced)."""
    if _engine.is_polars(df):
        expr, divisors = compile_polars(node, dict(df.schema), zero_division)
        check_divisors_polars(df, divisors)
        return df.with_columns(expr.alias(name))
    result = df.copy()
    result[name] = pandas_column(node, df, zero_division)
    return result


def boolean_mask(df, node: Node):
    """Two-valued boolean mask (pandas Series or polars Series)."""
    if _engine.is_polars(df):
        expr, _ = compile_polars(node, dict(df.schema))
        return df.select(plf.db_bool(expr).alias("_mask")).to_series()
    return pdf.db_bool(pandas_column(node, df))


def filter_rows(df, node: Node, keep: bool = True):
    if _engine.is_polars(df):
        expr, _ = compile_polars(node, dict(df.schema))
        mask = plf.db_bool(expr)
        return df.filter(mask if keep else ~mask)
    mask = pdf.db_bool(pandas_column(node, df))
    return df[mask if keep else ~mask].reset_index(drop=True)
