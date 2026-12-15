# databroom/core/backends/_text.py
"""
Pure-Python helpers shared by the pandas and polars backends.

Keeping name transformations here guarantees both engines produce exactly the
same column names.
"""

import re
import unicodedata
from typing import Any, Iterable, List

_NON_SNAKE_CHARS = re.compile(r"[^a-z0-9_]")
_WHITESPACE = re.compile(r"\s+")


def strip_accents(value: Any) -> Any:
    """Remove accents (and any other non-ASCII character) from a string."""
    if not isinstance(value, str):
        return value
    normalized = unicodedata.normalize("NFKD", value)
    return normalized.encode("ASCII", "ignore").decode("utf-8")


def snake_case_column(value: Any) -> Any:
    """Column-name snake_case: lowercase, spaces -> '_', drop anything outside [a-z0-9_]."""
    if not isinstance(value, str):
        return value
    return _NON_SNAKE_CHARS.sub("", value.lower().replace(" ", "_"))


def transform_column_names(names: Iterable[Any], remove_accents: bool, snake_case: bool) -> List[Any]:
    """Apply the clean_columns name transformations in the canonical order."""
    result = list(names)
    if remove_accents:
        result = [strip_accents(name) for name in result]
    if snake_case:
        result = [snake_case_column(name) for name in result]
    return result


def clean_text_value(value: Any, remove_accents: bool, snakecase: bool) -> Any:
    """Row-value text cleaning used by clean_rows (pandas path)."""
    if not isinstance(value, str):
        return value
    if remove_accents:
        value = strip_accents(value)
    if snakecase:
        value = _WHITESPACE.sub("_", value.lower().strip())
    return value


def coerce_columns_list(columns: Any) -> List[str]:
    """Normalize iterable of column names (or a comma-separated string) into a list of strings."""
    if columns is None:
        raise ValueError("Column list cannot be empty")

    if isinstance(columns, str):
        normalized = [col.strip() for col in columns.split(",") if col.strip()]
    else:
        try:
            iterable = list(columns)
        except TypeError as exc:
            raise ValueError("Columns parameter must be an iterable of strings") from exc

        normalized = []
        for col in iterable:
            value = str(col).strip()
            if value:
                normalized.append(value)

    if not normalized:
        raise ValueError("Column list cannot be empty")
    return normalized


def dedupe_names(names: List[str]) -> List[str]:
    """Make names unique by appending _1, _2, ... to repeated values."""
    seen = {}
    used = set(names)
    result = []
    for name in names:
        if name not in seen:
            seen[name] = 0
            result.append(name)
            continue
        counter = seen[name]
        candidate = name
        while candidate in used or candidate in result:
            counter += 1
            candidate = f"{name}_{counter}"
        seen[name] = counter
        result.append(candidate)
    return result
