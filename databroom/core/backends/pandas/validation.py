# databroom/core/backends/pandas/validation.py
"""pandas implementations of validation helpers (special checks, summary, reconciliation)."""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

SUMMARY_COLUMNS = ["check", "type", "columns", "n_rows", "n_failed", "pct_failed", "passed",
                   "sum_abs_diff", "max_abs_diff"]


def unique_flag(df: pd.DataFrame, columns: List[str]) -> pd.Series:
    """True when the (non-missing) key appears once; rows with a missing key part pass."""
    keys = df[columns]
    present = keys.notna().all(axis=1)
    dup = keys.duplicated(keep=False) & present
    return pd.Series(~dup.to_numpy(), index=df.index)


def referential_flag(df: pd.DataFrame, columns: List[str], other: pd.DataFrame,
                     other_columns: List[str]) -> pd.Series:
    """True when the key exists in the other dataset; rows with a missing key part pass."""
    keys = df[columns].reset_index(drop=True)
    present = keys.notna().all(axis=1)
    ref = other[other_columns].dropna().drop_duplicates()
    ref.columns = columns
    ref = ref.assign(__databroom_hit__=True)
    hit = keys[present].merge(ref, on=columns, how="left")["__databroom_hit__"].eq(True)
    flags = np.ones(len(df), dtype=bool)
    flags[present.to_numpy()] = hit.to_numpy()
    return pd.Series(flags, index=df.index)


def monotonic_flag(df: pd.DataFrame, column: str, group_by: Optional[List[str]], order_by: Optional[List[str]],
                   strict: bool, decreasing: bool) -> pd.Series:
    """True when the value does not go backwards versus the previous row (missing values pass)."""
    work = df.reset_index(drop=True)
    order = work.sort_values(order_by, kind="mergesort", na_position="last").index if order_by else work.index
    ordered = work.loc[order]
    if group_by:
        prev = ordered.groupby(group_by, dropna=False, sort=False)[column].shift(1)
    else:
        prev = ordered[column].shift(1)
    cur = ordered[column]
    if decreasing:
        ok = (cur < prev) if strict else (cur <= prev)
    else:
        ok = (cur > prev) if strict else (cur >= prev)
    ok = ok | cur.isna() | prev.isna()
    flags = np.ones(len(work), dtype=bool)
    flags[ordered.index.to_numpy()] = ok.to_numpy()
    return pd.Series(flags, index=df.index)


def summary(frame: pd.DataFrame, group_by: Optional[List[str]], checks: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    One row per check (and group). ``frame`` holds the group columns, a boolean
    pass column per check (``flag``) and optionally a magnitude column (``magnitude``).
    """
    group_by = list(group_by or [])
    rows = []
    if group_by:
        groups = [(k if isinstance(k, tuple) else (k,), part)
                  for k, part in frame.groupby(group_by, dropna=False, sort=False)]
    else:
        groups = [((), frame)]
    for check in checks:
        for key, part in groups:
            fails = ~part[check["flag"]].astype(bool)
            n_rows = int(len(part))
            n_failed = int(fails.sum())
            pct = n_failed / n_rows * 100 if n_rows else np.nan
            mag = check.get("magnitude")
            values = part[mag].abs() if mag else None
            row = dict(zip(group_by, key))
            row.update({
                "check": check["name"], "type": check["type"], "columns": check["columns"],
                "n_rows": n_rows, "n_failed": n_failed, "pct_failed": pct,
                "passed": bool(n_failed == 0 or (n_rows and pct <= check["max_failed_pct"])),
                "sum_abs_diff": float(values.sum()) if mag else np.nan,
                "max_abs_diff": float(values.max()) if mag and values.notna().any() else np.nan,
            })
            rows.append(row)
    return pd.DataFrame(rows, columns=group_by + SUMMARY_COLUMNS)


def reconcile(left: pd.DataFrame, right: pd.DataFrame, keys: List[str], right_keys: List[str],
              compare: List[str], tolerance: float, relative: bool) -> pd.DataFrame:
    """
    Full outer reconciliation by keys (missing keys never match). Columns:
    keys, _status (both / left_only / right_only), for each compared column
    <c>_left, <c>_right, <c>_diff (numeric) and <c>_match, then _match.
    Order: left rows in order, then rows only on the right.
    """
    lk = left[keys].reset_index(drop=True)
    rk = right[right_keys].reset_index(drop=True)
    rk.columns = keys
    lvalid = lk.notna().all(axis=1).to_numpy()
    rvalid = rk.notna().all(axis=1).to_numpy()
    lpos = lk[lvalid].assign(__l=np.flatnonzero(lvalid))
    rpos = rk[rvalid].assign(__r=np.flatnonzero(rvalid))
    pairs = lpos.merge(rpos, on=keys, how="inner")[["__l", "__r"]]
    left_only = np.setdiff1d(np.arange(len(left)), pairs["__l"].to_numpy())
    right_only = np.setdiff1d(np.arange(len(right)), pairs["__r"].to_numpy())
    rows = pd.concat([pairs, pd.DataFrame({"__l": left_only, "__r": -1}),
                      pd.DataFrame({"__l": -1, "__r": right_only})], ignore_index=True).astype("int64")
    rows = rows.assign(_o=(rows["__l"] < 0).astype(int)).sort_values(["_o", "__l", "__r"], kind="mergesort")
    li, ri = rows["__l"].to_numpy(), rows["__r"].to_numpy()

    def take(frame, idx, col):
        values = frame[col].reset_index(drop=True)
        return values.reindex(np.where(idx >= 0, idx, -1)).reset_index(drop=True)

    out = {}
    for k, rkey in zip(keys, right_keys):
        out[k] = take(left, li, k).where(li >= 0, take(right, ri, rkey))
    status = np.where(li < 0, "right_only", np.where(ri < 0, "left_only", "both"))
    out["_status"] = status
    all_match = status == "both"
    for c in compare:
        a, b = take(left, li, c), take(right, ri, c)
        out[f"{c}_left"], out[f"{c}_right"] = a, b
        both_missing = a.isna() & b.isna()
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b) \
                and not pd.api.types.is_bool_dtype(a):
            diff = a.astype("float64") - b.astype("float64")
            out[f"{c}_diff"] = diff
            limit = tolerance * b.astype("float64").abs() if relative else tolerance
            match = (diff.abs() <= limit).fillna(False)
        else:
            match = (a == b).fillna(False)
        match = (match | both_missing).to_numpy() & (status == "both")
        out[f"{c}_match"] = match
        all_match = all_match & match
    out["_match"] = all_match
    return pd.DataFrame(out)
