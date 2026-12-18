# databroom/core/datasets.py
"""
Named datasets used by multi-table operations (concat, join, reconcile,
referential integrity) and by operations that store their result under a name
(``output=...``, e.g. validation reports).

Pipelines reference datasets by alias, never by value, so they stay JSON
serializable. A *source* dataset remembers where it was loaded from (path,
file type, read options) so a saved pipeline can reload it; a *derived*
dataset is produced by a pipeline step and is recreated when the pipeline runs
again.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from databroom.core import engine as _engine
from databroom.core.registry import OperationError, valid_alias


@dataclass
class DatasetEntry:
    df: Any
    source: Optional[Dict[str, Any]] = None  # {"path", "file_type", "read_options"}
    derived: bool = False
    step: Optional[int] = None               # pipeline step that produced it (derived)
    meta: Dict[str, Any] = field(default_factory=dict)


class DatasetRegistry:
    """Alias -> DataFrame registry shared by a pipeline."""

    def __init__(self):
        self._entries: Dict[str, DatasetEntry] = {}
        self._anonymous = 0

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def add(self, alias: str, df, source: Optional[Dict[str, Any]] = None,
            derived: bool = False, step: Optional[int] = None) -> str:
        if not valid_alias(alias):
            raise OperationError(f"'{alias}' is not a valid dataset alias (letters, digits and '_')")
        _engine.ensure_dataframe(df)
        self._entries[alias] = DatasetEntry(df=df, source=source, derived=derived, step=step)
        return alias

    def load(self, alias: str, path: str, file_type: Optional[str] = None,
             engine: Optional[str] = None, base_dir: Optional[str] = None,
             sha256: Optional[str] = None, **read_options) -> str:
        """Load a file and register it as a source dataset.

        With ``sha256`` (a snapshot, see :mod:`databroom.core.snapshots`) the file
        is checked first: a file that changed raises ``OperationError``. The hash
        is kept in the source, so a saved pipeline checks it again."""
        from databroom.core import file_io
        from databroom.core.snapshots import SnapshotError, verify_snapshot

        full_path = path
        if base_dir and not os.path.isabs(path):
            full_path = os.path.join(base_dir, path)
        if not os.path.exists(full_path):
            raise OperationError(f"Dataset '{alias}': file not found: {full_path}")
        if sha256:
            try:
                verify_snapshot(full_path, sha256)
            except SnapshotError as exc:
                raise OperationError(f"Dataset '{alias}': {exc}") from exc
        trust_pickle = read_options.pop("trust_pickle", False)
        df, report = file_io.read_file(full_path, file_type=file_type, engine=engine,
                                       trust_pickle=trust_pickle, **read_options)
        # trust_pickle is never saved: a pipeline file cannot grant it
        saved_options = dict(read_options)
        if report.separator and report.separator != "," and not any(
                saved_options.get(key) is not None for key in ("sep", "delimiter", "separator")):
            saved_options["sep"] = report.separator  # detected (.tsv / .txt): keep it for replays and code
        source = {"path": path, "file_type": report.file_type, "read_options": saved_options}
        if sha256:
            source["sha256"] = str(sha256).lower()
        return self.add(alias, df, source=source)

    def register_anonymous(self, df) -> str:
        """Register a DataFrame passed directly to an operation (no source path)."""
        for alias, entry in self._entries.items():
            if entry.df is df:
                return alias
        self._anonymous += 1
        alias = f"dataset_{self._anonymous}"
        while alias in self._entries:
            self._anonymous += 1
            alias = f"dataset_{self._anonymous}"
        return self.add(alias, df)

    def remove(self, alias: str) -> None:
        self._entries.pop(alias, None)

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------

    def __contains__(self, alias: str) -> bool:
        return alias in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def aliases(self) -> List[str]:
        return list(self._entries)

    def entry(self, alias: str) -> DatasetEntry:
        if alias not in self._entries:
            available = ", ".join(self._entries) or "none"
            raise OperationError(f"Dataset '{alias}' is not registered (available: {available})")
        return self._entries[alias]

    def get(self, alias: str, engine: Optional[str] = None):
        """Return the DataFrame, converted to ``engine`` when given."""
        df = self.entry(alias).df
        return _engine.convert(df, engine) if engine else df

    def items(self):
        return [(alias, entry.df) for alias, entry in self._entries.items()]

    def sources(self) -> Dict[str, Dict[str, Any]]:
        """Source datasets for the pipeline JSON (derived datasets are excluded)."""
        result = {}
        for alias, entry in self._entries.items():
            if entry.derived:
                continue
            result[alias] = dict(entry.source) if entry.source else {}
        return result

    def derived(self) -> Dict[str, Any]:
        return {alias: entry.df for alias, entry in self._entries.items() if entry.derived}

    # ------------------------------------------------------------------
    # Snapshots (step back / restore)
    # ------------------------------------------------------------------

    def snapshot(self) -> Dict[str, DatasetEntry]:
        """Shallow snapshot of the derived datasets (source datasets never change)."""
        return {alias: entry for alias, entry in self._entries.items() if entry.derived}

    def restore_derived(self, snapshot: Dict[str, DatasetEntry]) -> None:
        for alias in [a for a, e in self._entries.items() if e.derived]:
            del self._entries[alias]
        self._entries.update(snapshot)

    def clear_derived(self) -> None:
        self.restore_derived({})
