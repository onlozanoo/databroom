# databroom/core/expr/functions.py
"""
Whitelisted functions of the expression language.

Only these functions can be called; anything else is rejected by the parser.
Each entry: (min_args, max_args or None, result kind, description). The
result kind is used for type checks and by the SQL emitter ('bool' results
are two-valued: a comparison involving a missing value is False).
"""

FUNCTIONS = {
    # math
    "abs": (1, 1, "num", "Absolute value"),
    "ceil": (1, 1, "num", "Round up"),
    "floor": (1, 1, "num", "Round down"),
    "round": (1, 2, "num", "Round to n decimals (half to even, like numpy)"),
    "sqrt": (1, 1, "num", "Square root (null if the argument is negative)"),
    "exp": (1, 1, "num", "Exponential"),
    "log": (1, 1, "num", "Natural logarithm (null if the argument is <= 0)"),
    "log10": (1, 1, "num", "Base-10 logarithm (null if the argument is <= 0)"),
    "power": (2, 2, "num", "Power: power(x, y) = x ** y"),
    "least": (2, None, "any", "Row-wise minimum ignoring nulls"),
    "greatest": (2, None, "any", "Row-wise maximum ignoring nulls"),
    "clip": (3, 3, "num", "Limit x to the interval [lo, hi]; use None to skip a limit"),
    # missing values / conditionals
    "coalesce": (2, None, "any", "First non-null value"),
    "is_null": (1, 1, "bool", "Missing value (null or NaN)"),
    "not_null": (1, 1, "bool", "Value present"),
    "if_else": (3, 3, "any", "if_else(condition, if_true, if_false)"),
    "isin": (2, 2, "bool", "Membership in a list: isin(x, [a, b])"),
    "between": (3, 3, "bool", "lo <= x <= hi (both endpoints included)"),
    # text
    "lower": (1, 1, "str", "Lowercase"),
    "upper": (1, 1, "str", "Uppercase"),
    "strip": (1, 1, "str", "Remove leading and trailing spaces"),
    "length": (1, 1, "num", "Text length"),
    "contains": (2, 2, "bool", "Contains the literal text (case-sensitive)"),
    "startswith": (2, 2, "bool", "Starts with the text"),
    "endswith": (2, 2, "bool", "Ends with the text"),
    "matches": (2, 2, "bool", "Matches the regular expression (search)"),
    "concat": (2, None, "str", "Concatenate texts (null if any is null)"),
    # dates
    "year": (1, 1, "num", "Year"),
    "month": (1, 1, "num", "Month (1-12)"),
    "day": (1, 1, "num", "Day of the month"),
    "quarter": (1, 1, "num", "Quarter (1-4)"),
    "add_days": (2, 2, "date", "Add n days (n an integer literal)"),
    "add_months": (2, 2, "date", "Add n calendar months, clamping to month end (n an integer literal)"),
    "month_end": (1, 1, "date", "Last day of the month (no time)"),
    "month_start": (1, 1, "date", "First day of the month (no time)"),
    "days_between": (2, 2, "num", "Days between two dates: days_between(start, end), ignoring time"),
    "months_between": (2, 2, "num", "Calendar month difference: (year2-year1)*12 + (month2-month1)"),
    "format_date": (2, 2, "str", "Date as text with a strftime format: format_date(x, \"%Y-%m\")"),
}

# strftime directives accepted by format_date (portable across pandas, polars, R and SQL Server)
DATE_FORMAT_DIRECTIVES = {"Y": "yyyy", "y": "yy", "m": "MM", "d": "dd", "H": "HH", "M": "mm",
                          "S": "ss", "b": "MMM", "B": "MMMM", "%": "%"}


def check_date_format(fmt: str) -> str:
    """Validate a strftime format (only portable directives) and return it."""
    import re as _re

    for directive in _re.findall(r"%(.)", fmt.replace("%%", "")):
        if directive not in DATE_FORMAT_DIRECTIVES:
            raise ValueError(
                f"Unsupported date format directive %{directive}; use "
                + ", ".join(f"%{d}" for d in DATE_FORMAT_DIRECTIVES if d != "%")
            )
    return fmt

# Functions handled by the parser itself (never reach the IR as Func)
PARSER_FUNCTIONS = {
    "col": "Column reference by name: col(\"Name with spaces\")",
    "date": "Date literal: date(\"2024-01-31\") or date(\"2024-01-31 10:30:00\")",
}

BOOL_FUNCTIONS = {name for name, spec in FUNCTIONS.items() if spec[2] == "bool"}

# Functions whose last argument must be an integer literal
INT_LITERAL_ARGS = {"add_days": 1, "add_months": 1, "round": 1}
