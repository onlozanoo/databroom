"""
Expression engine: safety of the parser and equivalence between the pandas
engine, the polars engine, the generated pandas / polars code and (when a SQL
Server is available) the generated T-SQL.
"""

import datetime as dt
import math
import re
import warnings

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom.core import expr
from databroom.core.expr import pandas_funcs, polars_funcs
from databroom.core.expr.evaluate import check_divisors_polars, compile_polars, pandas_column
from databroom.core.expr.nodes import BinOp, BoolOp, Cmp, Col, Func, ListLit, Lit, Unary
from databroom.core.expr.parser import ExpressionError, parse_condition, parse_expression
from databroom.core.expr.printers import (
    PandasPrinter,
    PolarsPrinter,
    PrintUnsupported,
    RPrinter,
    TsqlPrinter,
    helper_sources,
)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "__import__('os').system('x')",
    "df.columns",
    "a[0]",
    "(lambda x: x)(1)",
    "[x for x in a]",
    "open('f')",
    "round(a, ndigits=2)",
    "a if b",
    "f'{a}'",
    "(a := 1)",
    "{'a': 1}",
    "a.b()",
    "__class__",
    "unknown_function(a)",
    "*a",
    "a @ b",
    "a << 1",
    "a is 1",
    "a == None",
])
def test_parser_rejects_unsafe_or_invalid(text):
    with pytest.raises(ExpressionError):
        parse_expression(text)


def test_parser_limits():
    with pytest.raises(ExpressionError, match="too long"):
        parse_expression("a + " * 2000 + "a")
    with pytest.raises(ExpressionError, match="empty"):
        parse_expression("  ")


def test_parse_structures():
    assert parse_expression("a + 2 * b") == BinOp("+", Col("a"), BinOp("*", Lit(2), Col("b")))
    assert parse_expression("`Monto total` > 0") == Cmp(">", Col("Monto total"), Lit(0))
    assert parse_expression('col("x y") >= -1') == Cmp(">=", Col("x y"), Lit(-1))
    assert parse_expression("x in ['a', 'b']") == Func("isin", (Col("x"), ListLit(("a", "b"))))
    assert parse_expression("not x in [1]") == Unary("not", Func("isin", (Col("x"), ListLit((1,)))))
    assert parse_expression("x not in [1]") == Unary("not", Func("isin", (Col("x"), ListLit((1,)))))
    assert parse_expression("0 < x <= 5") == BoolOp("and", (Cmp("<", Lit(0), Col("x")), Cmp("<=", Col("x"), Lit(5))))
    assert parse_expression("x is None") == Func("is_null", (Col("x"),))
    assert parse_expression("(a > 1) & (b < 2)") == BoolOp("and", (Cmp(">", Col("a"), Lit(1)), Cmp("<", Col("b"), Lit(2))))
    assert parse_expression("1 if a > 0 else 0") == Func("if_else", (Cmp(">", Col("a"), Lit(0)), Lit(1), Lit(0)))
    assert parse_expression('date("2024-01-31")') == Lit(dt.date(2024, 1, 31))


def test_parse_condition_dsl():
    node = parse_condition({"all": [
        {"column": "age", "op": ">=", "value": 18},
        {"any": [{"column": "city", "op": "in", "value": ["A", "B"]},
                 {"column": "city", "op": "is_null"}]},
        {"not": {"column": "end", "op": "<", "value_column": "start"}},
        {"column": "d", "op": "between", "value": [{"date": "2024-01-01"}, {"date": "2024-12-31"}]},
    ]})
    assert isinstance(node, BoolOp) and node.op == "and" and len(node.operands) == 4
    assert parse_condition("age >= 18") == parse_condition({"column": "age", "op": "ge", "value": 18})
    assert parse_condition([{"column": "a", "op": "not_null"}]) == Func("not_null", (Col("a"),))


@pytest.mark.parametrize("bad", [
    {"column": "a"},
    {"column": "a", "op": "~"},
    {"column": "a", "op": "in", "value": "x"},
    {"column": "a", "op": "between", "value": [1]},
    {"column": "a", "op": "==", "value": None},
    {"column": "a", "op": "matches", "value": "("},
    {"all": []},
    [],
    42,
])
def test_condition_dsl_errors(bad):
    with pytest.raises(ExpressionError):
        parse_condition(bad)


# ---------------------------------------------------------------------------
# Equivalence matrix
# ---------------------------------------------------------------------------

@pytest.fixture
def data():
    return pd.DataFrame({
        "a": [10, -7, 0, 3, 25, 4],
        "b": [2, 2, 0, -2, 4, 3],
        "x": [1.5, -2.25, np.nan, 0.15, 2.5, 100.0],
        "w": [1.0, 2.0, 3.0, 0.0, 1.0, 2.0],
        "s": [" Alpha ", "beta", None, "GAMMA", "alpha beta", "x"],
        "c": ["A", "B", "A", None, "C", "B"],
        "d1": pd.to_datetime(["2024-01-31", "2024-02-29", None, "2023-12-15", "2024-03-01", "2024-06-30"]),
        "d2": pd.to_datetime(["2024-03-15", "2024-02-29", "2024-01-01", "2024-12-31", "2024-02-28", "2025-01-01"]),
    })


EXPRESSIONS = [
    "a + b", "a - b * 2", "a * x", "a / b", "a // b", "a % b", "x ** 2", "a ** 0.5", "-x",
    "abs(a - 20)", "ceil(x)", "floor(x)", "round(x, 1)", "round(x)", "round(a / 3, 2)",
    "sqrt(x)", "exp(w)", "log(x)", "log10(a)", "power(w, 3)",
    "least(a, x, 5)", "greatest(a, x)", "clip(x, 0, 2)", "clip(a, None, 5)", "coalesce(x, 0)",
    "is_null(x)", "not_null(s)", "if_else(a > b, a, b)", "1 if x > 1 else 0",
    "isin(c, ['A', 'C'])", "c not in ['B']", "between(a, 0, 10)", "between(x, 0.15, 2.5)",
    "a > b", "a >= 3 and x < 2", "a > 100 or is_null(x)", "not (a > 0)", "c == 'A'", "c != 'A'",
    "s > 'beta'",
    "lower(s)", "upper(s)", "strip(s)", "length(s)", "contains(s, 'lph')", "startswith(s, 'be')",
    "endswith(s, 'a')", "concat(c, '-', c)",
    "year(d1)", "month(d1)", "day(d2)", "quarter(d2)", "add_days(d1, 10)", "add_months(d1, 1)",
    "add_months(d2, -2)", "month_end(d1)", "month_start(d2)", "days_between(d1, d2)",
    "months_between(d1, d2)", "d2 > date('2024-02-28')", "between(d1, date('2024-01-01'), date('2024-03-01'))",
    "a / b * w + x", "if_else(is_null(x), -1, round(x * 2, 0))",
    "format_date(d1, '%Y-%m')", "format_date(d2, '%d/%m/%Y %H:%M')", "format_date(d1, 'Q %b %Y')",
]

SQL_SKIP = set()


def _norm(values):
    """Comparable list: missing -> None, floats rounded, timestamps normalized."""
    out = []
    for v in values:
        if v is None or v is pd.NaT or (isinstance(v, float) and math.isnan(v)):
            out.append(None)
        elif isinstance(v, (pd.Timestamp, dt.datetime)):
            out.append(pd.Timestamp(v).to_pydatetime().replace(tzinfo=None))
        elif isinstance(v, dt.date):
            out.append(dt.datetime(v.year, v.month, v.day))
        elif isinstance(v, (bool, np.bool_)):
            out.append(bool(v))
        elif isinstance(v, (int, float, np.integer, np.floating)):
            out.append(round(float(v), 9))
        else:
            out.append(v)
    return out


def _pandas(text, df):
    return _norm(pandas_column(parse_expression(text), df).tolist())


def _polars(text, df):
    pdf = pl.from_pandas(df)
    e, divisors = compile_polars(parse_expression(text), dict(pdf.schema))
    check_divisors_polars(pdf, divisors)
    return _norm(pdf.select(e.alias("v"))["v"].to_list())


@pytest.mark.parametrize("text", EXPRESSIONS)
def test_pandas_and_polars_engines_agree(data, text):
    assert _polars(text, data) == _pandas(text, data)


def _dtypes(df):
    return {c: str(t) for c, t in df.dtypes.items()}


@pytest.mark.parametrize("text", EXPRESSIONS)
def test_generated_pandas_code_matches_engine(data, text):
    printer = PandasPrinter(_dtypes(data))
    code = printer.print(parse_expression(text))
    namespace = {"pd": pd, "np": np, "re": re, "warnings": warnings, "df": data.copy()}
    exec(helper_sources(pandas_funcs, printer.helpers), namespace)  # test-only
    value = eval(code, namespace)  # test-only: checks the generated code
    if not isinstance(value, pd.Series):
        value = pd.Series([value] * len(data))
    assert _norm(value.tolist()) == _pandas(text, data)


@pytest.mark.parametrize("text", EXPRESSIONS)
def test_generated_polars_code_matches_engine(data, text):
    pdf = pl.from_pandas(data)
    printer = PolarsPrinter({c: str(t) for c, t in pdf.schema.items()})
    code = printer.print(parse_expression(text))
    namespace = {"pl": pl, "datetime": dt}
    exec(helper_sources(polars_funcs, printer.helpers), namespace)  # test-only
    value = eval(code, namespace)  # test-only
    assert _norm(pdf.select(value.alias("v"))["v"].to_list()) == _polars(text, data)


@pytest.mark.parametrize("text", EXPRESSIONS)
def test_r_printer_translates_everything(data, text):
    code = RPrinter(_dtypes(data)).print(parse_expression(text))
    assert code and "TODO" not in code


def test_zero_division_policies(data):
    node = parse_expression("a / b")
    assert _pandas("a / b", data)[2] is None
    inf = pandas_column(node, data, "inf").tolist()
    assert math.isnan(inf[2])  # 0 / 0
    with pytest.raises(ZeroDivisionError):
        pandas_column(node, data, "error")
    pdf = pl.from_pandas(data)
    e, divisors = compile_polars(node, dict(pdf.schema), "error")
    with pytest.raises(ZeroDivisionError):
        check_divisors_polars(pdf, divisors)
    assert pdf.select(compile_polars(node, dict(pdf.schema), "inf")[0])[2, 0] != pdf.select(compile_polars(node, dict(pdf.schema), "inf")[0])[2, 0]  # NaN


def test_text_functions_reject_numbers(data):
    with pytest.raises(TypeError, match="text column"):
        pandas_column(parse_expression("lower(a)"), data)


def test_tsql_unsupported_constructs():
    with pytest.raises(PrintUnsupported, match="regular expressions"):
        TsqlPrinter().print(parse_expression("matches(s, 'a+')"))
    with pytest.raises(PrintUnsupported, match="infinity"):
        TsqlPrinter(zero_division="inf").print(parse_expression("a / b"))


# ---------------------------------------------------------------------------
# Live SQL Server (optional)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def mssql():
    from tests.sql_support import mssql_connection
    conn = mssql_connection()
    yield conn
    conn.close()


@pytest.mark.integration
@pytest.mark.parametrize("text", [e for e in EXPRESSIONS if "matches" not in e])
def test_generated_tsql_matches_engine(mssql, data, text):
    from tests.sql_support import fetch_frame, load_frame

    cursor = mssql.cursor()
    load_frame(cursor, data, "#src", row_id="_rid")
    printer = TsqlPrinter(_dtypes(data))
    value = printer.value(parse_expression(text))
    result = fetch_frame(cursor, f"SELECT {value} AS v FROM #src ORDER BY _rid")
    expected = _pandas(text, data)
    got = _norm(result["v"].tolist())
    if all(isinstance(v, bool) or v is None for v in expected):
        got = [None if v is None else bool(v) for v in got]
    assert got == expected
