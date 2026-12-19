# databroom/generators/emitters/broom.py
"""Python code that replays the pipeline through the Broom API (exact by construction)."""

from typing import Any, List, Tuple

from databroom.generators.emitters import Emitter, EmitState, Step, Unsupported

TEMPLATE = "python_pipeline.py.j2"


class _BroomEmitter(Emitter):
    """Every registered operation is a Broom method, so every step is supported."""

    def emit(self, step: Step, state: EmitState):
        params = dict(step.given)
        if step.output:
            params["output"] = step.output
        formatted = ", ".join(f"{key}={value!r}" for key, value in params.items())
        return f".{step.function}({formatted})"


emitter = _BroomEmitter("python", lowers=False)


def non_default(step: Step) -> Step:
    """Drop parameters equal to their default value (cleaner generated code)."""
    from databroom.core import registry

    defaults = registry.get(step.function).defaults()
    step.given = {k: v for k, v in step.given.items() if k not in defaults or defaults[k] != v}
    return step


def assemble(pieces: List[Tuple[Step, Any]], state: EmitState) -> str:
    """One chained statement with a method per line: ``df = df.a() \\``, then ``    .b()``."""
    code = ""
    for step, piece in pieces:
        if isinstance(piece, Unsupported):  # pragma: no cover - never raised for Broom
            code += f"\nraise NotImplementedError({piece.reason!r})"
            break
        code = f"df = df{piece}" if not code else code + " \\\n    " + piece
    return code
