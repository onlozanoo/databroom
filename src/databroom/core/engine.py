# databroom/core/engine.py
"""
Engine selection and backend-agnostic DataFrame helpers.

Databroom can run every operation on either pandas or polars. This module decides
which engine to use when loading a file (based on its size) and offers small
helpers that work the same way on both DataFrame types, so the rest of the code
base does not need to care which one it is holding.
"""

import os
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import polars as pl

from databroom.core.debug_logger import debug_log

PANDAS = "pandas"
POLARS = "polars"
AUTO = "auto"
VALID_ENGINES = (AUTO, PANDAS, POLARS)

DEFAULT_POLARS_THRESHOLD_MB = 50.0
THRESHOLD_ENV_VAR = "DATABROOM_POLARS_THRESHOLD_MB"


# ---------------------------------------------------------------------------
# Engine selection
# ---------------------------------------------------------------------------

def get_threshold_mb(threshold_mb: Optional[float] = None) -> float:
    """Resolve the polars size threshold: explicit value > env var > default."""
    if threshold_mb is not None:
        return float(threshold_mb)
    env_value = os.environ.get(THRESHOLD_ENV_VAR)
    if env_value:
        try:
            return float(env_value)
        except ValueError:
            debug_log(f"Ignoring invalid {THRESHOLD_ENV_VAR}={env_value!r}", "ENGINE")
    return DEFAULT_POLARS_THRESHOLD_MB


def get_file_size_bytes(source: Any) -> Optional[int]:
    """Return the size in bytes of a file path or file-like object (None if unknown)."""
    # Streamlit UploadedFile exposes .size
    size = getattr(source, "size", None)
    if isinstance(size, int):
        return size

    if hasattr(source, "seek") and hasattr(source, "tell"):
        try:
            position = source.tell()
            source.seek(0, os.SEEK_END)
            end = source.tell()
            source.seek(position)
            return int(end)
        except Exception:
            return None

    try:
        return os.path.getsize(os.fspath(source))
    except (OSError, TypeError):
        return None


PARQUET_SAMPLE_ROWS = 10_000


def get_parquet_data_size_bytes(source: Any) -> Optional[int]:
    """
    Estimated in-memory size of a Parquet file's data.

    Parquet is compressed and dictionary-encoded, so its file size badly
    underestimates the data (a 66 MB CSV becomes a ~6 MB Parquet). The estimate
    reads the row count from the footer and extrapolates the in-memory size of
    the first rows, which keeps the engine choice consistent after converting a
    large CSV to Parquet.
    """
    name = getattr(source, "name", None) if not isinstance(source, (str, os.PathLike)) else os.fspath(source)
    if not isinstance(name, str) or not name.lower().endswith((".parquet", ".pq")):
        return None

    position = source.tell() if hasattr(source, "tell") else None
    try:
        import pyarrow.parquet as pq

        total_rows = pq.read_metadata(source).num_rows
        if position is not None:
            source.seek(0)
        sample = pl.read_parquet(source, n_rows=PARQUET_SAMPLE_ROWS)
        if total_rows == 0 or sample.height == 0:
            return int(sample.estimated_size())
        return int(sample.estimated_size() * total_rows / sample.height)
    except Exception as exc:
        debug_log(f"Could not estimate Parquet data size: {exc}", "ENGINE")
        return None
    finally:
        if position is not None:
            source.seek(position)


def normalize_engine(engine: Optional[str]) -> str:
    """Validate and normalize an engine name."""
    value = (engine or AUTO).lower().strip()
    if value not in VALID_ENGINES:
        raise ValueError(f"Unknown engine '{engine}'. Use one of: {', '.join(VALID_ENGINES)}")
    return value


def select_engine(
    source: Any,
    engine: Optional[str] = AUTO,
    threshold_mb: Optional[float] = None,
) -> Tuple[str, str, Optional[int]]:
    """
    Decide which engine to use for a file.

    Returns:
        (engine, reason, size_bytes)
    """
    requested = normalize_engine(engine)
    size_bytes = get_file_size_bytes(source)

    if requested != AUTO:
        reason = f"engine forced to {requested}"
    else:
        threshold = get_threshold_mb(threshold_mb)
        # Parquet: compare the uncompressed data size, not the (compressed) file size
        data_size = get_parquet_data_size_bytes(source)
        measured = data_size if data_size is not None else size_bytes
        label = f"~{format_size(measured)} in memory" if data_size is not None else format_size(measured)
        if measured is None:
            requested = PANDAS
            reason = "file size unknown, defaulting to pandas"
        elif measured >= threshold * 1024 ** 2:
            requested = POLARS
            reason = f"{label} >= {threshold:g} MB threshold"
        else:
            requested = PANDAS
            reason = f"{label} < {threshold:g} MB threshold"

    debug_log(f"Engine selected: {requested} ({reason})", "ENGINE")
    return requested, reason, size_bytes


def format_size(size_bytes: Optional[float]) -> str:
    """Human readable file size."""
    if size_bytes is None:
        return "unknown size"
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


# ---------------------------------------------------------------------------
# Backend detection
# ---------------------------------------------------------------------------

def is_pandas(df: Any) -> bool:
    return isinstance(df, pd.DataFrame)


def is_polars(df: Any) -> bool:
    return isinstance(df, pl.DataFrame)


def is_dataframe(df: Any) -> bool:
    return is_pandas(df) or is_polars(df)


def detect_backend(df: Any) -> str:
    if is_polars(df):
        return POLARS
    if is_pandas(df):
        return PANDAS
    raise ValueError("Input must be a pandas or polars DataFrame")


def ensure_dataframe(df: Any) -> None:
    if not is_dataframe(df):
        raise ValueError("Input must be a pandas or polars DataFrame")


# ---------------------------------------------------------------------------
# Backend-agnostic helpers
# ---------------------------------------------------------------------------

def copy_df(df):
    """Copy a DataFrame (polars clones are cheap: buffers are shared)."""
    return df.clone() if is_polars(df) else df.copy()


def shape(df) -> Tuple[int, int]:
    return tuple(df.shape)  # type: ignore[return-value]


def columns(df) -> list:
    return list(df.columns)


def is_empty(df) -> bool:
    return df.is_empty() if is_polars(df) else df.empty


def _polars_missing_exprs(df: "pl.DataFrame"):
    """One boolean expression per column: null, or NaN for float columns (pandas semantics)."""
    exprs = []
    for name, dtype in df.schema.items():
        expr = pl.col(name).is_null()
        if dtype.is_float():
            expr = expr | pl.col(name).is_nan()
        exprs.append(expr.alias(name))
    return exprs


def missing_counts(df) -> Dict[str, int]:
    """Missing values per column (null + NaN, matching pandas isnull())."""
    if is_polars(df):
        if df.width == 0:
            return {}
        counts = df.select([e.sum() for e in _polars_missing_exprs(df)])
        return {k: int(v[0]) for k, v in counts.to_dict(as_series=False).items()}
    return {str(k): int(v) for k, v in df.isnull().sum().items()}


def total_missing(df) -> int:
    return int(sum(missing_counts(df).values()))


def percent_missing(df) -> float:
    """Average percentage of missing cells (same formula as df.isnull().mean().mean() * 100)."""
    rows, cols = shape(df)
    if rows == 0 or cols == 0:
        return float("nan") if is_pandas(df) else 0.0
    if is_pandas(df):
        return float(df.isnull().mean().mean() * 100)
    return total_missing(df) / (rows * cols) * 100


def memory_bytes(df) -> int:
    if is_polars(df):
        return int(df.estimated_size())
    return int(df.memory_usage(deep=True).sum())


def duplicate_count(df) -> int:
    if is_polars(df):
        if df.height == 0:
            return 0
        # Count rows that repeat an earlier row (same as pandas duplicated().sum())
        return int(df.height - df.unique(maintain_order=True).height)
    return int(df.duplicated().sum())


def dtype_summary(df) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    dtypes = df.dtypes if is_polars(df) else list(df.dtypes)
    for dtype in dtypes:
        key = str(dtype)
        summary[key] = summary.get(key, 0) + 1
    return summary


def column_dtypes(df) -> List[str]:
    """One dtype string per column, in column order (engine-native names)."""
    return [str(dtype) for dtype in (df.dtypes if is_polars(df) else list(df.dtypes))]


def replace_columns(df, sub):
    """Return df with the columns of ``sub`` (same number of rows) replacing its own."""
    if is_polars(df):
        return df.with_columns(sub.get_columns())
    result = df.copy()
    for col in sub.columns:
        result[col] = sub[col].to_numpy()
    return result


def head(df, n: int = 5):
    return df.head(n)


def to_pandas(df) -> pd.DataFrame:
    if is_polars(df):
        return df.to_pandas()
    return df


def to_polars(df) -> pl.DataFrame:
    if is_pandas(df):
        return pl.from_pandas(df)
    return df


def convert(df, target: str):
    """Convert a DataFrame to the target engine ('pandas' or 'polars')."""
    if target == PANDAS:
        return to_pandas(df)
    if target == POLARS:
        return to_polars(df)
    raise ValueError(f"Unknown target engine '{target}'")
