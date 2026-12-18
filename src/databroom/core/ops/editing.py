# databroom/core/ops/editing.py
"""
Editing: manual changes to individual cells.

``edit_cells`` records each change as ``{row, column, old, new}``. The row is a
position (0-based) in the data the step receives, and ``old`` is the value the
cell held when the change was made. When the step runs again and the cell no
longer holds ``old`` (an earlier step was changed, the source file changed),
the step stops with an error instead of changing the wrong cell.

Values are JSON scalars and keep the column type: numbers for numeric
columns, true / false for boolean columns, ISO text for date columns and text
for text columns. ``None`` empties the cell.

Interfaces use two helpers: :func:`cell_value` reads the exact value of a cell
(to record ``old``) and :func:`parse_cell_text` turns what the user typed or
pasted into a value of the column type (:func:`cell_parser` does the same for
many values of one column; its ``category`` attribute is the column type).
"""

import datetime as _dt
import math
from typing import Any, Callable, Dict, List

from databroom.core import engine as _engine
from databroom.core.backends.common import parse_bool_text
from databroom.core.ops._common import backend, column_category, column_dtype, require_columns
from databroom.core.registry import OperationError, Param, operation

_KEYS = ("row", "column", "old", "new")


def _is_date_only(df, column: str) -> bool:
    """polars Date columns hold dates without time."""
    return _engine.is_polars(df) and str(column_dtype(df, column)).lower() == "date"


def _has_time_zone(df, column: str) -> bool:
    dtype = column_dtype(df, column)
    return getattr(dtype, "tz", None) is not None or getattr(dtype, "time_zone", None) is not None


# ---------------------------------------------------------------------------
# Helpers for interfaces
# ---------------------------------------------------------------------------

def _iso(value) -> str:
    if isinstance(value, _dt.datetime):
        if value.time() == _dt.time(0) and value.tzinfo is None:
            return value.date().isoformat()
        return value.isoformat()
    return value.isoformat()


def cell_value(df, row: int, column: str) -> Any:
    """Exact value of one cell as a JSON scalar (``None`` for missing values, ISO text for dates)."""
    require_columns(df, [column], "cell_value")
    rows = _engine.shape(df)[0]
    if not 0 <= row < rows:
        raise OperationError(f"Row {row} does not exist (the data has {rows} rows)")
    if _engine.is_polars(df):
        value = df.get_column(column)[row]
    else:
        import pandas as pd

        value = df[column].iat[row]
        if value is pd.NaT:
            value = None
        elif isinstance(value, pd.Timestamp):
            value = value.to_pydatetime()
        elif pd.api.types.is_scalar(value) and pd.isna(value):
            value = None
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (_dt.date, _dt.datetime)):
        return _iso(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def parse_cell_text(df, column: str, text: str) -> Any:
    """
    Value of the type of ``column`` from text typed or pasted by the user.

    Empty text (or only spaces) empties the cell. Numbers use a dot as the
    decimal separator; booleans accept true/false, yes/no, 1/0; dates use ISO
    format (YYYY-MM-DD, optionally with time). Raises OperationError with a
    message for the user when the text does not fit the column type.
    """
    return cell_parser(df, column)(text)


def cell_parser(df, column: str) -> Callable[[str], Any]:
    """:func:`parse_cell_text` for many values of one column (the column type is read once)."""
    require_columns(df, [column], "parse_cell_text")
    category = column_category(df, column)
    date_only = _is_date_only(df, column)

    def parse(text: str) -> Any:
        if not isinstance(text, str):
            raise OperationError("Expected text")
        stripped = text.strip()
        if stripped == "":
            return None
        if category == "integer":
            return _parse_integer(text, stripped)
        if category == "float":
            return _parse_float(text, stripped)
        if category == "boolean":
            value = parse_bool_text(stripped)
            if value is None:
                raise OperationError(f"'{text}' is not true or false")
            return value
        if category == "datetime":
            return _parse_date(text, stripped, column, date_only)
        return text

    parse.category = category
    return parse


def _parse_integer(text: str, stripped: str) -> int:
    try:
        number = float(stripped) if any(c in stripped for c in ".eE") else int(stripped)
    except ValueError:
        raise OperationError(f"'{text}' is not a whole number") from None
    if isinstance(number, float):
        if not math.isfinite(number) or number != int(number):
            raise OperationError(f"'{text}' is not a whole number")
        number = int(number)
    return number


def _parse_float(text: str, stripped: str) -> Any:
    try:
        number = float(stripped)
    except ValueError:
        hint = " (use a dot as the decimal separator)" if "," in stripped else ""
        raise OperationError(f"'{text}' is not a number{hint}") from None
    if math.isnan(number):
        return None
    if math.isinf(number):
        raise OperationError(f"'{text}' is not a finite number")
    return number


def _parse_date(text: str, stripped: str, column: str, date_only: bool) -> str:
    from databroom.core.expr.parser import parse_date_literal

    try:
        value = parse_date_literal(stripped.replace(" ", "T", 1) if len(stripped) > 10 else stripped)
    except ValueError:
        raise OperationError(f"'{text}' is not a date (use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS)") from None
    if isinstance(value, _dt.datetime) and value.tzinfo is not None:
        raise OperationError(f"'{text}' has a time zone; dates are written without one")
    if date_only and isinstance(value, _dt.datetime) and value.time() != _dt.time(0):
        raise OperationError(f"Column '{column}' holds dates without time")
    return _iso(value)


# ---------------------------------------------------------------------------
# edit_cells
# ---------------------------------------------------------------------------

def _scalar(value: Any, what: str) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if math.isinf(value):
            raise ValueError(f"{what} must be a finite number")
        return value
    raise ValueError(f"{what} must be a number, text, true/false or null, got {value!r}")


def _normalize_edits(value: List[Any]) -> List[Dict[str, Any]]:
    if not value:
        raise ValueError("edits cannot be empty")
    result = []
    seen = set()
    for i, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != set(_KEYS):
            raise ValueError(f"edit {i} must be an object with the keys row, column, old and new")
        row, column = item["row"], item["column"]
        if not isinstance(row, int) or isinstance(row, bool) or row < 0:
            raise ValueError(f"edit {i}: row must be a position >= 0")
        if not isinstance(column, str) or not column:
            raise ValueError(f"edit {i}: column must be a column name")
        if (row, column) in seen:
            raise ValueError(f"edit {i}: the cell (row {row}, column '{column}') is edited twice")
        seen.add((row, column))
        result.append({"row": row, "column": column, "old": _scalar(item["old"], f"edit {i}: old"),
                       "new": _scalar(item["new"], f"edit {i}: new")})
    return result


def _check_value(df, column: str, category: str, value: Any, what: str) -> Any:
    """Value converted to the column type (dates stay ISO text); OperationError when it does not fit."""
    if value is None:
        return None
    if category == "integer":
        if isinstance(value, float) and value == int(value):
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int):
            raise OperationError(f"{what}: {value!r} is not a whole number (column '{column}' is integer)")
        return value
    if category == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise OperationError(f"{what}: {value!r} is not a number (column '{column}' is numeric)")
        return float(value)
    if category == "boolean":
        if not isinstance(value, bool):
            raise OperationError(f"{what}: {value!r} is not true or false (column '{column}' is boolean)")
        return value
    if category == "datetime":
        if not isinstance(value, str):
            raise OperationError(f"{what}: {value!r} is not an ISO date (column '{column}' holds dates)")
        try:
            from databroom.core.expr.parser import parse_date_literal
            parsed = parse_date_literal(value)
        except ValueError:
            raise OperationError(f"{what}: {value!r} is not an ISO date (column '{column}' holds dates)") from None
        if isinstance(parsed, _dt.datetime) and parsed.tzinfo is not None:
            raise OperationError(f"{what}: {value!r} has a time zone; write dates without one")
        if _is_date_only(df, column) and isinstance(parsed, _dt.datetime) and parsed.time() != _dt.time(0):
            raise OperationError(f"{what}: column '{column}' holds dates without time")
        return _iso(parsed)
    if category in ("text", "category"):
        if not isinstance(value, str):
            raise OperationError(f"{what}: {value!r} is not text (column '{column}' is text)")
        return value
    return value  # mixed columns (pandas object columns with text and other values)


@operation(
    category="cleaning",
    params=[
        Param("edits", "list", validator=_normalize_edits,
              help="Changes [{row, column, old, new}]: row is a 0-based position, old the value the cell must "
                   "hold, new the value to write (null empties the cell)",
              ui={"item_fields": ["row", "column", "old", "new"]}),
    ],
    order_sensitive=True,
    example={"edits": [{"row": 2, "column": "balance", "old": None, "new": 1800.0}]},
)
def edit_cells(df, edits):
    """Change individual cells by hand (each change checks the value it replaces)."""
    require_columns(df, sorted({e["column"] for e in edits}), "edit_cells")
    rows = _engine.shape(df)[0]
    normalized = []
    categories = {}
    for e in edits:
        column = e["column"]
        if column not in categories:
            if _has_time_zone(df, column):
                raise OperationError(f"edit_cells does not support columns with a time zone ('{column}')")
            categories[column] = column_category(df, column)
        if e["row"] >= rows:
            raise OperationError(f"edit_cells: row {e['row']} does not exist (the data has {rows} rows)")
        where = f"edit_cells (row {e['row']}, column '{column}')"
        normalized.append({
            "row": e["row"], "column": column,
            "old": _check_value(df, column, categories[column], e["old"], where),
            "new": _check_value(df, column, categories[column], e["new"], where),
        })
    return backend(df, "table").edit_cells(df, normalized)
