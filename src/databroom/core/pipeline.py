# databroom/core/pipeline.py
"""
CleaningPipeline: runs registered operations on a DataFrame, keeps the history
of what was done (for reproducibility and code generation), snapshots for step
back, and the named datasets used by multi-table operations.
"""

import os

from databroom.core import cleaning_ops  # noqa: F401  (registers every operation)
from databroom.core import registry
from databroom.core.datasets import DatasetRegistry
from databroom.core.debug_logger import debug_log
from databroom.core.engine import copy_df, detect_backend
from databroom.core.history_tracker import build_log_entry
from databroom.core.pipeline_io import (
    load_pipeline,
    load_pipeline_document,
    migrate,
    save_pipeline,
)

# Every registered operation (original cleaning operations + catalog operations)
available_functions = registry.names()


class CleaningPipeline:
    def __init__(self, df):
        debug_log(f"Initializing CleaningPipeline with DataFrame shape: {df.shape}", "PIPELINE")
        self.df = df
        self.df_original = copy_df(df)  # Store the original DataFrame
        self.operations = registry.names()
        self.history_list = []
        self.df_snapshots = [copy_df(df)]  # Store DataFrame snapshots for step back
        self.datasets = DatasetRegistry()
        self.dataset_snapshots = [self.datasets.snapshot()]
        debug_log(f"Pipeline initialized with {len(self.operations)} operations", "PIPELINE")

    @property
    def engine(self):
        """Engine of the current DataFrame ('pandas' or 'polars')."""
        return detect_backend(self.df)

    def get_current_dataframe(self):
        """Return the current state of the DataFrame."""
        return self.df

    def get_history(self):
        """Return the complete history of operations performed."""
        return self.history_list.copy()

    def get_operation_count(self):
        """Return the number of operations performed."""
        return len(self.history_list)

    def can_step_back(self):
        """Check if step back is possible."""
        return len(self.df_snapshots) > 1

    def step_back(self):
        """
        Step back to the previous DataFrame state (also undoes datasets the
        step produced).

        Raises:
            ValueError: If no previous state is available to step back to
        """
        if not self.can_step_back():
            raise ValueError("No previous state available to step back to")

        self.df_snapshots.pop()
        self.dataset_snapshots.pop()
        if self.history_list:
            removed_operation = self.history_list.pop()
            debug_log(f"Removed operation from history: {removed_operation.get('function')}", "PIPELINE")

        self.df = copy_df(self.df_snapshots[-1])
        self.datasets.restore_derived(self.dataset_snapshots[-1])
        return self.df

    def restore(self):
        """Restore the DataFrame to its original state."""
        debug_log("Restoring DataFrame to original state", "PIPELINE")
        self.df = copy_df(self.df_original)
        self.history_list = []
        self.df_snapshots = [copy_df(self.df_original)]
        self.datasets.clear_derived()
        self.dataset_snapshots = [self.datasets.snapshot()]
        return self.df

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute_operation(self, operation, /, *args, **kwargs):
        """
        Execute a registered operation on the current DataFrame.

        Parameters are validated before anything runs. When the operation is
        given ``output="name"``, its result is stored as a named dataset and
        the current DataFrame is left unchanged.

        Returns:
            The current DataFrame after the operation.
        """
        debug_log(f"Pipeline executing operation: {operation} args={args} kwargs={kwargs}", "PIPELINE")
        if not registry.exists(operation):
            raise ValueError(f"Operation '{operation}' is not available in the pipeline.")
        spec = registry.get(operation)

        before = self.df
        extra = {}
        if spec.legacy:
            # Original operations: parameters are recorded exactly as given
            result = spec.func(before, *args, **kwargs)
            record_args, record_kwargs = args, kwargs
            new_df = result
        else:
            record_kwargs = spec.normalize(before, args, kwargs, datasets=self.datasets)
            record_args = ()
            call = spec.call_kwargs(record_kwargs, datasets=self.datasets, engine=detect_backend(before))
            output = call.pop("output", None)
            if spec.resolve is not None:
                extra["resolved"] = spec.resolve(before, **call)
            result = spec.impl(before, **call)
            if output:
                self.datasets.add(output, result, derived=True, step=len(self.history_list))
                extra["output"] = {"name": output, "shape": result.shape}
                new_df = before
            else:
                new_df = result

        self.df = new_df
        self.history_list.append(
            build_log_entry(spec.name, record_args, record_kwargs, before, new_df, extra=extra)
        )
        self.df_snapshots.append(copy_df(self.df))
        self.dataset_snapshots.append(self.datasets.snapshot())
        debug_log(f"After {spec.name} - shape {self.df.shape}, history {len(self.history_list)}", "PIPELINE")
        return self.df

    # ------------------------------------------------------------------
    # Datasets
    # ------------------------------------------------------------------

    def add_dataset(self, alias, source, **read_options):
        """Register a named dataset from a DataFrame or a file path."""
        if isinstance(source, (str, os.PathLike)):
            return self.datasets.load(alias, os.fspath(source), engine=self.engine, **read_options)
        return self.datasets.add(alias, source)

    def _ensure_datasets(self, sources, base_dir=None, engine=None):
        for alias, source in (sources or {}).items():
            if alias in self.datasets:
                continue
            path = (source or {}).get("path")
            read_options = dict((source or {}).get("read_options") or {})
            read_options.pop("trust_pickle", None)  # a pipeline file cannot grant trust
            if (source or {}).get("file_type") == "pickle" or str(path).lower().endswith((".pkl", ".pickle")):
                raise ValueError(
                    f"Dataset '{alias}' is a pickle file; pickles are never loaded from a pipeline file. "
                    f"Register it explicitly: broom.add_dataset('{alias}', path, trust_pickle=True)."
                )
            if not path:
                raise ValueError(
                    f"The pipeline uses dataset '{alias}', which is not registered and has no source path. "
                    f"Register it first (broom.add_dataset('{alias}', ...) or --dataset {alias}=PATH)."
                )
            self.datasets.load(alias, path, file_type=source.get("file_type"), engine=engine,
                               base_dir=base_dir, sha256=source.get("sha256"), **read_options)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save_pipeline(self, path: str):
        """Save the pipeline (steps + dataset sources). Return True if successful."""
        return save_pipeline(self.history_list, path, datasets=self.datasets.sources())

    def load_pipeline(self, path: str):
        """Load the steps of a pipeline file (v1 or v2)."""
        return load_pipeline(path)

    def load_pipeline_document(self, path: str):
        """Load a pipeline file as a full v2 document (steps + datasets)."""
        return load_pipeline_document(path)

    def run_pipeline(self, path=None, loaded_history=False):
        """
        Re-run a pipeline from the original DataFrame.

        Args:
            path: pipeline JSON file (used when ``loaded_history`` is not given;
                relative dataset paths are resolved from its folder).
            loaded_history: steps (v1 list) or a v2 document already loaded.
        """
        base_dir = None
        if loaded_history is False or loaded_history is None:
            if not path:
                raise ValueError("run_pipeline needs a pipeline path or loaded steps")
            document = load_pipeline_document(path)
            base_dir = os.path.dirname(os.path.abspath(path))
        else:
            document = migrate(loaded_history)
            if path:
                base_dir = os.path.dirname(os.path.abspath(path))

        steps = document["steps"]
        debug_log(f"Running pipeline with {len(steps)} steps", "PIPELINE")
        self._ensure_datasets(document.get("datasets"), base_dir=base_dir, engine=detect_backend(self.df_original))

        self.restore()
        for record in steps:
            self.execute_operation(record["function"], *record.get("args", []), **record.get("kwargs", {}))
        debug_log(f"Pipeline reconstructed - shape: {self.df.shape}", "PIPELINE")
