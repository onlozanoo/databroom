# broom.py

import warnings
from pathlib import Path
from typing import Optional

import inspect

from databroom.core import engine as eng
from databroom.core import file_io
from databroom.core import registry
from databroom.core.debug_logger import debug_log
from databroom.core.file_io import DatabroomFallbackWarning, LoadReport
from databroom.core.pipeline import CleaningPipeline

_LOADER_ERROR_LABELS = {"csv": "CSV", "excel": "Excel", "json": "JSON", "parquet": "Parquet", "pickle": "pickle"}


class Broom:
    """
    Fluent DataFrame cleaning API that runs on pandas or polars.

    When loading from a file the engine is chosen automatically from the file
    size (pandas below the threshold, polars at or above it). Pass
    engine="pandas" / "polars" to force one, or polars_threshold_mb to change
    the threshold (default 50 MB, env var DATABROOM_POLARS_THRESHOLD_MB).
    """

    def __init__(self, df, load_report: Optional[LoadReport] = None):
        eng.ensure_dataframe(df)
        debug_log(f"Initializing Broom with {eng.detect_backend(df)} DataFrame shape: {df.shape}", "BROOM")
        self.df = df
        self.load_report = load_report
        self.pipeline = CleaningPipeline(self.df)
        debug_log(f"Broom initialized - Pipeline created with {len(self.pipeline.operations)} available operations", "BROOM")

    # ------------------------------------------------------------------
    # Factories
    # ------------------------------------------------------------------

    @classmethod
    def _load(cls, file_source, file_type: Optional[str], engine: Optional[str],
              polars_threshold_mb: Optional[float], **kwargs):
        file_type = file_type or file_io.detect_file_type(file_source)
        debug_log(f"Loading {file_type} - source type: {type(file_source)}", "BROOM")
        try:
            df, report = file_io.read_file(
                file_source,
                file_type=file_type,
                engine=engine,
                threshold_mb=polars_threshold_mb,
                **kwargs,
            )
        except file_io.UntrustedPickleError:
            raise
        except Exception as e:
            debug_log(f"Error loading {file_type}: {e}", "BROOM")
            raise ValueError(f"Error loading {_LOADER_ERROR_LABELS.get(file_type, file_type)}: {e}") from e

        debug_log(report.summary(), "BROOM")
        broom = cls(df, load_report=report)
        if report.fallback_used:
            name = Path(report.source_name or "data").name
            warnings.warn(
                report.fallback_message()
                + f" Keep it with broom.save_temp_parquet('{Path(name).stem}.parquet')"
                + f" or run `databroom convert {name}`.",
                DatabroomFallbackWarning,
                stacklevel=3,
            )
        return broom

    @classmethod
    def from_csv(cls, file_source, engine: Optional[str] = eng.AUTO,
                 polars_threshold_mb: Optional[float] = None, **csv_kwargs):
        """Create Broom from a CSV file path or uploaded file object."""
        return cls._load(file_source, "csv", engine, polars_threshold_mb, **csv_kwargs)

    @classmethod
    def from_excel(cls, file_source, sheet_name=0, engine: Optional[str] = eng.AUTO,
                   polars_threshold_mb: Optional[float] = None, **excel_kwargs):
        """Create Broom from an Excel file."""
        return cls._load(file_source, "excel", engine, polars_threshold_mb,
                         sheet_name=sheet_name, **excel_kwargs)

    @classmethod
    def from_json(cls, file_source, engine: Optional[str] = eng.AUTO,
                  polars_threshold_mb: Optional[float] = None, **json_kwargs):
        """Create Broom from a JSON file."""
        return cls._load(file_source, "json", engine, polars_threshold_mb, **json_kwargs)

    @classmethod
    def from_parquet(cls, file_source, engine: Optional[str] = eng.AUTO,
                     polars_threshold_mb: Optional[float] = None, **parquet_kwargs):
        """Create Broom from a Parquet file."""
        return cls._load(file_source, "parquet", engine, polars_threshold_mb, **parquet_kwargs)

    @classmethod
    def from_pickle(cls, file_source, trust_pickle: bool = False, engine: Optional[str] = eng.AUTO,
                    polars_threshold_mb: Optional[float] = None):
        """
        Create Broom from a pickled DataFrame.

        Unpickling can execute arbitrary code: pass trust_pickle=True only for
        files you created or obtained from a trusted source.
        """
        return cls._load(file_source, "pickle", engine, polars_threshold_mb, trust_pickle=trust_pickle)

    @classmethod
    def from_file(cls, file_source, file_type=None, engine: Optional[str] = eng.AUTO,
                  polars_threshold_mb: Optional[float] = None, **kwargs):
        """Smart factory method - auto-detects file type (csv, excel, json, parquet) and engine."""
        return cls._load(file_source, file_type, engine, polars_threshold_mb, **kwargs)

    # ------------------------------------------------------------------
    # Engine / data access
    # ------------------------------------------------------------------

    @property
    def engine(self) -> str:
        """Engine of the current DataFrame: 'pandas' or 'polars'."""
        return self.pipeline.engine

    def get_df(self, as_: Optional[str] = None):
        """Return the current DataFrame (optionally converted: as_='pandas' or 'polars')."""
        df = self.pipeline.get_current_dataframe()
        return eng.convert(df, as_) if as_ else df

    def to_pandas(self):
        """Return the current DataFrame as pandas."""
        return self.get_df(as_=eng.PANDAS)

    def to_polars(self):
        """Return the current DataFrame as polars."""
        return self.get_df(as_=eng.POLARS)

    # ------------------------------------------------------------------
    # Saving / Parquet
    # ------------------------------------------------------------------

    def save(self, path: str, compression: Optional[str] = "zstd") -> str:
        """Save the current DataFrame; format from the extension (.csv, .xlsx, .json, .parquet)."""
        return file_io.write_file(self.get_df(), path, compression=compression)

    def to_clipboard(self, excel: bool = True):
        """Copy the current DataFrame to the system clipboard (tab separated)."""
        file_io.to_clipboard(self.get_df(), excel=excel)
        return self

    def to_parquet(self, path: str, compression: Optional[str] = "zstd") -> str:
        """Save the current DataFrame as Parquet and return the path."""
        if Path(path).suffix.lower() not in (".parquet", ".pq"):
            path = str(Path(path).with_suffix(".parquet"))
        return file_io.write_file(self.get_df(), path, compression=compression)

    def save_temp_parquet(self, path: Optional[str] = None) -> str:
        """
        Keep the temporary Parquet created by the Parquet bridge (polars fallback).

        Defaults to the source file name with a .parquet extension.
        """
        report = self.load_report
        if not report or not report.fallback_used or not report.temp_parquet_path:
            raise ValueError("No temporary Parquet available: the file was read directly. Use to_parquet() instead.")
        destination = path or file_io.default_parquet_path(report.source_name or "data.parquet")
        return file_io.save_parquet_copy(report.temp_parquet_path, destination)

    convert_to_parquet = staticmethod(file_io.convert_to_parquet)

    def get_history(self):
        """Return the complete history of operations performed."""
        return self.pipeline.get_history()
    
    def reset(self):
        """Reset the DataFrame to its initial state."""
        self.pipeline.restore()
        return self
    
    def can_step_back(self):
        """Check if step back is possible."""
        return self.pipeline.can_step_back()
    
    def step_back(self):
        """
        Step back to the previous DataFrame state.
        
        Returns:
            Broom: Self for method chaining
            
        Raises:
            ValueError: If no previous state is available to step back to
        """
        self.pipeline.step_back()
        return self
    
    def save_pipeline(self, path:str = 'pipeline.json'):
        """ Save the data pipeline from a Broom instance. Return True if successful."""
        return self.pipeline.save_pipeline(path)
         
    def load_pipeline(self, path: str):
        """ Load data into a Broom instance."""
        return self.pipeline.load_pipeline(path)
    
    def load_pipeline_document(self, path: str):
        """Load a pipeline file as a full v2 document (steps + dataset sources)."""
        return self.pipeline.load_pipeline_document(path)

    def run_pipeline(self, loaded_history=False, path: str = "pipeline.json"):
        """Re-run a saved pipeline (file path, steps list or v2 document) from the original data."""
        self.pipeline.run_pipeline(path=path, loaded_history=loaded_history)
        return self

    # ------------------------------------------------------------------
    # Generic operation access and named datasets
    # ------------------------------------------------------------------

    def apply(self, operation_name: str, /, *args, **params):
        """Run any registered operation by name: broom.apply("filter_rows", where="age >= 18")."""
        debug_log(f"Broom.apply {operation_name} args={args} params={params}", "BROOM")
        self.pipeline.execute_operation(operation_name, *args, **params)
        return self

    def add_dataset(self, alias: str, source, **read_options):
        """
        Register a named dataset for multi-table operations (join, concat,
        reconcile, referential checks). ``source`` is a DataFrame, a Broom or a
        file path (the path is saved with the pipeline so it can be reloaded).
        """
        if isinstance(source, Broom):
            source = source.get_df()
        self.pipeline.add_dataset(alias, source, **read_options)
        return self

    @property
    def datasets(self):
        """Named datasets: {alias: DataFrame} (sources and results stored with output=...)."""
        return dict(self.pipeline.datasets.items())

    def get_dataset(self, alias: str):
        """Return a named dataset (e.g. a validation report stored with output=...)."""
        return self.pipeline.datasets.get(alias)

    @property
    def validation_results(self):
        """Datasets produced by validation operations ({alias: DataFrame})."""
        results = {}
        for record in self.pipeline.history_list:
            output = record.get("output")
            if output and registry.get(record["function"]).kind == registry.VALIDATION:
                if output["name"] in self.pipeline.datasets:
                    results[output["name"]] = self.pipeline.datasets.get(output["name"])
        return results
    
    def remove_empty_cols(self, threshold: float = 0.9):
        """Remove empty columns based on a threshold of non-null values."""
        debug_log(f"Broom.remove_empty_cols called with threshold: {threshold}", "BROOM")
        self.pipeline.execute_operation('remove_empty_cols', threshold=threshold)
        debug_log("remove_empty_cols operation completed", "BROOM")
        
        return self

    def standardize_column_names(self):
        """Standardize column names by converting to lowercase and replacing spaces with underscores."""
        self.pipeline.execute_operation('standardize_column_names')

        return self
    
    def normalize_column_names(self):
        """Normalize column names by removing accents and special characters."""
        self.pipeline.execute_operation('normalize_column_names')

        return self
    
    def normalize_values(self):
        """Normalize values in dataframe."""
        self.pipeline.execute_operation('normalize_values')

        return self
    
    def standardize_values(self):
        """Standardize values in a specific column."""
        self.pipeline.execute_operation('standardize_values')

        return self
    
    def promote_headers(self, row_index=0, drop_promoted_row=True):
        """Promote a specific row to become the column headers."""
        debug_log(f"Broom.promote_headers called with params: row_index={row_index}, drop_promoted_row={drop_promoted_row}", "BROOM")
        self.pipeline.execute_operation('promote_headers', 
                                       row_index=row_index,
                                       drop_promoted_row=drop_promoted_row)
        debug_log("promote_headers operation completed", "BROOM")
        return self

    def rename_column(self, old: str, new: str):
        """Rename a column while enforcing uniqueness."""
        debug_log(f"Broom.rename_column called with params: old={old}, new={new}", "BROOM")
        self.pipeline.execute_operation('rename_column', old=old, new=new)
        debug_log("rename_column operation completed", "BROOM")
        return self

    def reorder_columns(self, columns):
        """Reorder columns; unspecified columns stay at the end."""
        debug_log(f"Broom.reorder_columns called with columns: {columns}", "BROOM")
        self.pipeline.execute_operation('reorder_columns', columns=columns)
        debug_log("reorder_columns operation completed", "BROOM")
        return self

    def drop_columns(self, columns):
        """Drop the specified columns."""
        debug_log(f"Broom.drop_columns called with columns: {columns}", "BROOM")
        self.pipeline.execute_operation('drop_columns', columns=columns)
        debug_log("drop_columns operation completed", "BROOM")
        return self

    def keep_columns(self, columns):
        """Keep only the specified columns in order."""
        debug_log(f"Broom.keep_columns called with columns: {columns}", "BROOM")
        self.pipeline.execute_operation('keep_columns', columns=columns)
        debug_log("keep_columns operation completed", "BROOM")
        return self

    def remove_empty_rows(self, threshold: int = 0.9):
        """Remove rows that are completely empty."""
        debug_log(f"Broom.remove_empty_rows called with threshold: {threshold}", "BROOM")
        self.pipeline.execute_operation('remove_empty_rows', threshold=threshold)
        debug_log("remove_empty_rows operation completed", "BROOM")
        return self

    def remove_n_rows(self, n: int, last: bool = False):
        """Remove the first or last n rows."""
        debug_log(f"Broom.remove_n_rows called with params: n={n}, last={last}", "BROOM")
        self.pipeline.execute_operation('remove_n_rows', n=n, last=last)
        debug_log("remove_n_rows operation completed", "BROOM")
        return self

    # New simplified cleaning methods
    def clean_columns(self, remove_empty=True, empty_threshold=0.9, snake_case=True, remove_accents=True):
        """Comprehensive column cleaning with all operations enabled by default."""
        debug_log(f"Broom.clean_columns called with params: remove_empty={remove_empty}, empty_threshold={empty_threshold}, snake_case={snake_case}, remove_accents={remove_accents}", "BROOM")
        self.pipeline.execute_operation('clean_columns', 
                                       remove_empty=remove_empty,
                                       empty_threshold=empty_threshold, 
                                       snake_case=snake_case,
                                       remove_accents=remove_accents)
        debug_log("clean_columns operation completed", "BROOM")
        return self
    
    def clean_rows(self, remove_empty=True, clean_text=True, remove_accents=True, snakecase=True):
        """Comprehensive row cleaning with all operations enabled by default."""
        debug_log(f"Broom.clean_rows called with params: remove_empty={remove_empty}, clean_text={clean_text}, remove_accents={remove_accents}, snakecase={snakecase}", "BROOM")
        self.pipeline.execute_operation('clean_rows',
                                       remove_empty=remove_empty,
                                       clean_text=clean_text,
                                       remove_accents=remove_accents,
                                       snakecase=snakecase)
        debug_log("clean_rows operation completed", "BROOM")
        return self
    
    def clean_all(self):
        """Ultimate cleaning function - applies both column and row cleaning with all defaults."""
        debug_log("Broom.clean_all called", "BROOM")
        self.pipeline.execute_operation('clean_all')
        debug_log("clean_all operation completed", "BROOM")
        return self


# ---------------------------------------------------------------------------
# Methods generated from the operation registry
# ---------------------------------------------------------------------------
# Every registered operation without a hand-written method gets one with the
# real signature and docstring, e.g. ``broom.filter_rows(where="age >= 18")``.

def _make_method(spec):
    def method(self, *args, **kwargs):
        return self.apply(spec.name, *args, **kwargs)

    params = [inspect.Parameter("self", inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    params += list(inspect.signature(spec.func).parameters.values())[1:]
    method.__name__ = spec.name
    method.__qualname__ = f"Broom.{spec.name}"
    method.__doc__ = spec.func.__doc__ or spec.summary
    method.__signature__ = inspect.Signature(params)
    return method


def _install_operation_methods():
    for spec in registry.all_operations():
        if not hasattr(Broom, spec.name):
            setattr(Broom, spec.name, _make_method(spec))


_install_operation_methods()
