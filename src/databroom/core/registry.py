# databroom/core/registry.py
"""
Operation registry: the single source of truth for every operation databroom
can run.

Each operation is described by an :class:`OperationSpec`. The spec holds a
serializable parameter schema (:class:`Param`), a category, its kind
(transform / integration / validation) and, for presets, an ``expand`` function
that turns its parameters into a list of base operations.

The pipeline, the Broom API, the CLI, the GUI and the code generators all read
this registry, so an operation is defined once and exposed everywhere.

Operations are registered with the :func:`operation` decorator (new operations)
or :func:`register_legacy` (the original cleaning operations, whose parameters
and behaviour must stay exactly as they were for backward compatibility).
"""

from __future__ import annotations

import inspect
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from databroom.core import engine as _engine

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REQUIRED = inspect.Parameter.empty

TRANSFORM = "transform"
INTEGRATION = "integration"
VALIDATION = "validation"
KINDS = (TRANSFORM, INTEGRATION, VALIDATION)

# Display order and labels of the categories (used by the CLI, GUI and docs)
CATEGORIES: Dict[str, str] = {
    "io": "Input and output",
    "selection": "Selection",
    "cleaning": "Cleaning",
    "standardization": "Standardization",
    "structure": "Structure",
    "integration": "Integration",
    "aggregation": "Aggregation",
    "time_series": "Time series",
    "transformation": "Transformation",
    "validation": "Validation",
}

# Old operation identifiers that were renamed: old -> new. Pipelines saved with
# an old identifier keep working. (Empty today; kept for future renames.)
LEGACY_ALIASES: Dict[str, str] = {}

_ALIAS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class OperationError(ValueError):
    """Invalid operation or parameters (raised before anything is executed)."""


# ---------------------------------------------------------------------------
# Parameter schema
# ---------------------------------------------------------------------------

PARAM_KINDS = (
    "column",       # an existing column name
    "columns",      # list of existing column names (also accepts "a, b")
    "new_column",   # name of a column to create
    "int",
    "float",
    "bool",
    "str",
    "choice",       # one of ``choices``
    "mapping",      # JSON object
    "list",         # JSON array (items validated by the operation)
    "condition",    # boolean expression (string) or condition DSL (dict/list)
    "expression",   # expression string
    "dataset",      # alias of a registered dataset
    "datasets",     # list of dataset aliases
    "any",          # any JSON-serializable value
)


@dataclass
class Param:
    """Schema of one operation parameter."""

    name: str
    kind: str = "any"
    default: Any = REQUIRED
    help: str = ""
    choices: Tuple[Any, ...] = ()
    nullable: bool = False
    min: Optional[float] = None
    max: Optional[float] = None
    # Extra checks for columns: must exist in the input DataFrame
    must_exist: bool = True
    # Optional callable(value) -> normalized value, raising ValueError on error
    validator: Optional[Callable[[Any], Any]] = None
    # Free-form metadata for interfaces (e.g. item fields of a list editor)
    ui: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.kind not in PARAM_KINDS:
            raise ValueError(f"Unknown parameter kind '{self.kind}' for '{self.name}'")
        if self.choices and self.kind == "any":
            self.kind = "choice"
        if self.default is None:
            self.nullable = True

    @property
    def required(self) -> bool:
        return self.default is REQUIRED

    def to_dict(self) -> Dict[str, Any]:
        """Serializable description (for the CLI, GUI and documentation)."""
        return {
            "name": self.name,
            "kind": self.kind,
            "required": self.required,
            "default": None if self.required else self.default,
            "choices": list(self.choices),
            "nullable": self.nullable,
            "help": self.help,
            # Added in 0.7.1 for interfaces that build forms from the schema
            "min": self.min,
            "max": self.max,
            "must_exist": self.must_exist,
            "ui": dict(self.ui),
        }


# ---------------------------------------------------------------------------
# Operation spec
# ---------------------------------------------------------------------------

@dataclass
class OperationSpec:
    """Description of one operation."""

    name: str
    func: Callable[..., Any]             # public, validating entry point
    impl: Callable[..., Any]             # implementation called with normalized params
    category: str
    params: List[Param]
    kind: str = TRANSFORM
    summary: str = ""
    legacy: bool = False
    order_sensitive: bool = False
    # Presets: base operations the preset expands to
    expand: Optional[Callable[[Dict[str, Any]], List[Tuple[str, Dict[str, Any]]]]] = None
    # Operations whose result may be stored as a named dataset (``output`` param)
    supports_output: bool = False
    example: Optional[Dict[str, Any]] = None
    # Data-dependent details recorded in the history for code generation,
    # e.g. the categories of one_hot: resolve(df, **params) -> JSON dict
    resolve: Optional[Callable[..., Dict[str, Any]]] = None
    # Datasets referenced inside composite parameters (e.g. referential checks):
    # dataset_refs(params) -> [alias, ...]; they are passed as _datasets={alias: df}
    dataset_refs: Optional[Callable[[Dict[str, Any]], List[str]]] = None
    # Row-local: every output row is computed from its own input row only (or rows are
    # kept/dropped one by one), so running the operation on the first rows shows exactly
    # what those rows become. False (the default) means the result may depend on other
    # rows (sorting, duplicates, aggregates, windows, data-dependent thresholds...), so a
    # preview on a sample is only approximate.
    row_local: bool = False

    @property
    def is_preset(self) -> bool:
        return self.expand is not None

    @property
    def param_names(self) -> List[str]:
        return [p.name for p in self.params]

    def param(self, name: str) -> Param:
        for p in self.params:
            if p.name == name:
                return p
        raise KeyError(name)

    def defaults(self) -> Dict[str, Any]:
        return {p.name: p.default for p in self.params if not p.required}

    def dataset_params(self) -> List[Param]:
        return [p for p in self.params if p.kind in ("dataset", "datasets")]

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "kind": self.kind,
            "summary": self.summary,
            "preset": self.is_preset,
            "legacy": self.legacy,
            "order_sensitive": self.order_sensitive,
            "row_local": self.row_local,
            "params": [p.to_dict() for p in self.params],
            "example": self.example,
        }

    # ------------------------------------------------------------------
    # Parameter handling
    # ------------------------------------------------------------------

    def bind(self, args: Sequence[Any], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Bind positional and keyword arguments to parameter names."""
        names = self.param_names
        if len(args) > len(names):
            raise OperationError(
                f"{self.name}() takes {len(names)} parameter(s) but {len(args)} were given"
            )
        bound: Dict[str, Any] = {}
        for name, value in zip(names, args):
            bound[name] = value
        for key, value in kwargs.items():
            if key in bound:
                raise OperationError(f"{self.name}() got multiple values for parameter '{key}'")
            bound[key] = value
        unknown = [k for k in bound if k not in names]
        if unknown:
            raise OperationError(
                f"Unknown parameter(s) for {self.name}: {unknown}. Valid parameters: {names}"
            )
        return bound

    def normalize(self, df, args: Sequence[Any] = (), kwargs: Optional[Dict[str, Any]] = None,
                  datasets=None) -> Dict[str, Any]:
        """
        Validate and normalize parameters before execution.

        Returns the parameters as they are recorded in the history: JSON
        serializable, defaults omitted unless explicitly given, dataset
        parameters as aliases.
        """
        bound = self.bind(args, kwargs or {})
        if self.legacy:
            return bound
        columns = set(_engine.columns(df)) if df is not None else None
        normalized: Dict[str, Any] = {}
        for p in self.params:
            if p.name not in bound:
                if p.required:
                    raise OperationError(f"Missing required parameter '{p.name}' for {self.name}")
                continue
            normalized[p.name] = _normalize_value(self.name, p, bound[p.name], columns, datasets)
        _ensure_serializable(self.name, normalized)
        return normalized

    def call_kwargs(self, record: Dict[str, Any], datasets=None, engine: Optional[str] = None) -> Dict[str, Any]:
        """Turn recorded parameters into implementation kwargs (aliases -> DataFrames)."""
        kwargs = dict(record)
        if self.dataset_refs is not None:
            refs = {}
            for alias in self.dataset_refs(record):
                if datasets is None:
                    raise OperationError(f"{self.name}: dataset '{alias}' can only be resolved in a pipeline "
                                         "(use broom.add_dataset)")
                refs[alias] = datasets.get(alias, engine=engine)
            kwargs["_datasets"] = refs
        if "_aliases" in inspect.signature(self.impl).parameters:
            kwargs["_aliases"] = {p.name: kwargs.get(p.name) for p in self.dataset_params()
                                  if not _engine.is_dataframe(kwargs.get(p.name))}
        for p in self.dataset_params():
            if p.name not in kwargs or kwargs[p.name] is None:
                continue
            value = kwargs[p.name]
            if p.kind == "dataset":
                kwargs[p.name] = _resolve_dataset(self.name, value, datasets, engine)
            else:
                kwargs[p.name] = [_resolve_dataset(self.name, v, datasets, engine) for v in value]
        return kwargs


def _resolve_dataset(op: str, value: Any, datasets, engine: Optional[str]):
    if _engine.is_dataframe(value):
        return _engine.convert(value, engine) if engine else value
    if datasets is None:
        raise OperationError(
            f"{op}: dataset '{value}' cannot be resolved outside a pipeline; pass a DataFrame instead"
        )
    return datasets.get(value, engine=engine)


def _ensure_serializable(op: str, params: Dict[str, Any]) -> None:
    try:
        json.dumps(params, allow_nan=True, default=_reject)
    except TypeError as exc:
        raise OperationError(f"Parameters of {op} must be JSON serializable: {exc}") from exc


def _reject(value):
    if _engine.is_dataframe(value):
        # DataFrames are only valid for dataset params; they are replaced by aliases
        raise TypeError("DataFrames must be registered as datasets and passed by alias")
    raise TypeError(f"value {value!r} of type {type(value).__name__} is not JSON serializable")


def _to_plain(value: Any) -> Any:
    """Convert numpy scalars and tuples into plain JSON values."""
    if hasattr(value, "item") and type(value).__module__ == "numpy":
        return value.item()
    if isinstance(value, tuple):
        return [_to_plain(v) for v in value]
    if isinstance(value, list):
        return [_to_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_plain(v) for k, v in value.items()}
    return value


def coerce_column_list(value: Any) -> List[str]:
    """Accept a list/tuple of names or a comma separated string."""
    if isinstance(value, str):
        items = [v.strip() for v in value.split(",")]
    elif isinstance(value, Iterable) and not isinstance(value, (bytes, dict)):
        items = [str(v).strip() if not isinstance(v, str) else v.strip() for v in value]
    else:
        raise ValueError("expected a list of column names")
    items = [v for v in items if v != ""]
    return items


def _normalize_value(op: str, p: Param, value: Any, columns, datasets) -> Any:
    value = _to_plain(value)
    if value is None:
        if p.nullable:
            return None
        raise OperationError(f"Parameter '{p.name}' of {op} cannot be null")
    try:
        result = _normalize_kind(p, value, columns, datasets)
        if p.validator is not None:
            result = p.validator(result)
        return result
    except OperationError:
        raise
    except (ValueError, TypeError) as exc:
        raise OperationError(f"Invalid parameter '{p.name}' for {op}: {exc}") from exc


def _normalize_kind(p: Param, value: Any, columns, datasets) -> Any:
    kind = p.kind
    if kind == "column":
        if not isinstance(value, str) or not value:
            raise ValueError("expected a column name")
        if p.must_exist and columns is not None and value not in columns:
            raise OperationError(f"Column not found: '{value}'")
        return value
    if kind == "columns":
        cols = coerce_column_list(value)
        if not cols and not p.nullable:
            raise ValueError("the column list cannot be empty")
        if len(set(cols)) != len(cols):
            raise ValueError(f"duplicated column names in {cols}")
        if p.must_exist and columns is not None:
            missing = [c for c in cols if c not in columns]
            if missing:
                raise OperationError(f"Columns not found: {missing}")
        return cols
    if kind == "new_column":
        if not isinstance(value, str) or not value.strip():
            raise ValueError("expected a non-empty column name")
        return value
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError("expected an integer")
        number = int(value) if not isinstance(value, float) or value.is_integer() else None
        if number is None:
            raise ValueError("expected an integer")
        _check_range(p, number)
        return number
    if kind == "float":
        if isinstance(value, bool):
            raise ValueError("expected a number")
        number = float(value)
        if math.isnan(number):
            raise ValueError("NaN is not a valid value")
        _check_range(p, number)
        return number
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in ("true", "false", "1", "0", "yes", "no"):
            return value.lower() in ("true", "1", "yes")
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError("expected true or false")
    if kind == "str":
        if not isinstance(value, str):
            raise ValueError("expected a string")
        return value
    if kind == "choice":
        if value not in p.choices:
            raise ValueError(f"'{value}' is not one of {list(p.choices)}")
        return value
    if kind == "mapping":
        if not isinstance(value, dict):
            raise ValueError("expected a mapping (JSON object)")
        return {str(k) if not isinstance(k, str) else k: v for k, v in value.items()}
    if kind == "list":
        if isinstance(value, (str, dict)) or not isinstance(value, Iterable):
            raise ValueError("expected a list")
        return list(value)
    if kind in ("condition", "expression", "any"):
        return value
    if kind == "dataset":
        return _dataset_alias(value, datasets)
    if kind == "datasets":
        if isinstance(value, str):
            value = coerce_column_list(value)
        if not isinstance(value, (list, tuple)) or not value:
            raise ValueError("expected a non-empty list of dataset aliases")
        return [_dataset_alias(v, datasets) for v in value]
    raise ValueError(f"unsupported parameter kind {kind}")


def _dataset_alias(value: Any, datasets) -> Any:
    if _engine.is_dataframe(value):
        # Direct API call with a DataFrame (no pipeline): kept as-is
        if datasets is None:
            return value
        return datasets.register_anonymous(value)
    if not isinstance(value, str) or not _ALIAS_RE.match(value):
        raise ValueError(f"'{value}' is not a valid dataset alias (letters, digits and '_')")
    if datasets is not None and value not in datasets:
        available = ", ".join(datasets.aliases()) or "none"
        raise OperationError(f"Dataset '{value}' is not registered (available: {available})")
    return value


def _check_range(p: Param, number) -> None:
    if p.min is not None and number < p.min:
        raise ValueError(f"must be >= {p.min}")
    if p.max is not None and number > p.max:
        raise ValueError(f"must be <= {p.max}")


def valid_alias(value: str) -> bool:
    return isinstance(value, str) and bool(_ALIAS_RE.match(value))


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_REGISTRY: Dict[str, OperationSpec] = {}


def register(spec: OperationSpec) -> OperationSpec:
    if spec.category not in CATEGORIES:
        raise ValueError(f"Unknown category '{spec.category}' for {spec.name}")
    if spec.kind not in KINDS:
        raise ValueError(f"Unknown kind '{spec.kind}' for {spec.name}")
    if spec.name in _REGISTRY and _REGISTRY[spec.name].impl is not spec.impl:
        raise ValueError(f"Operation '{spec.name}' is already registered")
    _REGISTRY[spec.name] = spec
    return spec


def get(name: str) -> OperationSpec:
    name = LEGACY_ALIASES.get(name, name)
    try:
        return _REGISTRY[name]
    except KeyError:
        raise OperationError(f"Operation '{name}' is not available") from None


def exists(name: str) -> bool:
    return LEGACY_ALIASES.get(name, name) in _REGISTRY


def names() -> List[str]:
    return list(_REGISTRY)


def all_operations(category: Optional[str] = None, include_legacy: bool = True) -> List[OperationSpec]:
    specs = list(_REGISTRY.values())
    if category:
        specs = [s for s in specs if s.category == category]
    if not include_legacy:
        specs = [s for s in specs if not s.legacy]
    order = list(CATEGORIES)
    return sorted(specs, key=lambda s: (order.index(s.category), s.is_preset, s.name))


def by_category(include_legacy: bool = True) -> Dict[str, List[OperationSpec]]:
    grouped: Dict[str, List[OperationSpec]] = {c: [] for c in CATEGORIES}
    for spec in all_operations(include_legacy=include_legacy):
        grouped[spec.category].append(spec)
    return {c: specs for c, specs in grouped.items() if specs}


def _params_from_signature(func, overrides: Optional[Dict[str, Param]] = None) -> List[Param]:
    overrides = overrides or {}
    params = []
    for i, (name, p) in enumerate(inspect.signature(func).parameters.items()):
        if i == 0 or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or name.startswith("_"):
            continue
        if name in overrides:
            params.append(overrides[name])
            continue
        params.append(Param(name, _kind_from_annotation(p.annotation, name), default=p.default))
    return params


def _kind_from_annotation(annotation, name: str) -> str:
    text = str(annotation)
    if annotation is bool:
        return "bool"
    if annotation is int:
        return "int"
    if annotation is float:
        return "float"
    if "List" in text or "list" in text:
        return "columns" if "column" in name else "list"
    if annotation is str:
        return "str"
    return "any"


def register_legacy(func, category: str, summary: Optional[str] = None,
                    params: Optional[Dict[str, Param]] = None, row_local: bool = False) -> OperationSpec:
    """Register an original operation: parameters are passed through untouched."""
    spec = OperationSpec(
        name=func.__name__,
        func=func,
        impl=func,
        category=category,
        params=_params_from_signature(func, params),
        summary=summary or (func.__doc__ or "").strip().split("\n")[0],
        legacy=True,
        row_local=row_local,
    )
    return register(spec)


def operation(name: Optional[str] = None, *, category: str, params: Sequence[Param],
              kind: str = TRANSFORM, summary: Optional[str] = None,
              order_sensitive: bool = False, supports_output: bool = False,
              expand=None, example: Optional[Dict[str, Any]] = None, resolve=None, dataset_refs=None,
              row_local: bool = False):
    """
    Register a new operation.

    The decorated function receives the DataFrame and the normalized
    parameters (dataset parameters already resolved to DataFrames). The
    decorator returns a public function with the same name that validates its
    parameters exactly like the pipeline does, so direct calls and pipeline
    calls behave identically.
    """
    def decorator(impl):
        op_name = name or impl.__name__
        param_list = list(params)
        if supports_output and "output" not in [p.name for p in param_list]:
            param_list.append(Param(
                "output", "str", default=None,
                help="Store the result as a named dataset and keep the current data unchanged",
                validator=_validate_output_alias,
            ))

        def public(df, *args, **kwargs):
            _engine.ensure_dataframe(df)
            spec = _REGISTRY[op_name]
            record = spec.normalize(df, args, kwargs)
            call = spec.call_kwargs(record, engine=_engine.detect_backend(df))
            call.pop("output", None)
            return spec.impl(df, **call)

        public.__name__ = op_name
        public.__qualname__ = op_name
        public.__doc__ = impl.__doc__
        public.__module__ = impl.__module__
        public.__signature__ = _signature(param_list)
        public.__wrapped_impl__ = impl

        doc = (impl.__doc__ or "").strip()
        spec = OperationSpec(
            name=op_name,
            func=public,
            impl=impl,
            category=category,
            params=param_list,
            kind=kind,
            summary=summary or (doc.split("\n")[0] if doc else op_name),
            order_sensitive=order_sensitive,
            expand=expand,
            supports_output=supports_output,
            example=example,
            resolve=resolve,
            dataset_refs=dataset_refs,
            row_local=row_local,
        )
        register(spec)
        return public

    return decorator


def _validate_output_alias(value):
    if not valid_alias(value):
        raise ValueError(f"'{value}' is not a valid dataset alias (letters, digits and '_')")
    return value


def _signature(param_list: List[Param]) -> inspect.Signature:
    parameters = [inspect.Parameter("df", inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    for p in param_list:
        parameters.append(inspect.Parameter(
            p.name, inspect.Parameter.POSITIONAL_OR_KEYWORD,
            default=p.default,
        ))
    return inspect.Signature(parameters)


def preset(name: str, *, category: str, params: Sequence[Param], expand,
           summary: str, kind: str = TRANSFORM, example: Optional[Dict[str, Any]] = None,
           order_sensitive: bool = False, supports_output: bool = False, row_local: bool = False):
    """
    Register a preset: a named configuration of base operations.

    ``expand(params) -> [(operation, params), ...]``. Execution and code
    generation both go through the expansion, so presets never duplicate the
    logic of the operations they use.
    """
    defaults = {p.name: p.default for p in params if p.default is not REQUIRED}

    def impl(df, **kwargs):
        kwargs.pop("output", None)
        return run_expansion(df, expand({**defaults, **kwargs}))

    impl.__name__ = name
    impl.__doc__ = summary
    return operation(name, category=category, params=params, kind=kind, summary=summary,
                     expand=expand, example=example, order_sensitive=order_sensitive,
                     supports_output=supports_output, row_local=row_local)(impl)


def run_expansion(df, steps: List[Tuple[str, Dict[str, Any]]], datasets=None):
    """Run a list of (operation, params) on df, returning the final DataFrame."""
    for op_name, op_params in steps:
        spec = get(op_name)
        record = spec.normalize(df, (), op_params, datasets=datasets)
        call = spec.call_kwargs(record, datasets=datasets, engine=_engine.detect_backend(df))
        call.pop("output", None)
        df = spec.impl(df, **call)
    return df


def expand_fully(name: str, params: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Expand a preset (recursively) into base operations; base operations map to themselves."""
    spec = get(name)
    if not spec.is_preset:
        return [(spec.name, params)]
    filled = {**spec.defaults(), **params}
    filled.pop("output", None)
    steps: List[Tuple[str, Dict[str, Any]]] = []
    for op_name, op_params in spec.expand(filled):
        steps.extend(expand_fully(op_name, op_params))
    return steps
