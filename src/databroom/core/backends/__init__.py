# databroom/core/backends/__init__.py
"""
Engine-specific implementations of the cleaning operations.

Every public function in ``pandas_ops`` must have a mirror with the same name and
signature in ``polars_ops`` (enforced by tests/core/test_backend_parity.py).
``databroom.core.cleaning_ops`` dispatches to the right module based on the
DataFrame type.
"""

from databroom.core.backends import pandas_ops, polars_ops

PRIMITIVE_OPERATIONS = (
    "remove_empty_cols",
    "remove_empty_rows",
    "clean_columns",
    "clean_rows",
    "rename_column",
    "reorder_columns",
    "drop_columns",
    "keep_columns",
    "promote_headers",
    "remove_n_rows",
)

__all__ = ["pandas_ops", "polars_ops", "PRIMITIVE_OPERATIONS"]
