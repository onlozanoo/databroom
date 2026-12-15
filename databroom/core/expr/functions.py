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
    "abs": (1, 1, "num", "Valor absoluto"),
    "ceil": (1, 1, "num", "Redondeo hacia arriba"),
    "floor": (1, 1, "num", "Redondeo hacia abajo"),
    "round": (1, 2, "num", "Redondeo a n decimales (mitad al par, como numpy)"),
    "sqrt": (1, 1, "num", "Raíz cuadrada (nulo si el argumento es negativo)"),
    "exp": (1, 1, "num", "Exponencial"),
    "log": (1, 1, "num", "Logaritmo natural (nulo si el argumento es <= 0)"),
    "log10": (1, 1, "num", "Logaritmo en base 10 (nulo si el argumento es <= 0)"),
    "power": (2, 2, "num", "Potencia power(x, y) = x ** y"),
    "least": (2, None, "any", "Mínimo por fila ignorando nulos"),
    "greatest": (2, None, "any", "Máximo por fila ignorando nulos"),
    "clip": (3, 3, "num", "Limita x al intervalo [lo, hi]; usar None para omitir un límite"),
    # missing values / conditionals
    "coalesce": (2, None, "any", "Primer valor no nulo"),
    "is_null": (1, 1, "bool", "Valor faltante (nulo o NaN)"),
    "not_null": (1, 1, "bool", "Valor presente"),
    "if_else": (3, 3, "any", "if_else(condición, si_verdadero, si_falso)"),
    "isin": (2, 2, "bool", "Pertenencia a una lista: isin(x, [a, b])"),
    "between": (3, 3, "bool", "lo <= x <= hi (ambos extremos incluidos)"),
    # text
    "lower": (1, 1, "str", "Minúsculas"),
    "upper": (1, 1, "str", "Mayúsculas"),
    "strip": (1, 1, "str", "Elimina espacios al inicio y al final"),
    "length": (1, 1, "num", "Longitud del texto"),
    "contains": (2, 2, "bool", "Contiene el texto literal (sensible a mayúsculas)"),
    "startswith": (2, 2, "bool", "Empieza por el texto"),
    "endswith": (2, 2, "bool", "Termina en el texto"),
    "matches": (2, 2, "bool", "Coincide con la expresión regular (búsqueda)"),
    "concat": (2, None, "str", "Concatena textos (nulo si alguno es nulo)"),
    # dates
    "year": (1, 1, "num", "Año"),
    "month": (1, 1, "num", "Mes (1-12)"),
    "day": (1, 1, "num", "Día del mes"),
    "quarter": (1, 1, "num", "Trimestre (1-4)"),
    "add_days": (2, 2, "date", "Suma n días (n entero literal)"),
    "add_months": (2, 2, "date", "Suma n meses calendario, recortando a fin de mes (n entero literal)"),
    "month_end": (1, 1, "date", "Último día del mes (sin hora)"),
    "month_start": (1, 1, "date", "Primer día del mes (sin hora)"),
    "days_between": (2, 2, "num", "Días entre dos fechas: days_between(inicio, fin), sin horas"),
    "months_between": (2, 2, "num", "Diferencia de meses calendario: (año2-año1)*12 + (mes2-mes1)"),
    "format_date": (2, 2, "str", "Fecha como texto con formato strftime: format_date(x, \"%Y-%m\")"),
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
    "col": "Referencia a columna por nombre: col(\"Nombre con espacios\")",
    "date": "Fecha literal: date(\"2024-01-31\") o date(\"2024-01-31 10:30:00\")",
}

BOOL_FUNCTIONS = {name for name, spec in FUNCTIONS.items() if spec[2] == "bool"}

# Functions whose last argument must be an integer literal
INT_LITERAL_ARGS = {"add_days": 1, "add_months": 1, "round": 1}
