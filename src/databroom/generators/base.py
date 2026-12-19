# databroom/generators/base.py
"""
Code generation from a pipeline history.

Targets:

- ``python`` (alias ``py``, ``broom``): replays the pipeline with the Broom API.
- ``pandas``: plain pandas code (no databroom dependency).
- ``polars``: plain polars code (no databroom dependency).
- ``R`` (alias ``r``): tidyverse code.
- ``sql`` (alias ``tsql``): SQL Server (T-SQL, 2019+) script.

Every step is translated by the emitter of the target language
(:mod:`databroom.generators.emitters`). Steps that cannot be translated
faithfully raise :class:`UntranslatableStepError` (``strict=True``, the
default) or produce an explicit stop in the script (``strict=False``); they
never produce code with different semantics.
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from jinja2 import Environment, FileSystemLoader

from databroom.core import registry
from databroom.generators.emitters import (
    EmitState,
    Unsupported,
    UntranslatableStepError,
    get_emitter,
    lower,
    steps_from_history,
)

TEMPLATES_DIR = Path(__file__).parent / "templates"

LANGUAGE_ALIASES = {
    "python": "broom",
    "py": "broom",
    "broom": "broom",
    "pandas": "pandas",
    "polars": "polars",
    "r": "r",
    "sql": "tsql",
    "tsql": "tsql",
    "t-sql": "tsql",
    "sqlserver": "tsql",
}

LANGUAGE_LABELS = {
    "broom": "Python (Databroom)",
    "pandas": "Python (pandas)",
    "polars": "Python (polars)",
    "r": "R (tidyverse)",
    "tsql": "SQL Server (T-SQL)",
}


#: Read options of a source file that generated scripts repeat. Any other read option of the main file or of a
#: named dataset is not written in the script (callers can warn about it).
READ_OPTIONS = ("sep", "encoding", "sheet_name")

#: Package that reads a non-delimited source in the R script (called with ``pkg::``).
_R_READERS = {"parquet": "arrow", "excel": "readxl", "json": "jsonlite"}

#: Encoding names Python accepts -> names readr's ``locale(encoding=)`` accepts.
_R_ENCODINGS = {"utf8": "UTF-8", "latin1": "ISO-8859-1", "iso88591": "ISO-8859-1", "cp1252": "windows-1252"}


def _source_sep(source: Optional[Dict[str, Any]]) -> Optional[str]:
    """Non-comma separator saved in a dataset source's read options (None otherwise)."""
    options = (source or {}).get("read_options") or {}
    for key in ("sep", "delimiter", "separator"):
        value = options.get(key)
        if value not in (None, "", ","):
            return value
    return None


def _source_type(source: Optional[Dict[str, Any]]) -> str:
    """File type of a source: its ``file_type`` or, without one, the type of its path's extension."""
    from databroom.core.file_io import EXTENSION_TO_TYPE

    source = source or {}
    if source.get("file_type"):
        return source["file_type"]
    path = str(source.get("path") or "")
    return EXTENSION_TO_TYPE.get(Path(path.replace("\\", "/")).suffix.lower(), "csv")


def _read_options(source: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The read options the scripts repeat, for the source's file type: ``sep`` (non-comma) and ``encoding``
    for delimited text, ``sheet_name`` for Excel."""
    options = (source or {}).get("read_options") or {}
    kind = _source_type(source)
    result: Dict[str, Any] = {}
    if kind == "csv":
        sep = _source_sep(source)
        if sep is not None:
            result["sep"] = sep
        if options.get("encoding"):
            result["encoding"] = options["encoding"]
    elif kind == "excel" and options.get("sheet_name") not in (None, ""):
        result["sheet_name"] = options["sheet_name"]
    return result


def _py_read_kwargs(source: Optional[Dict[str, Any]]) -> str:
    """``, sep=';', encoding='latin-1'`` - the read options as Python keyword arguments ("" without any)."""
    return "".join(f", {key}={value!r}" for key, value in _read_options(source).items())


def _r_string(value: str) -> str:
    import json

    return json.dumps(str(value), ensure_ascii=False)


def _r_reader(source: Optional[Dict[str, Any]], fallback: str = "data.csv") -> str:
    """R expression that reads a source as a tibble, by its file type and read options."""
    source = source or {}
    path = _r_string(source.get("path") or fallback)
    kind = _source_type(source)
    options = _read_options(source)
    if kind == "parquet":
        return f"arrow::read_parquet({path})"
    if kind == "excel":
        sheet = options.get("sheet_name")
        if isinstance(sheet, int):
            return f"readxl::read_excel({path}, sheet = {sheet + 1})"  # pandas counts sheets from 0
        return f"readxl::read_excel({path}{f', sheet = {_r_string(sheet)}' if sheet is not None else ''})"
    if kind == "json":
        if str(source.get("path") or "").lower().endswith((".ndjson", ".jsonl")):
            return f"tibble::as_tibble(jsonlite::stream_in(file({path}), verbose = FALSE))"
        return f"tibble::as_tibble(jsonlite::fromJSON({path}))"
    encoding = options.get("encoding")
    locale = ""
    if encoding:
        key = str(encoding).lower().replace("-", "").replace("_", "")
        locale = f", locale = locale(encoding = {_r_string(_R_ENCODINGS.get(key, encoding))})"
    if "sep" in options:
        return f"read_delim({path}, delim = {options['sep']!r}{locale}, show_col_types = FALSE)"
    return f"read_csv({path}{locale}, show_col_types = FALSE)"


def _r_packages(sources) -> List[str]:
    """Packages the R script calls with ``pkg::`` to read ``sources``."""
    kinds = {_source_type(source) for source in sources}
    return [package for kind, package in _R_READERS.items() if kind in kinds]


def resolve_language(language: str) -> str:
    key = str(language).strip().lower()
    if key not in LANGUAGE_ALIASES:
        raise ValueError(
            f"Unsupported language '{language}'. Use one of: {', '.join(sorted(LANGUAGE_ALIASES))}"
        )
    return LANGUAGE_ALIASES[key]


class CodeGenerator:
    def __init__(self, language):
        self.target = resolve_language(language)
        # Kept for backward compatibility ('python' / 'R' / new targets)
        self.language = {"broom": "python", "r": "R"}.get(self.target, self.target)
        self.module = get_emitter(self.target)
        self.history = []        # [(function, kwargs)] - backward compatible view
        self.records = []        # full history records
        self.datasets = {}
        self.templates, self.templates_path = self._load_templates()
        self.problems = []

    @property
    def function_defaults(self) -> Dict[str, Dict[str, Any]]:
        """Default parameter values of every operation (from the registry)."""
        return {spec.name: spec.defaults() for spec in registry.all_operations()}

    def _load_templates(self):
        files = sorted(p.name for p in TEMPLATES_DIR.iterdir() if p.suffix == ".j2" and p.name != "macros.j2")
        return [f.split(".")[0] for f in files], files

    def load_history(self, history, datasets: Optional[Dict[str, Dict[str, Any]]] = None):
        """
        Load the history to translate.

        Every step is kept, in order: applying an operation twice must produce
        two calls in the generated code.
        """
        records = []
        for record in history or []:
            if not isinstance(record, dict) or not record.get("function"):
                continue
            records.append(record)
        self.records = records
        self.history = [(r["function"], dict(r.get("kwargs") or {})) for r in records]
        if datasets is not None:
            self.datasets = dict(datasets)
        return self.history

    def _filter_non_default_params(self, func_name, params_dict):
        defaults = registry.get(func_name).defaults() if registry.exists(func_name) else {}
        return {k: v for k, v in params_dict.items() if k not in defaults or defaults[k] != v}

    def translate(self, strict: bool = True):
        """Return (body, state) for the loaded history."""
        if not self.records:
            raise ValueError("No history available to generate code.")
        steps = steps_from_history(self.records)
        emitter = self.module.emitter
        if self.target == "broom":
            steps = [self.module.non_default(s) for s in steps]
        elif emitter.lowers:
            steps = lower(steps)

        state = EmitState(language=self.target, datasets=dict(self.datasets))
        pieces = []
        problems = []
        for step in steps:
            try:
                pieces.append((step, emitter.emit(step, state)))
            except Unsupported as exc:
                problems.append((step.index, step.origin or step.function, exc.reason))
                pieces.append((step, exc))
        self.problems = problems
        if problems and strict:
            raise UntranslatableStepError(LANGUAGE_LABELS[self.target], problems)
        return self.module.assemble(pieces, state), state

    def untranslatable_steps(self):
        """[(step, operation, reason)] for the loaded history (does not raise)."""
        self.translate(strict=False)
        return list(self.problems)

    def generate_code(self, strict: bool = True):
        """Generate the code of the steps (without the script header / loading code)."""
        body, _ = self.translate(strict=strict)
        return body

    def render_script(self, data_filename=None, engine=None, strict: bool = True,
                      source: Optional[Dict[str, Any]] = None, **options) -> str:
        """
        Generate the complete script.

        ``source`` describes how the data file was read, like a named dataset:
        ``{"file_type", "read_options"}``. The script repeats its file type and
        the read options in ``READ_OPTIONS`` (separator, encoding, Excel sheet);
        without it the file type comes from the extension and ``csv_sep`` gives
        the separator.

        SQL options: ``sql_source_table`` (default: the data file name) and
        ``sql_order_column`` (column that defines the row order of the source
        table; without it SQL Server's read order is used).
        """
        body, state = self.translate(strict=strict)
        env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), trim_blocks=True, lstrip_blocks=True)
        env.filters["pyrepr"] = repr
        # paths are written with | tojson: a double-quoted literal valid in Python and R (Windows
        # backslashes, quotes); accents stay readable
        env.policies["json.dumps_kwargs"] = {"ensure_ascii": False}
        env.filters["source_sep"] = _source_sep
        template = env.get_template(self.module.TEMPLATE)
        # Separator of a delimited data file that is not comma separated (";", "\t", ...)
        csv_sep = options.pop("csv_sep", None)
        main_options = dict((source or {}).get("read_options") or {})
        if csv_sep not in (None, "", ",") and not _source_sep({"read_options": main_options}):
            main_options["sep"] = csv_sep
        main = {"path": data_filename or "your_data_file.csv", "file_type": (source or {}).get("file_type"),
                "read_options": main_options}
        main["file_type"] = _source_type(main)
        csv_sep = _source_sep(main) if main["file_type"] == "csv" else None
        context = {
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "steps": body,
            "filename": data_filename,
            "engine": engine,
            "csv_sep": csv_sep,
            # how each file is read, computed here so the templates need no custom filter
            "main_read_kwargs": _py_read_kwargs(main),
            "dataset_read_kwargs": {alias: _py_read_kwargs(src) for alias, src in state.datasets.items()},
            "main_reader": _r_reader(main),
            "dataset_readers": {alias: _r_reader(src, f"{alias}.csv") for alias, src in state.datasets.items()},
            "datasets": state.datasets,
            "helpers": state.helpers,
            "libraries": state.libraries,
            "data": state.data,
        }
        if hasattr(self.module, "context"):
            context.update(self.module.context(state))
        if self.target == "r":
            context["reader_packages"] = _r_packages([main, *state.datasets.values()])
        if hasattr(self.module, "source_options"):
            context.update(self.module.source_options(data_filename, options))
        context.update(options)
        return template.render(context)

    def export_code(self, filename, data_filename=None, engine=None, strict: bool = True, **options):
        """Write the complete script to ``filename``."""
        script = self.render_script(data_filename=data_filename, engine=engine, strict=strict, **options)
        with open(filename, "w", encoding="utf-8") as f:
            f.write(script)
        return filename


__all__ = ["CodeGenerator", "UntranslatableStepError", "LANGUAGE_LABELS", "READ_OPTIONS", "resolve_language"]
