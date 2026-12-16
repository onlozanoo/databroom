# databroom/core/catalog.py
"""
Functional coverage catalog.

The 44-item dictionary of data-preparation and validation operations used in
model validation is a *coverage catalog*, not the structure of the software:
each item is resolved by a base operation, a preset or a reproducible
composition of operations. Every item carries a runnable example on demo
data, so coverage (execution on both engines and translatability to every
code target) is computed, not asserted.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

Step = Tuple[str, Dict[str, Any]]


@dataclass
class CatalogItem:
    number: int
    category: str
    name: str
    purpose: str
    resolution: str                     # direct | preset | composition | io
    operations: List[str]
    steps: List[Step] = field(default_factory=list)
    note: str = ""

    def describe(self) -> Dict[str, Any]:
        return {"number": self.number, "category": self.category, "name": self.name,
                "purpose": self.purpose, "resolution": self.resolution,
                "operations": self.operations, "steps": [list(s) for s in self.steps], "note": self.note}


# ---------------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------------

def demo_data() -> pd.DataFrame:
    """Small loan panel used by the catalog examples."""
    return pd.DataFrame({
        "loan_id": [1, 2, 3, 4, 5, 6, 7, 8],
        "client_id": [" c01", "C02", "c03 ", "C01", "c04", "C02", None, "c09"],
        "segment": ["retail", "sme", "retail", "corp", "sme", "retail", None, "corp"],
        "month": [1, 1, 2, 2, 3, 3, 4, 4],
        "obs_date": pd.to_datetime(["2024-01-31"] * 8),
        "default_date": pd.to_datetime([None, "2024-06-15", None, "2025-03-01", "2024-02-10", None,
                                        "2024-12-31", None]),
        "balance": [1000.0, 2500.0, np.nan, 400.0, 1200.0, 800.0, 50.0, 3000.0],
        "rate": [0.10, 0.12, 0.09, 0.15, 0.11, 0.10, 0.20, 0.08],
        "pd": [0.02, 0.15, 0.01, 0.40, 0.08, 0.03, 0.95, 0.05],
        "lgd": [0.45, 0.40, 0.45, 0.60, 0.35, 0.45, 0.75, 0.30],
        "ccf": [1.0, 0.8, 1.0, 0.5, 0.9, 1.0, 1.0, 0.7],
        "days_past_due": [0, 95, 0, 30, 120, 0, 200, 10],
        "status": ["A", "I", "A", "A", "X", "I", "A", "A"],
        "amount_txt": ["1000", "2500", "n/a", "400", "1200", "800", "50", "3000"],
    })


def demo_datasets() -> Dict[str, pd.DataFrame]:
    return {
        "clients": pd.DataFrame({"client_id": ["C01", "C02", "C03", "C04"], "region": ["N", "S", "E", "W"],
                                 "score": [710, 640, 590, 820]}),
        "loans_q2": pd.DataFrame({"loan_id": [9, 10], "segment": ["sme", "retail"], "balance": [700.0, 150.0],
                                  "month": [5, 5]}),
        "system_b": pd.DataFrame({"loan_id": [1, 2, 3, 4, 5, 11], "balance": [1000.0, 2500.0, np.nan, 410.0, 1200.0,
                                                                         99.0]}),
    }


KEYS = [("normalize_keys", {"columns": ["client_id"], "remove_accents": False})]

# ---------------------------------------------------------------------------
# The 44 items
# ---------------------------------------------------------------------------

ITEMS: List[CatalogItem] = [
    CatalogItem(1, "Entrada y salida", "Importación de datos",
                "Incorporar información procedente de fuentes externas o archivos almacenados.", "io",
                ["Broom.from_file", "Broom.from_pickle", "Broom.add_dataset"],
                note="CSV, TSV, Excel, JSON/NDJSON, Parquet y pickle (solo con trust_pickle=True)."),
    CatalogItem(2, "Entrada y salida", "Exportación de datos",
                "Almacenar o transferir resultados para su utilización posterior.", "io",
                ["Broom.save", "Broom.to_parquet", "Broom.to_clipboard"],
                note="CSV, Excel, JSON, Parquet y portapapeles; el pipeline y el código también se exportan."),
    CatalogItem(3, "Selección", "Selección de variables",
                "Conservar las variables necesarias para un procesamiento determinado.", "direct",
                ["select_columns", "keep_columns", "drop_columns"],
                [("select_columns", {"columns": ["loan_id", "segment"], "dtypes": ["numeric"]})]),
    CatalogItem(4, "Selección", "Filtrado de observaciones",
                "Seleccionar registros que cumplen criterios definidos.", "direct", ["filter_rows"],
                [("filter_rows", {"where": "segment in ['retail', 'sme'] and between(balance, 500, 3000)"})]),
    CatalogItem(5, "Limpieza", "Tratamiento de valores faltantes",
                "Identificar, sustituir o excluir valores faltantes según reglas establecidas.", "direct",
                ["handle_missing", "remove_empty_rows", "remove_empty_cols"],
                [("handle_missing", {"strategy": "median", "columns": ["balance"], "group_by": ["segment"],
                                     "add_indicator": True}),
                 ("handle_missing", {"strategy": "drop_any", "columns": ["segment"]})]),
    CatalogItem(6, "Limpieza", "Eliminación de duplicados",
                "Evitar la repetición no deseada de observaciones.", "direct", ["drop_duplicates"],
                KEYS + [("drop_duplicates", {"subset": ["client_id"], "keep": "last", "order_by": ["month"]})]),
    CatalogItem(7, "Limpieza", "Normalización de texto",
                "Homogeneizar cadenas de texto eliminando diferencias de formato.", "direct",
                ["transform_text", "clean_rows"],
                [("transform_text", {"columns": ["client_id", "segment"],
                                     "steps": ["strip", "upper", {"replace": {"pattern": "C", "repl": "K"}}]})]),
    CatalogItem(8, "Limpieza", "Sustitución de valores",
                "Reemplazar valores específicos de acuerdo con reglas definidas.", "direct",
                ["replace_values", "case_when"],
                [("replace_values", {"columns": ["status"], "mapping": {"X": "I"}})]),
    CatalogItem(9, "Estandarización", "Conversión de tipos de datos",
                "Garantizar que las variables tengan formatos adecuados para su procesamiento.", "direct",
                ["cast_types"], [("cast_types", {"types": {"amount_txt": "float", "loan_id": "str"},
                                                 "errors": "coerce"})]),
    CatalogItem(10, "Estandarización", "Transformación de fechas y periodos",
                "Homogeneizar las representaciones temporales y obtener componentes de fechas.", "preset",
                ["date_transform", "derive"],
                [("date_transform", {"column": "obs_date", "operation": "month_end", "alias": "period_end"}),
                 ("date_transform", {"column": "obs_date", "operation": "part", "part": "year"}),
                 ("date_transform", {"column": "obs_date", "operation": "format", "fmt": "%Y-%m",
                                     "alias": "period"})]),
    CatalogItem(11, "Estandarización", "Homologación de identificadores",
                "Establecer identificadores consistentes entre diferentes fuentes de información.", "preset",
                ["normalize_keys", "join"],
                KEYS + [("join", {"other": "clients", "on": ["client_id"], "how": "left", "validate": "m:1"})]),
    CatalogItem(12, "Estructuración", "Renombramiento de variables",
                "Estandarizar la nomenclatura de las variables.", "direct",
                ["rename_columns", "rename_column", "clean_columns"],
                [("rename_columns", {"mapping": {"pd": "prob_default", "lgd": "loss_given_default"}})]),
    CatalogItem(13, "Estructuración", "Reorganización de datos",
                "Modificar la estructura, los índices o la disposición de los datos.", "direct",
                ["reorder_columns", "add_row_index", "drop_columns", "promote_headers"],
                [("reorder_columns", {"columns": ["segment", "balance"]}),
                 ("add_row_index", {"name": "row_id"})]),
    CatalogItem(14, "Estructuración", "Ordenamiento de observaciones",
                "Organizar registros según criterios definidos.", "direct", ["sort_rows"],
                [("sort_rows", {"by": ["segment", "balance"], "descending": [False, True]})]),
    CatalogItem(15, "Integración", "Concatenación de conjuntos de datos",
                "Consolidar información mediante la unión vertical u horizontal.", "direct", ["concat"],
                [("concat", {"others": ["loans_q2"], "align": "union", "source_column": "source"})]),
    CatalogItem(16, "Integración", "Cruce de conjuntos de datos",
                "Incorporar información de diferentes fuentes mediante llaves de correspondencia.", "direct",
                ["join"], KEYS + [("join", {"other": "clients", "on": ["client_id"], "how": "inner",
                                            "validate": "m:1", "indicator": "match"})]),
    CatalogItem(17, "Integración", "Producto cartesiano",
                "Generar todas las combinaciones posibles entre observaciones.", "direct", ["join"],
                [("select_columns", {"columns": ["loan_id"]}),
                 ("join", {"other": "clients", "how": "cross", "max_rows": 1000})]),
    CatalogItem(18, "Agregación", "Agrupación de observaciones",
                "Organizar registros en conjuntos definidos por características comunes.", "direct",
                ["aggregate"], [("aggregate", {"group_by": ["segment"], "aggs": [{"func": "size"}]})]),
    CatalogItem(19, "Agregación", "Cálculo de estadísticas agregadas",
                "Obtener estadísticas representativas de conjuntos de observaciones.", "direct", ["aggregate"],
                [("aggregate", {"group_by": ["segment"], "aggs": [
                    {"column": "balance", "func": "sum"}, {"column": "pd", "func": "mean"},
                    {"column": "pd", "func": "min"}, {"column": "pd", "func": "max"}]})]),
    CatalogItem(20, "Agregación", "Cálculo de frecuencias y cardinalidad",
                "Cuantificar observaciones, ocurrencias y valores distintos.", "preset",
                ["value_counts", "aggregate"],
                [("value_counts", {"columns": ["status"], "normalize": True, "output": "status_freq"}),
                 ("aggregate", {"group_by": ["segment"], "aggs": [{"column": "client_id", "func": "nunique"},
                                                                  {"column": "client_id", "func": "count"}]})]),
    CatalogItem(21, "Agregación", "Transformaciones dentro de grupos",
                "Calcular valores por grupo conservando la granularidad original.", "direct", ["window"],
                [("window", {"column": "balance", "func": "sum", "group_by": ["segment"],
                             "alias": "segment_balance"}),
                 ("window", {"column": "pd", "func": "rank", "group_by": ["segment"], "alias": "pd_rank"})]),
    CatalogItem(22, "Series temporales", "Generación de rezagos y adelantos",
                "Obtener valores correspondientes a periodos anteriores o posteriores.", "preset",
                ["lag", "lead", "window"],
                [("lag", {"column": "balance", "group_by": ["segment"], "order_by": ["month"]}),
                 ("lead", {"column": "days_past_due", "group_by": ["segment"], "order_by": ["month"]})]),
    CatalogItem(23, "Series temporales", "Cálculo de diferencias temporales",
                "Determinar el tiempo transcurrido entre eventos u observaciones.", "preset", ["date_diff"],
                [("date_diff", {"start": "obs_date", "end": "default_date", "alias": "days_to_default"}),
                 ("date_diff", {"start": "obs_date", "end": "default_date", "alias": "months_to_default",
                                "unit": "months"})]),
    CatalogItem(24, "Series temporales", "Construcción de ventanas temporales",
                "Delimitar observaciones según horizontes temporales definidos.", "preset",
                ["time_window_flag", "filter_rows"],
                [("time_window_flag", {"date": "default_date", "reference": "obs_date", "start": 0, "end": 12,
                                       "alias": "default_12m"})]),
    CatalogItem(25, "Series temporales", "Construcción de indicadores acumulados",
                "Representar eventos o condiciones acumulados dentro de horizontes definidos.", "preset",
                ["cumulative_flag", "window"],
                [("cumulative_flag", {"where": "days_past_due >= 90", "alias": "ever_90dpd",
                                      "group_by": ["segment"], "order_by": ["month"]})]),
    CatalogItem(26, "Transformación", "Construcción de variables derivadas",
                "Generar nuevas variables a partir de información existente.", "direct", ["derive"],
                [("derive", {"expressions": {"ead": "balance * ccf", "expected_loss": "pd * lgd * ead"}})]),
    CatalogItem(27, "Transformación", "Recodificación de variables",
                "Transformar valores originales en nuevas representaciones o categorías.", "direct",
                ["replace_values"],
                [("replace_values", {"columns": ["status"], "mapping": {"A": "Activo", "I": "Inactivo"},
                                     "unmapped": "default", "default": "Otro"})]),
    CatalogItem(28, "Transformación", "Clasificación condicional",
                "Asignar categorías o valores según reglas lógicas, intervalos o prioridades.", "preset",
                ["case_when", "bin_values"],
                [("case_when", {"alias": "risk", "rules": [{"when": "pd >= 0.2", "then": "high"},
                                                           {"when": "pd >= 0.05", "then": "medium"}],
                                "default": "low"}),
                 ("bin_values", {"column": "days_past_due", "edges": [0, 30, 90, 9999],
                                 "labels": ["0-30", "31-90", "90+"]})]),
    CatalogItem(29, "Transformación", "Creación de variables indicadoras",
                "Representar categorías o condiciones mediante indicadores binarios.", "direct",
                ["one_hot", "flag"],
                [("flag", {"where": "days_past_due >= 90", "alias": "default_flag"}),
                 ("one_hot", {"columns": ["status"]})]),
    CatalogItem(30, "Transformación", "Aplicación de funciones matemáticas",
                "Ejecutar transformaciones matemáticas sobre variables numéricas.", "preset",
                ["math_transform", "derive"],
                [("math_transform", {"column": "balance", "function": "log", "alias": "log_balance"}),
                 ("math_transform", {"column": "rate", "function": "power", "exponent": 2, "alias": "rate_sq"})]),
    CatalogItem(31, "Transformación", "Cálculo de razones, tasas y proporciones",
                "Expresar relaciones relativas entre magnitudes.", "preset", ["ratio"],
                [("ratio", {"numerator": "days_past_due", "denominator": "month", "alias": "dpd_per_month"})]),
    CatalogItem(32, "Transformación", "Cálculo de promedios ponderados",
                "Obtener valores medios considerando la importancia relativa de las observaciones.", "preset",
                ["weighted_average"],
                [("weighted_average", {"value": "pd", "weight": "balance", "group_by": ["segment"],
                                       "keep_rows": True, "alias": "segment_wpd"})]),
    CatalogItem(33, "Transformación", "Descuento de flujos financieros",
                "Expresar flujos futuros en términos de valor presente.", "preset", ["discount_cashflow"],
                [("discount_cashflow", {"amount": "balance", "rate": "rate", "periods": "month", "alias": "pv"})]),
    CatalogItem(34, "Transformación", "Aplicación de factores de ajuste",
                "Modificar magnitudes mediante factores de corrección o penalización.", "preset",
                ["apply_factor"], [("apply_factor", {"column": "balance", "factor": "ccf", "alias": "ead"})]),
    CatalogItem(35, "Transformación", "Acumulación de magnitudes",
                "Consolidar valores a través de observaciones o periodos.", "preset",
                ["cumulative_sum", "aggregate"],
                [("cumulative_sum", {"column": "balance", "group_by": ["segment"], "order_by": ["month"]})]),
    CatalogItem(36, "Transformación", "Aplicación de límites y restricciones",
                "Restringir valores o resultados según umbrales definidos.", "preset", ["clip_values"],
                [("clip_values", {"column": "pd", "lower": 0.0003, "upper": 0.5})]),
    CatalogItem(37, "Validación", "Comparación de resultados",
                "Identificar diferencias entre valores, cálculos o implementaciones.", "direct", ["validate"],
                [("derive", {"expressions": {"el_model": "pd * lgd * balance",
                                             "el_check": "round(pd * lgd * balance, 2)"}}),
                 ("validate", {"checks": [{"type": "compare", "a": "el_model", "b": "el_check",
                                           "tolerance": 0.01}], "mode": "flag"})]),
    CatalogItem(38, "Validación", "Conciliación de registros",
                "Verificar la correspondencia de observaciones entre fuentes de información.", "direct",
                ["reconcile"],
                [("reconcile", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"]})]),
    CatalogItem(39, "Validación", "Cuantificación de discrepancias",
                "Medir la frecuencia y magnitud de diferencias identificadas.", "direct",
                ["reconcile", "validate"],
                [("reconcile", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"],
                                "tolerance": 1.0, "mode": "summary", "output": "discrepancies"})]),
    CatalogItem(40, "Validación", "Verificación de unicidad",
                "Comprobar que las llaves identifican registros de manera única.", "direct", ["validate"],
                KEYS + [("validate", {"checks": [{"type": "unique", "columns": ["client_id"]}],
                                      "mode": "summary", "output": "uniqueness"})]),
    CatalogItem(41, "Validación", "Verificación de integridad referencial",
                "Comprobar que los identificadores tienen correspondencia válida entre fuentes.", "direct",
                ["validate"],
                KEYS + [("validate", {"checks": [{"type": "referential", "columns": ["client_id"],
                                                  "other": "clients"}], "mode": "failures"})]),
    CatalogItem(42, "Validación", "Validación de dominios y formatos",
                "Comprobar que los datos cumplen los tipos, rangos y valores permitidos.", "direct",
                ["validate"],
                [("validate", {"checks": [
                    {"type": "in_set", "column": "status", "values": ["A", "I"]},
                    {"type": "range", "columns": ["pd", "lgd"], "min": 0, "max": 1},
                    {"type": "dtype", "column": "balance", "expected": "numeric"},
                    {"type": "rule", "expr": "days_past_due >= 0", "name": "dpd_non_negative"}],
                    "mode": "summary", "group_by": ["segment"], "output": "domains"})],
                note="El tipo 'regex' valida formatos en pandas, polars y R; SQL Server 2019 no tiene regex."),
    CatalogItem(43, "Validación", "Validación de consistencia temporal",
                "Verificar la coherencia cronológica de observaciones y eventos.", "direct", ["validate"],
                [("validate", {"checks": [
                    {"type": "temporal_order", "start": "obs_date", "end": "default_date"},
                    {"type": "monotonic", "column": "month", "order_by": ["loan_id"]}], "mode": "flag"})]),
    CatalogItem(44, "Validación", "Evaluación de completitud",
                "Medir la disponibilidad de información requerida.", "direct", ["validate"],
                [("validate", {"checks": [{"type": "completeness", "columns": ["balance", "default_date"],
                                           "threshold": 0.9}], "mode": "summary", "output": "completeness"})]),
]

LANGUAGES = ("python", "pandas", "polars", "r", "sql")


def items() -> List[CatalogItem]:
    return list(ITEMS)


def get(number: int) -> CatalogItem:
    for item in ITEMS:
        if item.number == number:
            return item
    raise KeyError(number)


def run_example(item: CatalogItem, engine: str = "pandas"):
    """Run the item's example on the demo data; returns the Broom (None for io items)."""
    import polars as pl

    from databroom.core.broom import Broom

    if not item.steps:
        return None
    convert = (lambda d: d.copy()) if engine == "pandas" else pl.from_pandas
    broom = Broom(convert(demo_data()))
    for alias, frame in demo_datasets().items():
        broom.add_dataset(alias, convert(frame))
    for op, params in item.steps:
        broom.apply(op, **params)
    return broom


def coverage(languages: Tuple[str, ...] = LANGUAGES) -> List[Dict[str, Any]]:
    """Run every example on both engines and check code generation for each language."""
    from databroom.generators.base import CodeGenerator

    rows = []
    for item in ITEMS:
        row = {"number": item.number, "category": item.category, "name": item.name,
               "resolution": item.resolution, "operations": ", ".join(item.operations), "note": item.note}
        if not item.steps:
            row.update({"pandas_engine": "n/a", "polars_engine": "n/a",
                        **{lang: "n/a (API / CLI / GUI)" for lang in languages}})
            rows.append(row)
            continue
        brooms = {}
        for engine in ("pandas", "polars"):
            try:
                brooms[engine] = run_example(item, engine)
                row[f"{engine}_engine"] = "ok"
            except Exception as exc:  # pragma: no cover - reported in the matrix
                row[f"{engine}_engine"] = f"error: {exc}"
        broom = brooms.get("pandas")
        for lang in languages:
            if broom is None:
                row[lang] = "-"
                continue
            gen = CodeGenerator(lang)
            gen.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
            problems = gen.untranslatable_steps()
            row[lang] = "ok" if not problems else "; ".join(f"{op}: {reason}" for _, op, reason in problems)
        rows.append(row)
    return rows
