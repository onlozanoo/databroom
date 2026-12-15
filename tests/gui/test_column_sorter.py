"""Tests for the drag-and-drop column sorter helpers."""

import pytest

from databroom.gui.components.column_sorter import moved_columns


@pytest.mark.parametrize(
    "original, new_order, expected",
    [
        (["a", "b", "c", "d"], ["a", "b", "c", "d"], []),
        # Dragging one column to the front only reports that column
        (["a", "b", "c", "d"], ["d", "a", "b", "c"], ["d"]),
        (["a", "b", "c", "d"], ["b", "c", "d", "a"], ["a"]),
        (["a", "b", "c", "d", "e"], ["a", "d", "b", "c", "e"], ["d"]),
        # Swapping two adjacent columns reports one of them
        (["a", "b", "c"], ["b", "a", "c"], ["b"]),
        # Reversal: all but one column moved
        (["a", "b", "c"], ["c", "b", "a"], ["c", "b"]),
        ([1, 2, 3], [3, 1, 2], [3]),
        ([], [], []),
    ],
)
def test_moved_columns(original, new_order, expected):
    assert moved_columns(original, new_order) == expected
