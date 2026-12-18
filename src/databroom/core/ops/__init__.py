# databroom/core/ops/__init__.py
"""
Catalog operations, grouped by family.

Importing this package registers every operation in
:mod:`databroom.core.registry`. Each module defines generic, parametrizable
operations (and presets built on them); the pandas / polars implementations
live in :mod:`databroom.core.backends`.
"""

from databroom.core.ops import (  # noqa: E402,F401
    cleaning,
    selection,
    standardization,
    structure,
    transformation,
)

from databroom.core.ops import integration  # noqa: E402,F401
from databroom.core.ops import aggregation, time_series  # noqa: E402,F401
from databroom.core.ops import validation  # noqa: E402,F401
from databroom.core.ops import editing  # noqa: E402,F401
