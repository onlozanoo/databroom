"""Spanish translations of the operation metadata (parameter help, guides, catalog, functions).

Keys are the English source texts. A test checks that every text shown by the GUI has an entry.
"""

# flake8: noqa: E501

MESSAGES = {
    # ----------------------------------------------------------------------
    # Operation categories
    # ----------------------------------------------------------------------
    "Input and output":
        "Entrada y salida",
    "Selection":
        "Selección",
    "Cleaning":
        "Limpieza",
    "Standardization":
        "Estandarización",
    "Structure":
        "Estructuración",
    "Integration":
        "Integración",
    "Aggregation":
        "Agregación",
    "Time series":
        "Series temporales",
    "Transformation":
        "Transformación",
    "Validation":
        "Validación",
    # ----------------------------------------------------------------------
    # Parameter help (registry)
    # ----------------------------------------------------------------------
    "Condition: expression ('age >= 18 and region in [\"N\", \"S\"]') or DSL":
        "Condición: expresión ('edad >= 18 and region in [\"N\", \"S\"]') o DSL",
    "True: keep the rows that satisfy it; False: drop them":
        "True: conservar las filas que cumplen; False: eliminarlas",
    "Explicit columns (in this order)":
        "Columnas explícitas (en este orden)",
    "Type categories: numeric, integer, float, text, boolean, datetime, category":
        "Categorías de tipo: numeric, integer, float, text, boolean, datetime, category",
    "Regular expression on the column name":
        "Expresión regular sobre el nombre de la columna",
    "keep: keep only the selection; drop: remove it":
        "keep: conservar solo la selección; drop: eliminarla",
    "Columns that define a duplicate (all if omitted)":
        "Columnas que definen un duplicado (todas si se omite)",
    "first / last: keep one occurrence; none: drop every repeated row":
        "first / last: conservar una aparición; none: eliminar todas las repetidas",
    "Order that defines the first / last occurrence":
        "Orden que define la primera / última aparición",
    "drop_any / drop_all: exclude rows; value / mean / median / mode / ffill / bfill: impute":
        "drop_any / drop_all: excluir filas; value / mean / median / mode / ffill / bfill: imputar",
    "Columns to treat (all if omitted)":
        "Columnas a tratar (todas si se omite)",
    "Replacement value (strategy='value')":
        "Valor de reemplazo (strategy='value')",
    "Compute mean/median/mode or fill within groups":
        "Calcular mean/median/mode o rellenar dentro de grupos",
    "Order for ffill / bfill (the output order does not change)":
        "Orden para ffill / bfill (el orden de salida no cambia)",
    "Add <col>_missing columns before imputing":
        "Añadir columnas <col>_missing antes de imputar",
    "{old: new} or a list of pairs [[old, new], ...]":
        "{viejo: nuevo} o lista de pares [[viejo, nuevo], ...]",
    "exact: whole values; substring / regex: replace inside the text":
        "exact: valores completos; substring / regex: reemplazo dentro del texto",
    "Unmapped values: keep them (replace), null (map) or 'default'":
        "Valores sin correspondencia: conservar (replace), nulo (map) o 'default'",
    "Text columns":
        "Columnas de texto",
    "Steps in order: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}":
        "Pasos en orden: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}",
    "{column: type}; types: int, float, str, bool, date, datetime, category":
        "{columna: tipo}; tipos: int, float, str, bool, date, datetime, category",
    "raise: error if any value cannot be converted; coerce: turn it into a missing value":
        "raise: error si algún valor no se puede convertir; coerce: convertirlo en faltante",
    "{column: strftime format} for dates stored as text (ISO 8601 by default)":
        "{columna: formato strftime} para textos con fechas (por defecto ISO 8601)",
    "strftime format for operation='format' (%Y %m %d %H %M %S %y %b %B)":
        "Formato strftime para operation='format' (%Y %m %d %H %M %S %y %b %B)",
    "Amount for operation='add' (may be negative)":
        "Cantidad para operation='add' (puede ser negativa)",
    "End date for operation='diff'":
        "Fecha final para operation='diff'",
    "Result column (replaces the column by default; part creates <col>_<part>)":
        "Columna resultado (por defecto reemplaza la columna; part crea <col>_<part>)",
    "Regex of characters to remove, e.g. '[^A-Za-z0-9]'":
        "Regex de caracteres a eliminar, p. ej. '[^A-Za-z0-9]'",
    "Left-pad with zeros up to n characters":
        "Rellenar con ceros a la izquierda hasta n caracteres",
    "Convert to text first (e.g. numeric keys)":
        "Convertir primero a texto (p. ej. llaves numéricas)",
    "{current_name: new_name}":
        "{nombre_actual: nombre_nuevo}",
    "Sort columns, in priority order":
        "Columnas de ordenamiento, en orden de prioridad",
    "true/false or one value per column":
        "true/false o una lista por columna",
    "Aliases of the datasets to stack, in order":
        "Alias de los datasets a unir, en orden",
    "strict: same columns; union: missing columns become missing values":
        "strict: mismas columnas; union: columnas faltantes como valores faltantes",
    "Column with the origin of each row ('main' or the alias)":
        "Columna con el origen de cada fila ('main' o el alias)",
    "Alias of the dataset to join with":
        "Alias del dataset con el que se cruza",
    "Keys with the same name in both":
        "Llaves con el mismo nombre en ambos",
    "Keys of the current dataset":
        "Llaves del dataset actual",
    "Keys of the other dataset":
        "Llaves del otro dataset",
    "inner, left, right, outer, cross (Cartesian product), semi, anti":
        "inner, left, right, outer, cross (producto cartesiano), semi, anti",
    "Expected cardinality: 1:1, 1:m, m:1 or m:m (error if not met)":
        "Cardinalidad esperada: 1:1, 1:m, m:1 o m:m (error si no se cumple)",
    "Suffix for repeated columns of the other dataset":
        "Sufijo para columnas repetidas del otro dataset",
    "Abort if the result would exceed this many rows (protects against exploding joins)":
        "Aborta si el resultado superaría estas filas (protege de cruces explosivos)",
    "Column with both / left_only / right_only":
        "Columna con both / left_only / right_only",
    "Grouping variables (without them: a single row)":
        "Variables de agrupación (sin ellas: una sola fila)",
    "Sort the result by these output columns":
        "Ordenar el resultado por estas columnas de salida",
    "Add the 'percent' column":
        "Añadir la columna 'percent'",
    "Sort from most to least frequent":
        "Ordenar de mayor a menor frecuencia",
    "Group statistic (sum, mean, ... keeping every row) or ordered function (shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_*)":
        "Estadístico por grupo (sum, mean, ... conservando filas) o función ordenada (shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_*)",
    "Order within each group (stable, nulls last)":
        "Orden dentro de cada grupo (estable, nulos al final)",
    "Offset for shift / diff / pct_change (negative = lead)":
        "Desplazamiento para shift / diff / pct_change (negativo = adelanto)",
    "Window size for rolling_* (rows)":
        "Tamaño de la ventana para rolling_* (filas)",
    "Minimum observations in the window":
        "Observaciones mínimas en la ventana",
    "backward: looking back (past); forward: looking ahead (future)":
        "backward: hacia atrás (pasado); forward: hacia adelante (futuro)",
    "Descending order for rank":
        "Orden descendente para rank",
    "Weight for weighted_mean":
        "Ponderador para weighted_mean",
    "backward: already happened up to this row; forward: will happen from this row on":
        "backward: ya ocurrió hasta esta fila; forward: ocurrirá desde esta fila",
    "Horizon in rows (unbounded if omitted)":
        "Horizonte en filas (sin límite si se omite)",
    "Event date":
        "Fecha del evento",
    "Reference date (e.g. observation date)":
        "Fecha de referencia (p. ej. fecha de observación)",
    "Start of the horizon relative to the reference":
        "Inicio del horizonte respecto a la referencia",
    "End of the horizon relative to the reference":
        "Fin del horizonte respecto a la referencia",
    "Included endpoints; (start, end] by default":
        "Extremos incluidos; por defecto (inicio, fin]",
    "{column: expression}; each expression may use the columns created before it":
        "{columna: expresión}; cada expresión puede usar las columnas creadas antes",
    "Division by zero: null (missing), inf (IEEE) or error":
        "División por cero: null (faltante), inf (IEEE) o error",
    "Prefix (text or {column: prefix}); the column name by default":
        "Prefijo (texto o {columna: prefijo}); por defecto el nombre",
    "Number or name of the column with the factor":
        "Número o nombre de la columna con el factor",
    "Increasing edges, e.g. [0, 30, 60, 90]":
        "Límites crecientes, p. ej. [0, 30, 60, 90]",
    "Right-closed intervals (a, b]":
        "Intervalos cerrados por la derecha (a, b]",
    "[{'when': condition, 'then': value | {'column': c} | {'expr': e}}, ...]":
        "[{'when': condición, 'then': valor | {'column': c} | {'expr': e}}, ...]",
    "Value when no rule matches (missing if omitted)":
        "Valor si ninguna regla se cumple (faltante si se omite)",
    "Number or column (no limit if omitted)":
        "Número o columna (sin límite si se omite)",
    "Column or number":
        "Columna o número",
    "Rate per period: column or number (0.05 = 5 %)":
        "Tasa por periodo: columna o número (0.05 = 5 %)",
    "Number of periods: column or number":
        "Número de periodos: columna o número",
    "Decimals for round":
        "Decimales para round",
    "Exponent for power":
        "Exponente para power",
    "Column (text) or number":
        "Columna (texto) o número",
    "Multiplier, e.g. 100 for percentages":
        "Multiplicador, p. ej. 100 para porcentajes",
    "True: keep the granularity (transform)":
        "True: conservar la granularidad (transform)",
    "Dataset to reconcile with":
        "Dataset con el que se concilia",
    "Keys (same names in both, unless right_keys)":
        "Llaves (mismos nombres en ambos, salvo right_keys)",
    "Keys of the other dataset if they differ":
        "Llaves del otro dataset si difieren",
    "Columns to compare (the common ones by default)":
        "Columnas a comparar (por defecto, las comunes)",
    "Tolerated absolute difference (numeric)":
        "Diferencia absoluta tolerada (numéricas)",
    "Tolerance relative to the other dataset's value":
        "Tolerancia relativa al valor del otro dataset",
    "List of rules {'type': ..., ...}; types: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential":
        "Lista de reglas {'type': ..., ...}; tipos: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential",
    "flag: one indicator per row; failures: rows that fail; summary: statistics per rule":
        "flag: indicador por fila; failures: filas que incumplen; summary: estadísticas por regla",
    "Break the summary down by these variables":
        "Desagregar el resumen por estas variables",
    "Prefix of the indicator columns":
        "Prefijo de las columnas indicadoras",
    # ----------------------------------------------------------------------
    # Shared parameter help
    # ----------------------------------------------------------------------
    "Name of the result column":
        "Nombre de la columna resultado",
    "Column to operate on":
        "Columna sobre la que se opera",
    "Columns to operate on":
        "Columnas sobre las que se opera",
    "Compute within each group defined by these columns":
        "Calcular dentro de cada grupo definido por estas columnas",
    "Order of the rows within each group":
        "Orden de las filas dentro de cada grupo",
    "Store the result as a dataset with this name and leave the data unchanged":
        "Guardar el resultado como dataset con este nombre y dejar los datos sin cambios",
    "Minimum share of non-missing values (0 to 1)":
        "Proporción mínima de valores no faltantes (0 a 1)",
    "Share of missing values from which a column counts as empty":
        "Proporción de faltantes a partir de la cual una columna se considera vacía",
    "Remove the empty rows / columns":
        "Eliminar las filas / columnas vacías",
    "Remove accents":
        "Quitar acentos",
    "Convert to snake_case":
        "Convertir a snake_case",
    "Convert the text to snake_case":
        "Convertir el texto a snake_case",
    "Remove extra spaces":
        "Quitar espacios sobrantes",
    "Upper case (upper), lower case (lower) or unchanged (keep)":
        "Mayúsculas (upper), minúsculas (lower) o sin cambio (keep)",
    "Remove leading and trailing spaces":
        "Quitar espacios al inicio y al final",
    "How many periods to shift":
        "Cuántos periodos desplazarse",
    "Kind of transformation":
        "Tipo de transformación",
    "Part of the date (operation='part')":
        "Parte de la fecha (operation='part')",
    "Time unit":
        "Unidad de tiempo",
    "Other dataset or column":
        "Otro dataset o columna",
    "Start":
        "Inicio",
    "End":
        "Fin",
    "Condition (expression)":
        "Condición (expresión)",
    "Value when it holds":
        "Valor cuando se cumple",
    "Value when it does not hold":
        "Valor cuando no se cumple",
    "Interval labels (one fewer than the edges)":
        "Etiquetas de los intervalos (una menos que los límites)",
    "Mathematical function":
        "Función matemática",
    "periodic: (1 + rate) ^ periods; continuous: e^(rate × periods)":
        "periodic: (1 + tasa) ^ periodos; continuous: e^(tasa × periodos)",
    "Name of the count column":
        "Nombre de la columna de conteo",
    "Join type":
        "Tipo de unión",
    "Separator between prefix and category":
        "Separador entre prefijo y categoría",
    "Skip the first category":
        "Omitir la primera categoría",
    "Type of the 0/1 columns":
        "Tipo de las columnas 0/1",
    "Missing values last":
        "Faltantes al final",
    "Number of the first row":
        "Número de la primera fila",
    "Column name":
        "Nombre de la columna",
    "Default value":
        "Valor por defecto",
    "Row (from 0) that holds the names":
        "Fila (desde 0) que contiene los nombres",
    "Remove that row from the data":
        "Eliminar esa fila de los datos",
    "Number of rows / periods":
        "Número de filas / periodos",
    "True: from the end":
        "True: desde el final",
    "Current name":
        "Nombre actual",
    "New name":
        "Nombre nuevo",
    "Shape of the result":
        "Forma del resultado",
    "How ties are numbered":
        "Cómo se numeran los empates",
    "Suffix of the indicator columns":
        "Sufijo de las columnas indicadoras",
    "Descending order":
        "Orden descendente",
    "Include the lower edge in the first interval":
        "Incluir el límite inferior en el primer intervalo",
    "Division by zero: null (missing), inf (infinity) or error":
        "División por cero: null (faltante), inf (infinito) o error",
    "Column with the values":
        "Columna con los valores",
    "Column with the weights":
        "Columna con los pesos (ponderador)",
    # ----------------------------------------------------------------------
    # Parameter kinds
    # ----------------------------------------------------------------------
    "column":
        "columna",
    "list of columns":
        "lista de columnas",
    "new column name":
        "nombre de columna nueva",
    "integer":
        "entero",
    "number":
        "número",
    "yes / no":
        "sí / no",
    "option":
        "opción",
    "text":
        "texto",
    "JSON dictionary":
        "diccionario JSON",
    "JSON list":
        "lista JSON",
    "condition":
        "condición",
    "expression":
        "expresión",
    "value":
        "valor",
    # ----------------------------------------------------------------------
    # Demo tables
    # ----------------------------------------------------------------------
    "Loans":
        "Préstamos",
    "Monthly panel by account":
        "Panel mensual por cuenta",
    "Loan dates":
        "Fechas de préstamos",
    "Messy text and names":
        "Texto y nombres desordenados",
    "Table with the header in the first row":
        "Tabla con la cabecera en la primera fila",
    "Report with title and total rows":
        "Reporte con filas de título y total",
    # ----------------------------------------------------------------------
    # Extra demo datasets
    # ----------------------------------------------------------------------
    "client master table (client_id key in upper case, no spaces)":
        "maestro de clientes (llave client_id en mayúsculas, sin espacios)",
    "new loans from the second quarter (same columns except rate, pd, ...)":
        "préstamos nuevos del segundo trimestre (mismas columnas salvo rate, pd, ...)",
    "the same loans according to another system (one different balance, one missing and one extra)":
        "los mismos préstamos según otro sistema (un saldo distinto, uno faltante y uno extra)",
    # ----------------------------------------------------------------------
    # Guides
    # ----------------------------------------------------------------------
    # select_columns
    "Select variables":
        "Seleccionar variables",
    "Keeps or removes columns chosen by name, by data type (numeric, text, dates...) or by a pattern in their name.":
        "Conserva o elimina columnas elegidas por nombre, por tipo de dato (numéricas, texto, fechas...) o por un patrón en su nombre.",
    "To keep only the variables a calculation or a model needs, or to drop every column of a given type at once.":
        "Para quedarte solo con las variables que necesita un cálculo o un modelo, o para quitar de una vez todas las columnas de cierto tipo.",
    "Numeric only":
        "Solo numéricas",
    "Keeps every numeric column without typing their names.":
        "Conserva todas las columnas numéricas, sin tener que escribir sus nombres.",
    "Names + type":
        "Nombres + tipo",
    "The named columns come first, in that order; then the columns of the requested type.":
        "Las columnas nombradas van primero y en ese orden; después las del tipo pedido.",
    "Drop by pattern":
        "Eliminar por patrón",
    "mode='drop' removes the selection: here, every column whose name ends in 'date'.":
        "mode='drop' elimina la selección: aquí, toda columna cuyo nombre termina en 'date'.",
    "Available types: numeric, integer, float, text, boolean, datetime, category.":
        "Tipos disponibles: numeric, integer, float, text, boolean, datetime, category.",
    "The pattern is a regular expression: '^tmp_' = starts with tmp_, 'date$' = ends with date.":
        "El patrón es una expresión regular: '^tmp_' = empieza por tmp_, 'date$' = termina en date.",
    # keep_columns
    "Keep columns":
        "Conservar columnas",
    "Keeps only the given columns, in the given order.":
        "Deja solo las columnas indicadas, en el orden indicado.",
    "When you know exactly which columns you want. To choose by type or pattern use select_columns.":
        "Cuando sabes exactamente qué columnas quieres. Para elegir por tipo o patrón usa select_columns.",
    "Three columns":
        "Tres columnas",
    "The result follows the order of the list, not the original one.":
        "El resultado sigue el orden de la lista, no el original.",
    # drop_columns
    "Drop columns":
        "Eliminar columnas",
    "Removes the given columns and keeps the rest.":
        "Quita las columnas indicadas y conserva el resto.",
    "To discard helper variables, sensitive identifiers or columns that will not be used.":
        "Para descartar variables auxiliares, identificadores sensibles o columnas que no se usarán.",
    "Drop two columns":
        "Quitar dos columnas",
    # filter_rows
    "Filter observations":
        "Filtrar observaciones",
    "Keeps (or drops) the rows that satisfy a condition written as an expression.":
        "Conserva (o elimina) las filas que cumplen una condición escrita como expresión.",
    "To define the population under analysis: a segment, a balance range, the defaulters, etc.":
        "Para delimitar la población de análisis: un segmento, un rango de saldo, los morosos, etc.",
    "Balance above 1000":
        "Saldo mayor a 1000",
    "The row with a missing balance does not satisfy the condition: missing values never do.":
        "La fila con saldo faltante no cumple la condición: los faltantes nunca la cumplen.",
    "List and range":
        "Lista y rango",
    "Combine conditions with and / or. between includes both endpoints.":
        "Combina condiciones con and / or. between incluye ambos extremos.",
    "Drop defaulters":
        "Eliminar morosos",
    "keep=False drops the rows that satisfy the condition instead of keeping them.":
        "keep=False elimina las filas que cumplen la condición en vez de conservarlas.",
    "Rows with missing values":
        "Filas con faltantes",
    "is_null / not_null select missing values explicitly.":
        "is_null / not_null permiten seleccionar faltantes explícitamente.",
    "Expressions: + - * / ** %, comparisons (> >= == !=), and / or / not, 'x in [...]', between(x, a, b), is_null(x), round, log, sqrt, abs, least, greatest, coalesce, if_else, year, month, add_months, days_between... Columns with spaces go in `backticks`. Arbitrary code is never executed.":
        "Expresiones: + - * / ** %, comparaciones (> >= == !=), and / or / not, 'x in [...]', between(x, a, b), is_null(x), round, log, sqrt, abs, least, greatest, coalesce, if_else, year, month, add_months, days_between... Las columnas con espacios van entre `comillas invertidas`. Nunca se ejecuta código arbitrario.",
    # handle_missing
    "Handle missing values":
        "Tratar valores faltantes",
    "Identifies, imputes or excludes missing values (empty, None or NaN) with the chosen strategy.":
        "Identifica, imputa o excluye valores faltantes (vacíos, None o NaN) con la estrategia elegida.",
    "Before calculating or modelling: decide whether a missing value is dropped, filled with a fixed value, with a statistic (mean, median, mode) or with the previous / next value.":
        "Antes de calcular o modelar: decidir si un faltante se elimina, se rellena con un valor fijo, con un estadístico (media, mediana, moda) o con el valor anterior / siguiente.",
    "Median by segment + indicator":
        "Mediana por segmento + indicador",
    "The missing balance (loan 3, retail) takes the retail median. balance_missing marks which values were imputed.":
        "El saldo faltante (préstamo 3, retail) toma la mediana del retail. balance_missing marca qué valores fueron imputados.",
    "Fill with a value":
        "Rellenar con un valor",
    "Drop rows with missing values":
        "Eliminar filas con faltantes",
    "drop_any drops the row if any of the columns is missing; drop_all only if all of them are.":
        "drop_any elimina la fila si falta cualquiera de las columnas; drop_all solo si faltan todas.",
    "Carry the previous value forward":
        "Arrastrar el valor anterior",
    "ffill copies the last known value; bfill, the next one.":
        "ffill copia el último valor conocido; bfill, el siguiente.",
    "Without 'columns' every column is treated.":
        "Sin 'columns' se tratan todas las columnas.",
    "add_indicator keeps track of what was imputed, useful for audits or for the model.":
        "add_indicator conserva la información de qué se imputó, útil para auditar o para el modelo.",
    # drop_duplicates
    "Remove duplicates":
        "Eliminar duplicados",
    "Removes repeated rows: identical in every column or in the columns that define the key.":
        "Elimina filas repetidas: idénticas en todas las columnas o en las columnas que definen la llave.",
    "So that each client, loan or event appears only once before joining or aggregating.":
        "Para que cada cliente, préstamo o evento aparezca una sola vez antes de cruzar o agregar.",
    "By client, first occurrence":
        "Por cliente, primera aparición",
    "'C02' appears twice: the first one is kept.":
        "'C02' aparece dos veces: se conserva la primera.",
    "Keep the most recent":
        "Conservar la más reciente",
    "order_by defines which occurrence is the last one (the highest month).":
        "order_by define qué aparición es la última (el mes más alto).",
    "Drop every repeated row":
        "Eliminar todas las repetidas",
    "keep='none' drops every row of the repeated keys.":
        "keep='none' elimina todas las filas de las llaves repetidas.",
    "' c01' and 'C01' are different keys to a computer. Harmonize them first with normalize_keys (or transform_text) so they match.":
        "' c01' y 'C01' son llaves distintas para el ordenador. Homologa antes con normalize_keys (o transform_text) para que coincidan.",
    # transform_text
    "Normalize text":
        "Normalizar texto",
    "Applies text cleaning steps in order: trim spaces, upper / lower case, remove accents, collapse spaces, replace and pad with zeros.":
        "Aplica, en orden, pasos de limpieza de texto: quitar espacios, mayúsculas / minúsculas, quitar acentos, colapsar espacios, reemplazar y rellenar con ceros.",
    "To make codes, names or categories written in different ways uniform.":
        "Para homogeneizar códigos, nombres o categorías escritos de formas distintas.",
    "Spaces and upper case":
        "Espacios y mayúsculas",
    "Replace":
        "Reemplazar",
    "Digits only, zero-padded":
        "Solo dígitos con ceros",
    "With regex=True the pattern is a regular expression; zfill left-pads with zeros.":
        "Con regex=True el patrón es una expresión regular; zfill rellena con ceros a la izquierda.",
    "Steps: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}.":
        "Pasos: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}.",
    "Missing values stay missing.":
        "Los faltantes siguen siendo faltantes.",
    # replace_values
    "Replace or recode values":
        "Sustituir o recodificar valores",
    "Changes values with a {current value: new value} dictionary, whole values or inside the text.":
        "Cambia valores según un diccionario {valor actual: valor nuevo}, completo o dentro del texto.",
    "To fix wrong codes or translate codes into readable labels.":
        "Para corregir códigos erróneos o traducir códigos a etiquetas legibles.",
    "Fix a code":
        "Corregir un código",
    "Only 'X' changes; the other values are kept.":
        "Solo cambia 'X'; los demás valores se conservan.",
    "Recode with a default value":
        "Recodificar con valor por defecto",
    "Values without a match ('X') take the default value.":
        "Los valores sin correspondencia ('X') toman el valor por defecto.",
    "No match → missing":
        "Sin correspondencia → faltante",
    "Inside the text":
        "Dentro del texto",
    # clean_rows
    "Clean text values (original)":
        "Limpiar valores de texto (original)",
    "All-round cleaning of the values: removes empty rows, extra spaces and accents, and turns the text into snake_case.":
        "Limpieza integral de los valores: quita filas vacías, espacios sobrantes y acentos, y pasa el texto a snake_case.",
    "A quick clean-up of all the text. To choose columns and steps use transform_text.":
        "Una limpieza rápida de todo el texto. Para elegir columnas y pasos usa transform_text.",
    "Everything on":
        "Todo activado",
    "No snake_case":
        "Sin snake_case",
    "Keep accents":
        "Conservar acentos",
    # clean_all
    "Full clean-up (original)":
        "Limpieza completa (original)",
    "Applies clean_columns and clean_rows with their default values: column names and values.":
        "Aplica clean_columns y clean_rows con sus valores por defecto: nombres de columna y valores.",
    "For a first one-click clean-up of a messy table.":
        "Para una primera limpieza de una tabla desordenada con un solo clic.",
    "One click":
        "Un clic",
    # normalize_values
    "Normalize values (deprecated)":
        "Normalizar valores (obsoleta)",
    "Old version of the text value clean-up.":
        "Versión antigua de la limpieza de valores de texto.",
    "Kept for old pipelines.":
        "Se mantiene para pipelines antiguos.",
    "Default":
        "Por defecto",
    # standardize_values
    "Standardize values (deprecated)":
        "Estandarizar valores (obsoleta)",
    "Old version of the value clean-up; 'columns' limits the clean-up to those columns.":
        "Versión antigua de la limpieza de valores; 'columns' limita la limpieza a esas columnas.",
    "Every column":
        "Todas las columnas",
    "One column":
        "Una columna",
    # remove_empty_rows
    "Remove empty rows (original)":
        "Eliminar filas vacías (original)",
    "Removes the rows with too many missing values, according to a threshold.":
        "Elimina las filas con demasiados valores faltantes según un umbral.",
    "To drop blank or almost empty rows from exported files.":
        "Para quitar filas en blanco o casi vacías de archivos exportados.",
    "Default threshold":
        "Umbral por defecto",
    "Stricter":
        "Más estricto",
    "To control exactly which columns must be complete use handle_missing with strategy='drop_any' or 'drop_all'.":
        "Para controlar exactamente qué columnas deben estar completas usa handle_missing con strategy='drop_any' o 'drop_all'.",
    # remove_empty_cols
    "Remove empty columns (original)":
        "Eliminar columnas vacías (original)",
    "Removes the columns with too many missing values, according to a threshold.":
        "Elimina las columnas con demasiados valores faltantes según un umbral.",
    "To discard columns without information.":
        "Para descartar columnas sin información.",
    # cast_types
    "Convert data types":
        "Convertir tipos de datos",
    "Converts columns to integer, decimal, text, boolean, date, datetime or category.":
        "Convierte columnas a número entero, decimal, texto, lógico, fecha, fecha-hora o categoría.",
    "When a number arrives as text, a date as text, or a numeric key must be text.":
        "Cuando un número llega como texto, una fecha como texto o una llave numérica debe ser texto.",
    "Text to number (coerce)":
        "Texto a número (coerce)",
    "errors='coerce' turns anything that is not a number ('n/a') into a missing value.":
        "errors='coerce' convierte lo que no es número ('n/a') en faltante.",
    "Text to number (raise)":
        "Texto a número (raise)",
    "With errors='raise' (the default) the operation stops if any value cannot be converted. That way no data is lost without you noticing.":
        "Con errors='raise' (por defecto) la operación se detiene si algún valor no se puede convertir. Así no se pierden datos sin darte cuenta.",
    "Number to text and category":
        "Número a texto y categoría",
    "Types: int, float, str, bool, date, datetime, category.":
        "Tipos: int, float, str, bool, date, datetime, category.",
    "'formats' gives the format of dates written as text, e.g. {'date': '%d/%m/%Y'}.":
        "'formats' indica el formato de fechas escritas como texto, p. ej. {'fecha': '%d/%m/%Y'}.",
    # date_transform
    "Transform dates and periods":
        "Transformar fechas y periodos",
    "Extracts parts of a date (year, month, quarter), formats it as text, moves it to the end or start of the month, adds periods or computes the difference with another date.":
        "Obtiene partes de una fecha (año, mes, trimestre), la formatea como texto, la lleva a fin o inicio de mes, le suma periodos o calcula la diferencia con otra fecha.",
    "To build periods (YYYY-MM), month-end cut-offs or terms.":
        "Para construir periodos (AAAA-MM), cortes de fin de mes o plazos.",
    "Month end":
        "Fin de mes",
    "Year":
        "Año",
    "Period YYYY-MM":
        "Periodo AAAA-MM",
    "Add 3 months":
        "Sumar 3 meses",
    "Adding months follows the calendar: 2024-01-31 + 3 months = 2024-04-30.":
        "Sumar meses respeta el calendario: 31/01/2024 + 3 meses = 30/04/2024.",
    "Difference in days":
        "Diferencia en días",
    "Without 'alias' the result replaces the original column.":
        "Sin 'alias' el resultado reemplaza la columna original.",
    # normalize_keys
    "Harmonize identifiers":
        "Homologar identificadores",
    "Puts keys into a single format: text, no spaces, the same case, no accents and, if asked, without unwanted characters and left-padded with zeros.":
        "Deja las llaves en un formato único: texto, sin espacios, mismo uso de mayúsculas, sin acentos y, si se pide, sin caracteres no deseados y con ceros a la izquierda.",
    "Before joining or deduplicating tables whose keys are written differently in each source.":
        "Antes de cruzar o deduplicar tablas cuyas llaves se escriben distinto en cada fuente.",
    "' c01' and 'C01' become the same key 'C01'.":
        "' c01' y 'C01' pasan a ser la misma llave 'C01'.",
    "Digits only, 4 positions":
        "Solo dígitos, 4 posiciones",
    "Numeric key to text":
        "Llave numérica a texto",
    # rename_columns
    "Rename variables":
        "Renombrar variables",
    "Renames several columns at once with a {current: new} dictionary.":
        "Cambia el nombre de varias columnas a la vez con un diccionario {actual: nuevo}.",
    "To standardize naming across sources or adopt the names a model expects.":
        "Para estandarizar la nomenclatura entre fuentes o adoptar los nombres de un modelo.",
    "Two columns":
        "Dos columnas",
    "The resulting names must be unique; otherwise the operation stops.":
        "Los nombres resultantes deben ser únicos; si no, la operación se detiene.",
    # rename_column
    "Rename one column (original)":
        "Renombrar una columna (original)",
    "Renames one column.":
        "Cambia el nombre de una columna.",
    "For a one-off change; for several use rename_columns.":
        "Para un cambio puntual; para varios usa rename_columns.",
    # reorder_columns
    "Reorder columns (original)":
        "Reordenar columnas (original)",
    "Puts the given columns first; the rest follow in their original order.":
        "Pone primero las columnas indicadas; el resto queda detrás en su orden original.",
    "To bring the keys and main variables to the front.":
        "Para dejar las llaves y variables principales al inicio.",
    "Segment and balance first":
        "Segmento y saldo primero",
    # sort_rows
    "Sort observations":
        "Ordenar observaciones",
    "Sorts the rows by one or more columns, ascending or descending.":
        "Ordena las filas por una o varias columnas, ascendente o descendente.",
    "To review extremes, prepare time series or present results.":
        "Para revisar extremos, preparar series temporales o presentar resultados.",
    "By balance":
        "Por saldo",
    "Missing values go last.":
        "Los faltantes quedan al final.",
    "Segment and balance descending":
        "Segmento y saldo descendente",
    "One direction per column: segment A-Z and, within each one, balance from highest to lowest.":
        "Una dirección por columna: segmento A-Z y, dentro de cada uno, saldo de mayor a menor.",
    "Missing values first":
        "Faltantes primero",
    "The sort is stable: ties keep their previous order.":
        "El orden es estable: los empates conservan su orden previo.",
    # add_row_index
    "Add a row number":
        "Añadir número de fila",
    "Adds a consecutive row number as the first column (like reset_index).":
        "Agrega como primera columna un número de fila consecutivo (equivale a reset_index).",
    "To keep the original order or create a technical identifier.":
        "Para conservar el orden original o crear un identificador técnico.",
    "From 0":
        "Desde 0",
    "From 1":
        "Desde 1",
    # promote_headers
    "Use a row as the header (original)":
        "Usar una fila como cabecera (original)",
    "Takes a row as the column names and, by default, removes it from the data.":
        "Toma una fila como nombres de columna y, por defecto, la elimina de los datos.",
    "When a file has its real header in a data row (Excel exports).":
        "Cuando un archivo trae la cabecera real en una fila de datos (exportaciones de Excel).",
    "First row":
        "Primera fila",
    "Keep the row":
        "Conservar la fila",
    # remove_n_rows
    "Remove the first or last rows (original)":
        "Eliminar las primeras o últimas filas (original)",
    "Removes n rows from the start or the end.":
        "Elimina n filas del principio o del final.",
    "To remove titles, notes or totals that come inside the file.":
        "Para quitar títulos, notas o totales que vienen dentro del archivo.",
    "Remove the title":
        "Quitar el título",
    "Remove the total":
        "Quitar el total",
    # clean_columns
    "Clean column names (original)":
        "Limpiar nombres de columnas (original)",
    "Normalizes the column names (snake_case, no accents or spaces) and removes empty columns.":
        "Normaliza los nombres de columna (snake_case, sin acentos ni espacios) y elimina columnas vacías.",
    "When starting with a file whose headers have spaces, accents or capital letters.":
        "Al empezar con un archivo cuyos encabezados tienen espacios, acentos o mayúsculas.",
    "Keep empty columns":
        "Conservar columnas vacías",
    # normalize_column_names
    "Normalize column names (deprecated)":
        "Normalizar nombres de columnas (obsoleta)",
    "Old version of the column name clean-up.":
        "Versión antigua de la limpieza de nombres de columna.",
    # standardize_column_names
    "Standardize column names (deprecated)":
        "Estandarizar nombres de columnas (obsoleta)",
    # concat
    "Concatenate datasets":
        "Concatenar conjuntos de datos",
    "Stacks other datasets below (vertical) or beside (horizontal) the current one.":
        "Apila otros datasets debajo (vertical) o al lado (horizontal) del actual.",
    "To consolidate periods, portfolios or sources with the same structure.":
        "Para consolidar periodos, carteras o fuentes con la misma estructura.",
    "Stack with a source column":
        "Apilar con columna de origen",
    "loans_q2 has no 'pd': with align='union' it becomes missing. 'source' tells where each row comes from.":
        "loans_q2 no tiene 'pd': con align='union' queda como faltante. 'source' indica de dónde viene cada fila.",
    "Different columns (strict)":
        "Columnas distintas (strict)",
    "With align='strict' (the default) the columns must match; otherwise the operation stops instead of making up values.":
        "Con align='strict' (por defecto) las columnas deben coincidir; si no, la operación se detiene en vez de inventar valores.",
    # join
    "Join datasets":
        "Cruzar conjuntos de datos",
    "Joins the current dataset with another one by keys: left, inner, right, outer, semi, anti or Cartesian product.":
        "Une el dataset actual con otro por llaves: left, inner, right, outer, semi, anti o cruce cartesiano.",
    "To bring in information from another source (e.g. the client master) or find records without a match.":
        "Para traer información de otra fuente (p. ej. el maestro de clientes) o detectar registros sin pareja.",
    "Left: bring in client data":
        "Left: traer datos del cliente",
    "Every loan is kept. Badly written keys (' c01', 'c03 ') find no client: 'match' shows it.":
        "Se conservan todos los préstamos. Las llaves mal escritas (' c01', 'c03 ') no encuentran cliente: 'match' lo muestra.",
    "Inner: matches only":
        "Inner: solo con pareja",
    "Anti: loans without a client":
        "Anti: préstamos sin cliente",
    "anti returns the rows without a match: ideal for finding orphans.":
        "anti devuelve las filas sin correspondencia: ideal para encontrar huérfanos.",
    "Validate cardinality":
        "Validar cardinalidad",
    "'C02' has two loans, so the relationship is not 1:1 and the operation stops. Use 'm:1' (many loans per client).":
        "'C02' está en dos préstamos, así que la relación no es 1:1 y la operación se detiene. Usa 'm:1' (muchos préstamos por cliente).",
    "Cartesian product":
        "Producto cartesiano",
    "Every combination (8 × 4 = 32 rows). max_rows protects against exploding joins.":
        "Todas las combinaciones (8 × 4 = 32 filas). max_rows protege de cruces explosivos.",
    "Missing keys never match each other.":
        "Las llaves faltantes nunca coinciden entre sí.",
    # aggregate
    "Group and summarize":
        "Agrupar y resumir",
    "Groups the rows and computes statistics per group: one row per group.":
        "Agrupa las filas y calcula estadísticas por grupo: una fila por grupo.",
    "To get totals, averages, counts or distinct values by segment, period, etc.":
        "Para obtener totales, promedios, conteos o valores distintos por segmento, periodo, etc.",
    "Count by segment":
        "Conteo por segmento",
    "size counts rows (including the group with a missing segment).":
        "size cuenta filas (incluido el grupo de segmento faltante).",
    "Statistics":
        "Estadísticas",
    "Weighted average":
        "Promedio ponderado",
    "Table totals":
        "Totales de la tabla",
    "Without group_by you get a single row with the totals.":
        "Sin group_by se obtiene una sola fila con los totales.",
    "As a separate dataset":
        "Como dataset aparte",
    "With 'output' the data does not change: the result is stored as a dataset with that name, which you can use later (join it, export it) or view in the validation tab.":
        "Con 'output' los datos no cambian: el resultado se guarda como un dataset con ese nombre y puedes usarlo después (cruzarlo, exportarlo) o verlo en la pestaña de validación.",
    "Functions: count, size, nunique, sum, mean, median, min, max, std, var, first, last, weighted_mean, n_null, pct_null.":
        "Funciones: count, size, nunique, sum, mean, median, min, max, std, var, first, last, weighted_mean, n_null, pct_null.",
    "To keep every row and add the group's value use window.":
        "Para conservar todas las filas y añadir el valor del grupo usa window.",
    # value_counts
    "Frequencies":
        "Frecuencias",
    "Counts how many times each value (or combination of values) appears and, if asked, its percentage.":
        "Cuenta cuántas veces aparece cada valor (o combinación de valores) y, si se pide, su porcentaje.",
    "To see the distribution of a categorical variable or the cardinality of a key.":
        "Para conocer la distribución de una variable categórica o la cardinalidad de una llave.",
    "By segment":
        "Por segmento",
    "With percentage":
        "Con porcentaje",
    "Combinations":
        "Combinaciones",
    # window
    "Within-group calculations (windows)":
        "Cálculos dentro de grupos (ventanas)",
    "Computes one value per row from the rows of its group: group total, previous value, difference, running total, rank or moving average. No rows are removed.":
        "Calcula un valor por fila usando las filas de su grupo: total del grupo, valor anterior, diferencia, acumulado, ranking o media móvil. No elimina filas.",
    "To compare each observation with its group or with its own past.":
        "Para comparar cada observación con su grupo o con su propio pasado.",
    "Total per account":
        "Total por cuenta",
    "Each row gets the total of its account (like a groupby + transform).":
        "Cada fila recibe el total de su cuenta (como un groupby + transform).",
    "Previous month's value":
        "Valor del mes anterior",
    "The example rows are not sorted by month: order_by sets the order within each group without moving the rows.":
        "Las filas del ejemplo no están ordenadas por mes: order_by define el orden dentro de cada grupo sin mover las filas de sitio.",
    "Monthly change":
        "Variación mensual",
    "2-month moving average":
        "Media móvil de 2 meses",
    "Rank within the account":
        "Ranking dentro de la cuenta",
    "Group functions: sum, mean, median, min, max, std, var, count, size, nunique, weighted_mean. Ordered: shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_sum / mean / min / max.":
        "Funciones de grupo: sum, mean, median, min, max, std, var, count, size, nunique, weighted_mean. De orden: shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_sum / mean / min / max.",
    # lag
    "Lag (previous value)":
        "Rezago (valor anterior)",
    "Brings the value from earlier periods within each group, following an order.":
        "Trae el valor de periodos anteriores dentro de cada grupo, según un orden.",
    "To compare with the previous month or build past-behaviour variables.":
        "Para comparar con el mes anterior o construir variables de comportamiento pasado.",
    "Previous month":
        "Mes anterior",
    "2 months ago":
        "Hace 2 meses",
    # lead
    "Lead (next value)":
        "Adelanto (valor siguiente)",
    "Brings the value from later periods within each group, following an order.":
        "Trae el valor de periodos posteriores dentro de cada grupo, según un orden.",
    "To build target variables: what will happen in the coming periods.":
        "Para construir variables objetivo: qué ocurrirá en los próximos periodos.",
    "Next month":
        "Mes siguiente",
    # cumulative_sum
    "Accumulate magnitudes":
        "Acumular magnitudes",
    "Running sum within each group following an order (or what is left to accumulate).":
        "Suma acumulada dentro de cada grupo siguiendo un orden (o lo que falta por acumular).",
    "For cumulative payments, cumulative losses or balances consolidated over time.":
        "Para pagos acumulados, pérdidas acumuladas o saldos consolidados en el tiempo.",
    "Cumulative payments":
        "Pagos acumulados",
    "What is left to pay":
        "Lo que queda por pagar",
    "direction='forward' accumulates from the row to the end.":
        "direction='forward' acumula desde la fila hasta el final.",
    # cumulative_flag
    "Cumulative indicator":
        "Indicador acumulado",
    "Marks with 1 the rows from which a condition has already happened (or the rows where it will happen within a horizon).":
        "Marca con 1 las filas a partir de las cuales una condición ya ocurrió (o las filas en las que ocurrirá dentro de un horizonte).",
    "For 'ever 90+ days past due' or for the target variable 'defaults in the next n months'.":
        "Para 'alguna vez en mora 90+' o para la variable objetivo 'incumple en los próximos n meses'.",
    "Ever 90+ days past due":
        "Alguna vez en mora 90+",
    "Defaults in the next 2 months":
        "Incumple en los próximos 2 meses",
    # date_diff
    "Difference between dates":
        "Diferencia entre fechas",
    "Time between two dates in calendar days, weeks, months or years.":
        "Tiempo entre dos fechas en días, semanas, meses o años calendario.",
    "For terms, ages or time to an event.":
        "Para plazos, antigüedad o tiempo hasta un evento.",
    "Days":
        "Días",
    "If either date is missing, the result is missing.":
        "Si falta alguna de las fechas, el resultado es faltante.",
    "Months":
        "Meses",
    # time_window_flag
    "Time window":
        "Ventana temporal",
    "Marks the rows whose date falls within a horizon relative to a reference date.":
        "Marca las filas cuya fecha cae dentro de un horizonte relativo a una fecha de referencia.",
    "For 'default within 12 months after the observation' and similar definitions.":
        "Para 'incumplimiento en los 12 meses posteriores a la observación' y definiciones similares.",
    "Default within 12 months":
        "Default en 12 meses",
    "By default the interval is (start, end]: after the reference and up to 12 months.":
        "Por defecto el intervalo es (inicio, fin]: después de la referencia y hasta 12 meses.",
    "Both endpoints":
        "Ambos extremos",
    # derive
    "Create variables with formulas":
        "Crear variables con fórmulas",
    "Creates or replaces columns from arithmetic, logical, mathematical or date expressions.":
        "Crea o reemplaza columnas a partir de expresiones aritméticas, lógicas, matemáticas o de fechas.",
    "For any calculated variable: EAD, expected loss, margins, indicators, etc.":
        "Para cualquier variable calculada: EAD, pérdida esperada, márgenes, indicadores, etc.",
    "EAD and expected loss":
        "EAD y pérdida esperada",
    "An expression may use the columns created before it in the same operation.":
        "Una expresión puede usar las columnas creadas antes en la misma operación.",
    "Logical indicator":
        "Indicador lógico",
    "Division by zero → missing":
        "División por cero → faltante",
    "Where ccf = 1 the divisor is 0 and the result is missing (zero_division='null').":
        "Donde ccf = 1 el divisor es 0 y el resultado es faltante (zero_division='null').",
    "Division by zero → error":
        "División por cero → error",
    # case_when
    "Conditional classification":
        "Clasificación condicional",
    "Assigns a value according to rules evaluated in order: the first one that matches wins.":
        "Asigna un valor según reglas evaluadas en orden: gana la primera que se cumple.",
    "To classify into risk levels, bands or business categories.":
        "Para clasificar en niveles de riesgo, tramos o categorías de negocio.",
    "Risk level":
        "Nivel de riesgo",
    "The loan with pd 0.40 matches both rules: the first one wins ('high').":
        "El préstamo con pd 0.40 cumple ambas reglas: gana la primera ('high').",
    "Value from another column":
        "Valor de otra columna",
    # flag
    "Indicator variable":
        "Variable indicadora",
    "Creates a column with 1 when the condition holds and 0 otherwise.":
        "Crea una columna con 1 cuando se cumple la condición y 0 en caso contrario.",
    "To mark default, segments or any business condition.":
        "Para marcar incumplimiento, segmentos o cualquier condición de negocio.",
    "90+ days past due":
        "Mora 90+",
    "Custom labels":
        "Etiquetas propias",
    # bin_values
    "Classify into intervals":
        "Clasificar en intervalos",
    "Assigns each numeric value to the interval it falls in, according to given edges.":
        "Asigna cada valor numérico al intervalo en que cae, según límites dados.",
    "For days-past-due, balance or score bands.":
        "Para tramos de mora, de saldo o de puntaje.",
    "Days-past-due bands":
        "Tramos de mora",
    "Intervals (a, b]: 30 falls in '0-30'. include_lowest includes 0.":
        "Intervalos (a, b]: 30 cae en '0-30'. include_lowest incluye el 0.",
    "No labels":
        "Sin etiquetas",
    # one_hot
    "Dummy variables (one-hot)":
        "Variables dummy (one-hot)",
    "Creates one 0/1 column per category of a variable.":
        "Crea una columna 0/1 por cada categoría de una variable.",
    "To use categorical variables in models that need numbers.":
        "Para usar variables categóricas en modelos que requieren números.",
    "Segment":
        "Segmento",
    "Prefix and drop the first":
        "Prefijo y sin la primera",
    "drop_first avoids collinearity in regressions.":
        "drop_first evita la colinealidad en regresiones.",
    # math_transform
    "Mathematical functions":
        "Funciones matemáticas",
    "Applies a function to a column: logarithm, square root, rounding, ceiling, floor, absolute value, exponential or power.":
        "Aplica una función a una columna: logaritmo, raíz, redondeo, techo, piso, valor absoluto, exponencial o potencia.",
    "To transform skewed variables, round results or compute powers.":
        "Para transformar variables asimétricas, redondear resultados o calcular potencias.",
    "Logarithm":
        "Logaritmo",
    "Round":
        "Redondear",
    "Banker's rounding (half-even): a trailing 5 goes to the nearest even digit, 0.15 → 0.2 and 0.05 → 0.0.":
        "Redondeo bancario (half-even): un 5 final va al par más cercano, 0.15 → 0.2 y 0.05 → 0.0.",
    "Power":
        "Potencia",
    # ratio
    "Ratios, rates and proportions":
        "Razones, tasas y proporciones",
    "Divides two magnitudes (columns or numbers) and optionally scales the result.":
        "Divide dos magnitudes (columnas o números) y opcionalmente escala el resultado.",
    "For payment rates, percentages or relative indicators.":
        "Para tasas de pago, porcentajes o indicadores relativos.",
    "Payment rate %":
        "Tasa de pago %",
    "Zero denominator":
        "Denominador cero",
    "Where payment = 0 the result is missing instead of infinity or an error.":
        "Donde payment = 0 el resultado queda faltante en vez de infinito o error.",
    # weighted_average
    "Computes sum(value × weight) / sum(weight), by group or keeping every row.":
        "Calcula sum(valor × peso) / sum(peso), por grupo o conservando todas las filas.",
    "For rates or average PD weighted by balance.":
        "Para tasas o PD promedio ponderadas por saldo.",
    "One row per segment":
        "Una fila por segmento",
    "Keep the rows":
        "Conservar las filas",
    "keep_rows=True adds the group average to every row.":
        "keep_rows=True añade el promedio del grupo a cada fila.",
    "Rows with a missing value or weight are left out.":
        "Las filas con valor o peso faltante no participan.",
    # discount_cashflow
    "Discount cash flows (present value)":
        "Descontar flujos (valor presente)",
    "Computes the present value: amount / (1 + rate) ^ periods (or with continuous compounding).":
        "Calcula el valor presente: monto / (1 + tasa) ^ periodos (o con capitalización continua).",
    "For recoveries, expected cash flows or comparisons over time.":
        "Para recuperaciones, flujos esperados o comparaciones en el tiempo.",
    "Rate per loan":
        "Tasa por préstamo",
    "Fixed 10 % rate":
        "Tasa fija 10 %",
    "Continuous":
        "Continua",
    "amount × e^(−rate × periods).":
        "monto × e^(−tasa × periodos).",
    "amount, rate and periods accept a column or a number.":
        "monto, tasa y periodos aceptan una columna o un número.",
    # apply_factor
    "Apply adjustment factors":
        "Aplicar factores de ajuste",
    "Multiplies (or divides) a magnitude by a fixed factor or by another column.":
        "Multiplica (o divide) una magnitud por un factor fijo o por otra columna.",
    "For CCF, penalty factors, currency conversion or regulatory adjustments.":
        "Para CCF, factores de penalización, conversión de moneda o ajustes regulatorios.",
    "EAD = balance × CCF":
        "EAD = saldo × CCF",
    "Fixed factor":
        "Factor fijo",
    "Divide":
        "Dividir",
    # clip_values
    "Limits and constraints":
        "Límites y restricciones",
    "Clips the values to a minimum and / or a maximum (fixed or from another column).":
        "Recorta los valores a un mínimo y / o un máximo (fijos o de otra columna).",
    "To apply regulatory floors (minimum PD), caps or bound extreme values.":
        "Para aplicar pisos regulatorios (PD mínima), topes o acotar valores extremos.",
    "PD between 3 % and 50 %":
        "PD entre 3 % y 50 %",
    "Floor only":
        "Solo piso",
    # validate
    "Validate quality rules":
        "Validar reglas de calidad",
    "Evaluates rules without changing the data: uniqueness, completeness, missing values, domains, ranges, formats, types, business rules, temporal order, monotonicity, calculation comparison and referential integrity.":
        "Evalúa reglas sin modificar los datos: unicidad, completitud, faltantes, dominios, rangos, formatos, tipos, reglas de negocio, orden temporal, monotonía, comparación de cálculos e integridad referencial.",
    "To document and measure the quality of the information before using it.":
        "Para documentar y cuantificar la calidad de la información antes de usarla.",
    "Indicator per row":
        "Indicador por fila",
    "mode='flag' adds one true / false column per rule: True = passes.":
        "mode='flag' añade una columna verdadero / falso por regla: True = cumple.",
    "Failing rows":
        "Filas que incumplen",
    "Summary per rule":
        "Resumen por regla",
    "Per rule: evaluated, failed, % and whether it passes. With 'output' the data does not change: the result is stored as a dataset with that name, which you can use later (join it, export it) or view in the validation tab.":
        "Por regla: evaluados, incumplen, % y si pasa. Con 'output' los datos no cambian: el resultado se guarda como un dataset con ese nombre y puedes usarlo después (cruzarlo, exportarlo) o verlo en la pestaña de validación.",
    "Referential integrity":
        "Integridad referencial",
    "Loans whose client does not exist in the master table.":
        "Préstamos cuyo cliente no existe en el maestro.",
    "Rule types: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential.":
        "Tipos de regla: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential.",
    "Every rule accepts 'name' (its name in the result) and 'max_failed_pct' (tolerance).":
        "Cada regla acepta 'name' (nombre en el resultado) y 'max_failed_pct' (tolerancia).",
    # reconcile
    "Reconcile with another source":
        "Conciliar con otra fuente",
    "Compares record by record with another source by keys: whether it is in both and whether the values match (with a tolerance).":
        "Compara registro a registro con otra fuente por llaves: si está en ambas y si los valores coinciden (con tolerancia).",
    "To reconcile the source system with the model, two cut-offs or two implementations.":
        "Para conciliar el sistema fuente con el modelo, dos cortes o dos implementaciones.",
    "Detail":
        "Detalle",
    "One row per key with both values, whether they match and the difference.":
        "Una fila por llave con ambos valores, si coinciden y la diferencia.",
    "Mismatches only":
        "Solo discrepancias",
    "Summary with tolerance":
        "Resumen con tolerancia",
    "Differences of up to 5 count as equal. With 'output' the data does not change: the result is stored as a dataset with that name, which you can use later (join it, export it) or view in the validation tab.":
        "Diferencias de hasta 5 se consideran iguales. Con 'output' los datos no cambian: el resultado se guarda como un dataset con ese nombre y puedes usarlo después (cruzarlo, exportarlo) o verlo en la pestaña de validación.",
    # ----------------------------------------------------------------------
    # Coverage catalog
    # ----------------------------------------------------------------------
    "Data import":
        "Importación de datos",
    "Bring in information from external sources or stored files.":
        "Incorporar información procedente de fuentes externas o archivos almacenados.",
    "CSV, TSV, Excel, JSON/NDJSON, Parquet and pickle (only with trust_pickle=True).":
        "CSV, TSV, Excel, JSON/NDJSON, Parquet y pickle (solo con trust_pickle=True).",
    "Data export":
        "Exportación de datos",
    "Store or transfer results for later use.":
        "Almacenar o transferir resultados para su utilización posterior.",
    "CSV, Excel, JSON, Parquet and clipboard; the pipeline and the code are exported too.":
        "CSV, Excel, JSON, Parquet y portapapeles; el pipeline y el código también se exportan.",
    "Variable selection":
        "Selección de variables",
    "Keep the variables a given process needs.":
        "Conservar las variables necesarias para un procesamiento determinado.",
    "Observation filtering":
        "Filtrado de observaciones",
    "Select the records that meet defined criteria.":
        "Seleccionar registros que cumplen criterios definidos.",
    "Missing value treatment":
        "Tratamiento de valores faltantes",
    "Identify, replace or exclude missing values according to set rules.":
        "Identificar, sustituir o excluir valores faltantes según reglas establecidas.",
    "Duplicate removal":
        "Eliminación de duplicados",
    "Avoid unwanted repetition of observations.":
        "Evitar la repetición no deseada de observaciones.",
    "Text normalization":
        "Normalización de texto",
    "Make text strings uniform by removing formatting differences.":
        "Homogeneizar cadenas de texto eliminando diferencias de formato.",
    "Value replacement":
        "Sustitución de valores",
    "Replace specific values according to defined rules.":
        "Reemplazar valores específicos de acuerdo con reglas definidas.",
    "Data type conversion":
        "Conversión de tipos de datos",
    "Make sure variables have suitable formats for processing.":
        "Garantizar que las variables tengan formatos adecuados para su procesamiento.",
    "Date and period transformation":
        "Transformación de fechas y periodos",
    "Make time representations uniform and extract date components.":
        "Homogeneizar las representaciones temporales y obtener componentes de fechas.",
    "Identifier harmonization":
        "Homologación de identificadores",
    "Establish consistent identifiers across information sources.":
        "Establecer identificadores consistentes entre diferentes fuentes de información.",
    "Variable renaming":
        "Renombramiento de variables",
    "Standardize variable naming.":
        "Estandarizar la nomenclatura de las variables.",
    "Data reorganization":
        "Reorganización de datos",
    "Change the structure, indexes or layout of the data.":
        "Modificar la estructura, los índices o la disposición de los datos.",
    "Observation sorting":
        "Ordenamiento de observaciones",
    "Order records according to defined criteria.":
        "Organizar registros según criterios definidos.",
    "Dataset concatenation":
        "Concatenación de conjuntos de datos",
    "Consolidate information by stacking vertically or horizontally.":
        "Consolidar información mediante la unión vertical u horizontal.",
    "Dataset joins":
        "Cruce de conjuntos de datos",
    "Bring in information from other sources through matching keys.":
        "Incorporar información de diferentes fuentes mediante llaves de correspondencia.",
    "Generate every possible combination of observations.":
        "Generar todas las combinaciones posibles entre observaciones.",
    "Observation grouping":
        "Agrupación de observaciones",
    "Organize records into sets defined by shared characteristics.":
        "Organizar registros en conjuntos definidos por características comunes.",
    "Aggregate statistics":
        "Cálculo de estadísticas agregadas",
    "Obtain representative statistics of sets of observations.":
        "Obtener estadísticas representativas de conjuntos de observaciones.",
    "Frequencies and cardinality":
        "Cálculo de frecuencias y cardinalidad",
    "Count observations, occurrences and distinct values.":
        "Cuantificar observaciones, ocurrencias y valores distintos.",
    "Within-group transformations":
        "Transformaciones dentro de grupos",
    "Compute values per group while keeping the original granularity.":
        "Calcular valores por grupo conservando la granularidad original.",
    "Lags and leads":
        "Generación de rezagos y adelantos",
    "Obtain the values of earlier or later periods.":
        "Obtener valores correspondientes a periodos anteriores o posteriores.",
    "Time differences":
        "Cálculo de diferencias temporales",
    "Determine the time elapsed between events or observations.":
        "Determinar el tiempo transcurrido entre eventos u observaciones.",
    "Time windows":
        "Construcción de ventanas temporales",
    "Delimit observations by defined time horizons.":
        "Delimitar observaciones según horizontes temporales definidos.",
    "Cumulative indicators":
        "Construcción de indicadores acumulados",
    "Represent events or conditions accumulated within defined horizons.":
        "Representar eventos o condiciones acumulados dentro de horizontes definidos.",
    "Derived variables":
        "Construcción de variables derivadas",
    "Create new variables from existing information.":
        "Generar nuevas variables a partir de información existente.",
    "Variable recoding":
        "Recodificación de variables",
    "Turn original values into new representations or categories.":
        "Transformar valores originales en nuevas representaciones o categorías.",
    "Assign categories or values by logical rules, intervals or priorities.":
        "Asignar categorías o valores según reglas lógicas, intervalos o prioridades.",
    "Indicator variables":
        "Creación de variables indicadoras",
    "Represent categories or conditions with binary indicators.":
        "Representar categorías o condiciones mediante indicadores binarios.",
    "Applying mathematical functions":
        "Aplicación de funciones matemáticas",
    "Apply mathematical transformations to numeric variables.":
        "Ejecutar transformaciones matemáticas sobre variables numéricas.",
    "Calculating ratios, rates and proportions":
        "Cálculo de razones, tasas y proporciones",
    "Express relative relationships between magnitudes.":
        "Expresar relaciones relativas entre magnitudes.",
    "Weighted averages":
        "Cálculo de promedios ponderados",
    "Obtain mean values that account for the relative weight of observations.":
        "Obtener valores medios considerando la importancia relativa de las observaciones.",
    "Cash flow discounting":
        "Descuento de flujos financieros",
    "Express future cash flows in present value terms.":
        "Expresar flujos futuros en términos de valor presente.",
    "Adjustment factors":
        "Aplicación de factores de ajuste",
    "Modify magnitudes with correction or penalty factors.":
        "Modificar magnitudes mediante factores de corrección o penalización.",
    "Cumulative magnitudes":
        "Acumulación de magnitudes",
    "Accumulate values across observations or periods.":
        "Consolidar valores a través de observaciones o periodos.",
    "Applying limits and constraints":
        "Aplicación de límites y restricciones",
    "Restrict values or results to defined thresholds.":
        "Restringir valores o resultados según umbrales definidos.",
    "Result comparison":
        "Comparación de resultados",
    "Identify differences between values, calculations or implementations.":
        "Identificar diferencias entre valores, cálculos o implementaciones.",
    "Record reconciliation":
        "Conciliación de registros",
    "Check that observations correspond across information sources.":
        "Verificar la correspondencia de observaciones entre fuentes de información.",
    "Discrepancy measurement":
        "Cuantificación de discrepancias",
    "Measure the frequency and size of the differences found.":
        "Medir la frecuencia y magnitud de diferencias identificadas.",
    "Uniqueness check":
        "Verificación de unicidad",
    "Check that keys identify records uniquely.":
        "Comprobar que las llaves identifican registros de manera única.",
    "Referential integrity check":
        "Verificación de integridad referencial",
    "Check that identifiers have a valid match across sources.":
        "Comprobar que los identificadores tienen correspondencia válida entre fuentes.",
    "Domain and format validation":
        "Validación de dominios y formatos",
    "Check that the data meets the allowed types, ranges and values.":
        "Comprobar que los datos cumplen los tipos, rangos y valores permitidos.",
    "The 'regex' rule checks formats in pandas, polars and R; SQL Server 2019 has no regex.":
        "El tipo 'regex' valida formatos en pandas, polars y R; SQL Server 2019 no tiene regex.",
    "Temporal consistency validation":
        "Validación de consistencia temporal",
    "Check the chronological consistency of observations and events.":
        "Verificar la coherencia cronológica de observaciones y eventos.",
    "Completeness assessment":
        "Evaluación de completitud",
    "Measure the availability of required information.":
        "Medir la disponibilidad de información requerida.",
    # ----------------------------------------------------------------------
    # Expression functions
    # ----------------------------------------------------------------------
    "Absolute value":
        "Valor absoluto",
    "Round up":
        "Redondeo hacia arriba",
    "Round down":
        "Redondeo hacia abajo",
    "Round to n decimals (half to even, like numpy)":
        "Redondeo a n decimales (mitad al par, como numpy)",
    "Square root (null if the argument is negative)":
        "Raíz cuadrada (nulo si el argumento es negativo)",
    "Exponential":
        "Exponencial",
    "Natural logarithm (null if the argument is <= 0)":
        "Logaritmo natural (nulo si el argumento es <= 0)",
    "Base-10 logarithm (null if the argument is <= 0)":
        "Logaritmo en base 10 (nulo si el argumento es <= 0)",
    "Power: power(x, y) = x ** y":
        "Potencia power(x, y) = x ** y",
    "Row-wise minimum ignoring nulls":
        "Mínimo por fila ignorando nulos",
    "Row-wise maximum ignoring nulls":
        "Máximo por fila ignorando nulos",
    "Limit x to the interval [lo, hi]; use None to skip a limit":
        "Limita x al intervalo [lo, hi]; usar None para omitir un límite",
    "First non-null value":
        "Primer valor no nulo",
    "Missing value (null or NaN)":
        "Valor faltante (nulo o NaN)",
    "Value present":
        "Valor presente",
    "if_else(condition, if_true, if_false)":
        "if_else(condición, si_verdadero, si_falso)",
    "Membership in a list: isin(x, [a, b])":
        "Pertenencia a una lista: isin(x, [a, b])",
    "lo <= x <= hi (both endpoints included)":
        "lo <= x <= hi (ambos extremos incluidos)",
    "Lowercase":
        "Minúsculas",
    "Uppercase":
        "Mayúsculas",
    "Text length":
        "Longitud del texto",
    "Contains the literal text (case-sensitive)":
        "Contiene el texto literal (sensible a mayúsculas)",
    "Starts with the text":
        "Empieza por el texto",
    "Ends with the text":
        "Termina en el texto",
    "Matches the regular expression (search)":
        "Coincide con la expresión regular (búsqueda)",
    "Concatenate texts (null if any is null)":
        "Concatena textos (nulo si alguno es nulo)",
    "Month (1-12)":
        "Mes (1-12)",
    "Day of the month":
        "Día del mes",
    "Quarter (1-4)":
        "Trimestre (1-4)",
    "Add n days (n an integer literal)":
        "Suma n días (n entero literal)",
    "Add n calendar months, clamping to month end (n an integer literal)":
        "Suma n meses calendario, recortando a fin de mes (n entero literal)",
    "Last day of the month (no time)":
        "Último día del mes (sin hora)",
    "First day of the month (no time)":
        "Primer día del mes (sin hora)",
    "Days between two dates: days_between(start, end), ignoring time":
        "Días entre dos fechas: days_between(inicio, fin), sin horas",
    "Calendar month difference: (year2-year1)*12 + (month2-month1)":
        "Diferencia de meses calendario: (año2-año1)*12 + (mes2-mes1)",
    "Date as text with a strftime format: format_date(x, \"%Y-%m\")":
        "Fecha como texto con formato strftime: format_date(x, \"%Y-%m\")",
    # ----------------------------------------------------------------------
    # Expression functions (parser)
    # ----------------------------------------------------------------------
    "Column reference by name: col(\"Name with spaces\")":
        "Referencia a columna por nombre: col(\"Nombre con espacios\")",
    "Date literal: date(\"2024-01-31\") or date(\"2024-01-31 10:30:00\")":
        "Fecha literal: date(\"2024-01-31\") o date(\"2024-01-31 10:30:00\")",
    # ----------------------------------------------------------------------
    # What changed (guides.FrameDiff.summary) and parameter tables
    # ----------------------------------------------------------------------
    "Result with a different structure: {rows} rows × {cols} columns.":
        "Resultado con otra estructura: {rows} filas × {cols} columnas.",
    "Renamed columns: {names}":
        "Columnas renombradas: {names}",
    "New columns: {names}":
        "Columnas nuevas: {names}",
    "Removed columns: {names}":
        "Columnas eliminadas: {names}",
    "Columns in a different order.":
        "Columnas en otro orden.",
    "Rows and values changed at once: {before} → {after} rows.":
        "Cambiaron filas y valores a la vez: {before} → {after} filas.",
    "Rows removed: {n}":
        "Filas eliminadas: {n}",
    "(red in the input)":
        "(en rojo en la entrada)",
    "New rows: {n}":
        "Filas nuevas: {n}",
    "(green in the result)":
        "(en verde en el resultado)",
    "The same rows, in a different order.":
        "Las mismas filas, en otro orden.",
    "Values changed: {n}":
        "Valores modificados: {n}",
    "(yellow)":
        "(en amarillo)",
    "No changes in the data.":
        "Sin cambios en los datos.",
    "required":
        "obligatorio",
    # Same text in both languages (technical notation)
    "[{'column', 'func', 'alias', 'weight'}]; func: count, size, nunique, sum, mean, median, min, max, std, var, first, last, n_null, pct_null, pct_rows, weighted_mean":
        "[{'column', 'func', 'alias', 'weight'}]; func: count, size, nunique, sum, mean, median, min, max, std, var, first, last, n_null, pct_null, pct_rows, weighted_mean",
    "dataset (alias)":
        "dataset (alias)",
    "datasets (alias)":
        "datasets (alias)",
    "pd → prob_default":
        "pd → prob_default",
    "options":
        "opciones",
    # edit_cells
    "Changes [{row, column, old, new}]: row is a 0-based position, old the value the cell must hold, new the value to write (null empties the cell)":
        "Cambios [{row, column, old, new}]: row es la posición (desde 0), old el valor que debe tener la celda, new el valor a escribir (null vacía la celda)",
    "Edit cells by hand":
        "Editar celdas a mano",
    "Writes new values in individual cells. Each change remembers the row position, the column and the value it replaces; if the cell no longer holds that value when the step runs again, the step stops instead of changing the wrong cell.":
        "Escribe valores nuevos en celdas concretas. Cada cambio recuerda la posición de la fila, la columna y el valor que reemplaza; si al volver a ejecutar el paso la celda ya no tiene ese valor, el paso se detiene en lugar de cambiar la celda equivocada.",
    "For one-off corrections that no rule describes: a typo, a missing value you know, a wrong code.":
        "Para correcciones puntuales que ninguna regla describe: una errata, un faltante cuyo valor conoces, un código equivocado.",
    "Fill a missing balance":
        "Completar un saldo faltante",
    "Row 2 (counting from 0) had no balance; old = null records that it was empty.":
        "La fila 2 (contando desde 0) no tenía saldo; old = null registra que estaba vacía.",
    "Fix a segment and a status":
        "Corregir un segmento y un estado",
    "The value changed":
        "El valor cambió",
    "The cell holds 1000.0, not 999.0: the step stops so the wrong value is never overwritten.":
        "La celda contiene 1000.0, no 999.0: el paso se detiene para no sobrescribir nunca un valor equivocado.",
    "Rows are positions in the data the step receives: if an earlier step removes or sorts rows, the check on the old value stops the step.":
        "Las filas son posiciones en los datos que recibe el paso: si un paso anterior elimina u ordena filas, la comprobación del valor anterior detiene el paso.",
    "Prefer a rule (replace_values, handle_missing) when the same correction applies to many rows.":
        "Prefiere una regla (replace_values, handle_missing) cuando la misma corrección se aplica a muchas filas.",
}
