# databroom/core/snapshots.py
"""
Snapshots: a dataset state frozen in a Parquet file.

Multi-table operations (``join``, ``concat``, ``reconcile``) reference their
secondary inputs by alias. When that input is itself the result of cleaning
steps (another dataset of a project, for example), an interface freezes it in
a snapshot so the pipeline that uses it does not depend on another, changing,
history::

    info = write_snapshot(clients_df, "snapshots/clients.parquet")
    broom.add_dataset("clients", info.path, sha256=info.sha256)   # checked on load
    broom.join("clients", on="client_id")

A snapshot records the SHA-256 of its file, its shape and its schema. Loading
it with the expected hash fails with :class:`SnapshotError` when the file was
replaced or changed, instead of silently giving another result. A pipeline
dataset source may carry the hash (``{"path", "file_type", "read_options",
"sha256"}``): :meth:`~databroom.core.broom.Broom.run_pipeline` then checks it
too.

Parquet keeps column types (integers, floats, booleans, dates, text). Columns
mixing values of several types are stored as text, as in any Parquet export.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from databroom.core import engine as eng

FILE_TYPE = "parquet"
SUFFIX = ".parquet"
_CHUNK = 1 << 20


class SnapshotError(ValueError):
    """A snapshot file is missing, unreadable or not the one that was recorded."""


@dataclass
class SnapshotInfo:
    """What :func:`write_snapshot` wrote: enough to check and describe the file later."""

    path: str
    sha256: str
    rows: int
    columns: int
    schema: List[Dict[str, str]] = field(default_factory=list)  # [{"name", "dtype"}]
    engine: str = "pandas"  # engine of the DataFrame that was written

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def source(self, path: Optional[str] = None) -> Dict[str, Any]:
        """The dataset source for a pipeline document (``path`` overrides the stored one,
        for example to make it relative to the pipeline file)."""
        return {"path": path if path is not None else self.path, "file_type": FILE_TYPE,
                "read_options": {}, "sha256": self.sha256}


def file_sha256(path: str) -> str:
    """SHA-256 (hex) of a file's bytes."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _schema(df) -> List[Dict[str, str]]:
    return [{"name": str(name), "dtype": str(dtype)} for name, dtype in zip(eng.columns(df), eng.column_dtypes(df))]


def write_snapshot(df, path: str, compression: Optional[str] = "zstd") -> SnapshotInfo:
    """
    Write ``df`` (pandas or polars) to the Parquet file ``path`` and describe it.

    The file is written to a temporary file in the same folder first and then
    moved into place, so a failure never leaves a partial snapshot. An existing
    file at ``path`` is replaced. The folder must exist.

    Raises:
        SnapshotError: ``path`` does not end in ``.parquet`` or cannot be written.
    """
    from databroom.core import file_io

    eng.ensure_dataframe(df)
    target = Path(path)
    if target.suffix.lower() != SUFFIX:
        raise SnapshotError(f"A snapshot is a {SUFFIX} file: {path}")
    if not target.parent.is_dir():
        raise SnapshotError(f"The snapshot folder does not exist: {target.parent}")
    fd, temporary = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=SUFFIX, dir=target.parent)
    os.close(fd)
    try:
        file_io.write_file(df, temporary, compression=compression)
        digest = file_sha256(temporary)
        os.replace(temporary, target)
    except Exception as exc:  # engine writers raise many exception types
        raise SnapshotError(f"Cannot write the snapshot {path}: {exc}") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    rows, cols = eng.shape(df)
    return SnapshotInfo(path=str(path), sha256=digest, rows=rows, columns=cols, schema=_schema(df),
                        engine=eng.detect_backend(df))


def verify_snapshot(path: str, sha256: str) -> None:
    """Raise :class:`SnapshotError` unless ``path`` exists and has the SHA-256 ``sha256``."""
    if not os.path.isfile(path):
        raise SnapshotError(f"Snapshot not found: {path}")
    actual = file_sha256(path)
    if actual != str(sha256).lower():
        raise SnapshotError(
            f"The snapshot {path} is not the one that was recorded (SHA-256 {actual[:12]}…, "
            f"expected {str(sha256)[:12]}…): it was replaced or changed after it was written"
        )


def load_snapshot(path: str, sha256: Optional[str] = None, engine: Optional[str] = None):
    """
    Read a snapshot written by :func:`write_snapshot`.

    Args:
        path: the Parquet file.
        sha256: the expected hash; when given the file is checked before it is read.
        engine: ``"pandas"``, ``"polars"`` or ``None`` / ``"auto"`` (chosen from the size).

    Raises:
        SnapshotError: the file is missing, changed (hash) or unreadable.
    """
    from databroom.core import file_io

    if sha256:
        verify_snapshot(path, sha256)
    elif not os.path.isfile(path):
        raise SnapshotError(f"Snapshot not found: {path}")
    try:
        df, _report = file_io.read_file(path, file_type=FILE_TYPE, engine=engine or eng.AUTO)
    except Exception as exc:
        raise SnapshotError(f"Cannot read the snapshot {path}: {exc}") from exc
    return df
