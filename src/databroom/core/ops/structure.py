# databroom/core/ops/structure.py
"""Structure: renaming, ordering and row indexes."""

from databroom.core import engine as _engine
from databroom.core.ops._common import backend, check_new_names, mapping_of_strings, require_columns
from databroom.core.registry import OperationError, Param, operation


@operation(
    category="structure",
    row_local=True,
    params=[Param("mapping", "mapping", validator=lambda m: mapping_of_strings(m, "rename_columns"),
                  help="{current_name: new_name}")],
    example={"mapping": {"Cust ID": "customer_id", "Amt": "amount"}},
)
def rename_columns(df, mapping):
    """Rename several variables at once (the resulting names must be unique)."""
    require_columns(df, mapping, "rename_columns")
    final = [mapping.get(c, c) for c in _engine.columns(df)]
    dup = sorted({n for n in final if final.count(n) > 1})
    if dup:
        raise OperationError(f"rename_columns would create duplicated column names: {dup}")
    return backend(df, "table").rename_columns(df, mapping)


def _descending(by, descending):
    if isinstance(descending, bool):
        return [descending] * len(by)
    if isinstance(descending, list) and len(descending) == len(by) and all(isinstance(d, bool) for d in descending):
        return descending
    raise OperationError("descending must be true/false or a list with one boolean per 'by' column")


@operation(
    category="structure",
    params=[
        Param("by", "columns", help="Sort columns, in priority order"),
        Param("descending", "any", default=False, help="true/false or one value per column"),
        Param("nulls_last", "bool", default=True),
    ],
    example={"by": ["customer_id", "date"], "descending": [False, True]},
)
def sort_rows(df, by, descending=False, nulls_last=True):
    """Sort observations (stable: ties keep their previous order)."""
    return backend(df, "table").sort_rows(df, by, _descending(by, descending), nulls_last)


@operation(
    category="structure",
    row_local=True,
    params=[
        Param("name", "new_column", default="row_id"),
        Param("offset", "int", default=0),
    ],
    order_sensitive=True,
    example={"name": "row_id", "offset": 1},
)
def add_row_index(df, name="row_id", offset=0):
    """Add a sequential row number as the first column (the reset_index equivalent)."""
    check_new_names(_engine.columns(df), [name], "add_row_index")
    return backend(df, "table").add_row_index(df, name, offset)
