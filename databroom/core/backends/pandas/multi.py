# databroom/core/backends/pandas/multi.py
"""
pandas implementations of multi-table operations.

Join semantics shared with polars, R and SQL: missing keys never match, the
output order is fixed (see ``join``) and key columns given with ``on`` are
coalesced.
"""

import warnings
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

_L, _R = "__databroom_l__", "__databroom_r__"


def _pairs(left: pd.DataFrame, right: pd.DataFrame, left_on: List[str], right_on: List[str]) -> pd.DataFrame:
    """Matching (left position, right position) pairs; missing keys never match."""
    lk = left[left_on].copy()
    lk[_L] = np.arange(len(left))
    lk = lk[left[left_on].notna().all(axis=1).to_numpy()]
    rk = right[right_on].copy()
    rk.columns = left_on
    rk[_R] = np.arange(len(right))
    rk = rk[right[right_on].notna().all(axis=1).to_numpy()]
    if lk.empty or rk.empty:
        return pd.DataFrame({_L: pd.Series(dtype="int64"), _R: pd.Series(dtype="int64")})
    return lk.merge(rk, on=left_on, how="inner")[[_L, _R]]


def estimate_rows(left: pd.DataFrame, right: pd.DataFrame, left_on: List[str], right_on: List[str],
                  how: str) -> int:
    if how == "cross":
        return len(left) * len(right)
    if how in ("semi", "anti"):
        return len(left)
    lk = left[left_on][left[left_on].notna().all(axis=1)]
    rk = right[right_on][right[right_on].notna().all(axis=1)]
    rk.columns = left_on
    lc = lk.value_counts(dropna=False).rename("nl").reset_index()
    rc = rk.value_counts(dropna=False).rename("nr").reset_index()
    both = lc.merge(rc, on=left_on, how="inner")
    matched = int((both["nl"] * both["nr"]).sum())
    left_only = len(left) - int(both["nl"].sum())
    right_only = len(right) - int(both["nr"].sum())
    return matched + (left_only if how in ("left", "outer") else 0) + (right_only if how in ("right", "outer") else 0)


def duplicated_keys(df: pd.DataFrame, keys: List[str]) -> int:
    present = df[keys][df[keys].notna().all(axis=1)]
    return int(present.duplicated(keep=False).sum())


def join(left: pd.DataFrame, right: pd.DataFrame, left_on: List[str], right_on: List[str], how: str,
         right_columns: Dict[str, str], coalesce_keys: bool, indicator: Optional[str]) -> pd.DataFrame:
    """
    ``right_columns`` maps right column -> output name (keys dropped when coalesced).

    Output order: inner / left / outer / cross -> left order, then right order
    within each left row; rows only in the right table come last (outer) in
    right order. Right join -> right order, then left order.
    """
    if how == "cross":
        pairs = pd.DataFrame({_L: np.repeat(np.arange(len(left)), len(right)),
                              _R: np.tile(np.arange(len(right)), len(left))})
    else:
        pairs = _pairs(left, right, left_on, right_on)
    if how in ("semi", "anti"):
        hit = np.zeros(len(left), dtype=bool)
        hit[pairs[_L].to_numpy()] = True
        keep = hit if how == "semi" else ~hit
        return left[keep].reset_index(drop=True)

    parts = [pairs]
    if how in ("left", "outer"):
        missing = np.setdiff1d(np.arange(len(left)), pairs[_L].to_numpy())
        parts.append(pd.DataFrame({_L: missing, _R: np.full(len(missing), -1)}))
    if how in ("right", "outer"):
        missing = np.setdiff1d(np.arange(len(right)), pairs[_R].to_numpy())
        parts.append(pd.DataFrame({_L: np.full(len(missing), -1), _R: missing}))
    rows = pd.concat(parts, ignore_index=True).astype("int64")
    if how == "right":
        rows = rows.sort_values([_R, _L], kind="mergesort")
    else:
        rows = rows.assign(_only=(rows[_L] < 0).astype(int)).sort_values(
            ["_only", _L, _R], kind="mergesort").drop(columns="_only")
    li = rows[_L].to_numpy()
    ri = rows[_R].to_numpy()

    def take(frame: pd.DataFrame, idx: np.ndarray, column: str) -> pd.Series:
        values = frame[column].reset_index(drop=True)
        if (idx >= 0).all():
            return values.iloc[idx].reset_index(drop=True)
        out = values.reindex(np.where(idx >= 0, idx, -1))
        return out.reset_index(drop=True)

    out = {}
    for col in left.columns:
        out[col] = take(left, li, col)
    if coalesce_keys:
        for lk, rk in zip(left_on, right_on):
            out[lk] = out[lk].where(li >= 0, take(right, ri, rk))
    for col, name in right_columns.items():
        out[name] = take(right, ri, col)
    result = pd.DataFrame(out)
    if indicator:
        result[indicator] = np.where(li < 0, "right_only", np.where(ri < 0, "left_only", "both"))
    return result


def concat(frames: List[pd.DataFrame], labels: List[str], how: str, columns: List[str],
           source_column: Optional[str], casts: Dict[str, str]) -> pd.DataFrame:
    if how == "horizontal":
        return pd.concat([f.reset_index(drop=True) for f in frames], axis=1)
    parts = []
    for frame, label in zip(frames, labels):
        part = frame.reset_index(drop=True).reindex(columns=columns)
        for col, target in casts.items():
            part[col] = part[col].astype("float64") if target == "float" else part[col]
        if source_column:
            part[source_column] = label
        parts.append(part)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)  # all-missing columns in some parts
        return pd.concat(parts, ignore_index=True)
