# databroom/core/expr/unparse.py
"""IR -> expression text (inverse of the parser). Used by presets that build expressions."""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from databroom.core.expr.nodes import BinOp, BoolOp, Cmp, Col, Func, ListLit, Lit, Node, Unary

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_KEYWORDS = {"and", "or", "not", "in", "is", "if", "else", "True", "False", "None", "lambda", "for",
             "while", "def", "class", "return", "import", "from", "as", "with", "pass", "yield",
             "global", "nonlocal", "del", "try", "except", "finally", "raise", "assert", "break",
             "continue", "elif", "async", "await"}


def quote_column(name: str) -> str:
    """Column reference usable in an expression."""
    if _IDENT.match(name) and name not in _KEYWORDS and not name.startswith("__"):
        return name
    return "`" + name.replace("\\", "\\\\").replace("`", "\\`") + "`"


def literal_text(value: Any) -> str:
    if isinstance(value, _dt.datetime):
        return f"date({value.isoformat(sep=' ')!r})"
    if isinstance(value, _dt.date):
        return f"date({value.isoformat()!r})"
    if isinstance(value, float) and value != value:
        raise ValueError("NaN cannot be used as a literal")
    return repr(value)


def value_text(value: Any) -> str:
    """JSON parameter value -> expression text ({"column": x} / {"expr": ...} / literal)."""
    if isinstance(value, dict):
        if set(value) == {"column"}:
            return quote_column(str(value["column"]))
        if set(value) == {"expr"}:
            return f"({value['expr']})"
        if set(value) == {"date"}:
            return f"date({value['date']!r})"
        raise ValueError(f"Unsupported value {value!r}: use a literal, {{'column': ...}} or {{'expr': ...}}")
    if isinstance(value, (list, tuple)):
        raise ValueError(f"Unsupported value {value!r}: lists are not values")
    return literal_text(value)


def to_text(node: Node) -> str:
    if isinstance(node, Col):
        return quote_column(node.name)
    if isinstance(node, Lit):
        return literal_text(node.value)
    if isinstance(node, ListLit):
        return "[" + ", ".join(literal_text(v) for v in node.values) + "]"
    if isinstance(node, BinOp):
        return f"({to_text(node.left)} {node.op} {to_text(node.right)})"
    if isinstance(node, Unary):
        if node.op == "not":
            return f"(not {to_text(node.operand)})"
        return f"(-{to_text(node.operand)})"
    if isinstance(node, Cmp):
        return f"({to_text(node.left)} {node.op} {to_text(node.right)})"
    if isinstance(node, BoolOp):
        return "(" + f" {node.op} ".join(to_text(o) for o in node.operands) + ")"
    if isinstance(node, Func):
        return f"{node.name}(" + ", ".join(to_text(a) for a in node.args) + ")"
    raise TypeError(node)


def condition_text(condition) -> str:
    """Condition (string or DSL) -> expression text."""
    from databroom.core.expr.parser import parse_condition

    if isinstance(condition, str):
        parse_condition(condition)
        return f"({condition})"
    return to_text(parse_condition(condition))
