"""Import / export additions: pickle (explicit trust only) and clipboard."""

import json

import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.core import file_io
from databroom.core.file_io import UntrustedPickleError
from databroom.core.pipeline_io import FORMAT_NAME


@pytest.fixture
def frame():
    return pd.DataFrame({"a": [1, 2], "b": ["x", None]})


def test_pickle_requires_trust(frame, tmp_path):
    path = tmp_path / "data.pkl"
    frame.to_pickle(path)
    with pytest.raises(UntrustedPickleError, match="trust_pickle=True"):
        Broom.from_pickle(str(path))
    with pytest.raises(UntrustedPickleError):
        Broom.from_file(str(path))
    broom = Broom.from_pickle(str(path), trust_pickle=True)
    pd.testing.assert_frame_equal(broom.get_df(), frame)
    polars_broom = Broom.from_pickle(str(path), trust_pickle=True, engine="polars")
    assert isinstance(polars_broom.get_df(), pl.DataFrame)


def test_pickle_must_contain_a_dataframe(tmp_path):
    path = tmp_path / "obj.pkl"
    pd.to_pickle({"not": "a frame"}, path)
    with pytest.raises(ValueError, match="does not contain a DataFrame"):
        Broom.from_pickle(str(path), trust_pickle=True)


def test_pipeline_never_loads_pickles(frame, tmp_path):
    frame.to_pickle(tmp_path / "lookup.pkl")
    path = tmp_path / "p.json"
    path.write_text(json.dumps({
        "format": FORMAT_NAME, "version": 2,
        "datasets": {"lookup": {"path": "lookup.pkl", "file_type": "pickle",
                                "read_options": {"trust_pickle": True}}},
        "steps": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="never loaded from a pipeline file"):
        Broom(frame).run_pipeline(path=str(path))
    # registering it explicitly works, and trust is not saved
    broom = Broom(frame).add_dataset("lookup", str(tmp_path / "lookup.pkl"), trust_pickle=True)
    broom.run_pipeline(path=str(path))
    saved = tmp_path / "saved.json"
    broom.save_pipeline(str(saved))
    assert "trust_pickle" not in saved.read_text(encoding="utf-8")


def test_clipboard_uses_engine_writer(frame, monkeypatch):
    calls = []
    monkeypatch.setattr(pd.DataFrame, "to_clipboard", lambda self, **kw: calls.append(("pandas", kw)))
    monkeypatch.setattr(pl.DataFrame, "write_clipboard", lambda self, **kw: calls.append(("polars", kw)))
    Broom(frame).to_clipboard()
    Broom(pl.from_pandas(frame)).to_clipboard()
    assert calls == [("pandas", {"index": False, "excel": True}), ("polars", {"separator": "\t"})]


def test_clipboard_errors_are_clear(frame, monkeypatch):
    def boom(self, **kw):
        raise RuntimeError("no display")
    monkeypatch.setattr(pd.DataFrame, "to_clipboard", boom)
    with pytest.raises(ValueError, match="clipboard is not available"):
        Broom(frame).to_clipboard()


def test_detect_pickle_type():
    assert file_io.detect_file_type("x.pickle") == "pickle"
