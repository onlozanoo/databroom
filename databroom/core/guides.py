"""
Interactive guides: a plain-language explanation and runnable scenarios for every operation.

Each guide explains what an operation does and when to use it. Its scenarios
run the operation on small demo tables where the effect is easy to see. The
GUI's "Aprende" tab uses them as a playground: the user switches scenarios,
edits the parameters and sees the result and the equivalent code at once.
Everything here is plain data and pure functions (no Streamlit), so the CLI and
the tests use it too.
"""

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from databroom.core import registry
from databroom.core.catalog import demo_data, demo_datasets

# ---------------------------------------------------------------------------
# Demo tables
# ---------------------------------------------------------------------------


def _panel() -> pd.DataFrame:
    """Two accounts observed over four months; rows are deliberately not sorted."""
    return pd.DataFrame({
        "account": ["A", "A", "A", "A", "B", "B", "B", "B"],
        "month": [3, 1, 4, 2, 2, 1, 4, 3],
        "balance": [900.0, 1000.0, 850.0, 950.0, 510.0, 520.0, 480.0, 500.0],
        "payment": [50.0, 0.0, 50.0, 50.0, 10.0, 0.0, 20.0, 10.0],
        "days_past_due": [95, 0, 120, 30, 0, 0, 0, 15],
    })


def _dates() -> pd.DataFrame:
    return pd.DataFrame({
        "loan_id": [1, 2, 3, 4, 5],
        "open_date": pd.to_datetime(["2023-01-15", "2023-02-28", "2023-06-30", "2024-01-31", "2024-03-10"]),
        "obs_date": pd.to_datetime(["2024-01-31"] * 5),
        "default_date": pd.to_datetime(["2024-03-15", None, "2025-06-01", "2024-01-15", "2024-12-31"]),
    })


def _messy() -> pd.DataFrame:
    return pd.DataFrame({
        " Client Name ": ["  Ana  María ", "JOSÉ PÉREZ", None, "luis-gómez", "Ana María"],
        "Región": ["Norte", "SUR ", None, "norte", "Norte"],
        "Annual Income": [1200.0, 800.0, None, 950.0, 1200.0],
        "Empty Column": [None, None, None, None, None],
    })


def _raw_header() -> pd.DataFrame:
    """A table whose real header is in the first row (typical of Excel exports)."""
    return pd.DataFrame([["loan_id", "client", "balance"], ["1", "Ana", "100"], ["2", "Luis", "250"],
                         ["3", "Eva", "80"]], columns=["column_0", "column_1", "column_2"])


def _report() -> pd.DataFrame:
    """A report with a title row at the top and a total row at the bottom."""
    return pd.DataFrame({"segment": ["Cartera a enero", "retail", "sme", "corp", "Total"],
                         "balance": [None, 1800.0, 3700.0, 3400.0, 8900.0]})


DATA = {
    "prestamos": ("Préstamos", demo_data),
    "panel": ("Panel mensual por cuenta", _panel),
    "fechas": ("Fechas de préstamos", _dates),
    "texto": ("Texto y nombres desordenados", _messy),
    "cabecera": ("Tabla con la cabecera en la primera fila", _raw_header),
    "reporte": ("Reporte con filas de título y total", _report),
}


def demo_frame(name: str, columns: Optional[List[str]] = None) -> pd.DataFrame:
    df = DATA[name][1]()
    return df[list(columns)].copy() if columns else df


def extra_datasets() -> Dict[str, pd.DataFrame]:
    """Other tables available to joins, concatenations, reconciliations and referential checks."""
    return demo_datasets()


EXTRA_DESCRIPTIONS = {
    "clients": "maestro de clientes (llave client_id en mayúsculas, sin espacios)",
    "loans_q2": "préstamos nuevos del segundo trimestre (mismas columnas salvo rate, pd, ...)",
    "system_b": "los mismos préstamos según otro sistema (un saldo distinto, uno faltante y uno extra)",
}

# ---------------------------------------------------------------------------
# Guides
# ---------------------------------------------------------------------------


@dataclass
class Scenario:
    label: str
    params: Dict[str, Any]
    note: str = ""
    fails: bool = False            # the scenario shows an error on purpose


@dataclass
class Guide:
    name: str
    title: str
    what: str
    when: str
    data: str
    scenarios: List[Scenario]
    columns: Optional[List[str]] = None
    tips: List[str] = field(default_factory=list)
    datasets: List[str] = field(default_factory=list)
    replacement: Optional[str] = None   # deprecated operations: what to use instead

    @property
    def spec(self) -> registry.OperationSpec:
        return registry.get(self.name)

    def frame(self) -> pd.DataFrame:
        return demo_frame(self.data, self.columns)

    def data_label(self) -> str:
        return DATA[self.data][0]


S = Scenario
LOANS_BASIC = ["loan_id", "client_id", "segment", "balance", "pd", "days_past_due", "status"]
KEYS_TIP = ("' c01' y 'C01' son llaves distintas para el ordenador. Homologa antes con normalize_keys "
            "(o transform_text) para que coincidan.")
ORDER_TIP = ("Las filas del ejemplo no están ordenadas por mes: order_by define el orden dentro de cada "
             "grupo sin mover las filas de sitio.")
EXPR_TIP = ("Expresiones: + - * / ** %, comparaciones (> >= == !=), and / or / not, 'x in [...]', "
            "between(x, a, b), is_null(x), round, log, sqrt, abs, least, greatest, coalesce, if_else, "
            "year, month, add_months, days_between... Las columnas con espacios van entre `comillas "
            "invertidas`. Nunca se ejecuta código arbitrario.")
OUTPUT_TIP = ("Con 'output' los datos no cambian: el resultado se guarda como un dataset con ese nombre y "
              "puedes usarlo después (cruzarlo, exportarlo) o verlo en la pestaña de validación.")

GUIDES_LIST: List[Guide] = [
    # ------------------------------------------------------------------ selection
    Guide("select_columns", "Seleccionar variables",
          "Conserva o elimina columnas elegidas por nombre, por tipo de dato (numéricas, texto, fechas...) "
          "o por un patrón en su nombre.",
          "Para quedarte solo con las variables que necesita un cálculo o un modelo, o para quitar de una "
          "vez todas las columnas de cierto tipo.",
          "prestamos", [
              S("Solo numéricas", {"dtypes": ["numeric"]},
                "Conserva todas las columnas numéricas, sin tener que escribir sus nombres."),
              S("Nombres + tipo", {"columns": ["loan_id", "segment"], "dtypes": ["datetime"]},
                "Las columnas nombradas van primero y en ese orden; después las del tipo pedido."),
              S("Eliminar por patrón", {"pattern": "date$", "mode": "drop"},
                "mode='drop' elimina la selección: aquí, toda columna cuyo nombre termina en 'date'."),
          ], ["loan_id", "client_id", "segment", "obs_date", "default_date", "balance", "pd"],
          tips=["Tipos disponibles: numeric, integer, float, text, boolean, datetime, category.",
                "El patrón es una expresión regular: '^tmp_' = empieza por tmp_, 'date$' = termina en date."]),
    Guide("keep_columns", "Conservar columnas",
          "Deja solo las columnas indicadas, en el orden indicado.",
          "Cuando sabes exactamente qué columnas quieres. Para elegir por tipo o patrón usa select_columns.",
          "prestamos", [S("Tres columnas", {"columns": ["loan_id", "balance", "segment"]},
                          "El resultado sigue el orden de la lista, no el original.")], LOANS_BASIC),
    Guide("drop_columns", "Eliminar columnas",
          "Quita las columnas indicadas y conserva el resto.",
          "Para descartar variables auxiliares, identificadores sensibles o columnas que no se usarán.",
          "prestamos", [S("Quitar dos columnas", {"columns": ["pd", "status"]})], LOANS_BASIC),
    Guide("filter_rows", "Filtrar observaciones",
          "Conserva (o elimina) las filas que cumplen una condición escrita como expresión.",
          "Para delimitar la población de análisis: un segmento, un rango de saldo, los morosos, etc.",
          "prestamos", [
              S("Saldo mayor a 1000", {"where": "balance > 1000"},
                "La fila con saldo faltante no cumple la condición: los faltantes nunca la cumplen."),
              S("Lista y rango", {"where": "segment in ['retail', 'sme'] and between(balance, 500, 3000)"},
                "Combina condiciones con and / or. between incluye ambos extremos."),
              S("Eliminar morosos", {"where": "days_past_due >= 90", "keep": False},
                "keep=False elimina las filas que cumplen la condición en vez de conservarlas."),
              S("Filas con faltantes", {"where": "is_null(segment) or is_null(balance)"},
                "is_null / not_null permiten seleccionar faltantes explícitamente."),
          ], LOANS_BASIC, tips=[EXPR_TIP]),
    # ------------------------------------------------------------------ cleaning
    Guide("handle_missing", "Tratar valores faltantes",
          "Identifica, imputa o excluye valores faltantes (vacíos, None o NaN) con la estrategia elegida.",
          "Antes de calcular o modelar: decidir si un faltante se elimina, se rellena con un valor fijo, "
          "con un estadístico (media, mediana, moda) o con el valor anterior / siguiente.",
          "prestamos", [
              S("Mediana por segmento + indicador",
                {"strategy": "median", "columns": ["balance"], "group_by": ["segment"], "add_indicator": True},
                "El saldo faltante (préstamo 3, retail) toma la mediana del retail. balance_missing marca "
                "qué valores fueron imputados."),
              S("Rellenar con un valor", {"strategy": "value", "columns": ["segment"], "value": "sin_segmento"}),
              S("Eliminar filas con faltantes", {"strategy": "drop_any", "columns": ["balance", "segment"]},
                "drop_any elimina la fila si falta cualquiera de las columnas; drop_all solo si faltan todas."),
              S("Arrastrar el valor anterior", {"strategy": "ffill", "columns": ["balance"],
                                                "order_by": ["loan_id"]},
                "ffill copia el último valor conocido; bfill, el siguiente."),
          ], LOANS_BASIC,
          tips=["Sin 'columns' se tratan todas las columnas.",
                "add_indicator conserva la información de qué se imputó, útil para auditar o para el modelo."]),
    Guide("drop_duplicates", "Eliminar duplicados",
          "Elimina filas repetidas: idénticas en todas las columnas o en las columnas que definen la llave.",
          "Para que cada cliente, préstamo o evento aparezca una sola vez antes de cruzar o agregar.",
          "prestamos", [
              S("Por cliente, primera aparición", {"subset": ["client_id"]},
                "'C02' aparece dos veces: se conserva la primera."),
              S("Conservar la más reciente", {"subset": ["client_id"], "keep": "last", "order_by": ["month"]},
                "order_by define qué aparición es la última (el mes más alto)."),
              S("Eliminar todas las repetidas", {"subset": ["client_id"], "keep": "none"},
                "keep='none' elimina todas las filas de las llaves repetidas."),
          ], ["loan_id", "client_id", "month", "balance"], tips=[KEYS_TIP]),
    Guide("transform_text", "Normalizar texto",
          "Aplica, en orden, pasos de limpieza de texto: quitar espacios, mayúsculas / minúsculas, quitar "
          "acentos, colapsar espacios, reemplazar y rellenar con ceros.",
          "Para homogeneizar códigos, nombres o categorías escritos de formas distintas.",
          "prestamos", [
              S("Espacios y mayúsculas", {"columns": ["client_id", "segment"], "steps": ["strip", "upper"]}),
              S("Reemplazar", {"columns": ["client_id"], "steps": ["strip", "upper",
                                                                  {"replace": {"pattern": "C", "repl": "CLI-"}}]}),
              S("Solo dígitos con ceros", {"columns": ["client_id"], "steps": [
                  {"replace": {"pattern": "[^0-9]", "repl": "", "regex": True}}, {"zfill": 5}]},
                "Con regex=True el patrón es una expresión regular; zfill rellena con ceros a la izquierda."),
          ], ["loan_id", "client_id", "segment"],
          tips=["Pasos: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, "
                "{'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}.",
                "Los faltantes siguen siendo faltantes."]),
    Guide("replace_values", "Sustituir o recodificar valores",
          "Cambia valores según un diccionario {valor actual: valor nuevo}, completo o dentro del texto.",
          "Para corregir códigos erróneos o traducir códigos a etiquetas legibles.",
          "prestamos", [
              S("Corregir un código", {"columns": ["status"], "mapping": {"X": "I"}},
                "Solo cambia 'X'; los demás valores se conservan."),
              S("Recodificar con valor por defecto",
                {"columns": ["status"], "mapping": {"A": "Activo", "I": "Inactivo"}, "unmapped": "default",
                 "default": "Otro"},
                "Los valores sin correspondencia ('X') toman el valor por defecto."),
              S("Sin correspondencia → faltante", {"columns": ["status"], "mapping": {"A": "Activo"},
                                                   "unmapped": "null"}),
              S("Dentro del texto", {"columns": ["segment"], "mapping": {"retail": "minorista"},
                                     "match": "substring"}),
          ], ["loan_id", "segment", "status"]),
    Guide("clean_rows", "Limpiar valores de texto (original)",
          "Limpieza integral de los valores: quita filas vacías, espacios sobrantes y acentos, y pasa el texto "
          "a snake_case.",
          "Una limpieza rápida de todo el texto. Para elegir columnas y pasos usa transform_text.",
          "texto", [S("Todo activado", {}), S("Sin snake_case", {"snakecase": False}),
                    S("Conservar acentos", {"remove_accents": False})]),
    Guide("clean_all", "Limpieza completa (original)",
          "Aplica clean_columns y clean_rows con sus valores por defecto: nombres de columna y valores.",
          "Para una primera limpieza de una tabla desordenada con un solo clic.",
          "texto", [S("Un clic", {})]),
    Guide("normalize_values", "Normalizar valores (obsoleta)",
          "Versión antigua de la limpieza de valores de texto.", "Se mantiene para pipelines antiguos.",
          "texto", [S("Por defecto", {})], replacement="clean_rows"),
    Guide("standardize_values", "Estandarizar valores (obsoleta)",
          "Versión antigua de la limpieza de valores; 'columns' limita la limpieza a esas columnas.",
          "Se mantiene para pipelines antiguos.", "texto",
          [S("Todas las columnas", {}), S("Una columna", {"columns": ["Región"]})], replacement="clean_rows"),
    Guide("remove_empty_rows", "Eliminar filas vacías (original)",
          "Elimina las filas con demasiados valores faltantes según un umbral.",
          "Para quitar filas en blanco o casi vacías de archivos exportados.",
          "texto", [S("Umbral por defecto", {}), S("Más estricto", {"threshold": 0.5})],
          tips=["Para controlar exactamente qué columnas deben estar completas usa handle_missing con "
                "strategy='drop_any' o 'drop_all'."]),
    Guide("remove_empty_cols", "Eliminar columnas vacías (original)",
          "Elimina las columnas con demasiados valores faltantes según un umbral.",
          "Para descartar columnas sin información.",
          "texto", [S("Umbral por defecto", {}), S("Más estricto", {"threshold": 0.5})]),
    # ------------------------------------------------------------------ standardization
    Guide("cast_types", "Convertir tipos de datos",
          "Convierte columnas a número entero, decimal, texto, lógico, fecha, fecha-hora o categoría.",
          "Cuando un número llega como texto, una fecha como texto o una llave numérica debe ser texto.",
          "prestamos", [
              S("Texto a número (coerce)", {"types": {"amount_txt": "float"}, "errors": "coerce"},
                "errors='coerce' convierte lo que no es número ('n/a') en faltante."),
              S("Texto a número (raise)", {"types": {"amount_txt": "float"}},
                "Con errors='raise' (por defecto) la operación se detiene si algún valor no se puede "
                "convertir. Así no se pierden datos sin darte cuenta.", fails=True),
              S("Número a texto y categoría", {"types": {"loan_id": "str", "status": "category"}}),
          ], ["loan_id", "amount_txt", "status", "balance"],
          tips=["Tipos: int, float, str, bool, date, datetime, category.",
                "'formats' indica el formato de fechas escritas como texto, p. ej. {'fecha': '%d/%m/%Y'}."]),
    Guide("date_transform", "Transformar fechas y periodos",
          "Obtiene partes de una fecha (año, mes, trimestre), la formatea como texto, la lleva a fin o "
          "inicio de mes, le suma periodos o calcula la diferencia con otra fecha.",
          "Para construir periodos (AAAA-MM), cortes de fin de mes o plazos.",
          "fechas", [
              S("Fin de mes", {"column": "open_date", "operation": "month_end", "alias": "period_end"}),
              S("Año", {"column": "open_date", "operation": "part", "part": "year", "alias": "open_year"}),
              S("Periodo AAAA-MM", {"column": "open_date", "operation": "format", "fmt": "%Y-%m",
                                    "alias": "period"}),
              S("Sumar 3 meses", {"column": "open_date", "operation": "add", "n": 3, "unit": "months",
                                  "alias": "plus_3m"},
                "Sumar meses respeta el calendario: 31/01/2024 + 3 meses = 30/04/2024."),
              S("Diferencia en días", {"column": "open_date", "operation": "diff", "other": "obs_date",
                                       "unit": "days", "alias": "age_days"}),
          ], tips=["Sin 'alias' el resultado reemplaza la columna original."]),
    Guide("normalize_keys", "Homologar identificadores",
          "Deja las llaves en un formato único: texto, sin espacios, mismo uso de mayúsculas, sin acentos y, "
          "si se pide, sin caracteres no deseados y con ceros a la izquierda.",
          "Antes de cruzar o deduplicar tablas cuyas llaves se escriben distinto en cada fuente.",
          "prestamos", [
              S("Por defecto", {"columns": ["client_id"]}, "' c01' y 'C01' pasan a ser la misma llave 'C01'."),
              S("Solo dígitos, 4 posiciones", {"columns": ["client_id"], "remove": "[^0-9]", "zfill": 4}),
              S("Llave numérica a texto", {"columns": ["loan_id"], "to_text": True, "zfill": 3}),
          ], ["loan_id", "client_id", "segment"], tips=[KEYS_TIP]),
    # ------------------------------------------------------------------ structure
    Guide("rename_columns", "Renombrar variables",
          "Cambia el nombre de varias columnas a la vez con un diccionario {actual: nuevo}.",
          "Para estandarizar la nomenclatura entre fuentes o adoptar los nombres de un modelo.",
          "prestamos", [S("Dos columnas", {"mapping": {"pd": "prob_default", "days_past_due": "dpd"}})],
          LOANS_BASIC, tips=["Los nombres resultantes deben ser únicos; si no, la operación se detiene."]),
    Guide("rename_column", "Renombrar una columna (original)",
          "Cambia el nombre de una columna.", "Para un cambio puntual; para varios usa rename_columns.",
          "prestamos", [S("pd → prob_default", {"old": "pd", "new": "prob_default"})], LOANS_BASIC),
    Guide("reorder_columns", "Reordenar columnas (original)",
          "Pone primero las columnas indicadas; el resto queda detrás en su orden original.",
          "Para dejar las llaves y variables principales al inicio.",
          "prestamos", [S("Segmento y saldo primero", {"columns": ["segment", "balance"]})], LOANS_BASIC),
    Guide("sort_rows", "Ordenar observaciones",
          "Ordena las filas por una o varias columnas, ascendente o descendente.",
          "Para revisar extremos, preparar series temporales o presentar resultados.",
          "prestamos", [
              S("Por saldo", {"by": ["balance"]}, "Los faltantes quedan al final."),
              S("Segmento y saldo descendente", {"by": ["segment", "balance"], "descending": [False, True]},
                "Una dirección por columna: segmento A-Z y, dentro de cada uno, saldo de mayor a menor."),
              S("Faltantes primero", {"by": ["balance"], "nulls_last": False}),
          ], LOANS_BASIC, tips=["El orden es estable: los empates conservan su orden previo."]),
    Guide("add_row_index", "Añadir número de fila",
          "Agrega como primera columna un número de fila consecutivo (equivale a reset_index).",
          "Para conservar el orden original o crear un identificador técnico.",
          "prestamos", [S("Desde 0", {"name": "row_id"}), S("Desde 1", {"name": "row_id", "offset": 1})],
          ["client_id", "segment", "balance"]),
    Guide("promote_headers", "Usar una fila como cabecera (original)",
          "Toma una fila como nombres de columna y, por defecto, la elimina de los datos.",
          "Cuando un archivo trae la cabecera real en una fila de datos (exportaciones de Excel).",
          "cabecera", [S("Primera fila", {}), S("Conservar la fila", {"drop_promoted_row": False})]),
    Guide("remove_n_rows", "Eliminar las primeras o últimas filas (original)",
          "Elimina n filas del principio o del final.",
          "Para quitar títulos, notas o totales que vienen dentro del archivo.",
          "reporte", [S("Quitar el título", {"n": 1}), S("Quitar el total", {"n": 1, "last": True})]),
    Guide("clean_columns", "Limpiar nombres de columnas (original)",
          "Normaliza los nombres de columna (snake_case, sin acentos ni espacios) y elimina columnas vacías.",
          "Al empezar con un archivo cuyos encabezados tienen espacios, acentos o mayúsculas.",
          "texto", [S("Todo activado", {}), S("Conservar columnas vacías", {"remove_empty": False})]),
    Guide("normalize_column_names", "Normalizar nombres de columnas (obsoleta)",
          "Versión antigua de la limpieza de nombres de columna.", "Se mantiene para pipelines antiguos.",
          "texto", [S("Por defecto", {})], replacement="clean_columns"),
    Guide("standardize_column_names", "Estandarizar nombres de columnas (obsoleta)",
          "Versión antigua de la limpieza de nombres de columna.", "Se mantiene para pipelines antiguos.",
          "texto", [S("Por defecto", {})], replacement="clean_columns"),
    # ------------------------------------------------------------------ integration
    Guide("concat", "Concatenar conjuntos de datos",
          "Apila otros datasets debajo (vertical) o al lado (horizontal) del actual.",
          "Para consolidar periodos, carteras o fuentes con la misma estructura.",
          "prestamos", [
              S("Apilar con columna de origen", {"others": ["loans_q2"], "align": "union",
                                                 "source_column": "source"},
                "loans_q2 no tiene 'pd': con align='union' queda como faltante. 'source' indica de dónde "
                "viene cada fila."),
              S("Columnas distintas (strict)", {"others": ["loans_q2"]},
                "Con align='strict' (por defecto) las columnas deben coincidir; si no, la operación se "
                "detiene en vez de inventar valores.", fails=True),
          ], ["loan_id", "segment", "balance", "month", "pd"], datasets=["loans_q2"]),
    Guide("join", "Cruzar conjuntos de datos",
          "Une el dataset actual con otro por llaves: left, inner, right, outer, semi, anti o cruce cartesiano.",
          "Para traer información de otra fuente (p. ej. el maestro de clientes) o detectar registros sin pareja.",
          "prestamos", [
              S("Left: traer datos del cliente", {"other": "clients", "on": ["client_id"], "how": "left",
                                                  "indicator": "match"},
                "Se conservan todos los préstamos. Las llaves mal escritas (' c01', 'c03 ') no encuentran "
                "cliente: 'match' lo muestra."),
              S("Inner: solo con pareja", {"other": "clients", "on": ["client_id"], "how": "inner"}),
              S("Anti: préstamos sin cliente", {"other": "clients", "on": ["client_id"], "how": "anti"},
                "anti devuelve las filas sin correspondencia: ideal para encontrar huérfanos."),
              S("Validar cardinalidad", {"other": "clients", "on": ["client_id"], "validate": "1:1"},
                "'C02' está en dos préstamos, así que la relación no es 1:1 y la operación se detiene. "
                "Usa 'm:1' (muchos préstamos por cliente).", fails=True),
              S("Producto cartesiano", {"other": "clients", "how": "cross", "max_rows": 1000},
                "Todas las combinaciones (8 × 4 = 32 filas). max_rows protege de cruces explosivos."),
          ], ["loan_id", "client_id", "balance"], datasets=["clients"],
          tips=[KEYS_TIP, "Las llaves faltantes nunca coinciden entre sí."]),
    # ------------------------------------------------------------------ aggregation
    Guide("aggregate", "Agrupar y resumir",
          "Agrupa las filas y calcula estadísticas por grupo: una fila por grupo.",
          "Para obtener totales, promedios, conteos o valores distintos por segmento, periodo, etc.",
          "prestamos", [
              S("Conteo por segmento", {"group_by": ["segment"], "aggs": [{"func": "size"}]},
                "size cuenta filas (incluido el grupo de segmento faltante)."),
              S("Estadísticas", {"group_by": ["segment"], "aggs": [
                  {"column": "balance", "func": "sum"}, {"column": "pd", "func": "mean"},
                  {"column": "pd", "func": "max", "alias": "pd_max"}]}),
              S("Promedio ponderado", {"group_by": ["segment"], "aggs": [
                  {"column": "pd", "func": "weighted_mean", "weight": "balance", "alias": "pd_weighted"}]}),
              S("Totales de la tabla", {"aggs": [{"column": "balance", "func": "sum"},
                                                 {"column": "client_id", "func": "nunique"},
                                                 {"column": "balance", "func": "pct_null"}]},
                "Sin group_by se obtiene una sola fila con los totales."),
              S("Como dataset aparte", {"group_by": ["segment"], "aggs": [{"column": "balance", "func": "sum"}],
                                        "output": "balance_by_segment"}, OUTPUT_TIP),
          ], LOANS_BASIC,
          tips=["Funciones: count, size, nunique, sum, mean, median, min, max, std, var, first, last, "
                "weighted_mean, n_null, pct_null.",
                "Para conservar todas las filas y añadir el valor del grupo usa window."]),
    Guide("value_counts", "Frecuencias",
          "Cuenta cuántas veces aparece cada valor (o combinación de valores) y, si se pide, su porcentaje.",
          "Para conocer la distribución de una variable categórica o la cardinalidad de una llave.",
          "prestamos", [
              S("Por segmento", {"columns": ["segment"]}),
              S("Con porcentaje", {"columns": ["segment"], "normalize": True}),
              S("Combinaciones", {"columns": ["segment", "status"]}),
          ], LOANS_BASIC),
    # ------------------------------------------------------------------ time series
    Guide("window", "Cálculos dentro de grupos (ventanas)",
          "Calcula un valor por fila usando las filas de su grupo: total del grupo, valor anterior, diferencia, "
          "acumulado, ranking o media móvil. No elimina filas.",
          "Para comparar cada observación con su grupo o con su propio pasado.",
          "panel", [
              S("Total por cuenta", {"column": "balance", "func": "sum", "group_by": ["account"],
                                     "alias": "account_total"},
                "Cada fila recibe el total de su cuenta (como un groupby + transform)."),
              S("Valor del mes anterior", {"column": "balance", "func": "shift", "group_by": ["account"],
                                           "order_by": ["month"], "alias": "prev_balance"}, ORDER_TIP),
              S("Variación mensual", {"column": "balance", "func": "diff", "group_by": ["account"],
                                      "order_by": ["month"], "alias": "change"}),
              S("Media móvil de 2 meses", {"column": "balance", "func": "rolling_mean", "size": 2,
                                           "group_by": ["account"], "order_by": ["month"],
                                           "alias": "ma_2"}),
              S("Ranking dentro de la cuenta", {"column": "balance", "func": "rank", "group_by": ["account"],
                                                "descending": True, "alias": "rank"}),
          ], tips=["Funciones de grupo: sum, mean, median, min, max, std, var, count, size, nunique, "
                   "weighted_mean. De orden: shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, "
                   "rolling_sum / mean / min / max."]),
    Guide("lag", "Rezago (valor anterior)",
          "Trae el valor de periodos anteriores dentro de cada grupo, según un orden.",
          "Para comparar con el mes anterior o construir variables de comportamiento pasado.",
          "panel", [S("Mes anterior", {"column": "balance", "group_by": ["account"], "order_by": ["month"]},
                      ORDER_TIP),
                    S("Hace 2 meses", {"column": "balance", "periods": 2, "group_by": ["account"],
                                       "order_by": ["month"], "alias": "balance_lag2"})]),
    Guide("lead", "Adelanto (valor siguiente)",
          "Trae el valor de periodos posteriores dentro de cada grupo, según un orden.",
          "Para construir variables objetivo: qué ocurrirá en los próximos periodos.",
          "panel", [S("Mes siguiente", {"column": "days_past_due", "group_by": ["account"],
                                        "order_by": ["month"]}, ORDER_TIP)]),
    Guide("cumulative_sum", "Acumular magnitudes",
          "Suma acumulada dentro de cada grupo siguiendo un orden (o lo que falta por acumular).",
          "Para pagos acumulados, pérdidas acumuladas o saldos consolidados en el tiempo.",
          "panel", [S("Pagos acumulados", {"column": "payment", "group_by": ["account"], "order_by": ["month"]},
                      ORDER_TIP),
                    S("Lo que queda por pagar", {"column": "payment", "group_by": ["account"],
                                                 "order_by": ["month"], "direction": "forward",
                                                 "alias": "remaining_payments"},
                      "direction='forward' acumula desde la fila hasta el final.")]),
    Guide("cumulative_flag", "Indicador acumulado",
          "Marca con 1 las filas a partir de las cuales una condición ya ocurrió (o las filas en las que "
          "ocurrirá dentro de un horizonte).",
          "Para 'alguna vez en mora 90+' o para la variable objetivo 'incumple en los próximos n meses'.",
          "panel", [
              S("Alguna vez en mora 90+", {"where": "days_past_due >= 90", "alias": "ever_90",
                                           "group_by": ["account"], "order_by": ["month"]}),
              S("Incumple en los próximos 2 meses", {"where": "days_past_due >= 90", "alias": "bad_next_2",
                                                     "group_by": ["account"], "order_by": ["month"],
                                                     "direction": "forward", "size": 2}),
          ]),
    Guide("date_diff", "Diferencia entre fechas",
          "Tiempo entre dos fechas en días, semanas, meses o años calendario.",
          "Para plazos, antigüedad o tiempo hasta un evento.",
          "fechas", [S("Días", {"start": "obs_date", "end": "default_date", "alias": "days_to_default"},
                       "Si falta alguna de las fechas, el resultado es faltante."),
                     S("Meses", {"start": "open_date", "end": "obs_date", "alias": "age_months",
                                 "unit": "months"})]),
    Guide("time_window_flag", "Ventana temporal",
          "Marca las filas cuya fecha cae dentro de un horizonte relativo a una fecha de referencia.",
          "Para 'incumplimiento en los 12 meses posteriores a la observación' y definiciones similares.",
          "fechas", [S("Default en 12 meses", {"date": "default_date", "reference": "obs_date", "start": 0,
                                               "end": 12, "alias": "default_12m"},
                       "Por defecto el intervalo es (inicio, fin]: después de la referencia y hasta 12 meses."),
                     S("Ambos extremos", {"date": "default_date", "reference": "obs_date", "start": -1,
                                          "end": 12, "closed": "both", "alias": "window"})]),
    # ------------------------------------------------------------------ transformation
    Guide("derive", "Crear variables con fórmulas",
          "Crea o reemplaza columnas a partir de expresiones aritméticas, lógicas, matemáticas o de fechas.",
          "Para cualquier variable calculada: EAD, pérdida esperada, márgenes, indicadores, etc.",
          "prestamos", [
              S("EAD y pérdida esperada", {"expressions": {"ead": "balance * ccf",
                                                           "expected_loss": "pd * lgd * ead"}},
                "Una expresión puede usar las columnas creadas antes en la misma operación."),
              S("Indicador lógico", {"expressions": {"high_risk": "pd > 0.1 and days_past_due > 30"}}),
              S("División por cero → faltante", {"expressions": {"x": "balance / (ccf - 1)"}},
                "Donde ccf = 1 el divisor es 0 y el resultado es faltante (zero_division='null')."),
              S("División por cero → error", {"expressions": {"x": "balance / (ccf - 1)"},
                                               "zero_division": "error"}, fails=True),
          ], ["loan_id", "balance", "ccf", "pd", "lgd", "days_past_due"], tips=[EXPR_TIP]),
    Guide("case_when", "Clasificación condicional",
          "Asigna un valor según reglas evaluadas en orden: gana la primera que se cumple.",
          "Para clasificar en niveles de riesgo, tramos o categorías de negocio.",
          "prestamos", [
              S("Nivel de riesgo", {"alias": "risk", "rules": [{"when": "pd >= 0.2", "then": "high"},
                                                               {"when": "pd >= 0.05", "then": "medium"}],
                                    "default": "low"},
                "El préstamo con pd 0.40 cumple ambas reglas: gana la primera ('high')."),
              S("Valor de otra columna", {"alias": "exposure", "rules": [
                  {"when": "status == 'A'", "then": {"column": "balance"}}], "default": 0}),
          ], ["loan_id", "pd", "status", "balance"], tips=[EXPR_TIP]),
    Guide("flag", "Variable indicadora",
          "Crea una columna con 1 cuando se cumple la condición y 0 en caso contrario.",
          "Para marcar incumplimiento, segmentos o cualquier condición de negocio.",
          "prestamos", [S("Mora 90+", {"where": "days_past_due >= 90", "alias": "default_flag"}),
                        S("Etiquetas propias", {"where": "segment == 'retail'", "alias": "is_retail",
                                                "true_value": "sí", "false_value": "no"})],
          LOANS_BASIC, tips=[EXPR_TIP]),
    Guide("bin_values", "Clasificar en intervalos",
          "Asigna cada valor numérico al intervalo en que cae, según límites dados.",
          "Para tramos de mora, de saldo o de puntaje.",
          "prestamos", [S("Tramos de mora", {"column": "days_past_due", "edges": [0, 30, 90, 9999],
                                             "labels": ["0-30", "31-90", "90+"]},
                          "Intervalos (a, b]: 30 cae en '0-30'. include_lowest incluye el 0."),
                        S("Sin etiquetas", {"column": "balance", "edges": [0, 1000, 5000]})], LOANS_BASIC),
    Guide("one_hot", "Variables dummy (one-hot)",
          "Crea una columna 0/1 por cada categoría de una variable.",
          "Para usar variables categóricas en modelos que requieren números.",
          "prestamos", [S("Segmento", {"columns": ["segment"]}),
                        S("Prefijo y sin la primera", {"columns": ["segment"], "prefix": "seg", "drop_first": True},
                          "drop_first evita la colinealidad en regresiones.")],
          ["loan_id", "segment", "status"]),
    Guide("math_transform", "Funciones matemáticas",
          "Aplica una función a una columna: logaritmo, raíz, redondeo, techo, piso, valor absoluto, "
          "exponencial o potencia.",
          "Para transformar variables asimétricas, redondear resultados o calcular potencias.",
          "prestamos", [S("Logaritmo", {"column": "balance", "function": "log", "alias": "log_balance"}),
                        S("Redondear", {"column": "pd", "function": "round", "digits": 1, "alias": "pd_1"},
                          "Redondeo bancario (half-even): un 5 final va al par más cercano, 0.15 → 0.2 y 0.05 → 0.0."),
                        S("Potencia", {"column": "pd", "function": "power", "exponent": 2, "alias": "pd_sq"})],
          ["loan_id", "balance", "pd"]),
    Guide("ratio", "Razones, tasas y proporciones",
          "Divide dos magnitudes (columnas o números) y opcionalmente escala el resultado.",
          "Para tasas de pago, porcentajes o indicadores relativos.",
          "panel", [S("Tasa de pago %", {"numerator": "payment", "denominator": "balance", "alias": "pay_rate",
                                         "scale": 100}),
                    S("Denominador cero", {"numerator": "balance", "denominator": "payment",
                                           "alias": "months_to_pay"},
                      "Donde payment = 0 el resultado queda faltante en vez de infinito o error.")]),
    Guide("weighted_average", "Promedio ponderado",
          "Calcula sum(valor × peso) / sum(peso), por grupo o conservando todas las filas.",
          "Para tasas o PD promedio ponderadas por saldo.",
          "prestamos", [
              S("Una fila por segmento", {"value": "pd", "weight": "balance", "group_by": ["segment"]}),
              S("Conservar las filas", {"value": "pd", "weight": "balance", "group_by": ["segment"],
                                        "keep_rows": True, "alias": "segment_wpd"},
                "keep_rows=True añade el promedio del grupo a cada fila."),
          ], ["loan_id", "segment", "balance", "pd"],
          tips=["Las filas con valor o peso faltante no participan."]),
    Guide("discount_cashflow", "Descontar flujos (valor presente)",
          "Calcula el valor presente: monto / (1 + tasa) ^ periodos (o con capitalización continua).",
          "Para recuperaciones, flujos esperados o comparaciones en el tiempo.",
          "prestamos", [
              S("Tasa por préstamo", {"amount": "balance", "rate": "rate", "periods": "month", "alias": "pv"}),
              S("Tasa fija 10 %", {"amount": "balance", "rate": 0.1, "periods": 2, "alias": "pv"}),
              S("Continua", {"amount": "balance", "rate": "rate", "periods": "month", "alias": "pv",
                             "method": "continuous"}, "monto × e^(−tasa × periodos)."),
          ], ["loan_id", "balance", "rate", "month"],
          tips=["monto, tasa y periodos aceptan una columna o un número."]),
    Guide("apply_factor", "Aplicar factores de ajuste",
          "Multiplica (o divide) una magnitud por un factor fijo o por otra columna.",
          "Para CCF, factores de penalización, conversión de moneda o ajustes regulatorios.",
          "prestamos", [S("EAD = saldo × CCF", {"column": "balance", "factor": "ccf", "alias": "ead"}),
                        S("Factor fijo", {"column": "balance", "factor": 1.25, "alias": "stressed"}),
                        S("Dividir", {"column": "balance", "factor": 1000, "operation": "divide",
                                      "alias": "balance_k"})], ["loan_id", "balance", "ccf"]),
    Guide("clip_values", "Límites y restricciones",
          "Recorta los valores a un mínimo y / o un máximo (fijos o de otra columna).",
          "Para aplicar pisos regulatorios (PD mínima), topes o acotar valores extremos.",
          "prestamos", [S("PD entre 3 % y 50 %", {"column": "pd", "lower": 0.03, "upper": 0.5}),
                        S("Solo piso", {"column": "pd", "lower": 0.05, "alias": "pd_floor"})],
          ["loan_id", "pd"]),
    # ------------------------------------------------------------------ validation
    Guide("validate", "Validar reglas de calidad",
          "Evalúa reglas sin modificar los datos: unicidad, completitud, faltantes, dominios, rangos, formatos, "
          "tipos, reglas de negocio, orden temporal, monotonía, comparación de cálculos e integridad referencial.",
          "Para documentar y cuantificar la calidad de la información antes de usarla.",
          "prestamos", [
              S("Indicador por fila", {"checks": [{"type": "not_null", "column": "balance"},
                                                  {"type": "range", "column": "pd", "min": 0, "max": 0.5}],
                                       "mode": "flag"},
                "mode='flag' añade una columna verdadero / falso por regla: True = cumple."),
              S("Filas que incumplen", {"checks": [{"type": "in_set", "column": "status", "values": ["A", "I"]},
                                                   {"type": "rule", "expr": "days_past_due < 180",
                                                    "name": "dpd_lt_180"}],
                                        "mode": "failures"}),
              S("Resumen por regla", {"checks": [{"type": "unique", "columns": ["client_id"]},
                                                 {"type": "completeness", "columns": ["balance", "segment"],
                                                  "threshold": 0.9},
                                                 {"type": "range", "columns": ["pd"], "min": 0, "max": 0.5}],
                                      "mode": "summary", "output": "quality_report"},
                "Por regla: evaluados, incumplen, % y si pasa. " + OUTPUT_TIP),
              S("Integridad referencial", {"checks": [{"type": "referential", "columns": ["client_id"],
                                                       "other": "clients"}], "mode": "failures"},
                "Préstamos cuyo cliente no existe en el maestro."),
          ], LOANS_BASIC, datasets=["clients"],
          tips=["Tipos de regla: not_null, completeness, unique, in_set, range, regex, dtype, rule, "
                "temporal_order, monotonic, compare, referential.",
                "Cada regla acepta 'name' (nombre en el resultado) y 'max_failed_pct' (tolerancia).",
                EXPR_TIP]),
    Guide("reconcile", "Conciliar con otra fuente",
          "Compara registro a registro con otra fuente por llaves: si está en ambas y si los valores coinciden "
          "(con tolerancia).",
          "Para conciliar el sistema fuente con el modelo, dos cortes o dos implementaciones.",
          "prestamos", [
              S("Detalle", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"]},
                "Una fila por llave con ambos valores, si coinciden y la diferencia."),
              S("Solo discrepancias", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"],
                                       "mode": "mismatches"}),
              S("Resumen con tolerancia", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"],
                                           "tolerance": 5, "mode": "summary", "output": "reconciliation"},
                "Diferencias de hasta 5 se consideran iguales. " + OUTPUT_TIP),
          ], ["loan_id", "balance"], datasets=["system_b"]),
]

GUIDES: Dict[str, Guide] = {g.name: g for g in GUIDES_LIST}

# Parameters without their own help text in the registry
COMMON_PARAM_HELP = {
    "alias": "Nombre de la columna resultado",
    "column": "Columna sobre la que se opera",
    "columns": "Columnas sobre las que se opera",
    "group_by": "Calcular dentro de cada grupo definido por estas columnas",
    "order_by": "Orden de las filas dentro de cada grupo",
    "output": "Guardar el resultado como dataset con este nombre y dejar los datos sin cambios",
    "threshold": "Proporción mínima de valores no faltantes (0 a 1)",
    "empty_threshold": "Proporción de faltantes a partir de la cual una columna se considera vacía",
    "remove_empty": "Eliminar las filas / columnas vacías",
    "remove_accents": "Quitar acentos",
    "snake_case": "Convertir a snake_case",
    "snakecase": "Convertir el texto a snake_case",
    "clean_text": "Quitar espacios sobrantes",
    "case": "Mayúsculas (upper), minúsculas (lower) o sin cambio (keep)",
    "strip": "Quitar espacios al inicio y al final",
    "periods": "Cuántos periodos desplazarse",
    "direction": "backward: hacia atrás (pasado); forward: hacia adelante (futuro)",
    "operation": "Tipo de transformación",
    "part": "Parte de la fecha (operation='part')",
    "unit": "Unidad de tiempo",
    "other": "Otro dataset o columna",
    "start": "Inicio",
    "end": "Fin",
    "where": "Condición (expresión)",
    "true_value": "Valor cuando se cumple",
    "false_value": "Valor cuando no se cumple",
    "labels": "Etiquetas de los intervalos (una menos que los límites)",
    "function": "Función matemática",
    "method": "periodic: (1 + tasa) ^ periodos; continuous: e^(tasa × periodos)",
    "count_name": "Nombre de la columna de conteo",
    "how": "Tipo de unión",
    "separator": "Separador entre prefijo y categoría",
    "drop_first": "Omitir la primera categoría",
    "dtype": "Tipo de las columnas 0/1",
    "nulls_last": "Faltantes al final",
    "offset": "Número de la primera fila",
    "name": "Nombre de la columna",
    "default": "Valor por defecto",
    "row_index": "Fila (desde 0) que contiene los nombres",
    "drop_promoted_row": "Eliminar esa fila de los datos",
    "n": "Número de filas / periodos",
    "last": "True: desde el final",
    "old": "Nombre actual",
    "new": "Nombre nuevo",
    "mode": "Forma del resultado",
    "rank_method": "Cómo se numeran los empates",
    "indicator_suffix": "Sufijo de las columnas indicadoras",
    "descending": "Orden descendente",
    "include_lowest": "Incluir el límite inferior en el primer intervalo",
    "zero_division": "División por cero: null (faltante), inf (infinito) o error",
    "value": "Columna con los valores",
    "weight": "Columna con los pesos (ponderador)",
}

PARAM_KIND_LABELS = {
    "column": "columna", "columns": "lista de columnas", "new_column": "nombre de columna nueva",
    "int": "entero", "float": "número", "bool": "sí / no", "choice": "opción", "str": "texto",
    "mapping": "diccionario JSON", "list": "lista JSON", "condition": "condición", "expression": "expresión",
    "dataset": "dataset (alias)", "datasets": "datasets (alias)", "any": "valor",
}


def get_guide(name: str) -> Optional[Guide]:
    return GUIDES.get(name)


def param_help(param: registry.Param) -> str:
    """Spanish help of a parameter: its own help, else the shared one."""
    own = param.help or ""
    if own and not own.startswith("Store the result"):
        return own
    return COMMON_PARAM_HELP.get(param.name, own)


def param_table(spec: registry.OperationSpec) -> List[Dict[str, str]]:
    rows = []
    for p in spec.params:
        if p.required:
            default = "obligatorio"
        elif p.default is None:
            default = "—"
        else:
            default = json.dumps(p.default, ensure_ascii=False, default=str)
        text = param_help(p)
        if p.choices:
            text = (text + " · " if text else "") + "opciones: " + ", ".join(str(c) for c in p.choices)
        rows.append({"parámetro": p.name, "tipo": PARAM_KIND_LABELS.get(p.kind, p.kind),
                     "por defecto": default, "descripción": text})
    return rows


def catalog_items_for(name: str) -> List[str]:
    """Catalog items ('5. Tratamiento de valores faltantes') that use the operation."""
    from databroom.core.catalog import ITEMS

    return [f"{item.number}. {item.name}" for item in ITEMS
            if name in item.operations or any(op == name for op, _ in item.steps)]


def expansion(name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Base operations a preset turns into (empty for base operations)."""
    spec = registry.get(name)
    if not spec.is_preset:
        return []
    return [{"function": op, "kwargs": p} for op, p in registry.expand_fully(name, params)]


# ---------------------------------------------------------------------------
# Running a scenario
# ---------------------------------------------------------------------------


@dataclass
class RunResult:
    before: Any
    after: Any = None              # the data after the step (unchanged when output= is used)
    output: Optional[str] = None   # alias of the dataset the step created
    result: Any = None             # what to show as the result (the output dataset, else ``after``)
    error: Optional[str] = None
    broom: Any = None
    params: Dict[str, Any] = field(default_factory=dict)


def _convert(df, engine: str):
    import polars as pl

    from databroom.core import engine as eng

    if engine == "polars":
        return df if isinstance(df, pl.DataFrame) else pl.from_pandas(eng.to_pandas(df))
    return eng.to_pandas(df).copy()


def run(name: str, params: Dict[str, Any], data=None, datasets: Optional[Dict[str, Any]] = None,
        engine: str = "pandas") -> RunResult:
    """Apply one operation to the guide's demo data (or ``data``) without touching anything else."""
    from databroom.core.broom import Broom

    guide = get_guide(name)
    if data is None:
        data = guide.frame() if guide else demo_data()
    if datasets is None:
        datasets = extra_datasets()
    before = _convert(data, engine)
    broom = Broom(_convert(before, engine))
    for alias, frame in datasets.items():
        broom.add_dataset(alias, _convert(frame, engine))
    result = RunResult(before=before, broom=broom, params=dict(params))
    try:
        broom.apply(name, **params)
    except Exception as exc:  # shown to the user: validation and data errors are part of the lesson
        result.error = str(exc) or exc.__class__.__name__
        return result
    result.after = broom.get_df()
    output = params.get("output") if registry.get(name).supports_output else None
    if output:
        result.output = output
        result.result = broom.get_dataset(output)
    else:
        result.result = result.after
    return result


# ---------------------------------------------------------------------------
# What changed
# ---------------------------------------------------------------------------


@dataclass
class FrameDiff:
    new_columns: List[str]
    removed_columns: List[str]
    changed: Optional[pd.DataFrame] = None      # bool mask over ``after`` (same shape) when rows align
    removed_rows: Optional[List[bool]] = None   # mask over ``before``
    added_rows: Optional[List[bool]] = None     # mask over ``after``
    reordered: bool = False
    reshaped: bool = False                       # a new table (aggregation, output dataset...)
    renamed: Dict[str, str] = field(default_factory=dict)   # old name -> new name
    columns_moved: bool = False
    mixed: bool = False                          # rows removed / added and values changed at once

    @property
    def changed_cells(self) -> int:
        return 0 if self.changed is None else int(self.changed.to_numpy().sum())

    def summary(self, before, after) -> List[str]:
        lines = []
        rows_before, rows_after = len(before), len(after)
        if self.reshaped:
            lines.append(f"Resultado con otra estructura: {rows_after} filas × {len(after.columns)} columnas.")
        if self.renamed:
            lines.append("Columnas renombradas: " + ", ".join(f"`{a}` → `{b}`" for a, b in self.renamed.items()))
        if self.new_columns:
            lines.append("Columnas nuevas: " + ", ".join(f"`{c}`" for c in self.new_columns))
        if self.removed_columns and not self.reshaped:
            lines.append("Columnas eliminadas: " + ", ".join(f"`{c}`" for c in self.removed_columns))
        if self.columns_moved:
            lines.append("Columnas en otro orden.")
        if self.mixed:
            lines.append(f"Cambiaron filas y valores a la vez: {rows_before} → {rows_after} filas.")
        if self.removed_rows is not None and any(self.removed_rows):
            lines.append(f"Filas eliminadas: {sum(self.removed_rows)} (en rojo en la entrada)")
        if self.added_rows is not None and any(self.added_rows):
            lines.append(f"Filas nuevas: {sum(self.added_rows)} (en verde en el resultado)")
        if self.reordered:
            lines.append("Las mismas filas, en otro orden.")
        if self.changed_cells:
            lines.append(f"Valores modificados: {self.changed_cells} (en amarillo)")
        if not lines:
            lines.append("Sin cambios en los datos.")
        return lines


def _cell_key(value: Any) -> Any:
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.floating, float)) and float(value).is_integer():
        return int(value)
    if isinstance(value, np.generic):
        return value.item()
    return value


def _row_keys(df: pd.DataFrame, columns: List[str]) -> List[tuple]:
    return [tuple(repr(_cell_key(v)) for v in row) for row in df[columns].itertuples(index=False, name=None)]


def _differs(a: pd.Series, b: pd.Series) -> np.ndarray:
    a_null, b_null = a.isna().to_numpy(), b.isna().to_numpy()
    values = [repr(_cell_key(x)) != repr(_cell_key(y)) or type(_cell_key(x)) is not type(_cell_key(y))
              for x, y in zip(a.tolist(), b.tolist())]
    out = np.array(values, dtype=bool) if values else np.zeros(0, dtype=bool)
    return np.where(a_null & b_null, False, out)


def compare_frames(before, after, reshaped: bool = False) -> FrameDiff:
    """Describe what a step changed (pandas or polars frames)."""
    from databroom.core import engine as eng

    before, after = eng.to_pandas(before).reset_index(drop=True), eng.to_pandas(after).reset_index(drop=True)
    before_cols, after_cols = [str(c) for c in before.columns], [str(c) for c in after.columns]
    new_columns = [c for c in after_cols if c not in before_cols]
    removed_columns = [c for c in before_cols if c not in after_cols]
    common = [c for c in after_cols if c in before_cols]
    diff = FrameDiff(new_columns, removed_columns)
    if reshaped:
        diff.reshaped = True
        diff.new_columns = []
        return diff
    before, after = before.set_axis(before_cols, axis=1), after.set_axis(after_cols, axis=1)
    if len(before) == len(after):
        # a removed column whose values reappear under a new name was renamed
        for new in list(new_columns):
            for old in removed_columns:
                if old not in diff.renamed and not _differs(before[old], after[new]).any():
                    diff.renamed[old] = new
                    break
        diff.new_columns = [c for c in new_columns if c not in diff.renamed.values()]
        diff.removed_columns = [c for c in removed_columns if c not in diff.renamed]
    pairs = [(c, c) for c in common] + list(diff.renamed.items())
    if not pairs:
        diff.reshaped = True
        return diff
    order_before = [c for c in before_cols if c in common]
    order_after = [c for c in after_cols if c in common]
    diff.columns_moved = order_before != order_after
    if len(before) == len(after):
        changed = pd.DataFrame(False, index=after.index, columns=after_cols)
        for old, new in pairs:
            changed[new] = _differs(before[old], after[new])
        if changed.to_numpy().any() and Counter(_row_keys(before, common)) == Counter(_row_keys(after, common)):
            diff.reordered = True
        else:
            diff.changed = changed
        return diff
    if removed_columns:
        # rows and columns changed at once: a different table (e.g. aggregation)
        diff.reshaped = True
        return diff
    pool = Counter(_row_keys(after, common))
    removed = []
    for key in _row_keys(before, common):
        if pool[key] > 0:
            pool[key] -= 1
            removed.append(False)
        else:
            removed.append(True)
    pool = Counter(_row_keys(before, common))
    added = []
    for key in _row_keys(after, common):
        if pool[key] > 0:
            pool[key] -= 1
            added.append(False)
        else:
            added.append(True)
    if any(removed) and any(added) and not new_columns:
        # values changed too, so rows cannot be matched reliably
        diff.mixed = True
        return diff
    diff.removed_rows, diff.added_rows = removed, added
    return diff


# ---------------------------------------------------------------------------
# Equivalent code
# ---------------------------------------------------------------------------


def _py(value: Any) -> str:
    return repr(value)


def api_snippet(name: str, params: Dict[str, Any], datasets: List[str]) -> str:
    lines = ["from databroom import Broom", "", 'broom = Broom.from_file("datos.csv")']
    lines += [f'broom.add_dataset("{alias}", "{alias}.csv")' for alias in datasets]
    args = ", ".join(f"{k}={_py(v)}" for k, v in params.items())
    lines += [f"broom.{name}({args})", "", "df = broom.get_df()"]
    if registry.get(name).supports_output and params.get("output"):
        lines.append(f'resultado = broom.get_dataset("{params["output"]}")')
    return "\n".join(lines)


def json_snippet(name: str, params: Dict[str, Any]) -> str:
    return json.dumps({"function": name, "args": [], "kwargs": params}, ensure_ascii=False, indent=2)


def cli_snippet(name: str, params: Dict[str, Any], datasets: List[str]) -> str:
    step = json.dumps(params, ensure_ascii=False)
    parts = ["databroom clean datos.csv"]
    parts += [f"--dataset {alias}={alias}.csv" for alias in datasets]
    parts += [f"--step '{name}={step}'" if params else f"--step '{name}'", "--output-file limpio.csv"]
    return " \\\n  ".join(parts)


def generated_code(broom) -> Dict[str, Dict[str, Optional[str]]]:
    """{language: {'code': ..., 'problem': ...}} for the steps applied to ``broom``."""
    from databroom.generators.base import LANGUAGE_LABELS, CodeGenerator

    out = {}
    for lang in LANGUAGE_LABELS:
        gen = CodeGenerator(lang)
        gen.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
        try:
            code = gen.generate_code(strict=False)
            problems = gen.problems
        except Exception as exc:  # pragma: no cover - reported, never hidden
            code, problems = None, [(1, "", str(exc))]
        out[lang] = {"code": code, "problem": "; ".join(reason for _, _, reason in problems) or None}
    return out


def datasets_used(name: str, params: Dict[str, Any]) -> List[str]:
    """Dataset aliases the step reads (for the API / CLI snippets)."""
    spec = registry.get(name)
    aliases: List[str] = []
    if spec.dataset_refs:
        try:
            aliases = list(spec.dataset_refs(params))
        except Exception:
            aliases = []
    for p in spec.dataset_params():
        value = params.get(p.name)
        if isinstance(value, str):
            aliases.append(value)
        elif isinstance(value, list):
            aliases.extend(v for v in value if isinstance(v, str))
    return list(dict.fromkeys(aliases))
