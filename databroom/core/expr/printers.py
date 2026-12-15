# databroom/core/expr/printers.py
"""
Expression IR -> source code (pandas, polars, R, T-SQL).

pandas and polars code calls the same ``db_*`` helpers the engine uses (their
source is copied into the generated script), so results are identical. R and
T-SQL printers reproduce the same semantics: two-valued comparisons, missing
values on zero division, sign of ``%`` following the divisor, half-to-even
rounding on ``x * 10**n``.

Printers raise :class:`databroom.generators.emitters.Unsupported` when a
construct has no faithful translation.
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import re
from typing import Any, Callable, Dict, List, Optional, Set

from databroom.core.expr.functions import FUNCTIONS
from databroom.core.expr.nodes import BinOp, BoolOp, Cmp, Col, Func, ListLit, Lit, Node, Unary


class PrintUnsupported(Exception):
    """Raised when an expression cannot be translated faithfully."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _is_str_dtype(dtype: Optional[str]) -> bool:
    if dtype is None:
        return False
    d = str(dtype).lower()
    return d in ("object", "string", "str", "utf8", "string[python]", "string[pyarrow]") or d.startswith("string")


def _is_int_dtype(dtype: Optional[str]) -> bool:
    d = str(dtype or "").lower()
    return d.startswith("int") or d.startswith("uint")


def _is_float_dtype(dtype: Optional[str]) -> bool:
    return str(dtype or "").lower().startswith("float")


class _Base:
    def __init__(self, dtypes: Optional[Dict[str, str]] = None, zero_division: str = "null"):
        self.dtypes = dict(dtypes or {})
        self.zero_division = zero_division
        self.helpers: List[str] = []
        self.prechecks: List[str] = []  # code checking divisors (zero_division='error')

    def need(self, name: str) -> None:
        if name not in self.helpers:
            self.helpers.append(name)

    def is_text(self, node: Node) -> bool:
        if isinstance(node, Lit):
            return isinstance(node.value, str)
        if isinstance(node, Col):
            return _is_str_dtype(self.dtypes.get(node.name))
        if isinstance(node, Func):
            return FUNCTIONS.get(node.name, (0, 0, ""))[2] == "str" or (
                node.name in ("coalesce", "if_else", "least", "greatest")
                and any(self.is_text(a) for a in node.args[(1 if node.name == "if_else" else 0):]))
        if isinstance(node, BinOp) and node.op == "+":
            return self.is_text(node.left) or self.is_text(node.right)
        return False


# ---------------------------------------------------------------------------
# pandas
# ---------------------------------------------------------------------------

class PandasPrinter(_Base):
    """Prints a pandas expression over the DataFrame variable ``df``."""

    def __init__(self, dtypes=None, zero_division="null", frame: str = "df"):
        super().__init__(dtypes, zero_division)
        self.frame = frame

    def literal(self, value: Any) -> str:
        if isinstance(value, _dt.datetime):
            return f"pd.Timestamp({value.isoformat()!r})"
        if isinstance(value, _dt.date):
            return f"pd.Timestamp({value.isoformat()!r})"
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return f"float({str(value)!r})"
        return repr(value)

    def print(self, n: Node) -> str:
        if isinstance(n, Col):
            return f"{self.frame}[{n.name!r}]"
        if isinstance(n, Lit):
            return self.literal(n.value)
        if isinstance(n, ListLit):
            return "[" + ", ".join(self.literal(v) for v in n.values) + "]"
        if isinstance(n, BinOp):
            a, b = self.print(n.left), self.print(n.right)
            helper = {"/": "db_div", "//": "db_floordiv", "%": "db_mod"}.get(n.op)
            if helper:
                self.need(helper)
                return f"{helper}({a}, {b}, {self.zero_division!r})"
            if n.op == "**":
                self.need("db_pow")
                return f"db_pow({a}, {b})"
            return f"({a} {n.op} {b})"
        if isinstance(n, Unary):
            if n.op == "not":
                self.need("db_not")
                return f"db_not({self.print(n.operand)})"
            return f"(-{self.print(n.operand)})"
        if isinstance(n, Cmp):
            self.need("db_cmp")
            return f"db_cmp({self.print(n.left)}, {n.op!r}, {self.print(n.right)})"
        if isinstance(n, BoolOp):
            helper = "db_and" if n.op == "and" else "db_or"
            self.need(helper)
            return f"{helper}(" + ", ".join(self.print(o) for o in n.operands) + ")"
        if isinstance(n, Func):
            self.need(f"db_{n.name}")
            return f"db_{n.name}(" + ", ".join(self.print(a) for a in n.args) + ")"
        raise TypeError(n)


# ---------------------------------------------------------------------------
# polars
# ---------------------------------------------------------------------------

class PolarsPrinter(_Base):
    """Prints a polars expression (``pl.Expr``)."""

    def literal(self, value: Any) -> str:
        if isinstance(value, _dt.datetime):
            return f"pl.lit(datetime.datetime.fromisoformat({value.isoformat()!r}))"
        if isinstance(value, _dt.date):
            return f"pl.lit(datetime.date.fromisoformat({value.isoformat()!r}))"
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return f"pl.lit(float({str(value)!r}))"
        return f"pl.lit({value!r})"

    def print(self, n: Node) -> str:
        if isinstance(n, Col):
            code = f"pl.col({n.name!r})"
            return code + ".fill_nan(None)" if _is_float_dtype(self.dtypes.get(n.name)) else code
        if isinstance(n, Lit):
            return self.literal(n.value)
        if isinstance(n, ListLit):
            return repr(list(n.values))
        if isinstance(n, BinOp):
            a, b = self.print(n.left), self.print(n.right)
            helper = {"/": "db_div", "//": "db_floordiv", "%": "db_mod"}.get(n.op)
            if helper:
                self.need(helper)
                if self.zero_division == "error":
                    self.prechecks.append(b)
                return f"{helper}({a}, {b}, {self.zero_division!r})"
            if n.op == "**":
                self.need("db_pow")
                return f"db_pow({a}, {b})"
            return f"({a} {n.op} {b})"
        if isinstance(n, Unary):
            if n.op == "not":
                self.need("db_not")
                return f"db_not({self.print(n.operand)})"
            return f"(-{self.print(n.operand)})"
        if isinstance(n, Cmp):
            self.need("db_cmp")
            return f"db_cmp({self.print(n.left)}, {n.op!r}, {self.print(n.right)})"
        if isinstance(n, BoolOp):
            helper = "db_and" if n.op == "and" else "db_or"
            self.need(helper)
            return f"{helper}(" + ", ".join(self.print(o) for o in n.operands) + ")"
        if isinstance(n, Func):
            self.need(f"db_{n.name}")
            args = []
            for i, a in enumerate(n.args):
                plain = (n.name == "clip" and i > 0 and isinstance(a, Lit)) or (
                    n.name in ("contains", "startswith", "endswith", "matches", "add_days",
                               "add_months", "round", "format_date") and i > 0)
                args.append(repr(a.value) if plain else self.print(a))
            return f"db_{n.name}(" + ", ".join(args) + ")"
        raise TypeError(n)


# ---------------------------------------------------------------------------
# R (dplyr)
# ---------------------------------------------------------------------------

R_HELPERS = {
    "db_bool": "db_bool <- function(x) dplyr::coalesce(as.logical(x), FALSE)",
    "db_div": (
        "db_div <- function(a, b) {\n"
        "  a <- as.numeric(a); b <- as.numeric(b)\n"
        "  dplyr::if_else(b == 0, NA_real_, a / b)\n"
        "}"
    ),
    "db_pow": (
        "db_pow <- function(a, b) {\n"
        "  a <- as.numeric(a); b <- as.numeric(b)\n"
        "  r <- suppressWarnings(a^b)\n"
        "  r[!is.na(a) & !is.na(b) & a < 0 & b != floor(b)] <- NA_real_\n"
        "  r\n"
        "}"
    ),
    "db_round": (
        "db_round <- function(x, n = 0) {\n"
        "  p <- 10^n; y <- as.numeric(x) * p; f <- floor(y); d <- y - f\n"
        "  r <- ifelse(d > 0.5, f + 1, ifelse(d < 0.5, f, ifelse(f %% 2 == 0, f, f + 1)))\n"
        "  r / p\n"
        "}"
    ),
    "db_guard": (
        "db_guard <- function(x, ok, fun) {\n"
        "  x <- as.numeric(x); r <- rep(NA_real_, length(x)); keep <- !is.na(x) & ok(x)\n"
        "  r[keep] <- fun(x[keep]); r\n"
        "}"
    ),
    "db_check_divisor": (
        "db_check_divisor <- function(b) {\n"
        "  if (any(as.numeric(b) == 0, na.rm = TRUE)) stop(\"division by zero in expression (zero_division='error')\")\n"
        "  invisible(TRUE)\n"
        "}"
    ),
}


def r_ident(name: str) -> str:
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", name or "") and name not in (
            "if", "else", "repeat", "while", "function", "for", "next", "break", "TRUE", "FALSE",
            "NULL", "Inf", "NaN", "NA", "in"):
        return name
    escaped = (name or "").replace("\\", "\\\\").replace("`", "\\`")
    return f"`{escaped}`"


def r_literal(value: Any) -> str:
    if value is None:
        return "NA"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, _dt.datetime):
        return f'as.POSIXct("{value.isoformat(sep=" ")}", tz = "UTC")'
    if isinstance(value, _dt.date):
        return f'as.Date("{value.isoformat()}")'
    if isinstance(value, int):
        return f"{value}" if abs(value) < 2 ** 31 else repr(float(value))
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Inf" if value > 0 else "-Inf"
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise PrintUnsupported(f"value {value!r} has no R literal")


class RPrinter(_Base):
    def bool_(self, code: str) -> str:
        self.need("db_bool")
        return f"db_bool({code})"

    def print(self, n: Node) -> str:
        if isinstance(n, Col):
            return r_ident(n.name)
        if isinstance(n, Lit):
            return r_literal(n.value)
        if isinstance(n, ListLit):
            return "c(" + ", ".join(r_literal(v) for v in n.values) + ")"
        if isinstance(n, BinOp):
            a, b = self.print(n.left), self.print(n.right)
            if n.op == "+" and (self.is_text(n.left) or self.is_text(n.right)):
                return f"str_c({a}, {b})"
            if n.op in ("/", "//", "%"):
                div = self.div(a, b)
                if n.op == "/":
                    return div
                if n.op == "//":
                    return f"floor({div})"
                return f"(as.numeric({a}) - as.numeric({b}) * floor({div}))"
            if n.op == "**":
                self.need("db_pow")
                return f"db_pow({a}, {b})"
            return f"({a} {n.op} {b})"
        if isinstance(n, Unary):
            if n.op == "not":
                return f"(!{self.bool_(self.print(n.operand))})"
            return f"(-{self.print(n.operand)})"
        if isinstance(n, Cmp):
            return self.bool_(f"{self.print(n.left)} {n.op} {self.print(n.right)}")
        if isinstance(n, BoolOp):
            joiner = " & " if n.op == "and" else " | "
            return "(" + joiner.join(self.bool_(self.print(o)) for o in n.operands) + ")"
        if isinstance(n, Func):
            return self.func(n)
        raise TypeError(n)

    def div(self, a: str, b: str) -> str:
        if self.zero_division == "null":
            self.need("db_div")
            return f"db_div({a}, {b})"
        if self.zero_division == "error":
            self.need("db_check_divisor")
            self.prechecks.append(f"db_check_divisor({b})")
        return f"(as.numeric({a}) / as.numeric({b}))"

    def guard(self, x: str, ok: str, fun: str) -> str:
        self.need("db_guard")
        return f"db_guard({x}, function(v) {ok}, {fun})"

    def func(self, n: Func) -> str:
        name = n.name
        args = [self.print(a) for a in n.args]
        a0 = args[0]
        simple = {"abs": "abs", "exp": "exp", "lower": "tolower", "upper": "toupper",
                  "strip": "str_trim", "length": "str_length", "coalesce": "coalesce",
                  "year": "year", "month": "month", "day": "day", "quarter": "quarter",
                  "concat": "str_c"}
        if name in simple:
            return f"{simple[name]}(" + ", ".join(args) + ")"
        if name == "ceil":
            return f"ceiling(as.numeric({a0}))"
        if name == "floor":
            return f"floor(as.numeric({a0}))"
        if name == "round":
            self.need("db_round")
            return f"db_round({a0}, {args[1] if len(args) > 1 else 0})"
        if name == "sqrt":
            return self.guard(a0, "v >= 0", "sqrt")
        if name == "log":
            return self.guard(a0, "v > 0", "log")
        if name == "log10":
            return self.guard(a0, "v > 0", "log10")
        if name == "power":
            self.need("db_pow")
            return f"db_pow({a0}, {args[1]})"
        if name in ("least", "greatest"):
            fn = "pmin" if name == "least" else "pmax"
            return f"{fn}(" + ", ".join(args) + ", na.rm = TRUE)"
        if name == "clip":
            x = f"as.numeric({a0})"
            lo, hi = n.args[1], n.args[2]
            if not (isinstance(lo, Lit) and lo.value is None):
                x = f"pmax({x}, {args[1]})"
            if not (isinstance(hi, Lit) and hi.value is None):
                x = f"pmin({x}, {args[2]})"
            return x
        if name == "is_null":
            return f"is.na({a0})"
        if name == "not_null":
            return f"!is.na({a0})"
        if name == "if_else":
            return f"if_else({self.bool_(a0)}, {args[1]}, {args[2]})"
        if name == "isin":
            return self.bool_(f"{a0} %in% {args[1]}")
        if name == "between":
            return self.bool_(f"{a0} >= {args[1]} & {a0} <= {args[2]}")
        if name == "contains":
            return self.bool_(f"str_detect({a0}, fixed({args[1]}))")
        if name == "startswith":
            return self.bool_(f"startsWith({a0}, {args[1]})")
        if name == "endswith":
            return self.bool_(f"endsWith({a0}, {args[1]})")
        if name == "matches":
            return self.bool_(f"str_detect({a0}, regex({args[1]}))")
        if name == "add_days":
            return f"({a0} + days({args[1]}))"
        if name == "add_months":
            return f"({a0} %m+% months({args[1]}))"
        if name == "month_end":
            return f"as.Date(rollforward(as.Date({a0})))"
        if name == "month_start":
            return f"floor_date(as.Date({a0}), \"month\")"
        if name == "days_between":
            return f"as.numeric(as.Date({args[1]}) - as.Date({a0}))"
        if name == "months_between":
            return f"((year({args[1]}) - year({a0})) * 12 + (month({args[1]}) - month({a0})))"
        if name == "format_date":
            return f"format({a0}, {args[1]})"
        raise PrintUnsupported(f"function {name}() has no R translation")


# ---------------------------------------------------------------------------
# T-SQL (SQL Server 2019+)
# ---------------------------------------------------------------------------

BIN = "COLLATE Latin1_General_100_BIN2"


def sql_ident(name: str) -> str:
    return "[" + str(name).replace("]", "]]") + "]"


def sql_string(value: str) -> str:
    return "N'" + value.replace("'", "''") + "'"


def sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, _dt.datetime):
        return f"CAST('{value.isoformat(sep=' ')}' AS DATETIME2)"
    if isinstance(value, _dt.date):
        return f"CAST('{value.isoformat()}' AS DATE)"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise PrintUnsupported("SQL Server has no NaN / infinity values")
        return f"CAST({value!r} AS FLOAT)"
    if isinstance(value, str):
        return sql_string(value)
    raise PrintUnsupported(f"value {value!r} has no SQL literal")


def _dotnet_format(fmt: str) -> str:
    """strftime -> .NET custom format (literal text quoted)."""
    from databroom.core.expr.functions import DATE_FORMAT_DIRECTIVES

    out = []
    literal = []
    i = 0
    while i < len(fmt):
        if fmt[i] == "%" and i + 1 < len(fmt):
            if literal:
                out.append("'" + "".join(literal).replace("'", "\'") + "'")
                literal = []
            token = DATE_FORMAT_DIRECTIVES[fmt[i + 1]]
            out.append("%" if token == "%" else token)
            i += 2
        else:
            literal.append(fmt[i])
            i += 1
    if literal:
        out.append("'" + "".join(literal).replace("'", "\'") + "'")
    return "".join(out)


class TsqlPrinter(_Base):
    """
    Prints T-SQL. Boolean expressions are printed as 0/1 integer expressions
    (two-valued logic); use :meth:`condition` for a WHERE / CASE predicate.
    """

    def __init__(self, dtypes=None, zero_division="null", qualifier: str = ""):
        super().__init__(dtypes, zero_division)
        self.qualifier = qualifier  # e.g. "t." to qualify column names

    def is_bool(self, n: Node) -> bool:
        from databroom.core.expr.parser import is_boolean
        return is_boolean(n)

    def condition(self, n: Node) -> str:
        """Predicate usable in WHERE / WHEN."""
        return f"({self.print(n)}) = 1" if self.is_bool(n) else f"({self.print(n)}) <> 0"

    def flag(self, predicate: str) -> str:
        return f"CASE WHEN {predicate} THEN 1 ELSE 0 END"

    def value(self, n: Node) -> str:
        """Printed for storing in a column (booleans as BIT)."""
        code = self.print(n)
        return f"CAST({code} AS BIT)" if self.is_bool(n) else code

    def numeric(self, n: Node) -> str:
        return f"CAST({self.print(n)} AS FLOAT)"

    def text_cmp(self, a: str, op: str, b: str) -> str:
        if op == "==":
            return f"{a} {BIN} = {b} AND LEN({a} + N'.') = LEN({b} + N'.')"
        if op == "!=":
            return f"NOT ({a} {BIN} = {b} AND LEN({a} + N'.') = LEN({b} + N'.'))"
        return f"{a} {BIN} {op} {b}"

    def print(self, n: Node) -> str:
        if isinstance(n, Col):
            return self.qualifier + sql_ident(n.name)
        if isinstance(n, Lit):
            return sql_literal(n.value)
        if isinstance(n, ListLit):
            return "(" + ", ".join(sql_literal(v) for v in n.values) + ")"
        if isinstance(n, BinOp):
            return self.binop(n)
        if isinstance(n, Unary):
            if n.op == "not":
                return f"(1 - {self.print(n.operand)})" if self.is_bool(n.operand) \
                    else self.flag(f"NOT (({self.print(n.operand)}) <> 0)")
            return f"(-{self.print(n.operand)})"
        if isinstance(n, Cmp):
            a, b = self.print(n.left), self.print(n.right)
            sql_op = {"==": "=", "!=": "<>"}.get(n.op, n.op)
            if self.is_text(n.left) or self.is_text(n.right):
                pred = self.text_cmp(a, n.op, b)
            else:
                if n.op == "!=":
                    # missing operand -> False (as in pandas): needs both sides present
                    pred = f"{a} <> {b}"
                else:
                    pred = f"{a} {sql_op} {b}"
            return self.flag(pred)
        if isinstance(n, BoolOp):
            parts = [self.print(o) if self.is_bool(o) else self.flag(f"({self.print(o)}) <> 0")
                     for o in n.operands]
            if n.op == "and":
                return self.flag(" AND ".join(f"{p} = 1" for p in parts))
            return self.flag(" OR ".join(f"{p} = 1" for p in parts))
        if isinstance(n, Func):
            return self.func(n)
        raise TypeError(n)

    def div_parts(self, n: BinOp):
        a, b = self.numeric(n.left), self.numeric(n.right)
        if self.zero_division == "inf":
            raise PrintUnsupported("SQL Server cannot represent infinity (zero_division='inf')")
        if self.zero_division == "error":
            self.prechecks.append(self.print(n.right))
            return f"({a} / {b})"
        return f"({a} / NULLIF({b}, 0))"

    def binop(self, n: BinOp) -> str:
        if n.op == "/":
            return self.div_parts(n)
        if n.op == "//":
            return f"FLOOR({self.div_parts(n)})"
        if n.op == "%":
            return f"({self.numeric(n.left)} - {self.numeric(n.right)} * FLOOR({self.div_parts(n)}))"
        a, b = self.print(n.left), self.print(n.right)
        if n.op == "**":
            return self.power(n.left, n.right)
        if n.op == "+" and (self.is_text(n.left) or self.is_text(n.right)):
            return f"({a} + {b})"
        if n.op in ("+", "-", "*") and self.is_int(n.left) and self.is_int(n.right):
            return f"(CAST({a} AS BIGINT) {n.op} {b})"
        return f"({a} {n.op} {b})"

    def is_int(self, n: Node) -> bool:
        if isinstance(n, Lit):
            return isinstance(n.value, int) and not isinstance(n.value, bool)
        if isinstance(n, Col):
            return _is_int_dtype(self.dtypes.get(n.name))
        return False

    def power(self, base: Node, exponent: Node) -> str:
        a, b = self.numeric(base), self.numeric(exponent)
        return f"(CASE WHEN {a} < 0 AND {b} <> FLOOR({b}) THEN NULL ELSE POWER({a}, {b}) END)"

    def func(self, n: Func) -> str:
        name = n.name
        args = [self.print(a) for a in n.args]
        a0 = args[0]
        if name == "abs":
            return f"ABS({a0})"
        if name == "ceil":
            return f"CEILING({self.numeric(n.args[0])})"
        if name == "floor":
            return f"FLOOR({self.numeric(n.args[0])})"
        if name == "round":
            digits = n.args[1].value if len(n.args) > 1 else 0
            y = f"({self.numeric(n.args[0])} * POWER(CAST(10 AS FLOAT), {digits}))"
            f = f"FLOOR({y})"
            even = f"({f} - 2 * FLOOR({f} / 2)) = 0"
            return (f"((CASE WHEN {y} - {f} > 0.5 THEN {f} + 1 WHEN {y} - {f} < 0.5 THEN {f} "
                    f"WHEN {even} THEN {f} ELSE {f} + 1 END) / POWER(CAST(10 AS FLOAT), {digits}))")
        if name == "sqrt":
            return f"(CASE WHEN {a0} >= 0 THEN SQRT({self.numeric(n.args[0])}) END)"
        if name == "exp":
            return f"EXP({self.numeric(n.args[0])})"
        if name == "log":
            return f"(CASE WHEN {a0} > 0 THEN LOG({self.numeric(n.args[0])}) END)"
        if name == "log10":
            return f"(CASE WHEN {a0} > 0 THEN LOG10({self.numeric(n.args[0])}) END)"
        if name == "power":
            return self.power(n.args[0], n.args[1])
        if name in ("least", "greatest"):
            agg = "MIN" if name == "least" else "MAX"
            values = ", ".join(f"({a})" for a in args)
            return f"(SELECT {agg}(v) FROM (VALUES {values}) AS db_v(v))"
        if name == "clip":
            x = self.numeric(n.args[0])
            lo, hi = n.args[1], n.args[2]
            if not (isinstance(lo, Lit) and lo.value is None):
                x = f"(CASE WHEN {x} < {args[1]} THEN {args[1]} ELSE {x} END)"
            if not (isinstance(hi, Lit) and hi.value is None):
                x = f"(CASE WHEN {x} > {args[2]} THEN {args[2]} ELSE {x} END)"
            return x
        if name == "coalesce":
            return "COALESCE(" + ", ".join(args) + ")"
        if name == "is_null":
            return self.flag(f"{a0} IS NULL")
        if name == "not_null":
            return self.flag(f"{a0} IS NOT NULL")
        if name == "if_else":
            cond = n.args[0]
            pred = f"{args[0]} = 1" if self.is_bool(cond) else f"({args[0]}) <> 0"
            return f"(CASE WHEN {pred} THEN {args[1]} ELSE {args[2]} END)"
        if name == "isin":
            text = self.is_text(n.args[0]) or any(isinstance(v, str) for v in n.args[1].values)
            if text:
                return self.flag(" OR ".join(self.text_cmp(a0, "==", sql_literal(v)) for v in n.args[1].values))
            return self.flag(f"{a0} IN {args[1]}")
        if name == "between":
            if self.is_text(n.args[0]):
                return self.flag(f"{a0} {BIN} >= {args[1]} AND {a0} {BIN} <= {args[2]}")
            return self.flag(f"{a0} >= {args[1]} AND {a0} <= {args[2]}")
        if name == "lower":
            return f"LOWER({a0})"
        if name == "upper":
            return f"UPPER({a0})"
        if name == "strip":
            return f"TRIM(CHAR(9) + CHAR(10) + CHAR(11) + CHAR(12) + CHAR(13) + CHAR(32) FROM {a0})"
        if name == "length":
            return f"(LEN({a0} + N'.') - 1)"
        if name == "contains":
            text = n.args[1].value
            if text == "":
                return self.flag(f"{a0} IS NOT NULL")
            return self.flag(f"CHARINDEX({args[1]}, {a0} {BIN}) > 0")
        if name == "startswith":
            if n.args[1].value == "":
                return self.flag(f"{a0} IS NOT NULL")
            return self.flag(f"CHARINDEX({args[1]}, {a0} {BIN}) = 1")
        if name == "endswith":
            if n.args[1].value == "":
                return self.flag(f"{a0} IS NOT NULL")
            return self.flag(f"CHARINDEX(REVERSE({args[1]}), REVERSE({a0}) {BIN}) = 1")
        if name == "matches":
            raise PrintUnsupported("regular expressions are not available in SQL Server 2019")
        if name == "concat":
            return "(" + " + ".join(args) + ")"
        if name in ("year", "month", "day"):
            return f"{name.upper()}({a0})"
        if name == "quarter":
            return f"DATEPART(quarter, {a0})"
        if name == "add_days":
            return f"DATEADD(day, {n.args[1].value}, {a0})"
        if name == "add_months":
            return f"DATEADD(month, {n.args[1].value}, {a0})"
        if name == "month_end":
            return f"CAST(EOMONTH({a0}) AS DATETIME2)"
        if name == "month_start":
            return f"CAST(DATEFROMPARTS(YEAR({a0}), MONTH({a0}), 1) AS DATETIME2)"
        if name == "days_between":
            return f"DATEDIFF(day, {a0}, {args[1]})"
        if name == "months_between":
            return f"DATEDIFF(month, {a0}, {args[1]})"
        if name == "format_date":
            return f"FORMAT({a0}, {sql_string(_dotnet_format(n.args[1].value))}, 'en-US')"
        raise PrintUnsupported(f"function {name}() has no SQL Server translation")


# ---------------------------------------------------------------------------
# Helper sources for generated pandas / polars scripts
# ---------------------------------------------------------------------------

def helper_sources(module, names: List[str]) -> str:
    """Source code of the requested db_* helpers (and the helpers they call)."""
    import inspect

    needed: List[str] = []
    pending = list(names)
    while pending:
        name = pending.pop(0)
        if name in needed or not hasattr(module, name):
            continue
        needed.append(name)
        source = inspect.getsource(getattr(module, name))
        for called in re.findall(r"\b(db_[a-z0-9_]+)\(", source):
            if called not in needed:
                pending.append(called)
    order = [name for name, _ in inspect.getmembers(module, inspect.isfunction) if name in needed]
    # keep definition order of the module
    import inspect as _inspect
    order.sort(key=lambda n: _inspect.getsourcelines(getattr(module, n))[1])
    return "\n\n\n".join(_inspect.getsource(getattr(module, n)).rstrip() for n in order)
