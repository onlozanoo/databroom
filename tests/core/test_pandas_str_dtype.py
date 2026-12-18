"""pandas 3 reads text as the 'str' dtype (StringDtype with NaN as missing value), not object.

pandas 2.3 can build that dtype too, so these checks run on both versions.
"""

import numpy as np
import pandas as pd
import pytest

from databroom.core.backends.pandas.table import cast_types

STR = pd.StringDtype("python", na_value=np.nan)

CASES = {
    "int": ["1", " 2 ", None],
    "float": ["1.5", "2", None],
    "date": ["2024-01-31", "2024-02-01", None],
    "datetime": ["2024-01-31 10:30:00", "2024-02-01T08:00:00", None],
    "bool": ["yes", "False", None],
    "str": ["a", "b", None],
    "category": ["a", "b", None],
}


@pytest.mark.parametrize("target", sorted(CASES))
def test_str_dtype_casts_like_object(target):
    values = CASES[target]
    as_str = cast_types(pd.DataFrame({"a": pd.Series(values, dtype=STR)}), {"a": target})["a"]
    as_object = cast_types(pd.DataFrame({"a": pd.Series(values, dtype=object)}), {"a": target})["a"]
    assert str(as_str.dtype) == str(as_object.dtype)
    assert as_str.isna().tolist() == as_object.isna().tolist()
    assert as_str.dropna().astype(str).tolist() == as_object.dropna().astype(str).tolist()


def test_str_dtype_reports_bad_values():
    df = pd.DataFrame({"a": pd.Series(["1", "x"], dtype=STR)})
    with pytest.raises(Exception, match="x"):
        cast_types(df, {"a": "int"})
