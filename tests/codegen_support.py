"""
Equivalence harness: run a pipeline on both engines and through the
generated Broom / pandas / polars / T-SQL code, and compare the results.
"""

import datetime as dt
import math
import re
import unicodedata
import warnings
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
import polars as pl

from databroom import Broom
from databroom.generators.base import CodeGenerator

Steps = List[Tuple[str, Dict[str, Any]]]


def run_engine(df: pd.DataFrame, steps: Steps, engine: str, datasets: Optional[Dict[str, pd.DataFrame]] = None) -> Broom:
    data = df.copy() if engine == "pandas" else pl.from_pandas(df)
    broom = Broom(data)
    for alias, other in (datasets or {}).items():
        broom.add_dataset(alias, other.copy() if engine == "pandas" else pl.from_pandas(other))
    for op, params in steps:
        broom.apply(op, **params)
    return broom


def _value(v):
    if v is None or v is pd.NaT or v is pd.NA:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (pd.Timestamp, dt.datetime)):
        return pd.Timestamp(v).to_pydatetime().replace(tzinfo=None)
    if isinstance(v, dt.date):
        return dt.datetime(v.year, v.month, v.day)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return round(float(v), 9)
    if hasattr(v, "item"):
        return v.item()
    return v


def normalize(df) -> Tuple[List[str], List[List[Any]]]:
    pdf = df.to_pandas() if isinstance(df, pl.DataFrame) else df
    pdf = pdf.reset_index(drop=True)
    rows = [[_value(v) for v in row] for row in pdf.astype(object).itertuples(index=False)]
    return [str(c) for c in pdf.columns], rows


def bools_as_numbers(table):
    cols, rows = table
    return cols, [[(float(v) if isinstance(v, bool) else v) for v in row] for row in rows]


def generator(broom: Broom, language: str) -> CodeGenerator:
    gen = CodeGenerator(language)
    gen.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
    return gen


def run_python(broom: Broom, language: str, df: pd.DataFrame,
               datasets: Optional[Dict[str, pd.DataFrame]] = None):
    """Execute the generated code (test only) and return (df, datasets)."""
    gen = generator(broom, language)
    body, state = gen.translate()
    namespace: Dict[str, Any] = {
        "pd": pd, "np": np, "pl": pl, "re": re, "warnings": warnings, "unicodedata": unicodedata,
        "datetime": dt, "Any": Any, "Iterable": Iterable, "Dict": Dict, "List": List, "Optional": Optional, "Tuple": Tuple,
    }
    if language == "python":
        start = Broom(df.copy())
        for alias, other in (datasets or {}).items():
            start.add_dataset(alias, other.copy())
        namespace["df"] = start
        exec(compile(body, "generated_broom.py", "exec"), namespace)  # test only
        return namespace["df"].get_df(), namespace["df"].datasets
    prelude = gen.module.context(state)["prelude"]
    namespace["df"] = df.copy() if language == "pandas" else pl.from_pandas(df)
    namespace["datasets"] = {a: (o.copy() if language == "pandas" else pl.from_pandas(o))
                             for a, o in (datasets or {}).items()}
    exec(compile(prelude + "\n\n" + body, f"generated_{language}.py", "exec"), namespace)  # test only
    return namespace["df"], namespace["datasets"]


def run_tsql(conn, broom: Broom, df: pd.DataFrame, datasets: Optional[Dict[str, pd.DataFrame]] = None):
    """Run the generated T-SQL on SQL Server; returns the result tables (main first, then outputs)."""
    from tests.sql_support import load_frame

    cursor = conn.cursor()
    load_frame(cursor, df, "#src_data", row_id="_rid")
    for alias, other in (datasets or {}).items():
        load_frame(cursor, other, f"#src_{alias}", row_id="_rid")
    gen = generator(broom, "sql")
    script = gen.render_script("data.csv", sql_source_table="#src_data", sql_order_column="_rid")
    for alias in (datasets or {}):
        script = script.replace(f"FROM [dbo].[{alias}];", f"FROM #src_{alias};")
        script = script.replace(f"AS [_db_row], *\nINTO #ds_{alias}", f"AS [_db_row], *\nINTO #ds_{alias}")
    tables = []
    for batch in re.split(r"^\s*GO\s*$", script, flags=re.MULTILINE):  # like SSMS / sqlcmd
        if not batch.strip():
            continue
        cursor.execute(batch)
        while True:
            if cursor.description is not None:
                columns = [d[0] for d in cursor.description]
                tables.append(pd.DataFrame.from_records([tuple(r) for r in cursor.fetchall()], columns=columns))
            if not cursor.nextset():
                break
    return tables, script
