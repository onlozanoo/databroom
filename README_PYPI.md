# Databroom

Clean and prepare messy DataFrames from the CLI, an interactive GUI or Python, and export every step as
reproducible code: Databroom, pandas, polars, R (tidyverse) or SQL Server (T-SQL).

## Why Databroom?

**Manual pandas approach:**
```python
# 15+ lines of repetitive code
import pandas as pd
import unicodedata

df = pd.read_csv("messy_data.csv")
# Remove empty columns
df = df.loc[:, df.isnull().mean() < 0.9]
# Clean column names
df.columns = df.columns.str.lower().str.replace(' ', '_')
# Remove accents from text values
def clean_text(text):
    if pd.isna(text): return text
    return ''.join(c for c in unicodedata.normalize('NFKD', str(text))
                   if not unicodedata.combining(c))
for col in df.select_dtypes(include=['object']).columns:
    df[col] = df[col].apply(clean_text)
df.to_csv("clean_data.csv", index=False)
```

**Databroom approach:**
```bash
# One-liner equivalent, plus the script that reproduces it
databroom clean messy_data.csv --clean-all --output-file clean_data.csv --output-code clean.py
```

## Installation

```bash
pip install databroom            # engine, API and CLI
pip install "databroom[gui]"     # adds the Streamlit GUI
```

## What's new in 0.9

Better generated code, for front ends that show and export it (such as the Databroom GUI 0.4). Additive:
existing code and pipelines keep working.

- **Scripts read the data the way it was read**: `CodeGenerator.render_script(..., source={"file_type",
  "read_options"})` makes the Databroom, pandas, polars and R scripts repeat the separator, the encoding and the
  Excel sheet, for the main file and for named datasets (`READ_OPTIONS` lists them, so callers can warn about any
  other option). The pandas / polars helpers fall back to latin-1 like Databroom does, and R reads the main file
  by its type (Excel, JSON, Parquet) instead of always with `read_csv`. Without `source=` the output is unchanged.
- **Step lines**: after `render_script`, `CodeGenerator.step_spans` gives `(step, first_line, last_line)` for each
  operation the script repeats, in every language (chained Databroom and R steps included), so an interface can
  point at the code of one step.
- **Jupyter notebooks**: `CodeGenerator.render_notebook(...)` returns an nbformat 4 notebook (JSON text, no new
  dependency): a setup cell, then a markdown heading and a code cell per step, and a summary cell. Python kernel
  for Databroom / pandas / polars, `ir` for R; running its cells in order gives the script's result. T-SQL has
  none.
- The Databroom script writes one chained method per line.

## What's new in 0.8

History & Execution, for front ends that edit a pipeline after the fact (such as the Databroom GUI 0.3). Additive:
existing code and pipelines keep working.

- **History editing** (`databroom.core.history`): `insert_step`, `replace_step`, `move_step`, `set_enabled`,
  `remove_step` and `truncate` edit a list of pipeline v2 steps without changing it and return
  `HistoryChange(steps, first_affected)`; states before `first_affected` stay valid.
- **Execution** (`databroom.core.execution`): `run_steps(..., start=k)` resumes from an already computed state
  (same result as running every step again); `check_steps(data, steps)` reports each step as ok / error /
  disabled / not_run with the columns it leaves, so a change that breaks a later step is shown, never hidden;
  `run_steps(..., datasets=...)` registers the datasets that `join` / `concat` use.
- **Manual cell edits**: the `edit_cells` operation records edits `{row, column, old, new}` as one reproducible
  step (row = position; the step fails when the cell no longer holds `old`, it never edits another value). It
  is translated to pandas, polars and R; `cell_value`, `parse_cell_text` and `cell_parser` help interfaces read
  and parse typed values.
- **Snapshots** (`databroom.core.snapshots`): `write_snapshot(df, path)` freezes a DataFrame as Parquet and
  returns its SHA-256, shape and schema; dataset sources may carry that `sha256`, checked whenever the dataset is
  loaded or a saved pipeline runs, so a pipeline never reads a changed input silently.
- **Fixes**: `cast_types` treats the pandas 3 `str` dtype as text (it returned missing values); generated R
  scripts read Parquet and Excel named datasets with `arrow` / `readxl` (they used `read_csv`); generated
  scripts write file paths as escaped string literals (Windows paths such as `C:\Users\...` broke them).

## What's new in 0.7.1

Additive release for front ends such as the Databroom GUI (no behaviour changes):

- **`databroom.core.execution`**: `run_steps(broom, steps, until=None)` runs pipeline steps in order, skipping
  steps with `"enabled": false` and stopping before step `until`; failures raise `StepExecutionError` with the
  step index. `preview_step(data, function, args, kwargs, sample_rows=1000)` runs one operation on the first rows
  without changing the data or its history.
- **`row_local` operation flag**: `OperationSpec.row_local` (also in `describe()`) tells whether a preview on the
  first rows shows exactly what those rows become (filters, column maps, renames...) or is only approximate
  (sorting, duplicates, aggregates, windows, data-dependent thresholds).
- **Form metadata**: `Param.to_dict()` now also returns `min`, `max`, `must_exist` and `ui`.

## What's new in 0.7

- **Streamlit is optional** (breaking): `pip install databroom` installs the engine, API and CLI only.
  The Streamlit GUI and ydata-profiling moved to the `[gui]` extra; `databroom gui` explains how to add them.
  The engine, registry and code generators never import Streamlit (covered by tests).
- **`src/` layout**: the package now lives in `src/databroom`. Imports are unchanged.
- **Debug log is opt-in**: importing or using Databroom no longer creates a `logs/` folder. Set
  `DATABROOM_DEBUG=1` to write the debug log (to `DATABROOM_LOG_DIR`, default `logs`).
- **Ready for external front ends**: the operation registry, pipeline v2 steps and `Broom.apply` are used by
  the new Databroom GUI (React + FastAPI) through the public Python API.

## What's new in 0.6

- **Delimited text files**: `.txt` and `.tsv` are read as delimited text. `.tsv` uses tab, and the
  separator of a `.txt` file is detected (comma, semicolon, tab or pipe). Works in the API, the CLI, Parquet
  conversion and named datasets, and the generated code passes the separator used.
- **Custom separator in the GUI**: `.txt` / `.tsv` uploads, with the detected separator pre-selected and a
  choice of comma, semicolon, tab, pipe, space or any single character.
- **Column types in the GUI**: the Current Data table shows each column's data type in its header.

## What's new in 0.5

- **Operation catalog**: 51 operations for selection, cleaning, standardization, structure, joins and
  concatenation, aggregation, time series, transformations and validation, covering a 44-item data
  preparation and validation catalog (`databroom catalog`).
- **Code export to five targets**: Databroom, pandas, polars, R (tidyverse) and SQL Server (T-SQL). A step
  that cannot be translated with the same semantics stops the script instead of producing different results.
- **pandas or polars engine**: picked automatically from the file size (polars from 50 MB), or forced with
  `--engine`. Parquet input/output and `databroom convert` for much faster reloads.
- **Safe expressions** for filters, derived columns, conditional rules and validations (whitelisted syntax,
  never `eval`).
- **Named datasets** for joins, reconciliations and referential integrity checks.
- **GUI "Learn" tab**: an interactive example of every operation on demo data, with the result highlighted
  and the equivalent code in every language.
- **GUI in English or Spanish**: switch at the top of the sidebar, or open it with `?lang=es`.

## Quick Start

### Command Line Interface

```bash
# Full cleaning pipeline
databroom clean data.csv --clean-all --output-file cleaned.csv

# Any catalog operation, repeatable, with JSON parameters
databroom clean loans.csv \
  --step 'filter_rows={"where": "balance > 0 and segment in [\"retail\", \"sme\"]"}' \
  --step 'derive={"expressions": {"ead": "balance * ccf"}}' \
  --output-file clean.csv

# Join with another file registered as a named dataset
databroom clean loans.csv --dataset clients=clients.csv \
  --step 'join={"other": "clients", "on": ["client_id"], "how": "left"}' -o joined.csv

# Generate the same steps as polars, R or SQL Server code
databroom clean data.csv --clean-all --output-code clean.R --lang r
databroom clean loans.csv --step 'filter_rows={"where": "balance > 0"}' --output-code clean.sql --lang sql

# Discover operations (with runnable demos)
databroom list
databroom list handle_missing --demo

# Launch the interactive GUI
databroom gui
```

### Python API

```python
from databroom import Broom

broom = Broom.from_file("loans.csv")          # CSV, TSV, Excel, JSON, Parquet
broom.clean_columns()
broom.handle_missing(strategy="median", columns=["balance"], group_by=["segment"])
broom.filter_rows(where="days_past_due < 90")
broom.validate(checks=[{"type": "unique", "columns": ["loan_id"]}], mode="summary", output="quality")

df = broom.get_df()
report = broom.get_dataset("quality")
broom.save("clean.parquet")
```

## CLI commands

| Command | What it does |
|---|---|
| `databroom clean` | Apply operations to a file, save the result, the generated code and the pipeline |
| `databroom run` | Run a saved pipeline (JSON) on another file |
| `databroom convert` | Convert a data file to Parquet |
| `databroom list` | List operations by category, or explain one (`--demo` runs its examples) |
| `databroom catalog` | Show the 44-item coverage catalog (`--check` runs every example on both engines) |
| `databroom gui` | Launch the Streamlit GUI |

Common `clean` options:

```bash
# Smart operations
--clean-all / --clean-columns / --clean-rows
--promote-headers --promote-headers-row-index 1 --promote-headers-keep-row

# Catalog operations and datasets
--step 'name={"param": value}'   # repeatable
--dataset alias=path            # repeatable

# Engine
--engine auto|pandas|polars --save-parquet

# Output
--output-file clean.csv         # CSV, Excel, JSON or Parquet
--output-code script.py         # generated code
--lang py|pandas|polars|r|sql   # code language
--pipeline-file pipeline.json   # reusable pipeline
```

## GUI Interface

```bash
databroom gui
# Opens http://localhost:8501
```

- Drag & drop upload with import preview (CSV, TSV, TXT, Excel, JSON, Parquet, pickle after explicit consent)
- Every catalog operation as a form, plus quick cleaning, column reordering and step back / reset
- Validation results and named datasets in their own tab
- Code export in five languages and downloadable pipelines
- "Learn" tab with an interactive example of every operation
- English / Spanish interface

## Method Chaining

```python
from databroom import Broom

df = (Broom.from_csv("messy_data.csv")
      .promote_headers(row_index=1)
      .clean_columns(empty_threshold=0.8)
      .clean_rows(snakecase=False)
      .get_df())
```

## License

MIT License - see LICENSE file for details.
