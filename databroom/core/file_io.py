# databroom/core/file_io.py
"""
File reading / writing for both engines, Parquet conversion, and the
"Parquet bridge" fallback.

Parquet bridge: when polars cannot read a file directly (unsupported option,
schema inference error, exotic JSON layout, ...), the file is read with pandas,
written to a temporary Parquet file, and that Parquet is loaded with polars.
The session keeps running on polars and the caller is told about it (see
LoadReport.fallback_used) so it can suggest saving the Parquet for next time.
"""

import atexit
import csv
import io
import json
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import polars as pl
import pyarrow as pa

from databroom.core import engine as eng
from databroom.core.debug_logger import debug_log

SUPPORTED_FILE_TYPES = ("csv", "excel", "json", "parquet", "pickle")
EXTENSION_TO_TYPE = {
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "csv",
    ".xlsx": "excel",
    ".xls": "excel",
    ".json": "json",
    ".ndjson": "json",
    ".jsonl": "json",
    ".parquet": "parquet",
    ".pq": "parquet",
    ".pkl": "pickle",
    ".pickle": "pickle",
}
PARQUET_COMPRESSIONS = ("zstd", "snappy", "gzip", "lz4", "brotli", "none")

# Delimited text: .csv keeps pandas' default (comma) unless a separator is given;
# .tsv defaults to tab; .txt has no convention, so its separator is detected.
SNIFF_DELIMITERS = ",;\t|"
_SEPARATOR_KEYS = ("sep", "delimiter", "separator")

_TEMP_DIR = Path(tempfile.gettempdir()) / "databroom"
_temp_files: List[Path] = []


class DatabroomFallbackWarning(UserWarning):
    """Emitted when polars could not read a file and the Parquet bridge was used."""


class UntrustedPickleError(ValueError):
    """A pickle file was read without trust_pickle=True."""


PICKLE_WARNING = (
    "Pickle files can execute arbitrary code when they are loaded. Only open pickle files "
    "that you created yourself or that come from a source you trust."
)


def _read_pickle(source: Any, trust_pickle: bool):
    """Read a pickled pandas / polars DataFrame (only with explicit trust)."""
    if trust_pickle is not True:
        raise UntrustedPickleError(
            f"{PICKLE_WARNING} Pass trust_pickle=True (CLI: --trust-pickle) to read "
            f"'{source_name(source) or 'the file'}'."
        )
    _rewind(source)
    obj = pd.read_pickle(source)
    if not eng.is_dataframe(obj):
        raise ValueError(f"The pickle file does not contain a DataFrame (found {type(obj).__name__})")
    return obj


@dataclass
class LoadReport:
    """Describes how a file was loaded."""

    engine: str
    reason: str
    file_type: str
    size_bytes: Optional[int] = None
    source_name: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    temp_parquet_path: Optional[str] = None
    separator: Optional[str] = None  # delimited text only: the separator actually used

    @property
    def size_label(self) -> str:
        return eng.format_size(self.size_bytes)

    def summary(self) -> str:
        return f"{self.source_name or 'data'}: {self.size_label} -> {self.engine} ({self.reason})"

    def fallback_message(self) -> str:
        if not self.fallback_used:
            return ""
        name = self.source_name or "the file"
        return (
            f"Polars could not read '{name}' directly ({self.fallback_reason}). "
            f"It was read with pandas and converted to a temporary Parquet file "
            f"({self.temp_parquet_path}); processing continues on polars. "
            f"Save that Parquet and load it next time: it is much faster."
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def source_name(source: Any) -> Optional[str]:
    name = getattr(source, "name", None)
    if isinstance(name, str):
        return name
    try:
        return os.fspath(source)
    except TypeError:
        return None


def detect_file_type(source: Any) -> str:
    """Detect the file type from the file name / path extension."""
    name = source_name(source)
    if not name:
        raise ValueError("Cannot detect file type: source has no name. Pass file_type explicitly.")
    ext = Path(name).suffix.lower()
    file_type = EXTENSION_TO_TYPE.get(ext)
    if file_type is None:
        raise ValueError(f"Unsupported file type: {name}")
    return file_type


def _rewind(source: Any) -> None:
    if hasattr(source, "seek"):
        try:
            source.seek(0)
        except Exception:
            pass


def _peek(source: Any, peek_bytes: int) -> bytes:
    """Read the first bytes of a path or file-like object (the object is rewound)."""
    if hasattr(source, "read"):
        _rewind(source)
        head = source.read(peek_bytes)
        _rewind(source)
    else:
        with open(os.fspath(source), "rb") as handle:
            head = handle.read(peek_bytes)
    return head.encode("utf-8") if isinstance(head, str) else head


def is_delimited(name: Optional[str]) -> bool:
    """True for delimited text files (.csv, .tsv, .txt)."""
    return bool(name) and EXTENSION_TO_TYPE.get(Path(name).suffix.lower()) == "csv"


def sniff_separator(source: Any, default: str = ",", peek_bytes: int = 64 * 1024) -> str:
    """
    Detect the separator of a delimited text file from its first lines.

    Only the common separators (comma, semicolon, tab, pipe) are considered;
    ``default`` is returned when none of them is consistent.
    """
    try:
        head = _peek(source, peek_bytes)
    except OSError:
        return default
    text = head.decode("utf-8", errors="ignore").lstrip("﻿")
    lines = text.splitlines()
    if len(head) >= peek_bytes and len(lines) > 1:
        lines = lines[:-1]  # the last line may be cut in the middle
    sample = "\n".join(line for line in lines[:50] if line.strip())
    if not sample:
        return default
    try:
        return csv.Sniffer().sniff(sample, delimiters=SNIFF_DELIMITERS).delimiter
    except csv.Error:
        # One line or irregular quoting: use the separator that appears most in the header
        counts = {sep: lines[0].count(sep) for sep in SNIFF_DELIMITERS}
        best = max(counts, key=counts.get)
        return best if counts[best] else default


def _given_separator(kwargs: Dict[str, Any]) -> Optional[str]:
    for key in _SEPARATOR_KEYS:
        if kwargs.get(key) is not None:
            return kwargs[key]
    return None


def default_separator(source: Any) -> Optional[str]:
    """Separator to use for a delimited file when none is given (None = pandas default, comma)."""
    ext = Path(source_name(source) or "").suffix.lower()
    if ext == ".tsv":
        return "\t"
    if ext == ".txt":
        return sniff_separator(source)
    return None


def _with_default_separator(source: Any, kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Add the separator of a .tsv / .txt file to CSV read kwargs when the caller gave none."""
    if _given_separator(kwargs) is not None:
        return kwargs
    sep = default_separator(source)
    if sep is None or sep == ",":
        return kwargs
    debug_log(f"Separator {sep!r} used for {source_name(source)}", "IO")
    return {**kwargs, "sep": sep}


def _cleanup_temp_files() -> None:
    for path in _temp_files:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


atexit.register(_cleanup_temp_files)


def _new_temp_parquet_path(source: Any) -> Path:
    _TEMP_DIR.mkdir(parents=True, exist_ok=True)
    stem = Path(source_name(source) or "data").stem or "data"
    path = _TEMP_DIR / f"{stem}_{uuid.uuid4().hex[:8]}.parquet"
    _temp_files.append(path)
    return path


def make_arrow_safe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Return a pandas DataFrame that pyarrow can serialize: string column names and
    mixed-type object columns converted to strings (missing values preserved).
    """
    result = df
    if any(not isinstance(col, str) for col in df.columns):
        result = result.copy()
        result.columns = [str(col) for col in result.columns]

    for col in result.columns:
        series = result[col]
        if series.dtype != object:
            continue
        try:
            pa.array(series, from_pandas=True)
        except (pa.ArrowException, TypeError, ValueError):
            if result is df:
                result = df.copy()
            result[col] = series.map(lambda v: v if v is None or (isinstance(v, float) and v != v) else str(v))
            debug_log(f"Column '{col}' has mixed types; stored as strings for Arrow/Parquet", "IO")
    return result


def _parquet_compression(compression: Optional[str]) -> Optional[str]:
    if compression is None or str(compression).lower() in ("none", "uncompressed"):
        return None
    value = str(compression).lower()
    if value not in PARQUET_COMPRESSIONS:
        raise ValueError(f"Unsupported compression '{compression}'. Use one of: {', '.join(PARQUET_COMPRESSIONS)}")
    return value


# ---------------------------------------------------------------------------
# pandas readers
# ---------------------------------------------------------------------------

def _read_pandas(source: Any, file_type: str, **kwargs) -> pd.DataFrame:
    _rewind(source)
    if file_type == "csv":
        try:
            return pd.read_csv(source, **kwargs)
        except UnicodeDecodeError:
            debug_log("CSV is not valid UTF-8, retrying with latin-1", "IO")
            _rewind(source)
            return pd.read_csv(source, **{**kwargs, "encoding": "latin-1"})
    if file_type == "excel":
        return pd.read_excel(source, **kwargs)
    if file_type == "json":
        return pd.read_json(source, **kwargs)
    if file_type == "parquet":
        nrows = kwargs.pop("nrows", None)
        df = pd.read_parquet(source, **kwargs)
        return df.head(nrows) if nrows is not None else df
    raise ValueError(f"Unsupported file type: {file_type}")


# ---------------------------------------------------------------------------
# polars readers (pandas-style kwargs are translated)
# ---------------------------------------------------------------------------

_CSV_KWARG_MAP = {
    "sep": "separator",
    "delimiter": "separator",
    "separator": "separator",
    "nrows": "n_rows",
    "n_rows": "n_rows",
    "skiprows": "skip_rows",
    "usecols": "columns",
    "na_values": "null_values",
    "quotechar": "quote_char",
    "comment": "comment_prefix",
    "encoding": "encoding",
}


def _polars_encoding(encoding: Optional[str]) -> Optional[str]:
    if encoding is None:
        return None
    value = str(encoding).lower().replace("-", "").replace("_", "")
    return "utf8" if value == "utf8" else encoding


def translate_csv_kwargs(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Translate pandas read_csv kwargs to polars read_csv kwargs (TypeError if unsupported)."""
    translated: Dict[str, Any] = {}
    for key, value in kwargs.items():
        if key == "header":
            if value is None:
                translated["has_header"] = False
            elif isinstance(value, int) and not isinstance(value, bool):
                translated["has_header"] = True
                if value > 0:
                    translated["skip_rows"] = value
            else:
                raise TypeError(f"header={value!r} is not supported by polars")
        elif key in _CSV_KWARG_MAP:
            target = _CSV_KWARG_MAP[key]
            translated[target] = _polars_encoding(value) if target == "encoding" else value
        else:
            raise TypeError(f"Option '{key}' is not supported by the polars CSV reader")
    return translated


def _read_polars_csv(source: Any, **kwargs) -> pl.DataFrame:
    options = translate_csv_kwargs(kwargs)
    options.setdefault("infer_schema_length", 10000)
    _rewind(source)
    try:
        return pl.read_csv(source, **options)
    except pl.exceptions.ComputeError as exc:
        if "utf" not in str(exc).lower() or "encoding" in kwargs:
            raise
        debug_log("CSV is not valid UTF-8, retrying polars with latin-1", "IO")
        _rewind(source)
        return pl.read_csv(source, **{**options, "encoding": "latin-1"})


def _read_polars_excel(source: Any, **kwargs) -> pl.DataFrame:
    options: Dict[str, Any] = {}
    read_options: Dict[str, Any] = {}
    for key, value in kwargs.items():
        if key == "sheet_name":
            if isinstance(value, int):
                options["sheet_id"] = value + 1  # pandas is 0-based, polars 1-based (0 = all sheets)
            elif isinstance(value, str):
                options["sheet_name"] = value
            else:
                raise TypeError(f"sheet_name={value!r} is not supported by polars")
        elif key == "header":
            if value is None:
                options["has_header"] = False
            elif value == 0:
                options["has_header"] = True
            else:
                read_options["header_row"] = value
        elif key == "nrows":
            read_options["n_rows"] = value
        else:
            raise TypeError(f"Option '{key}' is not supported by the polars Excel reader")
    if read_options:
        options["read_options"] = read_options
    _rewind(source)
    return pl.read_excel(source, **options)


def _peek_json_layout(source: Any, peek_bytes: int = 1 << 20) -> str:
    """
    Classify a JSON file without reading all of it.

    Returns 'array' (a list of records), 'ndjson' (one object per line) or
    'object' (a single top-level object: pandas 'columns' / 'index' / 'split'
    layouts). polars only reads the first two correctly; it parses a single
    object as one row of structs, so 'object' must go through pandas.
    """
    head = _peek(source, peek_bytes)
    text = head.decode("utf-8", errors="ignore").lstrip("﻿ \t\r\n")
    if text.startswith("["):
        return "array"
    if not text.startswith("{"):
        return "object"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) >= 2 and lines[0].startswith("{") and lines[0].endswith("}") and lines[1].startswith("{"):
        try:
            json.loads(lines[0])
            return "ndjson"
        except ValueError:
            pass
    return "object"


def _read_polars_json(source: Any, **kwargs) -> pl.DataFrame:
    nrows = kwargs.pop("nrows", None)
    lines = kwargs.pop("lines", False)
    if kwargs:
        raise TypeError(f"Options {sorted(kwargs)} are not supported by the polars JSON reader")

    layout = "ndjson" if lines else _peek_json_layout(source)
    if layout == "object":
        raise TypeError(
            "JSON is a single top-level object (pandas 'columns'/'index'/'split' layout); "
            "polars only reads a list of records or NDJSON"
        )
    reader = pl.read_ndjson if layout == "ndjson" else pl.read_json
    _rewind(source)
    df = reader(source)
    return df.head(nrows) if nrows is not None else df


def _read_polars(source: Any, file_type: str, **kwargs) -> pl.DataFrame:
    if file_type == "csv":
        return _read_polars_csv(source, **kwargs)
    if file_type == "excel":
        return _read_polars_excel(source, **kwargs)
    if file_type == "json":
        return _read_polars_json(source, **kwargs)
    if file_type == "parquet":
        nrows = kwargs.pop("nrows", None)
        if kwargs:
            raise TypeError(f"Options {sorted(kwargs)} are not supported by the polars Parquet reader")
        _rewind(source)
        return pl.read_parquet(source, n_rows=nrows)
    raise ValueError(f"Unsupported file type: {file_type}")


def _short_error(exc: Exception, limit: int = 200) -> str:
    text = f"{type(exc).__name__}: {exc}".strip().splitlines()[0]
    return text if len(text) <= limit else text[: limit - 3] + "..."


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def read_file(
    source: Any,
    file_type: Optional[str] = None,
    engine: Optional[str] = eng.AUTO,
    threshold_mb: Optional[float] = None,
    **kwargs,
) -> Tuple[Any, LoadReport]:
    """
    Read a CSV / Excel / JSON / Parquet file (path or file-like object).

    The engine is chosen from the file size when engine="auto". If polars fails
    to read the file, the Parquet bridge is used (see module docstring).

    Returns:
        (DataFrame, LoadReport)
    """
    file_type = file_type or detect_file_type(source)
    if file_type not in SUPPORTED_FILE_TYPES:
        raise ValueError(f"Unsupported file type: {file_type}")
    trust_pickle = kwargs.pop("trust_pickle", False)
    if file_type == "csv":
        kwargs = _with_default_separator(source, kwargs)

    selected, reason, size_bytes = eng.select_engine(source, engine, threshold_mb)
    report = LoadReport(
        engine=selected,
        reason=reason,
        file_type=file_type,
        size_bytes=size_bytes,
        source_name=source_name(source),
        separator=(_given_separator(kwargs) or ",") if file_type == "csv" else None,
    )

    if file_type == "pickle":
        df = eng.convert(_read_pickle(source, trust_pickle), selected)
        debug_log(f"Loaded pickle - shape {df.shape}", "IO")
        return df, report

    if selected == eng.PANDAS:
        df = _read_pandas(source, file_type, **kwargs)
        debug_log(f"Loaded with pandas - shape {df.shape}", "IO")
        return df, report

    try:
        df = _read_polars(source, file_type, **dict(kwargs))
        debug_log(f"Loaded with polars - shape {df.shape}", "IO")
        return df, report
    except Exception as exc:
        polars_error = _short_error(exc)
        debug_log(f"Polars could not read the file: {polars_error}", "IO")

    # Parquet bridge: pandas -> temporary Parquet -> polars
    pdf = make_arrow_safe(_read_pandas(source, file_type, **kwargs))

    if "nrows" in kwargs:
        # Previews never write temp files
        return pl.from_pandas(pdf), report

    temp_path = _new_temp_parquet_path(source)
    pdf.to_parquet(temp_path, compression="zstd", index=False)
    del pdf
    df = pl.read_parquet(temp_path)

    report.fallback_used = True
    report.fallback_reason = polars_error
    report.temp_parquet_path = str(temp_path)
    debug_log(f"Parquet bridge used - temp file {temp_path}, shape {df.shape}", "IO")
    return df, report


def to_clipboard(df: Any, excel: bool = True) -> None:
    """Copy a DataFrame to the system clipboard (tab separated, ready to paste in Excel)."""
    try:
        if eng.is_polars(df):
            df.write_clipboard(separator="\t" if excel else ",")
        else:
            df.to_clipboard(index=False, excel=excel)
    except Exception as exc:  # pyperclip / platform errors
        raise ValueError(f"The clipboard is not available on this system: {exc}") from exc


def write_file(df: Any, path: str, compression: Optional[str] = "zstd") -> str:
    """Write a pandas or polars DataFrame; the format is taken from the extension."""
    ext = Path(path).suffix.lower()
    polars_df = eng.is_polars(df)

    if ext == ".csv":
        if polars_df:
            df.write_csv(path)
        else:
            df.to_csv(path, index=False)
    elif ext in (".xlsx", ".xls"):
        eng.to_pandas(df).to_excel(path, index=False)
    elif ext == ".json":
        if polars_df:
            df.write_json(path)
        else:
            df.to_json(path, orient="records", indent=2)
    elif ext in (".parquet", ".pq"):
        codec = _parquet_compression(compression)
        if polars_df:
            df.write_parquet(path, compression=codec or "uncompressed")
        else:
            make_arrow_safe(df).to_parquet(path, compression=codec, index=False)
    else:
        raise ValueError(f"Unsupported output format: {ext}")
    return str(path)


def to_parquet_bytes(df: Any, compression: Optional[str] = "zstd") -> bytes:
    """Serialize a pandas or polars DataFrame to Parquet bytes (for downloads)."""
    buffer = io.BytesIO()
    codec = _parquet_compression(compression)
    if eng.is_polars(df):
        df.write_parquet(buffer, compression=codec or "uncompressed")
    else:
        make_arrow_safe(df).to_parquet(buffer, compression=codec, index=False)
    return buffer.getvalue()


def to_csv_bytes(df: Any) -> bytes:
    if eng.is_polars(df):
        return df.write_csv().encode("utf-8")
    return df.to_csv(index=False).encode("utf-8")


def save_parquet_copy(temp_path: str, destination: str) -> str:
    """Copy a (temporary) Parquet file to a permanent destination."""
    destination_path = Path(destination)
    if destination_path.suffix.lower() not in (".parquet", ".pq"):
        destination_path = destination_path.with_suffix(".parquet")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(temp_path, destination_path)
    return str(destination_path)


def default_parquet_path(input_path: str) -> str:
    path = Path(input_path)
    target = path.with_suffix(".parquet")
    if target == path:
        target = path.with_name(f"{path.stem}_converted.parquet")
    return str(target)


def convert_to_parquet(
    input_path: str,
    output_path: Optional[str] = None,
    engine: Optional[str] = eng.AUTO,
    compression: Optional[str] = "zstd",
    threshold_mb: Optional[float] = None,
    **read_kwargs,
) -> str:
    """
    Convert a CSV / Excel / JSON / Parquet file to Parquet and return the output path.

    Large CSV files on the polars engine are streamed (scan_csv -> sink_parquet),
    so they never need to fit in memory.
    """
    input_path = os.fspath(input_path)
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    output_path = os.fspath(output_path) if output_path else default_parquet_path(input_path)
    if Path(output_path).suffix.lower() not in (".parquet", ".pq"):
        output_path = str(Path(output_path).with_suffix(".parquet"))
    if os.path.abspath(output_path) == os.path.abspath(input_path):
        raise ValueError("Output path must be different from the input path")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    file_type = detect_file_type(input_path)
    codec = _parquet_compression(compression)
    selected, reason, _ = eng.select_engine(input_path, engine, threshold_mb)
    debug_log(f"convert_to_parquet: {input_path} -> {output_path} using {selected} ({reason})", "IO")

    if file_type == "csv":
        read_kwargs = _with_default_separator(input_path, read_kwargs)

    if selected == eng.POLARS and file_type == "csv":
        try:
            options = translate_csv_kwargs(read_kwargs)
            options.pop("n_rows", None)
            options.setdefault("infer_schema_length", 10000)
            pl.scan_csv(input_path, **options).sink_parquet(output_path, compression=codec or "uncompressed")
            debug_log("CSV streamed to Parquet with polars", "IO")
            return output_path
        except Exception as exc:
            debug_log(f"Streaming conversion failed ({_short_error(exc)}); reading the file instead", "IO")

    df, _ = read_file(input_path, file_type=file_type, engine=selected, **read_kwargs)
    write_file(df, output_path, compression=compression)
    return output_path
