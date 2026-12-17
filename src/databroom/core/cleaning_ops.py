# databroom/core/cleaning_ops.py
"""
Public cleaning operations.

Every function here works on both pandas and polars DataFrames: it validates the
input (shared validation, identical error messages for both engines) and then
dispatches to the engine-specific implementation in
``databroom.core.backends.pandas_ops`` / ``polars_ops``.

The pipeline auto-discovers the public functions *defined* in this module, so a
new operation needs: a pandas implementation, its polars mirror, and a
dispatcher here (see ADDING_CLEANING_OPERATIONS.md).
"""

from typing import List, Optional

from databroom.core import engine as _engine
from databroom.core.backends import pandas_ops as _pandas_ops
from databroom.core.backends import polars_ops as _polars_ops
from databroom.core.backends._text import coerce_columns_list as _coerce_columns_list


def _impl(df):
    """Validate the input and return the backend module for its engine."""
    _engine.ensure_dataframe(df)
    return _polars_ops if _engine.is_polars(df) else _pandas_ops


def _check_columns_exist(df, columns, action: str) -> List[str]:
    cols = _coerce_columns_list(columns)
    missing = [col for col in cols if col not in _engine.columns(df)]
    if missing:
        raise ValueError(f"Columns not found for {action}: {missing}")
    return cols


# ---------------------------------------------------------------------------
# Primitive operations (one implementation per engine)
# ---------------------------------------------------------------------------

def remove_empty_cols(df, threshold: float = 0.9):
    """Remove empty columns from a DataFrame based on a threshold of non-null values."""
    return _impl(df).remove_empty_cols(df, threshold=threshold)


def remove_empty_rows(df, threshold: float = 0.9):
    """Remove rows that are empty based on a threshold of non-null values."""
    return _impl(df).remove_empty_rows(df, threshold=threshold)


def clean_columns(df,
                  remove_empty: bool = True,
                  empty_threshold: float = 0.9,
                  snake_case: bool = True,
                  remove_accents: bool = True):
    """Comprehensive column cleaning with all operations enabled by default."""
    return _impl(df).clean_columns(df,
                                   remove_empty=remove_empty,
                                   empty_threshold=empty_threshold,
                                   snake_case=snake_case,
                                   remove_accents=remove_accents)


def clean_rows(df,
               remove_empty: bool = True,
               clean_text: bool = True,
               remove_accents: bool = True,
               snakecase: bool = True):
    """Comprehensive row cleaning with all operations enabled by default."""
    return _impl(df).clean_rows(df,
                                remove_empty=remove_empty,
                                clean_text=clean_text,
                                remove_accents=remove_accents,
                                snakecase=snakecase)


def rename_column(df, old: str, new: str):
    """Rename a column while validating the existing and target names."""
    backend = _impl(df)

    if not isinstance(old, str) or not old:
        raise ValueError("Parameter 'old' must be a non-empty string")
    if not isinstance(new, str) or not new:
        raise ValueError("Parameter 'new' must be a non-empty string")

    current = _engine.columns(df)
    if old not in current:
        raise ValueError(f"Column '{old}' does not exist in the DataFrame")
    if new != old and new in current:
        raise ValueError(f"Column '{new}' already exists; choose a unique name")

    return backend.rename_column(df, old=old, new=new)


def reorder_columns(df, columns: List[str]):
    """Reorder columns, keeping unspecified columns appended in their original order."""
    backend = _impl(df)
    cols = _check_columns_exist(df, columns, "reordering")
    return backend.reorder_columns(df, columns=cols)


def drop_columns(df, columns: List[str]):
    """Drop the specified columns."""
    backend = _impl(df)
    cols = _check_columns_exist(df, columns, "dropping")
    return backend.drop_columns(df, columns=cols)


def keep_columns(df, columns: List[str]):
    """Keep only the specified columns in the provided order."""
    backend = _impl(df)
    cols = _check_columns_exist(df, columns, "keeping")
    return backend.keep_columns(df, columns=cols)


def promote_headers(df, row_index: int = 0, drop_promoted_row: bool = True):
    """Promote a specific row to become the column headers."""
    backend = _impl(df)
    n_rows = _engine.shape(df)[0]
    if row_index < 0 or row_index >= n_rows:
        raise ValueError(f"row_index must be between 0 and {n_rows - 1}")
    return backend.promote_headers(df, row_index=row_index, drop_promoted_row=drop_promoted_row)


def remove_n_rows(df, n: int, last: bool = False):
    """Remove the first or last n rows."""
    backend = _impl(df)
    if n < 0:
        raise ValueError("n must be a non-negative integer")
    return backend.remove_n_rows(df, n=n, last=last)


# ---------------------------------------------------------------------------
# Composite and legacy operations (engine-agnostic compositions)
# ---------------------------------------------------------------------------

def clean_all(df):
    """Ultimate cleaning function - applies both column and row cleaning with all defaults."""
    return clean_rows(clean_columns(df))


def standardize_column_names(df):
    """Legacy function - Use clean_columns() instead."""
    return clean_columns(df, remove_empty=False, snake_case=True, remove_accents=False)


def normalize_column_names(df):
    """Legacy function - Use clean_columns() instead."""
    return clean_columns(df, remove_empty=False, snake_case=False, remove_accents=True)


def normalize_values(df):
    """Legacy function - Use clean_rows() instead."""
    return clean_rows(df, remove_empty=False, clean_text=True, remove_accents=True, snakecase=False)


def standardize_values(df, columns: Optional[List[str]] = None):
    """Legacy function - Use clean_rows() instead. ``columns`` limits the text cleaning to those columns."""
    if columns is None:
        return clean_rows(df, clean_text=True, remove_accents=True, snakecase=True)
    cols = _check_columns_exist(df, columns, "standardizing")
    result = clean_rows(df, remove_empty=True, clean_text=False)
    cleaned = clean_rows(keep_columns(result, cols), remove_empty=False, clean_text=True,
                         remove_accents=True, snakecase=True)
    return _engine.replace_columns(result, cleaned)


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
# The original operations keep their identifiers and parameters exactly as they
# were (pipelines saved by older versions must keep working). Catalog
# operations live in databroom.core.ops and are re-exported here so that
# ``getattr(cleaning_ops, name)`` works for every registered operation.

from databroom.core import registry as _registry  # noqa: E402

# Third value: row_local (see OperationSpec.row_local)
for _func, _category, _row_local in (
    (remove_empty_cols, "cleaning", False),
    (remove_empty_rows, "cleaning", True),
    (clean_columns, "structure", False),
    (clean_rows, "cleaning", True),
    (rename_column, "structure", True),
    (reorder_columns, "structure", True),
    (drop_columns, "selection", True),
    (keep_columns, "selection", True),
    (promote_headers, "structure", False),
    (remove_n_rows, "structure", False),
    (clean_all, "cleaning", False),
    (standardize_column_names, "structure", True),
    (normalize_column_names, "structure", True),
    (normalize_values, "cleaning", True),
    (standardize_values, "cleaning", True),
):
    _registry.register_legacy(_func, _category, row_local=_row_local)

from databroom.core import ops as _ops  # noqa: E402,F401  (registers catalog operations)

for _spec in _registry.all_operations(include_legacy=False):
    globals()[_spec.name] = _spec.func

LEGACY_OPERATIONS = tuple(s.name for s in _registry.all_operations() if s.legacy)
