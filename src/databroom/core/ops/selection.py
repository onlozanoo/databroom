# databroom/core/ops/selection.py
"""Selection: choose variables (columns) and observations (rows)."""

from databroom.core import engine as _engine
from databroom.core import expr
from databroom.core.backends import pandas_ops, polars_ops
from databroom.core.backends.common import select_by
from databroom.core.ops._common import check_categories, check_regex
from databroom.core.registry import OperationError, Param, operation


def _resolve_selection(df, columns=None, dtypes=None, pattern=None, mode="keep"):
    if not columns and not dtypes and pattern is None:
        raise OperationError("select_columns needs at least one of: columns, dtypes, pattern")
    names = _engine.columns(df)
    types = list(df.dtypes)
    selected = select_by(names, types, columns, dtypes, pattern)
    if mode == "keep" and not selected:
        raise OperationError("select_columns: the selection matches no column")
    return selected


@operation(
    category="selection",
    row_local=True,
    params=[
        Param("columns", "columns", default=None, help="Explicit columns (in this order)"),
        Param("dtypes", "list", default=None, validator=check_categories,
              help="Type categories: numeric, integer, float, text, boolean, datetime, category"),
        Param("pattern", "str", default=None, validator=check_regex,
              help="Regular expression on the column name"),
        Param("mode", choices=("keep", "drop"), default="keep",
              help="keep: keep only the selection; drop: remove it"),
    ],
    resolve=lambda df, **p: {"columns": _resolve_selection(df, **p)},
    example={"dtypes": ["numeric"], "mode": "keep"},
)
def select_columns(df, columns=None, dtypes=None, pattern=None, mode="keep"):
    """Select variables by name, type category or name pattern (keep or drop them)."""
    selected = _resolve_selection(df, columns, dtypes, pattern, mode)
    impl = polars_ops if _engine.is_polars(df) else pandas_ops
    if mode == "keep":
        return impl.keep_columns(df, selected)
    if not selected:
        return _engine.copy_df(df)
    return impl.drop_columns(df, selected)


@operation(
    category="selection",
    row_local=True,
    params=[
        Param("where", "condition", validator=expr.validate_condition,
              help="Condition: expression ('age >= 18 and region in [\"N\", \"S\"]') or DSL"),
        Param("keep", "bool", default=True, help="True: keep the rows that satisfy it; False: drop them"),
    ],
    example={"where": "amount > 0 and status in ['A', 'B']"},
)
def filter_rows(df, where, keep=True):
    """Keep (or drop) the observations that satisfy a condition. Missing values never satisfy it."""
    node = expr.parse_condition(where)
    expr.check_columns(node, df, what="filter_rows")
    return expr.filter_rows(df, node, keep=keep)
