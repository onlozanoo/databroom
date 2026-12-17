# databroom/core/expr/nodes.py
"""Intermediate representation of expressions and conditions."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Any, Iterator, Tuple, Union


@dataclass(frozen=True)
class Col:
    name: str


@dataclass(frozen=True)
class Lit:
    value: Any  # int, float, str, bool, None, datetime.date, datetime.datetime


@dataclass(frozen=True)
class ListLit:
    values: Tuple[Any, ...]


@dataclass(frozen=True)
class BinOp:
    op: str  # + - * / // % **
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Unary:
    op: str  # - + not
    operand: "Node"


@dataclass(frozen=True)
class Cmp:
    op: str  # == != < <= > >=
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class BoolOp:
    op: str  # and / or
    operands: Tuple["Node", ...]


@dataclass(frozen=True)
class Func:
    name: str
    args: Tuple["Node", ...]


Node = Union[Col, Lit, ListLit, BinOp, Unary, Cmp, BoolOp, Func]


def walk(node: Node) -> Iterator[Node]:
    """Pre-order traversal."""
    yield node
    if isinstance(node, (BinOp, Cmp)):
        yield from walk(node.left)
        yield from walk(node.right)
    elif isinstance(node, Unary):
        yield from walk(node.operand)
    elif isinstance(node, BoolOp):
        for operand in node.operands:
            yield from walk(operand)
    elif isinstance(node, Func):
        for arg in node.args:
            yield from walk(arg)


def columns_used(node: Node):
    """Column names referenced by an expression, in order of appearance."""
    seen = []
    for item in walk(node):
        if isinstance(item, Col) and item.name not in seen:
            seen.append(item.name)
    return seen


def is_date_literal(value: Any) -> bool:
    return isinstance(value, (_dt.date, _dt.datetime))
