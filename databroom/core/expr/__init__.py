# databroom/core/expr/__init__.py
"""
Safe expression engine shared by every operation that needs a formula or a
condition (filters, derived variables, conditional classification, limits,
financial presets, validation rules, time windows).

- :mod:`parser`: string / condition DSL -> IR (whitelisted syntax, no eval)
- :mod:`evaluate`: IR -> pandas values / polars expressions
- :mod:`printers`: IR -> pandas, polars, R and T-SQL source code
"""

from databroom.core.expr.evaluate import (
    ZERO_DIVISION_POLICIES,
    boolean_mask,
    check_columns,
    compile_polars,
    evaluate_pandas,
    filter_rows,
    pandas_column,
    with_column,
)
from databroom.core.expr.functions import FUNCTIONS, PARSER_FUNCTIONS
from databroom.core.expr.nodes import Col, Lit, columns_used
from databroom.core.expr.parser import (
    DSL_OPERATORS,
    ExpressionError,
    is_boolean,
    parse_condition,
    parse_expression,
)


def validate_expression(value):
    """Param validator: parse to check, keep the original (serializable) form."""
    if not isinstance(value, str):
        raise ValueError("expected an expression string")
    parse_expression(value)
    return value


def validate_condition(value):
    """Param validator for conditions (expression string or DSL)."""
    parse_condition(value)
    return value


__all__ = [
    "Col", "Lit", "DSL_OPERATORS", "ExpressionError", "FUNCTIONS", "PARSER_FUNCTIONS",
    "ZERO_DIVISION_POLICIES", "boolean_mask", "check_columns", "columns_used", "compile_polars",
    "evaluate_pandas", "filter_rows", "is_boolean", "pandas_column", "parse_condition",
    "parse_expression", "validate_condition", "validate_expression", "with_column",
]
