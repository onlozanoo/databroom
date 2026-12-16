"""
Helpers to run generated T-SQL against a real SQL Server in tests.

Set ``DATABROOM_MSSQL`` to an ODBC connection string (or just a server name,
e.g. ``(localdb)\\MSSQLLocalDB``) to enable these tests; they only use
temporary ``#`` tables.
"""

import math
import os

import pandas as pd
import pytest


def mssql_connection():
    target = os.environ.get("DATABROOM_MSSQL")
    if not target:
        pytest.skip("DATABROOM_MSSQL is not set (live SQL Server tests disabled)")
    pyodbc = pytest.importorskip("pyodbc")
    if "=" not in target:
        target = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={target};Trusted_Connection=yes;"
    try:
        return pyodbc.connect(target, autocommit=True)
    except pyodbc.Error as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"SQL Server not reachable: {exc}")


def _sql_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "BIT"
    if pd.api.types.is_integer_dtype(series):
        return "BIGINT"
    if pd.api.types.is_float_dtype(series):
        return "FLOAT"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "DATETIME2"
    return "NVARCHAR(400)"


def _value(v):
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if hasattr(v, "item"):
        return v.item()
    return v


def load_frame(cursor, df: pd.DataFrame, table: str, row_id: str = None) -> None:
    """Create a temporary table with the content of ``df``."""
    columns = [(c, _sql_type(df[c])) for c in df.columns]
    if row_id:
        columns = [(row_id, "BIGINT")] + columns
    ddl = ", ".join(f"[{c}] {t}" for c, t in columns)
    cursor.execute(f"IF OBJECT_ID('tempdb..{table}') IS NOT NULL DROP TABLE {table}; CREATE TABLE {table} ({ddl})")
    if df.empty:
        return
    names = ", ".join(f"[{c}]" for c, _ in columns)
    marks = ", ".join("?" for _ in columns)
    rows = []
    for i, row in enumerate(df.itertuples(index=False)):
        values = [_value(v) for v in row]
        rows.append(([i] if row_id else []) + values)
    cursor.fast_executemany = False
    cursor.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", rows)


def fetch_frame(cursor, sql: str) -> pd.DataFrame:
    cursor.execute(sql)
    while cursor.description is None:  # skip row counts of previous statements
        if not cursor.nextset():
            return pd.DataFrame()
    columns = [d[0] for d in cursor.description]
    return pd.DataFrame.from_records([tuple(r) for r in cursor.fetchall()], columns=columns)
