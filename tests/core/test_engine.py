"""Tests for engine selection and backend-agnostic helpers."""

import io

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom.core import engine as eng

MB = 1024 ** 2


class _Upload(io.BytesIO):
    """Mimics a Streamlit UploadedFile (BytesIO + .name + .size)."""

    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name
        self.size = len(data)


@pytest.fixture
def clear_threshold_env(monkeypatch):
    monkeypatch.delenv(eng.THRESHOLD_ENV_VAR, raising=False)


class TestSelectEngine:
    def test_small_file_uses_pandas(self, tmp_path, clear_threshold_env):
        path = tmp_path / "small.csv"
        path.write_text("a,b\n1,2\n")
        engine, reason, size = eng.select_engine(str(path))
        assert engine == eng.PANDAS
        assert size == path.stat().st_size
        assert "<" in reason

    def test_threshold_boundary_uses_polars(self, tmp_path, clear_threshold_env):
        path = tmp_path / "data.csv"
        path.write_bytes(b"x" * 1024)
        threshold_mb = 1024 / MB  # exactly the file size
        assert eng.select_engine(str(path), threshold_mb=threshold_mb)[0] == eng.POLARS
        assert eng.select_engine(str(path), threshold_mb=threshold_mb * 2)[0] == eng.PANDAS

    def test_env_var_threshold(self, tmp_path, monkeypatch):
        path = tmp_path / "data.csv"
        path.write_bytes(b"x" * 2048)
        monkeypatch.setenv(eng.THRESHOLD_ENV_VAR, str(1024 / MB))
        assert eng.select_engine(str(path))[0] == eng.POLARS

    def test_uploaded_file_size(self, clear_threshold_env):
        upload = _Upload(b"a,b\n1,2\n", "file.csv")
        engine, _, size = eng.select_engine(upload, threshold_mb=4 / MB)
        assert size == upload.size
        assert engine == eng.POLARS

    def test_file_like_without_size_keeps_position(self):
        buffer = io.BytesIO(b"0123456789")
        buffer.seek(3)
        assert eng.get_file_size_bytes(buffer) == 10
        assert buffer.tell() == 3

    def test_forced_engine_ignores_size(self, tmp_path):
        path = tmp_path / "tiny.csv"
        path.write_text("a\n1\n")
        engine, reason, _ = eng.select_engine(str(path), engine="polars")
        assert engine == eng.POLARS
        assert "forced" in reason

    def test_invalid_engine(self, tmp_path):
        with pytest.raises(ValueError, match="Unknown engine"):
            eng.select_engine("whatever.csv", engine="spark")

    def test_parquet_uses_uncompressed_size(self, tmp_path, clear_threshold_env):
        # Highly compressible data: tiny file, much larger once decompressed
        path = tmp_path / "data.parquet"
        pd.DataFrame({"a": ["same value"] * 200_000}).to_parquet(path, compression="zstd")
        file_size = path.stat().st_size
        data_size = eng.get_parquet_data_size_bytes(str(path))
        assert data_size > file_size * 5
        threshold_mb = (file_size * 2) / MB  # above the file size, below the data size
        engine, reason, _ = eng.select_engine(str(path), threshold_mb=threshold_mb)
        assert engine == eng.POLARS
        assert "in memory" in reason

    def test_parquet_size_from_uploaded_file(self, tmp_path):
        path = tmp_path / "data.parquet"
        pd.DataFrame({"a": range(1000)}).to_parquet(path)
        upload = _Upload(path.read_bytes(), "data.parquet")
        upload.seek(5)
        assert eng.get_parquet_data_size_bytes(upload) > 0
        assert upload.tell() == 5

    def test_unknown_size_defaults_to_pandas(self, clear_threshold_env):
        assert eng.select_engine("does/not/exist.csv")[0] == eng.PANDAS


class TestHelpers:
    @pytest.fixture
    def frames(self):
        pdf = pd.DataFrame({"a": [1.0, np.nan, 3.0, 3.0], "b": ["x", None, "z", "z"]})
        return pdf, pl.from_pandas(pdf)

    def test_percent_missing_matches(self, frames):
        pdf, pldf = frames
        assert eng.percent_missing(pldf) == pytest.approx(eng.percent_missing(pdf))
        assert eng.total_missing(pldf) == eng.total_missing(pdf) == 2

    def test_polars_nan_counts_as_missing(self):
        pldf = pl.DataFrame({"a": [1.0, float("nan"), None]})
        assert eng.total_missing(pldf) == 2

    def test_duplicates_match(self, frames):
        pdf, pldf = frames
        assert eng.duplicate_count(pldf) == eng.duplicate_count(pdf) == 1

    def test_copy_is_independent(self, frames):
        pdf, pldf = frames
        assert eng.copy_df(pdf) is not pdf
        assert eng.copy_df(pldf) is not pldf

    def test_detect_and_convert(self, frames):
        pdf, pldf = frames
        assert eng.detect_backend(pdf) == eng.PANDAS
        assert eng.detect_backend(pldf) == eng.POLARS
        assert eng.is_polars(eng.convert(pdf, "polars"))
        assert eng.is_pandas(eng.convert(pldf, "pandas"))
        with pytest.raises(ValueError):
            eng.detect_backend([1, 2, 3])
