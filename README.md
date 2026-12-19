# 🧹 Databroom

*A powerful DataFrame cleaning tool with **Command Line Interface**, **Interactive GUI**, and **Programmatic API** - automatically generates reproducible **Python/pandas**, **R/tidyverse** code, and **CLI** Commands*

[![PyPI version](https://badge.fury.io/py/databroom.svg)](https://pypi.org/project/databroom/)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

🌐 [**Try the Demo App**](https://databroom.streamlit.app/) – Interactive GUI in the browser, no install needed.

<p align='center'>
<img width="612" height="612" alt="Image" src="https://github.com/user-attachments/assets/33b7c8fe-4aee-4459-ab68-61ff4004ac98" />
</p>

## 📑 Table of Contents

- [🧹 Databroom](#-databroom)
  - [📑 Table of Contents](#-table-of-contents)
  - [🆚 Why Databroom?](#-why-databroom)
    - [**The Problem: Manual Data Cleaning is Tedious**](#the-problem-manual-data-cleaning-is-tedious)
    - [**The Benefits**](#the-benefits)
    - [**When to Use Databroom**](#when-to-use-databroom)
  - [🚀 Quick Start](#-quick-start)
    - [Installation](#installation)
    - [Command Line Interface (Primary Interface)](#command-line-interface-primary-interface)
    - [Interactive GUI](#interactive-gui)
    - [GUI Screenshots](#gui-screenshots)
    - [Programmatic API](#programmatic-api)
  - [✨ Features](#-features)
    - [**🖥️ Command Line Interface**](#️-command-line-interface)
    - [**🎨 Interactive GUI**](#-interactive-gui)
    - [**⚙️ Programmatic API**](#️-programmatic-api)
    - [**🔄 Code Generation**](#-code-generation)
  - [🧰 Available Cleaning Operations](#-available-cleaning-operations)
    - [CLI Parameters](#cli-parameters)
  - [📊 Example Workflows](#-example-workflows)
    - [**Data Science Pipeline**](#data-science-pipeline)
    - [**R/Tidyverse Workflow**](#rtidyverse-workflow)
    - [**Batch Processing Setup**](#batch-processing-setup)
  - [🏗️ Architecture](#️-architecture)
  - [🛠️ Development](#️-development)
    - [Local Development](#local-development)
    - [Testing](#testing)
    - [Code Quality](#code-quality)
  - [📈 Project Status](#-project-status)
  - [🤝 Contributing](#-contributing)
    - [**Ways to Contribute**](#ways-to-contribute)
  - [📄 License](#-license)
  - [🔗 Links](#-links)

---

## 🆚 Why Databroom? 

### **The Problem: Manual Data Cleaning is Tedious**

**With pandas (manual approach):**
```python
# Pandas approach: ~50 lines of code
import pandas as pd
import unicodedata
import numpy as np

df = pd.read_excel("survey_data.xlsx")

# Remove empty columns
empty_threshold = 0.8
df = df.dropna(axis=1, thresh=int(empty_threshold * len(df)))

# Remove empty rows  
df = df.dropna(how='all')

# Fix column names
df.columns = df.columns.str.lower()
df.columns = df.columns.str.replace(' ', '_')
df.columns = df.columns.str.replace('[^a-z0-9_]', '', regex=True)

# Normalize text in all string columns
def clean_text(text):
    if pd.isna(text) or not isinstance(text, str):
        return text
    # Remove accents
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return text

string_columns = df.select_dtypes(include=['object']).columns
for col in string_columns:
    df[col] = df[col].apply(clean_text)

df.to_csv("cleaned_survey.csv", index=False)
```

**Databroom approach:**
```bash
databroom clean survey_data.xlsx \
  --clean-all \
  --empty-threshold 0.8 \
  --output-file cleaned_survey.csv \
  --output-code survey_cleaning.py \
  --verbose
```

**Result:** Same output, 1 command, includes reproducible script generation.
### **The Benefits**

| Feature | Manual Pandas | Databroom |
|---------|---------------|-----------|
| **Lines of code** | ~20+ lines | 1 command |
| **Time to implement** | 10-15 minutes | 10 seconds |
| **Error prone** | High (manual logic) | Low (tested operations) |
| **Reproducible** | Need to save script | Auto-generates code |
| **Cross-language** | Python only | Python + R output |
| **GUI option** | No | Yes (`databroom gui`) |
| **Parameter tuning** | Manual coding | CLI flags & GUI sliders |

### **When to Use Databroom**

✅ **Perfect for:**
- **🤖 Full automation** - Transform your entire data cleaning pipeline into a single command
- Quick data exploration and cleaning
- Batch processing multiple files
- Learning data cleaning best practices
- Generating reproducible cleaning scripts
- Teams needing consistent data preprocessing
- Converting workflows between Python and R

---

## 🚀 Quick Start

### Installation

```bash
# Engine, API and CLI
pip install databroom

# Verify installation
databroom --version

# Add the Streamlit GUI (streamlit, ydata-profiling)
pip install "databroom[gui]"
```

> **Since 0.7:** Streamlit and ydata-profiling are no longer installed by default.
> `databroom gui` needs the `[gui]` extra.

### Command Line Interface (Primary Interface)

Clean your data files instantly with powerful CLI commands:

```bash
# Smart clean everything (recommended)
databroom clean data.csv --clean-all --output-file clean.csv

# Column cleaning with custom threshold
databroom clean messy.xlsx --clean-columns --empty-threshold 0.8 --output-file cleaned.xlsx

# Complete cleaning pipeline with code generation
databroom clean survey.csv --clean-all --output-code cleaning_script.py --lang python

# Generate R/tidyverse code
databroom clean data.csv --clean-rows --output-code analysis.R --lang r

# Advanced options with verbose output
databroom clean dataset.json --clean-all --no-snakecase --verbose --info

# Launch interactive GUI
databroom gui

# List all available operations
databroom list
```

### Interactive GUI

Launch the web-based interface for visual data cleaning:

```bash
databroom gui
# Opens http://localhost:8501 in your browser
```

New to an operation? The **🎓 Learn** tab (also available before loading any file) has an interactive
example for every operation. You can switch between ready-made scenarios, edit the parameters and see:
- the input and the result, with new, modified and removed values highlighted;
- the same step as an API call, pipeline JSON, CLI command, and pandas / polars / R / SQL Server code.

From there, **"Usar esta operación con mis datos"** loads the operation into the sidebar form. In the terminal,
`databroom list <operation> --demo` explains the operation and runs the same examples.

### GUI Screenshots


<!-- Animated GIF -->

![Animated preview of Databroom GUI showing data upload, cleaning operations, and code export](assets/gui_demo.gif)

<!-- Current Data -->
<p align="center">
<img src="assets/gui_current_data.png" width="800"
     alt="Databroom GUI showing the Current Data tab with a preview of the loaded DataFrame, memory usage, and missing values summary">
</p>

<!-- History & Pipeline -->
<p align="center">
<img src="assets/gui_history.png" width="800"
     alt="Databroom GUI displaying the History & Pipeline tab to view past cleaning steps and save or run a cleaning pipeline">
</p>

<!-- Data Info -->
<p align="center">
<img src="assets/gui_data_info.png" width="800"
     alt="Databroom GUI presenting the Data Info tab with column types, non-null counts, and sample values">
</p>

<!-- Export Code -->
<p align="center">
<img src="assets/gui_code.png" width="800"
     alt="Databroom GUI in the Export Code tab showing auto-generated Python pandas code for the performed cleaning operations">
</p>

### Programmatic API

Use Databroom directly in your Python scripts:

```python
from databroom import Broom

# Load and clean data with method chaining
broom = Broom.from_file('data.csv')
result = broom.clean_all()  # Smart clean everything

# Or use specific operations
result = (broom
    .clean_columns(empty_threshold=0.9)
    .clean_rows())

# Get cleaned DataFrame
cleaned_df = result.get_df()
print(f"Cleaned {cleaned_df.shape[0]} rows × {cleaned_df.shape[1]} columns")

# Generate reproducible code
from databroom import CodeGenerator
generator = CodeGenerator('python')
generator.load_history(result.get_history())
generator.export_code('my_cleaning_pipeline.py')
```

---

## ✨ Features

### **🖥️ Command Line Interface**
- **Instant cleaning** with intuitive flags and parameters
- **Batch processing** capabilities for multiple files
- **Code generation** in Python (Databroom, plain pandas, plain polars), R/tidyverse and SQL Server (T-SQL)
- **Any catalog operation** with `--step 'operation={json}'` and named datasets with `--dataset alias=path`
- **Flexible output** formats (CSV, Excel, JSON, Parquet, clipboard)
- **Rich help** system with examples and colored output
- **Verbose mode** for detailed operation feedback

### **🎨 Interactive GUI**
- **Drag & drop** file upload (CSV, Excel, JSON, Parquet; pickle after an explicit trust confirmation)
- **Operation catalog** panel with a form for every operation, plus additional named datasets
- **Validation & Datasets** tab with validation reports
- **🎓 Learn** tab: an interactive example of every operation on demo data (scenarios, editable parameters,
  highlighted changes, equivalent code in every language)
- **Language switch** (English / Español) at the top of the sidebar; `?lang=es` in the URL opens it in Spanish
- **Live preview** of cleaning operations
- **Interactive parameter tuning** with sliders and inputs
- **Real-time code generation** with syntax highlighting
- **One-click download** of cleaned data and generated scripts
- **Operation history** with undo functionality
- **Pipeline management**: save current cleaning pipelines to JSON and re-upload them to reproduce or continue work

### **⚙️ Programmatic API**
- **Chainable methods** for fluent data cleaning workflows
- **Factory methods** for easy file loading (`from_csv()`, `from_excel()`, etc.)
- **History tracking** for reproducible operations
- **Template-based code generation** with Jinja2
- **Pipeline I/O**: export and load pipelines directly from Python for automated cleaning sessions

### **🔄 Code Generation**
- **Complete scripts** with imports, file loading, and execution
- **Same file reading**: scripts read the data file and named datasets the way they were read (file type,
  separator, encoding, Excel sheet): `render_script(source={"file_type": "excel", "read_options": {"sheet_name": "Data"}})`
- **Five targets**: Databroom API, plain pandas, plain polars, R/tidyverse and SQL Server (T-SQL)
- **Step lines**: after `render_script`, `generator.step_spans` lists `(step, first_line, last_line)` for every
  step, so an editor can highlight the code of one step (chained Databroom and R steps get a line each)
- **Jupyter notebooks**: `render_notebook(...)` returns the same code as an nbformat 4 notebook (setup cell, one
  markdown + code cell per step, summary); Python kernel for the Python targets, IRkernel (`ir`) for R
- **Faithful by design**: steps that cannot be translated with the same semantics are reported, never
  silently changed (see [docs/coverage.md](docs/coverage.md))
- **Template system** for customizable output formats
- **Reproducible workflows** that can be shared and version controlled


---

## 🧰 Available Operations

Databroom covers a catalog of 44 data preparation and validation operations (selection, cleaning,
standardization, structure, integration, aggregation, time series, transformation and validation)
through ~20 generic operations plus presets. Every operation runs on pandas and polars, is stored in
JSON pipelines and is exported to every code target.

- Reference with parameters and examples: [docs/operations.md](docs/operations.md)
- Coverage matrix and limitations: [docs/coverage.md](docs/coverage.md) (`databroom catalog --check`)
- Pipelines, datasets and compatibility: [docs/pipelines.md](docs/pipelines.md)

```python
from databroom import Broom

broom = (Broom.from_file("loans.csv")
         .add_dataset("clients", "clients.csv")
         .normalize_keys(["client_id"])
         .join("clients", on=["client_id"], how="left", validate="m:1")
         .handle_missing("median", columns=["balance"], group_by=["segment"])
         .derive({"ead": "balance * ccf", "expected_loss": "pd * lgd * ead"})
         .case_when("risk", [{"when": "pd >= 0.2", "then": "high"}], default="low")
         .lag("balance", group_by=["loan_id"], order_by=["month"])
         .validate([{"type": "unique", "columns": ["loan_id"]},
                    {"type": "range", "columns": ["pd", "lgd"], "min": 0, "max": 1},
                    {"type": "referential", "columns": ["client_id"], "other": "clients"}],
                   mode="summary", output="quality_report"))
report = broom.get_dataset("quality_report")
```

### Original cleaning operations

| Operation | CLI Flag | Purpose |
|-----------|----------|---------|
| **🧹 Clean All** | `--clean-all` | **Smart clean everything: columns + rows with all operations** |
| **📌 Promote Headers** | `--promote-headers` | **Convert a data row to column headers** |
| **📋 Clean Columns** | `--clean-columns` | Clean column names: snake_case + remove accents + remove empty |
| **📊 Clean Rows** | `--clean-rows` | Clean row data: snake_case + remove accents + remove empty |
| **✏️ Rename Column** | `--rename-column` | Rename a column (pair with `--rename-column-old/--rename-column-new`) |
| **🔀 Reorder Columns** | `--reorder-columns` | Reorder columns by listing the desired leading order |
| **🗑️ Drop Columns** | `--drop-columns` | Remove selected columns from the dataset |
| **📌 Keep Columns** | `--keep-columns` | Retain only the specified columns in the given order |

### CLI Parameters

```bash
# Smart Operations (recommended)
--clean-all                          # Clean everything: columns + rows
--clean-columns                      # Clean column names only
--clean-rows                         # Clean row data only

# Structure Operations
--promote-headers                    # Convert data row to column headers
--promote-headers-row-index 1        # Row index to promote (default: 0)
--promote-headers-keep-row           # Keep the promoted row in data
--rename-column --rename-column-old Producto --rename-column-new Item
--reorder-columns --reorder-columns-list "id,date,total"
--drop-columns --drop-columns-list "temp_column,notes"
--keep-columns --keep-columns-list "id,date,total"

# Advanced Options (disable specific operations)
--no-snakecase                       # Keep original text case in rows
--no-snakecase-cols                  # Keep original column name case
--no-remove-accents-vals             # Keep accents in text values
--no-remove-empty-cols               # Keep empty columns

# Parameters
--empty-threshold 0.8                # Custom missing value threshold (default: 0.9)

# Catalog operations and datasets
--step 'filter_rows={"where": "amount > 0"}'   # Any operation (repeatable, applied in order)
--dataset clients=clients.csv        # Named dataset for joins / reconcile (repeatable)
--trust-pickle                       # Allow reading .pkl files you trust

# Output options
--output-file cleaned.csv            # Save cleaned data
--output-code script.py              # Generate code file
--lang py|pandas|polars|r|sql        # Code target (sql = SQL Server)
--allow-partial-code                 # Write the script even if some steps are untranslatable
--to-clipboard                       # Copy the result to the clipboard
--pipeline-file pipeline.json        # Save the pipeline (run it later with 'databroom run')

# Behavior options
--verbose                            # Detailed output
--quiet                              # Minimal output  
--info                               # Show DataFrame info
```

---

## 📊 Example Workflows

### **Data Science Pipeline**
```bash
# Clean survey data and generate analysis script
databroom clean survey_data.xlsx \
  --clean-all \
  --empty-threshold 0.7 \
  --output-file clean_survey.csv \
  --output-code survey_analysis.py \
  --verbose
```

### **R/Tidyverse Workflow**
```bash
# Generate R script for tidyverse users
databroom clean research_data.csv \
  --clean-all \
  --output-code tidyverse_pipeline.R \
  --lang r
```

### **Model Validation Workflow**
```bash
# Join, derive and validate; export the same pipeline as SQL Server code
databroom clean loans.csv --dataset clients=clients.csv \
  --step 'normalize_keys={"columns": ["client_id"]}' \
  --step 'join={"other": "clients", "on": ["client_id"], "validate": "m:1"}' \
  --step 'derive={"expressions": {"expected_loss": "pd * lgd * balance"}}' \
  --step 'validate={"checks": [{"type": "unique", "columns": ["loan_id"]}], "mode": "flag"}' \
  -o validated.csv -c pipeline.sql --lang sql --pipeline-file pipeline.json

# Discover operations and the coverage catalog
databroom list                 # operations by category
databroom list reconcile       # parameters and example of one operation
databroom catalog --check      # the 44-item coverage matrix, verified live
```

### **Batch Processing Setup**
```bash
# Process multiple files with consistent operations
for file in data/*.csv; do
  databroom clean "$file" \
    --clean-columns \
    --output-file "clean_$(basename "$file")" \
    --quiet
done
```

---

## 🏗️ Architecture

Databroom follows a modular architecture designed for extensibility and maintainability:

```
src/databroom/
├── cli/                 # Command line interface (Typer + Rich)
│   ├── main.py          # Entry point and app configuration
│   ├── commands.py      # clean, run, convert, list, catalog, gui
│   ├── operations.py    # Original-operation flags
│   └── utils.py         # File handling, --step / --dataset, code generation
├── core/                # Processing engine (all interfaces use it)
│   ├── broom.py         # Fluent API (methods generated from the registry)
│   ├── registry.py      # Operation registry: parameter schema, validation, presets
│   ├── pipeline.py      # Execution, history, step back, named datasets
│   ├── pipeline_io.py   # Pipeline JSON (v2, migrates v1)
│   ├── datasets.py      # Named datasets for multi-table operations
│   ├── catalog.py       # 44-item coverage catalog with runnable examples
│   ├── cleaning_ops.py  # Original operations (+ re-export of all operations)
│   ├── ops/             # Catalog operations by family (selection ... validation)
│   ├── expr/            # Safe expression engine (parser, pandas, polars, printers)
│   ├── backends/        # pandas and polars implementations (mirrors)
│   ├── engine.py        # Engine selection (pandas / polars)
│   ├── guides.py        # Explanations and runnable scenarios of every operation
│   └── file_io.py       # Readers / writers, Parquet bridge, trusted pickle, clipboard
├── generators/          # Code generation
│   ├── base.py          # CodeGenerator (python, pandas, polars, r, sql)
│   ├── emitters/        # One emitter per target language
│   └── templates/       # Jinja2 script templates
├── gui/                 # Modular Streamlit web interface
│   ├── app.py           # Main orchestrator (83 lines)
│   ├── components/      # Reusable UI components
│   │   ├── file_upload.py    # File upload and processing
│   │   ├── operations.py     # Data cleaning operations
│   │   ├── op_forms.py       # Forms generated from the registry (catalog)
│   │   ├── playground.py     # "Learn" tab: interactive example of every operation
│   │   ├── datasets.py       # Additional named datasets
│   │   ├── controls.py       # Step back, reset, reload controls
│   │   └── tabs.py          # Data display and export tabs
│   └── utils/           # GUI utilities
│       ├── session.py        # Session state management
│       └── styles.py         # CSS styling and theming
└── tests/               # Comprehensive test suite
```

---

## 🛠️ Development

### Local Development

```bash
# Clone repository
git clone https://github.com/onlozanoo/databroom.git
cd databroom

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
pip install -e ".[dev,cli,all]"

# Run tests
pytest

# Run CLI locally
python -m databroom.cli.main --help
```

### Testing

```bash
# Run full test suite
pytest

# Run with coverage
pytest --cov=databroom

# Run specific test categories
pytest -m "not slow"           # Skip slow tests
pytest tests/cli/              # Test CLI only
pytest tests/core/             # Test core functionality
```

### Code Quality

```bash
# Format code
black src/databroom/
isort src/databroom/

# Lint
flake8 src/databroom/

# Type check
mypy src/databroom/
```

---

## 📈 Project Status

Current Version: v0.4 – Portable Pipelines Across GUI, CLI, and API
Design a cleaning pipeline once — apply it anywhere.

- Create a cleaning workflow visually in the GUI
- Export it as a JSON pipeline
- Run it headlessly via CLI or integrate into scripts and APIs
- Re-import it to GUI for review or extension

This update makes your data prep workflows reusable, versionable, and automatable across any environment — without code duplication or switching tools.

✅ **Fully Implemented**
- **Smart Operations**: `--clean-all`, `--clean-columns`, `--clean-rows`, `--promote-headers`
- **Modular GUI Architecture**: Organized components with 86% code reduction
- Complete CLI with simplified and legacy operations
- Interactive Streamlit GUI with live preview and organized operations
- Programmatic API with method chaining
- Python and R code generation with parameter filtering
- Comprehensive test suite
- Save/load cleaning pipelines as JSON
- **Live on PyPI**: `pip install databroom`
- Dynamic new operations loading system
- Extensible component-based GUI structure

🚧 **In Active Development**  
- Extended cleaning operations library
- Advanced parameter validation
- Performance optimizations
- Enhanced error handling

📋 **Planned Features**
- Preview in CLI
- Configuration presets and templates
- Enhanced batch processing workflows
- Custom cleaning operation plugins system
- Integration with pandas-profiling and data validation tools
- Advanced data quality reporting and metrics

---

## 🤝 Contributing

I welcome contributions! Here's how you can help:

### **Ways to Contribute**
- 🐛 **Bug Reports**: Submit issues with detailed reproduction steps
- 💡 **Feature Requests**: Propose new cleaning operations or CLI features
- 📝 **Documentation**: Improve examples, tutorials, or API docs
- 🧪 **Testing**: Add test cases or improve test coverage
- 💻 **Code**: Implement new features or fix existing issues

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 🔗 Links

- **PyPI Package**: https://pypi.org/project/databroom/
- **GitHub Repository**: https://github.com/onlozanoo/databroom
- **Documentation**: This README
- **Issues & Support**: https://github.com/onlozanoo/databroom/issues

*Built with ❤️ for the data science community*

