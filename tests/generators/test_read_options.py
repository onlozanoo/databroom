"""CORE-090-001: generated scripts read the data file the way it was read (file type, separator, encoding,
Excel sheet), for the main file and for named datasets."""

import glob
import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest

from databroom import Broom
from databroom.generators.base import READ_OPTIONS, CodeGenerator

ROWS = "Código;Ciudad;Importe\n1;Bogotá;10,5\n2;Medellín;7\n3;Cúcuta;\n"


def _rscript():
    found = os.environ.get("DATABROOM_RSCRIPT") or shutil.which("Rscript")
    if not found:
        found = next(iter(sorted(glob.glob("C:/Program Files/R/R-*/bin/Rscript.exe"), reverse=True)), None)
    return found


RSCRIPT = _rscript()


def _r_packages_available(*packages):
    if not RSCRIPT:
        return False
    test = " && ".join(f"requireNamespace('{p}', quietly = TRUE)" for p in packages)
    done = subprocess.run([RSCRIPT, "-e", f"quit(status = if ({test}) 0 else 1)"], capture_output=True)
    return done.returncode == 0


R_READY = _r_packages_available("tidyverse", "readxl", "jsonlite")


def _script(language, path, source=None, datasets=None, **kwargs):
    broom = Broom(pd.DataFrame({"A b": [1, 2]}))
    broom.standardize_column_names()
    gen = CodeGenerator(language)
    gen.load_history(broom.get_history(), datasets=datasets)
    return gen.render_script(data_filename=path, source=source, **kwargs)


@pytest.fixture
def files(tmp_path):
    """The same table as latin-1 ';' text, as the second sheet of a workbook and as JSON records."""
    latin = tmp_path / "datos.csv"
    latin.write_bytes(ROWS.encode("latin-1"))
    expected = pd.read_csv(latin, sep=";", encoding="latin-1")
    workbook = tmp_path / "datos.xlsx"
    with pd.ExcelWriter(workbook) as writer:
        pd.DataFrame({"x": [0]}).to_excel(writer, sheet_name="Portada", index=False)
        expected.to_excel(writer, sheet_name="Datos", index=False)
    records = tmp_path / "datos.json"
    expected.to_json(records, orient="records", force_ascii=False)
    return {"csv": latin, "excel": workbook, "json": records}


def test_the_read_options_scripts_repeat():
    assert READ_OPTIONS == ("sep", "encoding", "sheet_name")


def test_python_calls_repeat_the_read_options():
    source = {"file_type": "csv", "read_options": {"sep": ";", "encoding": "latin-1"}}
    assert "Broom.from_file(\"d.csv\", sep=';', encoding='latin-1')" in _script("broom", "d.csv", source)
    assert "read_data(\"d.csv\", sep=';', encoding='latin-1')" in _script("pandas", "d.csv", source)
    excel = {"file_type": "excel", "read_options": {"sheet_name": "Datos"}}
    assert "read_data(\"d.xlsx\", sheet_name='Datos')" in _script("polars", "d.xlsx", excel)
    # options of another file type are not written (an Excel sheet means nothing for text)
    assert "read_data(\"d.csv\")" in _script("pandas", "d.csv", {"read_options": {"sheet_name": "Datos"}})
    datasets = {"other": {"path": "o.csv", "file_type": "csv", "read_options": {"encoding": "cp1252"}}}
    assert "add_dataset(\"other\", \"o.csv\", encoding='cp1252')" in _script("broom", "d.csv", datasets=datasets)


def test_csv_sep_and_source_agree():
    # csv_sep (CLI, legacy GUI) still works, and a separator in the source wins
    assert "read_data(\"d.txt\", sep='|')" in _script("pandas", "d.txt", csv_sep="|")
    source = {"file_type": "csv", "read_options": {"sep": "\t"}}
    assert "read_data(\"d.txt\", sep='\\t')" in _script("pandas", "d.txt", source, csv_sep=",")


def test_r_reads_the_main_file_by_its_type():
    excel = _script("r", "d.xlsx", {"file_type": "excel", "read_options": {"sheet_name": "Datos"}})
    assert 'df_original <- readxl::read_excel("d.xlsx", sheet = "Datos")' in excel
    assert "# Required packages: tidyverse, stringi, readxl" in excel  # stringi: standardize_column_names
    assert 'readxl::read_excel("d.xlsx", sheet = 2)' in _script("r", "d.xlsx", {"read_options": {"sheet_name": 1}})
    assert 'df_original <- arrow::read_parquet("d.parquet")' in _script("r", "d.parquet")
    assert 'tibble::as_tibble(jsonlite::fromJSON("d.json"))' in _script("r", "d.json")
    latin = _script("r", "d.csv", {"file_type": "csv", "read_options": {"sep": ";", "encoding": "latin-1"}})
    assert ('read_delim("d.csv", delim = \';\', locale = locale(encoding = "ISO-8859-1"), '
            'show_col_types = FALSE)') in latin
    datasets = {"o": {"path": "o.csv", "file_type": "csv", "read_options": {"encoding": "cp1252"}}}
    assert ('datasets[["o"]] <- read_csv("o.csv", locale = locale(encoding = "windows-1252"), '
            'show_col_types = FALSE)') in _script("r", "d.csv", datasets=datasets)


def _run_python(code, folder):
    script = folder / "script.py"
    out = folder / "out.csv"
    script.write_text(code + "\n_df = df_cleaned.to_pandas() if hasattr(df_cleaned, 'to_pandas') else df_cleaned\n"
                      f"_df.to_csv({str(out)!r}, index=False)\n", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8",
                          cwd=folder, env=env, timeout=180)
    assert done.returncode == 0, done.stderr
    return pd.read_csv(out, dtype=str)


def _expected(path, **options):
    broom = Broom.from_file(str(path), engine="pandas", **options)
    broom.standardize_column_names()
    return broom, broom.get_df()


CASES = [
    ("csv", {"file_type": "csv", "read_options": {"sep": ";", "encoding": "latin-1"}}),
    ("csv", {"file_type": "csv", "read_options": {"sep": ";"}}),  # automatic: Databroom falls back to latin-1
    ("excel", {"file_type": "excel", "read_options": {"sheet_name": "Datos"}}),
    ("json", {"file_type": "json", "read_options": {}}),
]


@pytest.mark.parametrize("language", ["broom", "pandas", "polars"])
@pytest.mark.parametrize("kind, source", CASES)
def test_python_scripts_read_the_file_like_databroom(files, tmp_path, language, kind, source):
    broom, expected = _expected(files[kind], **source["read_options"])
    gen = CodeGenerator(language)
    gen.load_history(broom.get_history())
    code = gen.render_script(data_filename=str(files[kind]), source=source)
    result = _run_python(code, tmp_path)
    assert list(result.columns) == list(expected.columns)
    assert len(result) == len(expected) == 3
    assert result.iloc[:, 1].tolist() == ["Bogotá", "Medellín", "Cúcuta"]


@pytest.mark.skipif(not R_READY, reason="Rscript with tidyverse, readxl and jsonlite not available")
@pytest.mark.parametrize("kind, source", [CASES[0], CASES[2], CASES[3]])
def test_r_scripts_read_the_file_like_databroom(files, tmp_path, kind, source):
    broom, expected = _expected(files[kind], **source["read_options"])
    gen = CodeGenerator("r")
    gen.load_history(broom.get_history())
    code = gen.render_script(data_filename=str(files[kind]), source=source)
    out = tmp_path / "out.csv"
    script = tmp_path / "script.R"
    script.write_text(code + f"\nwrite_csv(df_cleaned, {str(out).replace(chr(92), '/')!r})\n", encoding="utf-8")
    done = subprocess.run([RSCRIPT, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0, done.stderr
    result = pd.read_csv(out, dtype=str, encoding="utf-8")
    assert list(result.columns) == list(expected.columns)
    assert result.iloc[:, 1].tolist() == ["Bogotá", "Medellín", "Cúcuta"]
