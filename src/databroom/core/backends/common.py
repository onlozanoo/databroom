# databroom/core/backends/common.py
"""Engine-independent helpers shared by the pandas and polars backends."""

import re
from typing import Any, Dict, List, Optional

DTYPE_CATEGORIES = ("numeric", "integer", "float", "text", "boolean", "datetime", "category")
TARGET_TYPES = ("int", "float", "str", "bool", "date", "datetime", "category")
TRUE_STRINGS = {"true", "1", "yes", "y", "si", "sí", "t"}
FALSE_STRINGS = {"false", "0", "no", "n", "f"}

TEXT_STEPS = ("strip", "lstrip", "rstrip", "lower", "upper", "remove_accents", "collapse_spaces",
              "replace", "zfill")


def dtype_category(dtype: Any) -> str:
    """Map a pandas or polars dtype to a portable category."""
    text = str(dtype).lower()
    if text in ("bool", "boolean"):
        return "boolean"
    if text.startswith(("int", "uint")):
        return "integer"
    if text.startswith(("float", "decimal")):
        return "float"
    if text.startswith(("datetime", "date")):
        return "datetime"
    if text.startswith(("categorical", "category", "enum")):
        return "category"
    return "text"


def matches_category(dtype: Any, category: str) -> bool:
    actual = dtype_category(dtype)
    if category == "numeric":
        return actual in ("integer", "float")
    return actual == category


def select_by(columns: List[str], dtypes: List[Any], names: Optional[List[str]],
              categories: Optional[List[str]], pattern: Optional[str]) -> List[str]:
    """Columns selected by explicit names (in that order), then dtype categories / regex (frame order)."""
    selected = list(names or [])
    for name, dtype in zip(columns, dtypes):
        if name in selected:
            continue
        if categories and any(matches_category(dtype, c) for c in categories):
            selected.append(name)
        elif pattern is not None and re.search(pattern, str(name)):
            selected.append(name)
    return selected


def normalize_text_steps(steps: List[Any]) -> List[Dict[str, Any]]:
    """Validate text steps: "strip" or {"replace": {...}} / {"zfill": 5} -> [{"op": ..., ...}]."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list, e.g. ['strip', 'upper']")
    result = []
    for step in steps:
        if isinstance(step, str):
            if step not in TEXT_STEPS or step in ("replace", "zfill"):
                raise ValueError(f"Unknown text step '{step}'. Use one of {TEXT_STEPS}")
            result.append({"op": step})
            continue
        if isinstance(step, dict) and len(step) == 1:
            (op, arg), = step.items()
            if op == "replace":
                if not isinstance(arg, dict) or "pattern" not in arg:
                    raise ValueError("replace needs {'pattern': ..., 'repl': ..., 'regex': false}")
                pattern = str(arg["pattern"])
                regex = bool(arg.get("regex", False))
                if regex:
                    try:
                        re.compile(pattern)
                    except re.error as exc:
                        raise ValueError(f"Invalid regular expression {pattern!r}: {exc}") from None
                    if re.search(r"\(\?<?[=!]", pattern) or re.search(r"\\[1-9]", pattern):
                        raise ValueError("look-around and back-references are not portable across engines")
                result.append({"op": "replace", "pattern": pattern, "repl": str(arg.get("repl", "")),
                               "regex": regex})
                continue
            if op == "zfill":
                width = int(arg)
                if width < 1:
                    raise ValueError("zfill width must be >= 1")
                result.append({"op": "zfill", "width": width})
                continue
        raise ValueError(f"Invalid text step {step!r}")
    return result


def validate_text_steps(steps):
    """Param validator: check the steps, keep them as given."""
    normalize_text_steps(steps)
    return steps


def python_repl_to_polars(repl: str) -> str:
    r"""Python replacement (\1, \g<1>) -> Rust regex replacement (${1})."""
    repl = repl.replace("$", "$$")
    repl = re.sub(r"\\g<(\d+)>", r"${\1}", repl)
    return re.sub(r"\\(\d)", r"${\1}", repl)


def parse_bool_text(value: str) -> Optional[bool]:
    text = value.strip().lower()
    if text in TRUE_STRINGS:
        return True
    if text in FALSE_STRINGS:
        return False
    return None


def conversion_error(column: str, target: str, examples: List[Any], count: int) -> ValueError:
    shown = ", ".join(repr(e) for e in examples[:3])
    return ValueError(
        f"Cannot convert {count} value(s) of column '{column}' to {target} (e.g. {shown}). "
        "Use errors='coerce' to turn them into missing values."
    )
