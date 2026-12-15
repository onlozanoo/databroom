"""The generated documentation covers every registered operation."""

from pathlib import Path

from databroom.core import registry

DOCS = Path(__file__).resolve().parent.parent / "docs"


def test_operations_reference_lists_every_operation():
    text = (DOCS / "operations.md").read_text(encoding="utf-8")
    missing = [name for name in registry.names() if f"### {name}\n" not in text]
    assert not missing, f"Regenerate docs with 'python tools/gen_docs.py': {missing}"


def test_coverage_has_final_matrix():
    text = (DOCS / "coverage.md").read_text(encoding="utf-8")
    assert "<!-- matrix:start -->" in text and text.count("\n| ") >= 44 + 44
