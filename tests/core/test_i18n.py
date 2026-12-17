"""Interface languages: English source texts, complete Spanish translations, English-only CLI."""

import ast
import re
import string
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from databroom import i18n
from databroom.cli.main import app
from databroom.core import catalog, guides, registry
from databroom.core.expr.functions import FUNCTIONS, PARSER_FUNCTIONS

GUI_DIR = Path(__file__).resolve().parents[2] / "src" / "databroom" / "gui"
TRANSLATED = [lang for lang in i18n.LANGUAGES if lang != i18n.DEFAULT]
# Accented letters and Spanish punctuation: the CLI must not print them (demo data aside)
SPANISH_CHARS = re.compile(r"[áéíóúñÁÉÍÓÚÑ¿¡]")


def _placeholders(text):
    """``{name}`` fields (literal braces such as "{column: type}" in help texts are not placeholders)."""
    try:
        fields = list(string.Formatter().parse(text))
    except ValueError:
        return []
    return sorted(name for _, name, spec, conv in fields if name and name.isidentifier() and not spec and not conv)


# ---------------------------------------------------------------------------
# Core API
# ---------------------------------------------------------------------------

def test_normalize_and_fallback():
    assert i18n.normalize("es-CO") == "es" and i18n.normalize("ES") == "es"
    assert i18n.normalize(None) == i18n.normalize("xx") == i18n.DEFAULT
    assert i18n.t("Selection", "es") == "Selección"
    assert i18n.t("Selection") == "Selection"
    assert i18n.t("A text nobody translated", "es") == "A text nobody translated"
    assert i18n.t("Rows removed: {n}", "es", n=3) == "Filas eliminadas: 3"
    # texts with braces are left alone when no placeholder values are given
    assert i18n.t("{old: new} or a list of pairs [[old, new], ...]", "es").startswith("{viejo: nuevo}")


@pytest.mark.parametrize("lang", TRANSLATED)
def test_translations_keep_placeholders(lang):
    for english, translated in i18n.messages(lang).items():
        assert _placeholders(english) == _placeholders(translated), english


# ---------------------------------------------------------------------------
# Every text shown to the user has a translation
# ---------------------------------------------------------------------------

def _content_texts():
    texts = list(registry.CATEGORIES.values())
    for spec in registry.all_operations(include_legacy=True):
        texts += [guides.param_help(p) for p in spec.params if guides.param_help(p)]
    texts += list(guides.PARAM_KIND_LABELS.values()) + [label for label, _ in guides.DATA.values()]
    texts += list(guides.EXTRA_DESCRIPTIONS.values())
    for guide in guides.GUIDES_LIST:
        texts += [guide.title, guide.what, guide.when, *guide.tips]
        texts += [s.label for s in guide.scenarios] + [s.note for s in guide.scenarios if s.note]
    for item in catalog.ITEMS:
        texts += [item.category, item.name, item.purpose] + ([item.note] if item.note else [])
    texts += [spec[3] for spec in FUNCTIONS.values()] + list(PARSER_FUNCTIONS.values())
    return texts


def _gui_texts():
    """Literal first arguments of every ``t(...)`` call in the GUI, plus the label tables it translates."""
    texts = []
    for path in GUI_DIR.rglob("*.py"):
        if path.name == "app_backup.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
                if name == "t" and isinstance(node.args[0].value, str):
                    texts.append(node.args[0].value)
    from databroom.core import file_io
    from databroom.gui.app import WELCOME_TEXT
    from databroom.gui.components.column_sorter import LABELS
    from databroom.gui.components.file_upload import ENGINE_OPTIONS, PARQUET_SOURCES
    from databroom.gui.components.playground import KINDS

    texts += [*LABELS.values(), *ENGINE_OPTIONS.values(), *PARQUET_SOURCES.values(), *KINDS.values(),
              WELCOME_TEXT, file_io.PICKLE_WARNING]
    texts += [c.capitalize() for c in guides.PARAM_TABLE_COLUMNS]
    return texts


@pytest.mark.parametrize("lang", TRANSLATED)
def test_operation_content_is_translated(lang):
    missing = sorted({text for text in _content_texts() if not i18n.has(text, lang)})
    assert not missing, f"Add these texts to databroom/i18n/{lang}_content.py: {missing}"


@pytest.mark.parametrize("lang", TRANSLATED)
def test_gui_texts_are_translated(lang):
    texts = _gui_texts()
    assert len(texts) > 200   # the scan found the GUI calls
    missing = sorted({text for text in texts if not i18n.has(text, lang)})
    assert not missing, f"Add these texts to databroom/i18n/{lang}_ui.py: {missing}"


# ---------------------------------------------------------------------------
# Localized helpers
# ---------------------------------------------------------------------------

def test_translated_guide():
    english = guides.get_guide("filter_rows")
    spanish = guides.get_guide("filter_rows", "es")
    assert english.title == "Filter observations" and spanish.title == "Filtrar observaciones"
    assert spanish.scenarios[0].params == english.scenarios[0].params   # parameters never change
    assert spanish.data_label("es") == "Préstamos"
    assert guides.GUIDES["filter_rows"].title == "Filter observations"   # the source stays English


def test_translated_tables_and_diff():
    rows = guides.param_table(registry.get("filter_rows"), "es")
    assert rows[0]["default"] == "obligatorio" and rows[0]["kind"] == "condición"
    assert guides.catalog_items_for("handle_missing", "es")[0] == "5. Tratamiento de valores faltantes"
    before = pd.DataFrame({"a": [1, 2]})
    after = before.assign(b=[3, 4]).iloc[:1]
    diff = guides.compare_frames(before, after)
    assert diff.summary(before, after, "es")[0] == "Columnas nuevas: `b`"
    assert diff.summary(before, after, colors=False)[0] == "New columns: b"


# ---------------------------------------------------------------------------
# The CLI speaks English only
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("args", [["list"], ["list", "handle_missing", "--demo"], ["list", "validate"],
                                  ["catalog"], ["catalog", "--item", "27"]])
def test_cli_output_is_english(args):
    result = CliRunner().invoke(app, args, env={"COLUMNS": "250"})
    assert result.exit_code == 0, result.output
    assert not SPANISH_CHARS.findall(result.output), SPANISH_CHARS.findall(result.output)
