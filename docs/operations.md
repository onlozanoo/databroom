# Referencia de operaciones

Documento generado con `python tools/gen_docs.py` a partir del registro de operaciones
(`databroom/core/registry.py`). Todas las operaciones están disponibles en la API
(`broom.<operación>(...)` o `broom.apply("<operación>", ...)`), en el CLI
(`databroom clean datos.csv --step '<operación>={...}'`), en la GUI (panel *Catálogo de
operaciones*) y en los pipelines JSON (`{"function": ..., "kwargs": {...}}`).

- **base**: operación con implementación propia en pandas y polars.
- **preset**: configuración predefinida que se expande en operaciones base
  (misma ejecución y mismo código generado que esas operaciones).
- **original**: operaciones de versiones anteriores (identificadores y parámetros sin cambios).
- Parámetros con `*` son obligatorios. `output` (cuando existe) guarda el resultado como
  dataset con nombre y deja los datos actuales sin cambios.

## Índice

- **Selección**: [`drop_columns`](#drop_columns), [`filter_rows`](#filter_rows), [`keep_columns`](#keep_columns), [`select_columns`](#select_columns)
- **Limpieza**: [`clean_all`](#clean_all), [`clean_rows`](#clean_rows), [`drop_duplicates`](#drop_duplicates), [`handle_missing`](#handle_missing), [`normalize_values`](#normalize_values), [`remove_empty_cols`](#remove_empty_cols), [`remove_empty_rows`](#remove_empty_rows), [`replace_values`](#replace_values), [`standardize_values`](#standardize_values), [`transform_text`](#transform_text)
- **Estandarización**: [`cast_types`](#cast_types), [`date_transform`](#date_transform), [`normalize_keys`](#normalize_keys)
- **Estructuración**: [`add_row_index`](#add_row_index), [`clean_columns`](#clean_columns), [`normalize_column_names`](#normalize_column_names), [`promote_headers`](#promote_headers), [`remove_n_rows`](#remove_n_rows), [`rename_column`](#rename_column), [`rename_columns`](#rename_columns), [`reorder_columns`](#reorder_columns), [`sort_rows`](#sort_rows), [`standardize_column_names`](#standardize_column_names)
- **Integración**: [`concat`](#concat), [`join`](#join)
- **Agregación**: [`aggregate`](#aggregate), [`value_counts`](#value_counts)
- **Series temporales**: [`window`](#window), [`cumulative_flag`](#cumulative_flag), [`date_diff`](#date_diff), [`lag`](#lag), [`lead`](#lead), [`time_window_flag`](#time_window_flag)
- **Transformación**: [`derive`](#derive), [`one_hot`](#one_hot), [`apply_factor`](#apply_factor), [`bin_values`](#bin_values), [`case_when`](#case_when), [`clip_values`](#clip_values), [`cumulative_sum`](#cumulative_sum), [`discount_cashflow`](#discount_cashflow), [`flag`](#flag), [`math_transform`](#math_transform), [`ratio`](#ratio), [`weighted_average`](#weighted_average)
- **Validación**: [`reconcile`](#reconcile), [`validate`](#validate)

## Selección

### drop_columns

*original · transform*

Drop the specified columns.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |

### filter_rows

*base · transform*

Keep (or drop) the observations that satisfy a condition. Missing values never satisfy it.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `where`* | condition | — | Condición: expresión ('edad >= 18 and region in ["N", "S"]') o DSL |
| `keep` | bool | `true` | True: conservar las filas que cumplen; False: eliminarlas |

```python
broom.filter_rows(where="amount > 0 and status in ['A', 'B']")
```

```bash
databroom clean datos.csv --step 'filter_rows={"where": "amount > 0 and status in ['A', 'B']"}' -o salida.csv
```

### keep_columns

*original · transform*

Keep only the specified columns in the provided order.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |

### select_columns

*base · transform*

Select variables by name, type category or name pattern (keep or drop them).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns` | columns | `null` | Columnas explícitas (en este orden) |
| `dtypes` | list | `null` | Categorías de tipo: numeric, integer, float, text, boolean, datetime, category |
| `pattern` | str | `null` | Expresión regular sobre el nombre de la columna |
| `mode` | choice (keep, drop) | `"keep"` | keep: conservar solo la selección; drop: eliminarla |

```python
broom.select_columns(dtypes=['numeric'], mode='keep')
```

```bash
databroom clean datos.csv --step 'select_columns={"dtypes": ["numeric"], "mode": "keep"}' -o salida.csv
```

## Limpieza

### clean_all

*original · transform*

Ultimate cleaning function - applies both column and row cleaning with all defaults.

### clean_rows

*original · transform*

Comprehensive row cleaning with all operations enabled by default.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `remove_empty` | bool | `true` |  |
| `clean_text` | bool | `true` |  |
| `remove_accents` | bool | `true` |  |
| `snakecase` | bool | `true` |  |

### drop_duplicates

*base · transform* · sensible al orden

Remove repeated observations; the remaining rows keep their original order.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `subset` | columns | `null` | Columnas que definen un duplicado (todas si se omite) |
| `keep` | choice (first, last, none) | `"first"` | first / last: conservar una aparición; none: eliminar todas las repetidas |
| `order_by` | columns | `null` | Orden que define la primera / última aparición |

```python
broom.drop_duplicates(subset=['customer_id'], keep='last', order_by=['date'])
```

```bash
databroom clean datos.csv --step 'drop_duplicates={"subset": ["customer_id"], "keep": "last", "order_by": ["date"]}' -o salida.csv
```

### handle_missing

*base · transform* · sensible al orden

Identify, impute or exclude missing values (null and NaN).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `strategy`* | choice (drop_any, drop_all, value, mean, median, mode, ffill, bfill) | — | drop_any / drop_all: excluir filas; value / mean / median / mode / ffill / bfill: imputar |
| `columns` | columns | `null` | Columnas a tratar (todas si se omite) |
| `value` | any | `null` | Valor de reemplazo (strategy='value') |
| `group_by` | columns | `null` | Calcular mean/median/mode o rellenar dentro de grupos |
| `order_by` | columns | `null` | Orden para ffill / bfill (el orden de salida no cambia) |
| `add_indicator` | bool | `false` | Añadir columnas <col>_missing antes de imputar |
| `indicator_suffix` | str | `"_missing"` |  |

```python
broom.handle_missing(strategy='median', columns=['income'], group_by=['segment'])
```

```bash
databroom clean datos.csv --step 'handle_missing={"strategy": "median", "columns": ["income"], "group_by": ["segment"]}' -o salida.csv
```

### normalize_values

*original · transform*

Legacy function - Use clean_rows() instead.

### remove_empty_cols

*original · transform*

Remove empty columns from a DataFrame based on a threshold of non-null values.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `threshold` | float | `0.9` |  |

### remove_empty_rows

*original · transform*

Remove rows that are empty based on a threshold of non-null values.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `threshold` | float | `0.9` |  |

### replace_values

*base · transform*

Substitute or recode values (replace / map semantics).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |
| `mapping`* | any | — | {viejo: nuevo} o lista de pares [[viejo, nuevo], ...] |
| `match` | choice (exact, substring, regex) | `"exact"` | exact: valores completos; substring / regex: reemplazo dentro del texto |
| `unmapped` | choice (keep, null, default) | `"keep"` | Valores sin correspondencia: conservar (replace), nulo (map) o 'default' |
| `default` | any | `null` |  |

```python
broom.replace_values(columns=['status'], mapping={'A': 'Activo', 'I': 'Inactivo'}, unmapped='default', default='Otro')
```

```bash
databroom clean datos.csv --step 'replace_values={"columns": ["status"], "mapping": {"A": "Activo", "I": "Inactivo"}, "unmapped": "default", "default": "Otro"}' -o salida.csv
```

### standardize_values

*original · transform*

Legacy function - Use clean_rows() instead. ``columns`` limits the text cleaning to those columns.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns` | columns | `null` |  |

### transform_text

*base · transform*

Normalize text values (trim, case, accents, spaces, replacements, zero padding).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — | Columnas de texto |
| `steps`* | list | — | Pasos en orden: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n} |

```python
broom.transform_text(columns=['name'], steps=['strip', 'collapse_spaces', 'upper'])
```

```bash
databroom clean datos.csv --step 'transform_text={"columns": ["name"], "steps": ["strip", "collapse_spaces", "upper"]}' -o salida.csv
```

## Estandarización

### cast_types

*base · transform*

Convert columns to int, float, str, bool, date, datetime or category.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `types`* | mapping | — | {columna: tipo}; tipos: int, float, str, bool, date, datetime, category |
| `errors` | choice (raise, coerce) | `"raise"` | raise: error si algún valor no se puede convertir; coerce: convertirlo en faltante |
| `formats` | mapping | `null` | {columna: formato strftime} para textos con fechas (por defecto ISO 8601) |

```python
broom.cast_types(types={'amount': 'float', 'date': 'date'}, errors='coerce')
```

```bash
databroom clean datos.csv --step 'cast_types={"types": {"amount": "float", "date": "date"}, "errors": "coerce"}' -o salida.csv
```

### date_transform

*preset · transform*

Date and period transformations: components, text format, month end/start, shifts, differences

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `operation`* | choice (part, format, month_end, month_start, add, diff) | — |  |
| `part` | choice (year, month, day, quarter) | `null` |  |
| `fmt` | str | `null` | Formato strftime para operation='format' (%Y %m %d %H %M %S %y %b %B) |
| `n` | int | `null` | Cantidad para operation='add' (puede ser negativa) |
| `unit` | choice (days, weeks, months, years) | `"days"` |  |
| `other` | column | `null` | Fecha final para operation='diff' |
| `alias` | new_column | `null` | Columna resultado (por defecto reemplaza la columna; part crea <col>_<part>) |

Se expande en: `derive`.

```python
broom.date_transform(column='date', operation='month_end', alias='period_end')
```

```bash
databroom clean datos.csv --step 'date_transform={"column": "date", "operation": "month_end", "alias": "period_end"}' -o salida.csv
```

### normalize_keys

*preset · transform*

Homologate identifiers: text type, trimmed, same case, without accents / separators, zero padded

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |
| `case` | choice (upper, lower, keep) | `"upper"` |  |
| `strip` | bool | `true` |  |
| `remove_accents` | bool | `true` |  |
| `remove` | str | `null` | Regex de caracteres a eliminar, p. ej. '[^A-Za-z0-9]' |
| `zfill` | int | `null` | Rellenar con ceros a la izquierda hasta n caracteres |
| `to_text` | bool | `true` | Convertir primero a texto (p. ej. llaves numéricas) |

Se expande en: `cast_types`, `transform_text`.

```python
broom.normalize_keys(columns=['customer_id'], remove='[^A-Za-z0-9]', zfill=10)
```

```bash
databroom clean datos.csv --step 'normalize_keys={"columns": ["customer_id"], "remove": "[^A-Za-z0-9]", "zfill": 10}' -o salida.csv
```

## Estructuración

### add_row_index

*base · transform* · sensible al orden

Add a sequential row number as the first column (the reset_index equivalent).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `name` | new_column | `"row_id"` |  |
| `offset` | int | `0` |  |

```python
broom.add_row_index(name='row_id', offset=1)
```

```bash
databroom clean datos.csv --step 'add_row_index={"name": "row_id", "offset": 1}' -o salida.csv
```

### clean_columns

*original · transform*

Comprehensive column cleaning with all operations enabled by default.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `remove_empty` | bool | `true` |  |
| `empty_threshold` | float | `0.9` |  |
| `snake_case` | bool | `true` |  |
| `remove_accents` | bool | `true` |  |

### normalize_column_names

*original · transform*

Legacy function - Use clean_columns() instead.

### promote_headers

*original · transform*

Promote a specific row to become the column headers.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `row_index` | int | `0` |  |
| `drop_promoted_row` | bool | `true` |  |

### remove_n_rows

*original · transform*

Remove the first or last n rows.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `n`* | int | — |  |
| `last` | bool | `false` |  |

### rename_column

*original · transform*

Rename a column while validating the existing and target names.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `old`* | str | — |  |
| `new`* | str | — |  |

### rename_columns

*base · transform*

Rename several variables at once (the resulting names must be unique).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `mapping`* | mapping | — | {nombre_actual: nombre_nuevo} |

```python
broom.rename_columns(mapping={'Cust ID': 'customer_id', 'Amt': 'amount'})
```

```bash
databroom clean datos.csv --step 'rename_columns={"mapping": {"Cust ID": "customer_id", "Amt": "amount"}}' -o salida.csv
```

### reorder_columns

*original · transform*

Reorder columns, keeping unspecified columns appended in their original order.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |

### sort_rows

*base · transform*

Sort observations (stable: ties keep their previous order).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `by`* | columns | — | Columnas de ordenamiento, en orden de prioridad |
| `descending` | any | `false` | true/false o una lista por columna |
| `nulls_last` | bool | `true` |  |

```python
broom.sort_rows(by=['customer_id', 'date'], descending=[False, True])
```

```bash
databroom clean datos.csv --step 'sort_rows={"by": ["customer_id", "date"], "descending": [false, true]}' -o salida.csv
```

### standardize_column_names

*original · transform*

Legacy function - Use clean_columns() instead.

## Integración

### concat

*base · integration*

Stack datasets vertically (rows) or horizontally (columns).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `others`* | datasets | — | Alias de los datasets a unir, en orden |
| `how` | choice (vertical, horizontal) | `"vertical"` |  |
| `align` | choice (strict, union) | `"strict"` | strict: mismas columnas; union: columnas faltantes como valores faltantes |
| `source_column` | new_column | `null` | Columna con el origen de cada fila ('main' o el alias) |

```python
broom.concat(others=['sales_2024'], align='union', source_column='source')
```

```bash
databroom clean datos.csv --step 'concat={"others": ["sales_2024"], "align": "union", "source_column": "source"}' -o salida.csv
```

### join

*base · integration*

Join with another dataset by keys (missing keys never match); cross join = cartesian product.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `other`* | dataset | — | Alias del dataset con el que se cruza |
| `on` | columns | `null` | Llaves con el mismo nombre en ambos |
| `left_on` | columns | `null` | Llaves del dataset actual |
| `right_on` | columns | `null` | Llaves del otro dataset |
| `how` | choice (inner, left, right, outer, cross, semi, anti) | `"left"` | inner, left, right, outer, cross (producto cartesiano), semi, anti |
| `validate` | choice (1:1, 1:m, m:1, m:m) | `"m:m"` | Cardinalidad esperada: 1:1, 1:m, m:1 o m:m (error si no se cumple) |
| `suffix` | str | `"_right"` | Sufijo para columnas repetidas del otro dataset |
| `max_rows` | int | `10000000` | Aborta si el resultado superaría estas filas (protege de cruces explosivos) |
| `indicator` | new_column | `null` | Columna con both / left_only / right_only |

```python
broom.join(other='clients', on=['client_id'], how='left', validate='m:1')
```

```bash
databroom clean datos.csv --step 'join={"other": "clients", "on": ["client_id"], "how": "left", "validate": "m:1"}' -o salida.csv
```

## Agregación

### aggregate

*base · transform*

Group observations and compute aggregated statistics (one row per group, first-appearance order).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `aggs`* | list | — | [{'column', 'func', 'alias', 'weight'}]; func: count, size, nunique, sum, mean, median, min, max, std, var, first, last, n_null, pct_null, pct_rows, weighted_mean |
| `group_by` | columns | `null` | Variables de agrupación (sin ellas: una sola fila) |
| `sort_by` | list | `null` | Ordenar el resultado por estas columnas de salida |
| `descending` | bool | `false` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.aggregate(group_by=['segment'], aggs=[{'column': 'balance', 'func': 'sum'}, {'column': 'client_id', 'func': 'nunique'}, {'column': 'pd', 'func': 'weighted_mean', 'weight': 'balance'}])
```

```bash
databroom clean datos.csv --step 'aggregate={"group_by": ["segment"], "aggs": [{"column": "balance", "func": "sum"}, {"column": "client_id", "func": "nunique"}, {"column": "pd", "func": "weighted_mean", "weight": "balance"}]}' -o salida.csv
```

### value_counts

*preset · transform*

Frequencies of the values (or combinations) of columns, optionally as percentages

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |
| `normalize` | bool | `false` | Añadir la columna 'percent' |
| `sort` | bool | `true` | Ordenar de mayor a menor frecuencia |
| `count_name` | new_column | `"count"` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

Se expande en: `aggregate`.

```python
broom.value_counts(columns=['segment'], normalize=True, output='segment_freq')
```

```bash
databroom clean datos.csv --step 'value_counts={"columns": ["segment"], "normalize": true, "output": "segment_freq"}' -o salida.csv
```

## Series temporales

### window

*base · transform* · sensible al orden

Values computed within groups keeping every row: group statistics, lags/leads, cumulative and rolling.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `func`* | choice (sum, mean, median, min, max, std, var, count, size, nunique, weighted_mean, shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_sum, rolling_mean, rolling_min, rolling_max) | — | Estadístico por grupo (sum, mean, ... conservando filas) o función ordenada (shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_*) |
| `alias` | new_column | `null` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` | Orden dentro de cada grupo (estable, nulos al final) |
| `periods` | int | `1` | Desplazamiento para shift / diff / pct_change (negativo = adelanto) |
| `size` | int | `null` | Tamaño de la ventana para rolling_* (filas) |
| `min_periods` | int | `null` | Observaciones mínimas en la ventana |
| `direction` | choice (backward, forward) | `"backward"` | backward: hacia atrás (pasado); forward: hacia adelante (futuro) |
| `rank_method` | choice (min, max, dense, first, average) | `"min"` |  |
| `descending` | bool | `false` | Orden descendente para rank |
| `weight` | column | `null` | Ponderador para weighted_mean |

```python
broom.window(column='balance', func='shift', group_by=['account'], order_by=['month'], alias='prev')
```

```bash
databroom clean datos.csv --step 'window={"column": "balance", "func": "shift", "group_by": ["account"], "order_by": ["month"], "alias": "prev"}' -o salida.csv
```

### cumulative_flag

*preset · transform* · sensible al orden

Cumulative indicator: 1 once a condition has happened (or will happen) within a horizon

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `where`* | condition | — |  |
| `alias`* | new_column | — |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `direction` | choice (backward, forward) | `"backward"` | backward: ya ocurrió hasta esta fila; forward: ocurrirá desde esta fila |
| `size` | int | `null` | Horizonte en filas (sin límite si se omite) |

Se expande en: `derive`, `window`, `select_columns`.

```python
broom.cumulative_flag(where='days_past_due >= 90', alias='bad_next_12', group_by=['account'], order_by=['month'], direction='forward', size=12)
```

```bash
databroom clean datos.csv --step 'cumulative_flag={"where": "days_past_due >= 90", "alias": "bad_next_12", "group_by": ["account"], "order_by": ["month"], "direction": "forward", "size": 12}' -o salida.csv
```

### date_diff

*preset · transform*

Time elapsed between two dates in days, weeks, calendar months or years

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `start`* | column | — |  |
| `end`* | column | — |  |
| `alias`* | new_column | — |  |
| `unit` | choice (days, weeks, months, years) | `"days"` |  |

Se expande en: `derive`.

```python
broom.date_diff(start='open_date', end='default_date', alias='months_to_default', unit='months')
```

```bash
databroom clean datos.csv --step 'date_diff={"start": "open_date", "end": "default_date", "alias": "months_to_default", "unit": "months"}' -o salida.csv
```

### lag

*preset · transform* · sensible al orden

Previous value (lag) within groups following an order

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `periods` | int | `1` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |

Se expande en: `window`.

```python
broom.lag(column='balance', group_by=['account'], order_by=['month'])
```

```bash
databroom clean datos.csv --step 'lag={"column": "balance", "group_by": ["account"], "order_by": ["month"]}' -o salida.csv
```

### lead

*preset · transform* · sensible al orden

Next value (lead) within groups following an order

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `periods` | int | `1` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |

Se expande en: `window`.

```python
broom.lead(column='status', group_by=['account'], order_by=['month'], periods=12)
```

```bash
databroom clean datos.csv --step 'lead={"column": "status", "group_by": ["account"], "order_by": ["month"], "periods": 12}' -o salida.csv
```

### time_window_flag

*preset · transform*

Flag observations whose date falls inside a horizon relative to a reference date

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `date`* | column | — | Fecha del evento |
| `reference`* | column | — | Fecha de referencia (p. ej. fecha de observación) |
| `alias`* | new_column | — |  |
| `start` | int | `0` | Inicio del horizonte respecto a la referencia |
| `end` | int | `12` | Fin del horizonte respecto a la referencia |
| `unit` | choice (days, weeks, months) | `"months"` |  |
| `closed` | choice (both, left, right, neither) | `"right"` | Extremos incluidos; por defecto (inicio, fin] |

Se expande en: `derive`.

```python
broom.time_window_flag(date='default_date', reference='obs_date', start=0, end=12, alias='default_12m')
```

```bash
databroom clean datos.csv --step 'time_window_flag={"date": "default_date", "reference": "obs_date", "start": 0, "end": 12, "alias": "default_12m"}' -o salida.csv
```

## Transformación

### derive

*base · transform*

Create or replace variables from expressions (arithmetic, math, dates, text, conditions).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `expressions`* | mapping | — | {columna: expresión}; cada expresión puede usar las columnas creadas antes |
| `zero_division` | choice (null, inf, error) | `"null"` | División por cero: null (faltante), inf (IEEE) o error |

```python
broom.derive(expressions={'margin': '(revenue - cost) / revenue', 'big': 'revenue > 1000'})
```

```bash
databroom clean datos.csv --step 'derive={"expressions": {"margin": "(revenue - cost) / revenue", "big": "revenue > 1000"}}' -o salida.csv
```

### one_hot

*base · transform*

Indicator (dummy) variables: one 0/1 column per category (sorted); the source column is dropped.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `columns`* | columns | — |  |
| `prefix` | any | `null` | Prefijo (texto o {columna: prefijo}); por defecto el nombre |
| `separator` | str | `"_"` |  |
| `drop_first` | bool | `false` |  |
| `dtype` | choice (int, bool) | `"int"` |  |

```python
broom.one_hot(columns=['segment'], prefix='seg')
```

```bash
databroom clean datos.csv --step 'one_hot={"columns": ["segment"], "prefix": "seg"}' -o salida.csv
```

### apply_factor

*preset · transform*

Adjustment factors: multiply (or divide) a magnitude by a coefficient or a factor column

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `factor`* | any | — | Número o nombre de la columna con el factor |
| `alias` | new_column | `null` |  |
| `operation` | choice (multiply, divide) | `"multiply"` |  |

Se expande en: `derive`.

```python
broom.apply_factor(column='exposure', factor='ccf', alias='ead')
```

```bash
databroom clean datos.csv --step 'apply_factor={"column": "exposure", "factor": "ccf", "alias": "ead"}' -o salida.csv
```

### bin_values

*preset · transform*

Classify a numeric variable into intervals (pd.cut); values outside the edges are missing

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `edges`* | list | — | Límites crecientes, p. ej. [0, 30, 60, 90] |
| `labels` | list | `null` |  |
| `alias` | new_column | `null` |  |
| `right` | bool | `true` | Intervalos cerrados por la derecha (a, b] |
| `include_lowest` | bool | `true` |  |

Se expande en: `derive`.

```python
broom.bin_values(column='days_past_due', edges=[0, 30, 60, 90, 9999], labels=['0-30', '31-60', '61-90', '90+'])
```

```bash
databroom clean datos.csv --step 'bin_values={"column": "days_past_due", "edges": [0, 30, 60, 90, 9999], "labels": ["0-30", "31-60", "61-90", "90+"]}' -o salida.csv
```

### case_when

*preset · transform*

Conditional classification: first matching rule wins (np.select / CASE WHEN)

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `alias`* | new_column | — |  |
| `rules`* | list | — | [{'when': condición, 'then': valor \| {'column': c} \| {'expr': e}}, ...] |
| `default` | any | `null` | Valor si ninguna regla se cumple (faltante si se omite) |

Se expande en: `derive`.

```python
broom.case_when(alias='risk', rules=[{'when': 'score < 500', 'then': 'high'}, {'when': 'score < 700', 'then': 'medium'}], default='low')
```

```bash
databroom clean datos.csv --step 'case_when={"alias": "risk", "rules": [{"when": "score < 500", "then": "high"}, {"when": "score < 700", "then": "medium"}], "default": "low"}' -o salida.csv
```

### clip_values

*preset · transform*

Limits and restrictions: cap values to [lower, upper]

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `lower` | any | `null` | Número o columna (sin límite si se omite) |
| `upper` | any | `null` | Número o columna (sin límite si se omite) |
| `alias` | new_column | `null` |  |

Se expande en: `derive`.

```python
broom.clip_values(column='pd', lower=0.0003, upper=1.0)
```

```bash
databroom clean datos.csv --step 'clip_values={"column": "pd", "lower": 0.0003, "upper": 1.0}' -o salida.csv
```

### cumulative_sum

*preset · transform* · sensible al orden

Accumulate magnitudes (running total) within groups

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |
| `direction` | choice (backward, forward) | `"backward"` |  |

Se expande en: `window`.

```python
broom.cumulative_sum(column='payment', group_by=['loan'], order_by=['date'])
```

```bash
databroom clean datos.csv --step 'cumulative_sum={"column": "payment", "group_by": ["loan"], "order_by": ["date"]}' -o salida.csv
```

### discount_cashflow

*preset · transform*

Present value of future flows: amount / (1 + rate) ** periods (or continuous exp(-rate * t))

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `amount`* | any | — | Columna o número |
| `rate`* | any | — | Tasa por periodo: columna o número (0.05 = 5 %) |
| `periods`* | any | — | Número de periodos: columna o número |
| `alias`* | new_column | — |  |
| `method` | choice (periodic, continuous) | `"periodic"` |  |

Se expande en: `derive`.

```python
broom.discount_cashflow(amount='recovery', rate=0.12, periods='years_to_recovery', alias='pv_recovery')
```

```bash
databroom clean datos.csv --step 'discount_cashflow={"amount": "recovery", "rate": 0.12, "periods": "years_to_recovery", "alias": "pv_recovery"}' -o salida.csv
```

### flag

*preset · transform*

Indicator variable: 1 when the condition holds, 0 otherwise

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `where`* | condition | — |  |
| `alias`* | new_column | — |  |
| `true_value` | any | `1` |  |
| `false_value` | any | `0` |  |

Se expande en: `derive`.

```python
broom.flag(where='days_past_due >= 90', alias='default_flag')
```

```bash
databroom clean datos.csv --step 'flag={"where": "days_past_due >= 90", "alias": "default_flag"}' -o salida.csv
```

### math_transform

*preset · transform*

Mathematical functions: ceil, floor, round, abs, sqrt, log, log10, exp, power

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `column`* | column | — |  |
| `function`* | choice (ceil, floor, round, abs, sqrt, log, log10, exp, power) | — |  |
| `alias` | new_column | `null` |  |
| `digits` | int | `0` | Decimales para round |
| `exponent` | float | `null` | Exponente para power |

Se expande en: `derive`.

```python
broom.math_transform(column='months', function='ceil', alias='months_up')
```

```bash
databroom clean datos.csv --step 'math_transform={"column": "months", "function": "ceil", "alias": "months_up"}' -o salida.csv
```

### ratio

*preset · transform*

Ratios, rates and proportions: numerator / denominator * scale (zero divisor -> missing)

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `numerator`* | any | — | Columna (texto) o número |
| `denominator`* | any | — | Columna (texto) o número |
| `alias`* | new_column | — |  |
| `scale` | float | `1.0` | Multiplicador, p. ej. 100 para porcentajes |
| `zero_division` | choice (null, inf, error) | `"null"` |  |

Se expande en: `derive`.

```python
broom.ratio(numerator='defaults', denominator='accounts', alias='default_rate', scale=100)
```

```bash
databroom clean datos.csv --step 'ratio={"numerator": "defaults", "denominator": "accounts", "alias": "default_rate", "scale": 100}' -o salida.csv
```

### weighted_average

*preset · transform*

Weighted average sum(x * w) / sum(w), per group or kept on every row

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `value`* | column | — |  |
| `weight`* | column | — |  |
| `group_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |
| `keep_rows` | bool | `false` | True: conservar la granularidad (transform) |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

Se expande en: `aggregate`.

```python
broom.weighted_average(value='rate', weight='balance', group_by=['portfolio'])
```

```bash
databroom clean datos.csv --step 'weighted_average={"value": "rate", "weight": "balance", "group_by": ["portfolio"]}' -o salida.csv
```

## Validación

### reconcile

*base · validation*

Reconcile records with another source by keys: presence on each side and value differences.

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `other`* | dataset | — | Dataset con el que se concilia |
| `keys`* | columns | — | Llaves (mismos nombres en ambos, salvo right_keys) |
| `right_keys` | columns | `null` | Llaves del otro dataset si difieren |
| `compare` | columns | `null` | Columnas a comparar (por defecto, las comunes) |
| `tolerance` | float | `0.0` | Diferencia absoluta tolerada (numéricas) |
| `relative` | bool | `false` | Tolerancia relativa al valor del otro dataset |
| `mode` | choice (detail, mismatches, summary) | `"detail"` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.reconcile(other='system_b', keys=['account'], compare=['balance'], tolerance=0.01, mode='summary', output='reconciliation')
```

```bash
databroom clean datos.csv --step 'reconcile={"other": "system_b", "keys": ["account"], "compare": ["balance"], "tolerance": 0.01, "mode": "summary", "output": "reconciliation"}' -o salida.csv
```

### validate

*base · validation*

Evaluate data-quality and consistency rules (uniqueness, completeness, domains, formats, ...).

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `checks`* | list | — | Lista de reglas {'type': ..., ...}; tipos: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential |
| `mode` | choice (flag, failures, summary) | `"flag"` | flag: indicador por fila; failures: filas que incumplen; summary: estadísticas por regla |
| `group_by` | columns | `null` | Desagregar el resumen por estas variables |
| `prefix` | str | `"chk_"` | Prefijo de las columnas indicadoras |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.validate(checks=[{'type': 'unique', 'columns': ['loan_id']}, {'type': 'not_null', 'columns': ['balance', 'rate']}, {'type': 'range', 'column': 'rate', 'min': 0, 'max': 1}, {'type': 'compare', 'a': 'pd_model', 'b': 'pd_recalc', 'tolerance': 1e-06}], mode='summary', output='validation_report')
```

```bash
databroom clean datos.csv --step 'validate={"checks": [{"type": "unique", "columns": ["loan_id"]}, {"type": "not_null", "columns": ["balance", "rate"]}, {"type": "range", "column": "rate", "min": 0, "max": 1}, {"type": "compare", "a": "pd_model", "b": "pd_recalc", "tolerance": 1e-06}], "mode": "summary", "output": "validation_report"}' -o salida.csv
```

## Lenguaje de expresiones

Usado por `filter_rows`, `derive`, `case_when`, `flag`, las reglas de `validate` y los presets.
Se analiza con una lista blanca de sintaxis (sin `eval`/`exec`): operadores `+ - * / // % **`,
comparaciones, `and` / `or` / `not` (también `&`, `|`, `~`), `x in [..]`, `a if c else b`,
columnas por nombre, entre acentos graves (`` `Monto total` ``) o con `col("...")`.

Semántica común a todos los motores y lenguajes: una comparación con un valor faltante es falsa;
la división por cero da faltante (`zero_division="null"`), infinito (`"inf"`) o error
(`"error"`); `%` toma el signo del divisor; `round` redondea al par sobre `x * 10**n`.

| Función | Argumentos | Descripción |
|---|---|---|
| `abs` | 1 | Valor absoluto |
| `add_days` | 2 | Suma n días (n entero literal) |
| `add_months` | 2 | Suma n meses calendario, recortando a fin de mes (n entero literal) |
| `between` | 3 | lo <= x <= hi (ambos extremos incluidos) |
| `ceil` | 1 | Redondeo hacia arriba |
| `clip` | 3 | Limita x al intervalo [lo, hi]; usar None para omitir un límite |
| `coalesce` | 2+ | Primer valor no nulo |
| `concat` | 2+ | Concatena textos (nulo si alguno es nulo) |
| `contains` | 2 | Contiene el texto literal (sensible a mayúsculas) |
| `day` | 1 | Día del mes |
| `days_between` | 2 | Días entre dos fechas: days_between(inicio, fin), sin horas |
| `endswith` | 2 | Termina en el texto |
| `exp` | 1 | Exponencial |
| `floor` | 1 | Redondeo hacia abajo |
| `format_date` | 2 | Fecha como texto con formato strftime: format_date(x, "%Y-%m") |
| `greatest` | 2+ | Máximo por fila ignorando nulos |
| `if_else` | 3 | if_else(condición, si_verdadero, si_falso) |
| `is_null` | 1 | Valor faltante (nulo o NaN) |
| `isin` | 2 | Pertenencia a una lista: isin(x, [a, b]) |
| `least` | 2+ | Mínimo por fila ignorando nulos |
| `length` | 1 | Longitud del texto |
| `log` | 1 | Logaritmo natural (nulo si el argumento es <= 0) |
| `log10` | 1 | Logaritmo en base 10 (nulo si el argumento es <= 0) |
| `lower` | 1 | Minúsculas |
| `matches` | 2 | Coincide con la expresión regular (búsqueda) |
| `month` | 1 | Mes (1-12) |
| `month_end` | 1 | Último día del mes (sin hora) |
| `month_start` | 1 | Primer día del mes (sin hora) |
| `months_between` | 2 | Diferencia de meses calendario: (año2-año1)*12 + (mes2-mes1) |
| `not_null` | 1 | Valor presente |
| `power` | 2 | Potencia power(x, y) = x ** y |
| `quarter` | 1 | Trimestre (1-4) |
| `round` | 1-2 | Redondeo a n decimales (mitad al par, como numpy) |
| `sqrt` | 1 | Raíz cuadrada (nulo si el argumento es negativo) |
| `startswith` | 2 | Empieza por el texto |
| `strip` | 1 | Elimina espacios al inicio y al final |
| `upper` | 1 | Mayúsculas |
| `year` | 1 | Año |
| `col` | 1 | Referencia a columna por nombre: col("Nombre con espacios") |
| `date` | 1 | Fecha literal: date("2024-01-31") o date("2024-01-31 10:30:00") |

**DSL de condiciones** (JSON, útil en la GUI y en pipelines): `{"column": c, "op": op, "value": v}`, `{"column": c, "op": op, "value_column": c2}`, `{"all": [...]}`, `{"any": [...]}`, `{"not": ...}`, `{"expr": "..."}`; una lista equivale a `all`. Operadores: `==`, `!=`, `>`, `>=`, `<`, `<=`, `in`, `not_in`, `between`, `is_null`, `not_null`, `contains`, `startswith`, `endswith`, `matches`.

## Valores admitidos

- Agregaciones (`aggregate`): `count`, `size`, `nunique`, `sum`, `mean`, `median`, `min`, `max`, `std`, `var`, `first`, `last`, `n_null`, `pct_null`, `pct_rows`, `weighted_mean`.
- Funciones de ventana (`window`): `sum`, `mean`, `median`, `min`, `max`, `std`, `var`, `count`, `size`, `nunique`, `weighted_mean`, `shift`, `diff`, `pct_change`, `cumsum`, `cummax`, `cummin`, `cumcount`, `rank`, `rolling_sum`, `rolling_mean`, `rolling_min`, `rolling_max`.
- Reglas de validación (`validate`): `not_null`, `completeness`, `unique`, `in_set`, `range`, `regex`, `dtype`, `rule`, `temporal_order`, `monotonic`, `compare`, `referential`. Cada regla admite `name` y `max_failed_pct` (porcentaje de incumplimientos tolerado).

