# databroom/generators/emitters/inline.py
"""
Copy databroom functions (and what they depend on) into generated scripts.

Generated pandas / polars scripts must not depend on databroom, yet they must
behave exactly like the engine. For non-trivial operations the script
therefore contains the source of the backend function the engine runs, plus
the helpers and constants it references.
"""

import inspect
import re
import types
from typing import Callable, Dict, Iterable, List

_STDLIB_MODULES = {"re", "warnings", "unicodedata", "math", "datetime"}


def _code_names(code: types.CodeType) -> List[str]:
    names = list(code.co_names)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            names.extend(_code_names(const))
    return names


def _is_databroom(obj) -> bool:
    return (getattr(obj, "__module__", "") or "").startswith("databroom.")


def collect(functions: Iterable[Callable]) -> str:
    """Source of ``functions`` and their databroom dependencies, in dependency order."""
    ordered: List[Callable] = []
    constants: Dict[str, object] = {}
    seen = set()

    def visit(func):
        key = (func.__module__, func.__name__)
        if key in seen:
            return
        seen.add(key)
        for name in _code_names(func.__code__):
            if name not in func.__globals__:
                continue
            value = func.__globals__[name]
            if inspect.isfunction(value) and _is_databroom(value):
                visit(value)
            elif isinstance(value, (str, int, float, bool, tuple, frozenset, set, dict, list, re.Pattern)) \
                    and not name.startswith("__"):
                constants[name] = value
        ordered.append(func)

    for func in functions:
        visit(func)

    parts = []
    for name, value in constants.items():
        if isinstance(value, re.Pattern):
            parts.append(f"{name} = re.compile({value.pattern!r}, {int(value.flags)})")
            continue
        if isinstance(value, set):
            value = set(sorted(value))
        parts.append(f"{name} = {value!r}")
    for func in ordered:
        parts.append(inspect.getsource(func).rstrip())
    return "\n\n\n".join(parts)
