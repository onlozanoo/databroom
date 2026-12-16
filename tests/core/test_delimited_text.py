"""Delimited text files: .txt / .tsv loading, separator detection and the separator in generated code."""

import io
import subprocess
import sys

import pandas as pd
import pytest

from databroom import Broom, convert_to_parquet
from databroom.core import file_io
from databroom.generators.base import CodeGenerator
from databroom.gui.components.file_upload import parse_custom_separator

ROWS = [["id", "name", "amount"], ["1", "Alice", "10.5"], ["2", "Bob", "20"], ["3", "Chloé", "7"]]


def _text(sep):
    return "\n".join(sep.join(row) for row in ROWS) + "\n"


class _Upload(io.BytesIO):
    """Mimics a Streamlit UploadedFile (BytesIO with a name)."""

    def __init__(self, data, name):
        super().__init__(data)
        self.name = name


@pytest.mark.parametrize("sep", [",", ";", "\t", "|"])
def test_sniff_separator(tmp_path, sep):
    path = tmp_path / "data.txt"
    path.write_text(_text(sep), encoding="utf-8")
    assert file_io.sniff_separator(str(path)) == sep


def test_sniff_separator_single_column_falls_back_to_default(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("name\nAlice\nBob\n", encoding="utf-8")
    assert file_io.sniff_separator(str(path)) == ","


def test_sniff_separator_rewinds_uploads():
    upload = _Upload(_text(";").encode("utf-8"), "data.txt")
    assert file_io.sniff_separator(upload) == ";"
    assert upload.tell() == 0


@pytest.mark.parametrize("engine", ["pandas", "polars"])
@pytest.mark.parametrize("sep", [";", "\t", "|", ","])
def test_txt_file_loads_with_detected_separator(tmp_path, engine, sep):
    path = tmp_path / "data.txt"
    path.write_text(_text(sep), encoding="utf-8")
    broom = Broom.from_file(str(path), engine=engine)
    df = broom.to_pandas()
    assert list(df.columns) == ["id", "name", "amount"]
    assert df["name"].tolist() == ["Alice", "Bob", "Chloé"]
    assert broom.load_report.separator == sep
    assert broom.load_report.fallback_used is False


def test_tsv_defaults_to_tab(tmp_path):
    path = tmp_path / "data.tsv"
    path.write_text(_text("\t"), encoding="utf-8")
    broom = Broom.from_file(str(path))
    assert list(broom.get_df().columns) == ["id", "name", "amount"]
    assert broom.load_report.separator == "\t"


def test_csv_keeps_comma_default_and_explicit_sep_wins(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text(_text(";"), encoding="utf-8")
    assert Broom.from_file(str(path)).load_report.separator == ","  # .csv is never guessed
    txt = tmp_path / "data.txt"
    txt.write_text(_text(";"), encoding="utf-8")
    broom = Broom.from_file(str(txt), sep=",")
    assert list(broom.get_df().columns) == ["id;name;amount"]


@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_custom_separator(tmp_path, engine):
    path = tmp_path / "data.txt"
    path.write_text(_text("~"), encoding="utf-8")
    broom = Broom.from_file(str(path), engine=engine, sep="~")
    assert broom.to_pandas()["name"].tolist() == ["Alice", "Bob", "Chloé"]
    assert broom.load_report.separator == "~"


def test_uploaded_txt_file():
    upload = _Upload(_text("|").encode("utf-8"), "export.TXT")
    broom = Broom.from_file(upload)
    assert broom.to_pandas()["amount"].tolist() == [10.5, 20, 7]


def test_convert_txt_to_parquet(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text(_text("\t"), encoding="utf-8")
    out = convert_to_parquet(str(path), engine="polars")
    assert list(pd.read_parquet(out).columns) == ["id", "name", "amount"]


def test_dataset_keeps_detected_separator(tmp_path):
    main = tmp_path / "main.csv"
    main.write_text(_text(","), encoding="utf-8")
    other = tmp_path / "other.txt"
    other.write_text(_text(";"), encoding="utf-8")
    broom = Broom.from_file(str(main))
    broom.add_dataset("other", str(other))
    source = broom.pipeline.datasets.sources()["other"]
    assert source["read_options"]["sep"] == ";"


@pytest.mark.parametrize("text,expected", [("~", "~"), ("\\t", "\t"), ("", None), ("ab", None), (None, None)])
def test_parse_custom_separator(text, expected):
    assert parse_custom_separator(text) == expected


# ---------------------------------------------------------------------------
# Generated code
# ---------------------------------------------------------------------------

def _script(language, csv_sep, datasets=None):
    broom = Broom(pd.DataFrame({"A b": [1, 2]}))
    broom.standardize_column_names()
    gen = CodeGenerator(language)
    gen.load_history(broom.get_history(), datasets=datasets)
    return gen.render_script(data_filename="data.txt", csv_sep=csv_sep)


def test_generated_code_passes_the_separator():
    assert "read_data(\"data.txt\", sep=';')" in _script("pandas", ";")
    assert "read_data(\"data.txt\", sep='\\t')" in _script("polars", "\t")
    assert "pl.read_csv(path, separator=sep)" in _script("polars", "\t")
    assert "Broom.from_file(\"data.txt\", sep='|')" in _script("python", "|")
    assert "read_delim(\"data.txt\", delim = ';'" in _script("r", ";")
    assert "read_csv(\"data.txt\", show_col_types = FALSE)" in _script("r", ",")
    assert "read_data(\"data.txt\")" in _script("pandas", None)


def test_generated_code_passes_dataset_separator():
    datasets = {"other": {"path": "other.txt", "file_type": "csv", "read_options": {"sep": "\t"}}}
    assert "read_data(\"other.txt\", sep='\\t')" in _script("pandas", None, datasets)
    assert "add_dataset(\"other\", \"other.txt\", sep='\\t')" in _script("python", None, datasets)


def test_generated_pandas_script_runs_on_txt(tmp_path):
    data = tmp_path / "data.txt"
    data.write_text("A b;C\n1;2\n", encoding="utf-8")
    broom = Broom.from_file(str(data))
    broom.standardize_column_names()
    gen = CodeGenerator("pandas")
    gen.load_history(broom.get_history())
    script = tmp_path / "script.py"
    script.write_text(gen.render_script(data_filename=str(data).replace("\\", "/"),
                                        csv_sep=broom.load_report.separator), encoding="utf-8")
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "(1, 2)" in result.stdout
