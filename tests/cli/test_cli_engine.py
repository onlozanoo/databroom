"""CLI tests for the engine options and the convert command."""

import pandas as pd
import polars as pl
import pytest
from typer.testing import CliRunner

from databroom.cli.main import app

runner = CliRunner()


@pytest.fixture
def csv_file(tmp_path):
    path = tmp_path / "data.csv"
    pd.DataFrame({
        "Column Name": [1, 2, None, 4],
        "Año": ["José", "MiXeD CaSe", None, "x"],
        "Empty": [None, None, None, None],
    }).to_csv(path, index=False)
    return path


def test_clean_with_polars_engine(csv_file, tmp_path):
    out = tmp_path / "clean.parquet"
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--engine", "polars", "-v", "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert "polars" in result.output
    assert pd.read_parquet(out).columns.tolist() == ["column_name", "ano"]


def test_clean_auto_picks_pandas_for_small_file(csv_file, tmp_path):
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "-v", "-o", str(tmp_path / "o.csv")])
    assert result.exit_code == 0, result.output
    assert "Engine: pandas" in result.output


def test_engine_outputs_match(csv_file, tmp_path):
    outputs = {}
    for engine in ("pandas", "polars"):
        out = tmp_path / f"{engine}.csv"
        result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--engine", engine, "-q", "-o", str(out)])
        assert result.exit_code == 0, result.output
        outputs[engine] = pd.read_csv(out)
    pd.testing.assert_frame_equal(outputs["pandas"], outputs["polars"], check_dtype=False)


def test_invalid_engine(csv_file):
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--engine", "spark"])
    assert result.exit_code == 1


def test_save_parquet_flag(csv_file, tmp_path):
    target = tmp_path / "input_copy.parquet"
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--save-parquet", "--parquet-path", str(target)])
    assert result.exit_code == 0, result.output
    assert pd.read_parquet(target).shape == (4, 3)


def test_fallback_notice_shown_even_when_quiet(csv_file, tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise pl.exceptions.ComputeError("simulated")

    monkeypatch.setattr(pl, "read_csv", broken)
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--engine", "polars", "-q",
                                 "-o", str(tmp_path / "o.csv")])
    assert result.exit_code == 0, result.output
    assert "Parquet bridge used" in result.output
    assert "databroom convert" in result.output


def test_convert_command(csv_file, tmp_path):
    out = tmp_path / "converted.parquet"
    result = runner.invoke(app, ["convert", str(csv_file), "-o", str(out), "--engine", "polars"])
    assert result.exit_code == 0, result.output
    assert pd.read_parquet(out).shape == (4, 3)
    assert "Parquet saved to" in result.output


def test_convert_default_output(csv_file):
    result = runner.invoke(app, ["convert", str(csv_file), "-q"])
    assert result.exit_code == 0, result.output
    assert csv_file.with_suffix(".parquet").exists()


def test_convert_bad_compression(csv_file):
    result = runner.invoke(app, ["convert", str(csv_file), "--compression", "zip"])
    assert result.exit_code == 1


def test_run_accepts_parquet_input(csv_file, tmp_path):
    parquet = tmp_path / "data.parquet"
    pd.read_csv(csv_file).to_parquet(parquet, index=False)
    pipeline = tmp_path / "pipe.json"
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--pipeline-file", str(pipeline), "-q"])
    assert result.exit_code == 0, result.output
    out = tmp_path / "x.csv"
    result = runner.invoke(app, ["run", str(parquet), str(pipeline), "--engine", "polars", "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert pd.read_csv(out).columns.tolist() == ["column_name", "ano"]


def test_generated_code_pins_forced_engine(csv_file, tmp_path):
    script = tmp_path / "script.py"
    result = runner.invoke(app, ["clean", str(csv_file), "--clean-all", "--engine", "polars", "-c", str(script)])
    assert result.exit_code == 0, result.output
    code = script.read_text()
    assert 'engine="polars"' in code
    assert "df = df.clean_all()" in code
