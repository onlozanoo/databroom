"""
Drag-and-drop column sorter for the Databroom GUI.

A dependency-free Streamlit custom component: the frontend is a single static
HTML file (``databroom/gui/static/column_sorter/index.html``) speaking the
Streamlit component protocol directly, so no Node build step or third-party
package is required.
"""

from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import streamlit.components.v1 as components

_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "static" / "column_sorter"

_column_sorter = components.declare_component("column_sorter", path=str(_FRONTEND_DIR))

# Interface texts of the frontend (English source texts, translated by the caller)
LABELS = {
    "filter": "Filter columns…",
    "empty": "No columns match the filter.",
    "hint": "Drag to reorder · Alt+↑/↓ moves the focused column",
    "list": "Column order",
    "position": "original position",
    "first": "Move to first",
    "up": "Move up",
    "down": "Move down",
    "last": "Move to last",
    "moved": "{n} moved",
    "unchanged": "Original order",
}


def column_sorter(
    items: Sequence[str],
    original: Sequence[str],
    dtypes: Optional[Dict[str, str]] = None,
    layout: str = "list",
    max_height: int = 360,
    show_filter: bool = True,
    show_hint: bool = True,
    key: Optional[str] = None,
    on_change: Optional[Callable[[], None]] = None,
    labels: Optional[Dict[str, str]] = None,
) -> Optional[List[str]]:
    """Render a sortable list of column names.

    Args:
        items: Column names in the pending (displayed) order.
        original: Column names in the DataFrame's current order; used to
            highlight the columns the user has moved.
        dtypes: Optional mapping of column name to a short dtype label.
        layout: ``"list"`` (single column, for the sidebar) or ``"grid"``
            (multi-column, for wide containers such as dialogs).
        max_height: Maximum height in pixels of the scrollable area.
        show_filter: Show the text box that highlights matching columns.
        show_hint: Show the keyboard/drag hint under the list.
        key: Streamlit widget key; the latest order is stored under it.
        on_change: Callback fired when the user changes the order.
        labels: Interface texts by id (see :data:`LABELS`), already translated;
            missing ones are shown in English.

    Returns:
        The last order sent by the frontend, or ``None`` if the user has not
        interacted with this instance yet.
    """
    return _column_sorter(
        items=[str(c) for c in items],
        original=[str(c) for c in original],
        dtypes=dtypes or {},
        layout=layout,
        max_height=int(max_height),
        show_filter=bool(show_filter),
        hide_hint=not show_hint,
        key=key,
        on_change=on_change,
        labels=dict(labels or {}),
        default=None,
    )


def moved_columns(original: Sequence[str], new_order: Sequence[str]) -> List[str]:
    """Return the columns that were explicitly moved, in their new order.

    Columns on the longest subsequence that kept its relative order are
    considered untouched (they only shifted to make room); the rest are the
    ones the user dragged.
    """
    position = {col: i for i, col in enumerate(original)}
    indices = [position[c] for c in new_order if c in position]

    tails: List[int] = []
    tail_pos: List[int] = []
    prev = [-1] * len(indices)
    for i, value in enumerate(indices):
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if tails[mid] < value:
                lo = mid + 1
            else:
                hi = mid
        if lo == len(tails):
            tails.append(value)
            tail_pos.append(i)
        else:
            tails[lo] = value
            tail_pos[lo] = i
        prev[i] = tail_pos[lo - 1] if lo > 0 else -1

    keep = set()
    k = tail_pos[-1] if tail_pos else -1
    while k >= 0:
        keep.add(indices[k])
        k = prev[k]

    return [c for c in new_order if c in position and position[c] not in keep]
