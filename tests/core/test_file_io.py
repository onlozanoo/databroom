"""Tests for file reading/writing on both engines, Parquet conversion and the Parquet bridge."""

import io
import json
import warnings
from pathlib import Path

import pandas as pd
import polars as pl
import pyarrow.parquet as pq
import pytest

from databroom import Broom, convert_to_parquet
from databroom.core import file_io
from databroom.core.file_io import DatabroomFallbackWarning

DATA = pd.DataFrame({
    "name": ["Alice", "Bob", "Chloé"],
    "age": [25, 30, 35],
    "city": ["New York", "London", "Paris"],
})


@pytest.fixture
def files(tmp_path):
    paths = {
        "csv": tmp_path / "data.csv",
        "excel": tmp_path / "data.xlsx",
        "json": tmp_path / "data.json",
        "parquet": tmp_path / "data.parquet",
    }
    DATA.to_csv(paths["csv"], index=False)
    DATA.to_excel(paths["excel"], index=False)
    DATA.to_json(paths["json"], orient="records")
    DATA.to_parquet(paths["parquet"], index=False)
    return paths


@pytest.mark.parametrize("file_type", ["csv", "excel", "json", "parquet"])
@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_read_each_format_on_each_engine(files, file_type, engine):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DatabroomFallbackWarning)  # these must load directly
        broom = Broom.from_file(str(files[file_type]), engine=engine)
    assert broom.engine == engine
    assert broom.load_report.fallback_used is False
    result = broom.to_pandas()
    assert list(result.columns) == list(DATA.columns)
    assert result["name"].tolist() == DATA["name"].tolist()
    assert [int(v) for v in result["age"]] == DATA["age"].tolist()


def test_auto_engine_uses_threshold(files):
    assert Broom.from_file(str(files["csv"])).engine == "pandas"
    assert Broom.from_file(str(files["csv"]), polars_threshold_mb=0).engine == "polars"


def test_pandas_style_csv_kwargs_translated_for_polars(tmp_path):
    path = tmp_path / "semi.csv"
    path.write_text("a;b\n1;2\n3;4\n5;6\n", encoding="utf-8")
    broom = Broom.from_csv(str(path), engine="polars", sep=";", encoding="utf-8", header=0, nrows=2)
    assert broom.engine == "polars"
    assert broom.get_df().shape == (2, 2)
    assert broom.load_report.fallback_used is False


def test_latin1_csv_on_polars(tmp_path):
    path = tmp_path / "latin.csv"
    path.write_bytes("name\nJosé\n".encode("latin-1"))
    broom = Broom.from_file(str(path), engine="polars")
    assert broom.get_df()["name"].to_list() == ["José"]


@pytest.mark.parametrize("orient,direct", [
    ("records", True),    # list of records: polars reads it directly
    ("columns", False),   # pandas' default layout: polars would misread it as 1 row of structs
    ("index", False),
    ("values", False),
])
def test_json_layouts_match_pandas_on_polars(tmp_path, orient, direct):
    path = tmp_path / f"{orient}.json"
    DATA.to_json(path, orient=orient)
    expected = pd.read_json(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DatabroomFallbackWarning)
        broom = Broom.from_file(str(path), engine="polars")
    assert broom.engine == "polars"
    assert broom.load_report.fallback_used is (not direct)
    result = broom.to_pandas()
    assert result.shape == expected.shape
    assert result.astype(str).values.tolist() == expected.astype(str).values.tolist()


def test_ndjson_read_directly_by_polars(tmp_path):
    path = tmp_path / "lines.json"
    DATA.to_json(path, orient="records", lines=True)
    broom = Broom.from_file(str(path), engine="polars")
    assert broom.load_report.fallback_used is False
    assert broom.get_df().shape == DATA.shape


def test_uploaded_file_object(files):
    upload = io.BytesIO(files["parquet"].read_bytes())
    upload.name = "uploaded.parquet"
    broom = Broom.from_file(upload, engine="polars")
    assert broom.get_df().shape == DATA.shape


@pytest.mark.parametrize("ext", [".csv", ".xlsx", ".json", ".parquet"])
@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_write_round_trip(tmp_path, ext, engine):
    broom = Broom(DATA.copy() if engine == "pandas" else pl.from_pandas(DATA))
    out = tmp_path / f"out{ext}"
    broom.save(str(out))
    back = Broom.from_file(str(out), engine="pandas").get_df()
    assert back["name"].tolist() == DATA["name"].tolist()


def test_parquet_bytes_with_mixed_object_column():
    df = pd.DataFrame({"mixed": [1, "text", None, 4.5]})
    data = file_io.to_parquet_bytes(df)
    # Read the stored values with pyarrow: pandas 3 turns a missing text value into NaN on read.
    back = pq.read_table(io.BytesIO(data))
    assert back.column("mixed").to_pylist() == ["1", "text", None, "4.5"]


class TestConvertToParquet:
    @pytest.mark.parametrize("engine", ["pandas", "polars"])
    def test_csv_conversion(self, files, tmp_path, engine):
        out = convert_to_parquet(str(files["csv"]), str(tmp_path / "out.parquet"), engine=engine)
        assert pd.read_parquet(out)["name"].tolist() == DATA["name"].tolist()

    def test_default_output_path(self, files):
        out = Broom.convert_to_parquet(str(files["json"]))
        assert out == str(files["json"].with_suffix(".parquet"))
        assert pd.read_parquet(out).shape == DATA.shape

    def test_parquet_input_gets_new_name(self, files):
        out = convert_to_parquet(str(files["parquet"]))
        assert Path(out).name == "data_converted.parquet"

    def test_excel_and_compression(self, files, tmp_path):
        out = convert_to_parquet(str(files["excel"]), str(tmp_path / "x.parquet"), compression="none")
        assert pd.read_parquet(out).shape == DATA.shape

    def test_missing_file(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            convert_to_parquet(str(tmp_path / "nope.csv"))

    def test_broom_to_parquet(self, tmp_path):
        broom = Broom(pl.from_pandas(DATA)).clean_columns()
        out = broom.to_parquet(str(tmp_path / "clean"))
        assert out.endswith(".parquet")
        assert pd.read_parquet(out).shape == DATA.shape


class TestParquetBridge:
    def test_bridge_when_polars_fails(self, files, monkeypatch, tmp_path):
        def broken_read_csv(*args, **kwargs):
            raise pl.exceptions.ComputeError("simulated polars failure")

        monkeypatch.setattr(pl, "read_csv", broken_read_csv)

        with pytest.warns(DatabroomFallbackWarning, match="temporary Parquet"):
            broom = Broom.from_file(str(files["csv"]), engine="polars")

        report = broom.load_report
        assert broom.engine == "polars"
        assert report.fallback_used is True
        assert "simulated polars failure" in report.fallback_reason
        assert Path(report.temp_parquet_path).exists()
        assert broom.get_df()["name"].to_list() == DATA["name"].tolist()

        saved = broom.save_temp_parquet(str(tmp_path / "keep.parquet"))
        assert pd.read_parquet(saved).shape == DATA.shape

    def test_bridge_for_json_layout_polars_cannot_read(self, tmp_path):
        path = tmp_path / "split.json"
        path.write_text(json.dumps(json.loads(DATA.to_json(orient="split"))))
        with pytest.warns(DatabroomFallbackWarning):
            broom = Broom.from_json(str(path), engine="polars", orient="split")
        assert broom.engine == "polars"
        assert broom.load_report.fallback_used
        assert broom.get_df().shape == DATA.shape

    def test_bridge_handles_mixed_types(self, tmp_path):
        path = tmp_path / "mixed.json"
        path.write_text(json.dumps([{"v": 1}, {"v": "text"}, {"v": None}]))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DatabroomFallbackWarning)
            broom = Broom.from_file(str(path), engine="polars")
        assert broom.engine == "polars"
        assert broom.get_df().height == 3

    def test_preview_never_writes_temp_file(self, files, monkeypatch):
        monkeypatch.setattr(pl, "read_csv", lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
        before = set(file_io._temp_files)
        broom = Broom.from_file(str(files["csv"]), engine="polars", nrows=2)
        assert broom.engine == "polars"
        assert broom.load_report.fallback_used is False
        assert set(file_io._temp_files) == before

    def test_save_temp_parquet_without_bridge_raises(self, files):
        broom = Broom.from_file(str(files["csv"]), engine="polars")
        with pytest.raises(ValueError, match="No temporary Parquet"):
            broom.save_temp_parquet()
