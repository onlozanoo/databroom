# databroom/core/expr/parser.py
"""
Safe parsing of expressions and conditions.

Expressions are parsed with :func:`ast.parse` in ``eval`` mode and then
converted node by node into the IR. Only an explicit whitelist of syntax is
accepted (names, literals, arithmetic, comparisons, boolean logic, calls to
whitelisted functions). Attribute access, subscripts, lambdas,
comprehensions, keyword arguments and every other construct are rejected, so
nothing is ever evaluated with ``eval`` / ``exec``.

Column references:

- a bare name: ``amount * rate``
- backticks for any other name: ```Monto total` * 2``
- ``col("Monto total")``

Conditions can also be given as a structured DSL (used by the GUI and handy
in JSON):

- ``{"column": "age", "op": ">=", "value": 18}``
- ``{"column": "end", "op": ">=", "value_column": "start"}``
- ``{"all": [cond, ...]}``, ``{"any": [cond, ...]}``, ``{"not": cond}``
- a list of conditions means ``all``.

DSL operators: ``== != > >= < <= in not_in between is_null not_null contains
startswith endswith matches``.
"""

from __future__ import annotations

import ast
import datetime as _dt
import re
from typing import Any, Dict, List, Tuple, Union

from databroom.core.expr.functions import FUNCTIONS, INT_LITERAL_ARGS
from databroom.core.expr.nodes import BinOp, BoolOp, Cmp, Col, Func, ListLit, Lit, Node, Unary, walk

MAX_LENGTH = 5000
MAX_NODES = 2000
MAX_DEPTH = 60

_BACKTICK = re.compile(r"`((?:[^`\\]|\\.)*)`")

_BINOPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//",
           ast.Mod: "%", ast.Pow: "**"}
_CMPOPS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}


class ExpressionError(ValueError):
    """Invalid or unsafe expression."""


# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------

def parse_expression(text: str) -> Node:
    """Parse an expression string into the IR (raises ExpressionError)."""
    if not isinstance(text, str):
        raise ExpressionError("An expression must be a string")
    if not text.strip():
        raise ExpressionError("The expression is empty")
    if len(text) > MAX_LENGTH:
        raise ExpressionError(f"The expression is too long (max {MAX_LENGTH} characters)")

    placeholders: Dict[str, str] = {}

    def replace(match):
        key = f"_bq{len(placeholders)}_"
        placeholders[key] = match.group(1).replace("\\`", "`").replace("\\\\", "\\")
        return key

    source = _BACKTICK.sub(replace, text)
    if "`" in source:
        raise ExpressionError("Unbalanced backtick in the expression")
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"Syntax error in expression {text!r}: {exc.msg}") from None

    count = sum(1 for _ in ast.walk(tree))
    if count > MAX_NODES:
        raise ExpressionError("The expression is too complex")
    node = _Converter(placeholders, text).convert(tree.body, 0)
    _check_types(node)
    return node


class _Converter:
    def __init__(self, placeholders: Dict[str, str], text: str):
        self.placeholders = placeholders
        self.text = text

    def fail(self, what: str):
        raise ExpressionError(f"{what} is not allowed in expressions ({self.text!r})")

    def convert(self, node: ast.AST, depth: int) -> Node:
        if depth > MAX_DEPTH:
            raise ExpressionError("The expression is nested too deeply")
        d = depth + 1

        if isinstance(node, ast.Constant):
            if node.value is None or isinstance(node.value, (bool, int, float, str)):
                return Lit(node.value)
            self.fail(f"Literal {node.value!r}")
        if isinstance(node, ast.Name):
            if node.id.startswith("__"):
                self.fail(f"Name '{node.id}'")
            return Col(self.placeholders.get(node.id, node.id))
        if isinstance(node, (ast.List, ast.Tuple)):
            values = []
            for elt in node.elts:
                item = self.convert(elt, d)
                if isinstance(item, Unary) and item.op == "-" and isinstance(item.operand, Lit):
                    item = Lit(-item.operand.value)
                if not isinstance(item, Lit):
                    raise ExpressionError("Lists may only contain literal values")
                values.append(item.value)
            return ListLit(tuple(values))
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.BitAnd):
                return BoolOp("and", (self.convert(node.left, d), self.convert(node.right, d)))
            if isinstance(node.op, ast.BitOr):
                return BoolOp("or", (self.convert(node.left, d), self.convert(node.right, d)))
            op = _BINOPS.get(type(node.op))
            if op is None:
                self.fail(f"Operator {type(node.op).__name__}")
            return BinOp(op, self.convert(node.left, d), self.convert(node.right, d))
        if isinstance(node, ast.UnaryOp):
            operand = self.convert(node.operand, d)
            if isinstance(node.op, (ast.Not, ast.Invert)):
                return Unary("not", operand)
            if isinstance(node.op, ast.USub):
                if isinstance(operand, Lit) and isinstance(operand.value, (int, float)) \
                        and not isinstance(operand.value, bool):
                    return Lit(-operand.value)
                return Unary("-", operand)
            if isinstance(node.op, ast.UAdd):
                return operand
            self.fail(f"Operator {type(node.op).__name__}")
        if isinstance(node, ast.BoolOp):
            op = "and" if isinstance(node.op, ast.And) else "or"
            return BoolOp(op, tuple(self.convert(v, d) for v in node.values))
        if isinstance(node, ast.Compare):
            return self.compare(node, d)
        if isinstance(node, ast.IfExp):
            return Func("if_else", (self.convert(node.test, d), self.convert(node.body, d),
                                    self.convert(node.orelse, d)))
        if isinstance(node, ast.Call):
            return self.call(node, d)
        self.fail(type(node).__name__)

    def compare(self, node: ast.Compare, d: int) -> Node:
        parts = []
        left = self.convert(node.left, d)
        for op, comparator in zip(node.ops, node.comparators):
            right = self.convert(comparator, d)
            if isinstance(op, (ast.In, ast.NotIn)):
                if not isinstance(right, ListLit):
                    raise ExpressionError("'in' requires a literal list, e.g. x in ['a', 'b']")
                part = Func("isin", (left, right))
                if isinstance(op, ast.NotIn):
                    part = Unary("not", part)
            elif isinstance(op, (ast.Is, ast.IsNot)):
                if not (isinstance(right, Lit) and right.value is None):
                    raise ExpressionError("'is' can only be used as 'x is None' / 'x is not None'")
                part = Func("is_null" if isinstance(op, ast.Is) else "not_null", (left,))
            else:
                cmp_op = _CMPOPS.get(type(op))
                if cmp_op is None:
                    self.fail(f"Comparison {type(op).__name__}")
                if isinstance(right, Lit) and right.value is None or isinstance(left, Lit) and left.value is None:
                    raise ExpressionError("Compare with None using is_null(x) / not_null(x)")
                part = Cmp(cmp_op, left, right)
            parts.append(part)
            left = right
        return parts[0] if len(parts) == 1 else BoolOp("and", tuple(parts))

    def call(self, node: ast.Call, d: int) -> Node:
        if not isinstance(node.func, ast.Name):
            self.fail("Calling attributes or expressions")
        name = node.func.id
        if node.keywords:
            self.fail(f"Keyword arguments in {name}()")
        if any(isinstance(a, ast.Starred) for a in node.args):
            self.fail("Argument unpacking")
        args = [self.convert(a, d) for a in node.args]

        if name == "col":
            if len(args) != 1 or not isinstance(args[0], Lit) or not isinstance(args[0].value, str):
                raise ExpressionError('col() takes one column name: col("Column name")')
            return Col(args[0].value)
        if name == "date":
            if len(args) != 1 or not isinstance(args[0], Lit) or not isinstance(args[0].value, str):
                raise ExpressionError('date() takes one ISO date string: date("2024-01-31")')
            return Lit(parse_date_literal(args[0].value))
        if name not in FUNCTIONS:
            raise ExpressionError(
                f"Unknown function '{name}'. Available: {', '.join(sorted(FUNCTIONS))}, col, date"
            )
        lo, hi, _, _ = FUNCTIONS[name]
        if len(args) < lo or (hi is not None and len(args) > hi):
            expected = f"{lo}" if lo == hi else f"{lo}+" if hi is None else f"{lo}-{hi}"
            raise ExpressionError(f"{name}() takes {expected} argument(s), got {len(args)}")
        if name in INT_LITERAL_ARGS and len(args) > INT_LITERAL_ARGS[name]:
            arg = args[INT_LITERAL_ARGS[name]]
            if not (isinstance(arg, Lit) and isinstance(arg.value, int) and not isinstance(arg.value, bool)):
                raise ExpressionError(f"The last argument of {name}() must be an integer literal")
        if name == "isin" and not isinstance(args[1], ListLit):
            raise ExpressionError("isin() requires a literal list: isin(x, ['a', 'b'])")
        if name == "isin" and any(v is None for v in args[1].values):
            raise ExpressionError("isin() lists cannot contain None; combine with is_null(x)")
        if name in ("contains", "startswith", "endswith", "matches", "format_date"):
            if not (isinstance(args[1], Lit) and isinstance(args[1].value, str)):
                raise ExpressionError(f"The second argument of {name}() must be a text literal")
            if name == "format_date":
                from databroom.core.expr.functions import check_date_format
                try:
                    check_date_format(args[1].value)
                except ValueError as exc:
                    raise ExpressionError(str(exc)) from None
            if name == "matches":
                try:
                    re.compile(args[1].value)
                except re.error as exc:
                    raise ExpressionError(f"Invalid regular expression {args[1].value!r}: {exc}") from None
        return Func(name, tuple(args))


def parse_date_literal(value: str):
    try:
        if len(value.strip()) <= 10:
            return _dt.date.fromisoformat(value.strip())
        return _dt.datetime.fromisoformat(value.strip())
    except ValueError:
        raise ExpressionError(f"Invalid date literal {value!r}; use ISO format YYYY-MM-DD") from None


def _check_types(node: Node) -> None:
    """Reject lists outside isin()."""
    for item in walk(node):
        for child in _children(item):
            if isinstance(child, ListLit) and not (isinstance(item, Func) and item.name == "isin"):
                raise ExpressionError("Lists are only allowed in 'x in [...]' / isin()")
    if isinstance(node, ListLit):
        raise ExpressionError("An expression cannot be a bare list")


def _children(node: Node):
    if isinstance(node, (BinOp, Cmp)):
        return (node.left, node.right)
    if isinstance(node, Unary):
        return (node.operand,)
    if isinstance(node, BoolOp):
        return node.operands
    if isinstance(node, Func):
        return node.args
    return ()


# ---------------------------------------------------------------------------
# Condition DSL
# ---------------------------------------------------------------------------

DSL_OPERATORS = ("==", "!=", ">", ">=", "<", "<=", "in", "not_in", "between", "is_null", "not_null",
                 "contains", "startswith", "endswith", "matches")

_DSL_ALIASES = {"=": "==", "eq": "==", "ne": "!=", "gt": ">", "ge": ">=", "lt": "<", "le": "<=",
                "isin": "in", "notin": "not_in", "not in": "not_in", "isna": "is_null",
                "isnull": "is_null", "notna": "not_null", "notnull": "not_null", "regex": "matches"}


def _dsl_value(value: Any) -> Node:
    if isinstance(value, dict) and set(value) == {"date"}:
        return Lit(parse_date_literal(value["date"]))
    if isinstance(value, dict) and set(value) == {"column"}:
        return Col(value["column"])
    if value is None or isinstance(value, (bool, int, float, str)):
        return Lit(value)
    raise ExpressionError(f"Unsupported condition value {value!r}")


def parse_condition(condition: Union[str, Dict[str, Any], List[Any]]) -> Node:
    """Parse a condition given as an expression string or as the DSL."""
    if isinstance(condition, str):
        return parse_expression(condition)
    if isinstance(condition, list):
        if not condition:
            raise ExpressionError("An empty list of conditions is not a condition")
        parts = tuple(parse_condition(c) for c in condition)
        return parts[0] if len(parts) == 1 else BoolOp("and", parts)
    if not isinstance(condition, dict):
        raise ExpressionError(f"A condition must be a string, an object or a list, got {condition!r}")

    if "all" in condition or "any" in condition:
        key = "all" if "all" in condition else "any"
        items = condition[key]
        if not isinstance(items, list) or not items:
            raise ExpressionError(f"'{key}' requires a non-empty list of conditions")
        parts = tuple(parse_condition(c) for c in items)
        return parts[0] if len(parts) == 1 else BoolOp("and" if key == "all" else "or", parts)
    if "not" in condition:
        return Unary("not", parse_condition(condition["not"]))
    if "expr" in condition:
        return parse_expression(condition["expr"])

    if "column" not in condition or "op" not in condition:
        raise ExpressionError(f"A condition needs 'column' and 'op' (or all/any/not/expr): {condition!r}")
    column = Col(str(condition["column"]))
    op = str(condition["op"]).strip().lower()
    op = _DSL_ALIASES.get(op, op)
    if op not in DSL_OPERATORS:
        raise ExpressionError(f"Unknown condition operator '{condition['op']}'. Use one of {DSL_OPERATORS}")

    if op in ("is_null", "not_null"):
        return Func(op, (column,))
    if "value_column" in condition:
        other: Node = Col(str(condition["value_column"]))
        if op not in ("==", "!=", ">", ">=", "<", "<="):
            raise ExpressionError(f"'value_column' can only be used with comparison operators, not '{op}'")
        return Cmp(op, column, other)
    if "value" not in condition:
        raise ExpressionError(f"Condition on '{condition['column']}' with op '{op}' needs a 'value'")
    value = condition["value"]

    if op in ("in", "not_in"):
        if not isinstance(value, list) or not value:
            raise ExpressionError(f"'{op}' needs a non-empty list as value")
        if any(v is None for v in value):
            raise ExpressionError("'in' lists cannot contain null; combine with is_null")
        node = Func("isin", (column, ListLit(tuple(value))))
        return node if op == "in" else Unary("not", node)
    if op == "between":
        if not isinstance(value, list) or len(value) != 2:
            raise ExpressionError("'between' needs a value [low, high]")
        return Func("between", (column, _dsl_value(value[0]), _dsl_value(value[1])))
    if op in ("contains", "startswith", "endswith", "matches"):
        if not isinstance(value, str):
            raise ExpressionError(f"'{op}' needs a text value")
        if op == "matches":
            try:
                re.compile(value)
            except re.error as exc:
                raise ExpressionError(f"Invalid regular expression {value!r}: {exc}") from None
        return Func(op, (column, Lit(value)))
    if value is None:
        raise ExpressionError("Compare with null using the is_null / not_null operators")
    return Cmp(op, column, _dsl_value(value))


def is_boolean(node: Node) -> bool:
    """True when the expression yields a (two-valued) boolean."""
    from databroom.core.expr.functions import BOOL_FUNCTIONS

    if isinstance(node, (Cmp, BoolOp)):
        return True
    if isinstance(node, Unary) and node.op == "not":
        return True
    if isinstance(node, Func) and node.name in BOOL_FUNCTIONS:
        return True
    if isinstance(node, Lit) and isinstance(node.value, bool):
        return True
    return False


def split_columns(node: Node, available) -> Tuple[List[str], List[str]]:
    """(used columns that exist, used columns that are missing)."""
    from databroom.core.expr.nodes import columns_used

    used = columns_used(node)
    missing = [c for c in used if c not in available]
    return used, missing
