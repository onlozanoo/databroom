# Operations reference

Generated with `python tools/gen_docs.py` from the operation registry
(`src/databroom/core/registry.py`). Every operation is available in the API
(`broom.<operation>(...)` or `broom.apply("<operation>", ...)`), in the CLI
(`databroom clean data.csv --step '<operation>={...}'`), in the GUI (*Operation catalog*
panel) and in JSON pipelines (`{"function": ..., "kwargs": {...}}`).

- **base**: operation with its own pandas and polars implementation.
- **preset**: predefined configuration that expands into base operations
  (same execution and same generated code as those operations).
- **original**: operations from earlier versions (identifiers and parameters unchanged).
- Parameters marked `*` are required. `output` (when present) stores the result as a
  named dataset and leaves the current data unchanged.

## Index

- **Selection**: [`drop_columns`](#drop_columns), [`filter_rows`](#filter_rows), [`keep_columns`](#keep_columns), [`select_columns`](#select_columns)
- **Cleaning**: [`clean_all`](#clean_all), [`clean_rows`](#clean_rows), [`drop_duplicates`](#drop_duplicates), [`edit_cells`](#edit_cells), [`handle_missing`](#handle_missing), [`normalize_values`](#normalize_values), [`remove_empty_cols`](#remove_empty_cols), [`remove_empty_rows`](#remove_empty_rows), [`replace_values`](#replace_values), [`standardize_values`](#standardize_values), [`transform_text`](#transform_text)
- **Standardization**: [`cast_types`](#cast_types), [`date_transform`](#date_transform), [`normalize_keys`](#normalize_keys)
- **Structure**: [`add_row_index`](#add_row_index), [`clean_columns`](#clean_columns), [`normalize_column_names`](#normalize_column_names), [`promote_headers`](#promote_headers), [`remove_n_rows`](#remove_n_rows), [`rename_column`](#rename_column), [`rename_columns`](#rename_columns), [`reorder_columns`](#reorder_columns), [`sort_rows`](#sort_rows), [`standardize_column_names`](#standardize_column_names)
- **Integration**: [`concat`](#concat), [`join`](#join)
- **Aggregation**: [`aggregate`](#aggregate), [`value_counts`](#value_counts)
- **Time series**: [`window`](#window), [`cumulative_flag`](#cumulative_flag), [`date_diff`](#date_diff), [`lag`](#lag), [`lead`](#lead), [`time_window_flag`](#time_window_flag)
- **Transformation**: [`derive`](#derive), [`one_hot`](#one_hot), [`apply_factor`](#apply_factor), [`bin_values`](#bin_values), [`case_when`](#case_when), [`clip_values`](#clip_values), [`cumulative_sum`](#cumulative_sum), [`discount_cashflow`](#discount_cashflow), [`flag`](#flag), [`math_transform`](#math_transform), [`ratio`](#ratio), [`weighted_average`](#weighted_average)
- **Validation**: [`reconcile`](#reconcile), [`validate`](#validate)

## Selection

### drop_columns

*original · transform*

Drop the specified columns.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |

### filter_rows

*base · transform*

Keep (or drop) the observations that satisfy a condition. Missing values never satisfy it.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `where`* | condition | — | Condition: expression ('age >= 18 and region in ["N", "S"]') or DSL |
| `keep` | bool | `true` | True: keep the rows that satisfy it; False: drop them |

```python
broom.filter_rows(where="amount > 0 and status in ['A', 'B']")
```

```bash
databroom clean data.csv --step 'filter_rows={"where": "amount > 0 and status in ['A', 'B']"}' -o out.csv
```

### keep_columns

*original · transform*

Keep only the specified columns in the provided order.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |

### select_columns

*base · transform*

Select variables by name, type category or name pattern (keep or drop them).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns` | columns | `null` | Explicit columns (in this order) |
| `dtypes` | list | `null` | Type categories: numeric, integer, float, text, boolean, datetime, category |
| `pattern` | str | `null` | Regular expression on the column name |
| `mode` | choice (keep, drop) | `"keep"` | keep: keep only the selection; drop: remove it |

```python
broom.select_columns(dtypes=['numeric'], mode='keep')
```

```bash
databroom clean data.csv --step 'select_columns={"dtypes": ["numeric"], "mode": "keep"}' -o out.csv
```

## Cleaning

### clean_all

*original · transform*

Ultimate cleaning function - applies both column and row cleaning with all defaults.

### clean_rows

*original · transform*

Comprehensive row cleaning with all operations enabled by default.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `remove_empty` | bool | `true` |  |
| `clean_text` | bool | `true` |  |
| `remove_accents` | bool | `true` |  |
| `snakecase` | bool | `true` |  |

### drop_duplicates

*base · transform* · order-sensitive

Remove repeated observations; the remaining rows keep their original order.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `subset` | columns | `null` | Columns that define a duplicate (all if omitted) |
| `keep` | choice (first, last, none) | `"first"` | first / last: keep one occurrence; none: drop every repeated row |
| `order_by` | columns | `null` | Order that defines the first / last occurrence |

```python
broom.drop_duplicates(subset=['customer_id'], keep='last', order_by=['date'])
```

```bash
databroom clean data.csv --step 'drop_duplicates={"subset": ["customer_id"], "keep": "last", "order_by": ["date"]}' -o out.csv
```

### edit_cells

*base · transform* · order-sensitive

Change individual cells by hand (each change checks the value it replaces).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `edits`* | list | — | Changes [{row, column, old, new}]: row is a 0-based position, old the value the cell must hold, new the value to write (null empties the cell) |

```python
broom.edit_cells(edits=[{'row': 2, 'column': 'balance', 'old': None, 'new': 1800.0}])
```

```bash
databroom clean data.csv --step 'edit_cells={"edits": [{"row": 2, "column": "balance", "old": null, "new": 1800.0}]}' -o out.csv
```

### handle_missing

*base · transform* · order-sensitive

Identify, impute or exclude missing values (null and NaN).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `strategy`* | choice (drop_any, drop_all, value, mean, median, mode, ffill, bfill) | — | drop_any / drop_all: exclude rows; value / mean / median / mode / ffill / bfill: impute |
| `columns` | columns | `null` | Columns to treat (all if omitted) |
| `value` | any | `null` | Replacement value (strategy='value') |
| `group_by` | columns | `null` | Compute mean/median/mode or fill within groups |
| `order_by` | columns | `null` | Order for ffill / bfill (the output order does not change) |
| `add_indicator` | bool | `false` | Add <col>_missing columns before imputing |
| `indicator_suffix` | str | `"_missing"` |  |

```python
broom.handle_missing(strategy='median', columns=['income'], group_by=['segment'])
```

```bash
databroom clean data.csv --step 'handle_missing={"strategy": "median", "columns": ["income"], "group_by": ["segment"]}' -o out.csv
```

### normalize_values

*original · transform*

Legacy function - Use clean_rows() instead.

### remove_empty_cols

*original · transform*

Remove empty columns from a DataFrame based on a threshold of non-null values.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `threshold` | float | `0.9` |  |

### remove_empty_rows

*original · transform*

Remove rows that are empty based on a threshold of non-null values.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `threshold` | float | `0.9` |  |

### replace_values

*base · transform*

Substitute or recode values (replace / map semantics).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |
| `mapping`* | any | — | {old: new} or a list of pairs [[old, new], ...] |
| `match` | choice (exact, substring, regex) | `"exact"` | exact: whole values; substring / regex: replace inside the text |
| `unmapped` | choice (keep, null, default) | `"keep"` | Unmapped values: keep them (replace), null (map) or 'default' |
| `default` | any | `null` |  |

```python
broom.replace_values(columns=['status'], mapping={'A': 'Active', 'I': 'Inactive'}, unmapped='default', default='Other')
```

```bash
databroom clean data.csv --step 'replace_values={"columns": ["status"], "mapping": {"A": "Active", "I": "Inactive"}, "unmapped": "default", "default": "Other"}' -o out.csv
```

### standardize_values

*original · transform*

Legacy function - Use clean_rows() instead. ``columns`` limits the text cleaning to those columns.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns` | columns | `null` |  |

### transform_text

*base · transform*

Normalize text values (trim, case, accents, spaces, replacements, zero padding).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — | Text columns |
| `steps`* | list | — | Steps in order: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, {'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n} |

```python
broom.transform_text(columns=['name'], steps=['strip', 'collapse_spaces', 'upper'])
```

```bash
databroom clean data.csv --step 'transform_text={"columns": ["name"], "steps": ["strip", "collapse_spaces", "upper"]}' -o out.csv
```

## Standardization

### cast_types

*base · transform*

Convert columns to int, float, str, bool, date, datetime or category.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `types`* | mapping | — | {column: type}; types: int, float, str, bool, date, datetime, category |
| `errors` | choice (raise, coerce) | `"raise"` | raise: error if any value cannot be converted; coerce: turn it into a missing value |
| `formats` | mapping | `null` | {column: strftime format} for dates stored as text (ISO 8601 by default) |

```python
broom.cast_types(types={'amount': 'float', 'date': 'date'}, errors='coerce')
```

```bash
databroom clean data.csv --step 'cast_types={"types": {"amount": "float", "date": "date"}, "errors": "coerce"}' -o out.csv
```

### date_transform

*preset · transform*

Date and period transformations: components, text format, month end/start, shifts, differences

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `operation`* | choice (part, format, month_end, month_start, add, diff) | — |  |
| `part` | choice (year, month, day, quarter) | `null` |  |
| `fmt` | str | `null` | strftime format for operation='format' (%Y %m %d %H %M %S %y %b %B) |
| `n` | int | `null` | Amount for operation='add' (may be negative) |
| `unit` | choice (days, weeks, months, years) | `"days"` |  |
| `other` | column | `null` | End date for operation='diff' |
| `alias` | new_column | `null` | Result column (replaces the column by default; part creates <col>_<part>) |

Expands into: `derive`.

```python
broom.date_transform(column='date', operation='month_end', alias='period_end')
```

```bash
databroom clean data.csv --step 'date_transform={"column": "date", "operation": "month_end", "alias": "period_end"}' -o out.csv
```

### normalize_keys

*preset · transform*

Homologate identifiers: text type, trimmed, same case, without accents / separators, zero padded

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |
| `case` | choice (upper, lower, keep) | `"upper"` |  |
| `strip` | bool | `true` |  |
| `remove_accents` | bool | `true` |  |
| `remove` | str | `null` | Regex of characters to remove, e.g. '[^A-Za-z0-9]' |
| `zfill` | int | `null` | Left-pad with zeros up to n characters |
| `to_text` | bool | `true` | Convert to text first (e.g. numeric keys) |

Expands into: `cast_types`, `transform_text`.

```python
broom.normalize_keys(columns=['customer_id'], remove='[^A-Za-z0-9]', zfill=10)
```

```bash
databroom clean data.csv --step 'normalize_keys={"columns": ["customer_id"], "remove": "[^A-Za-z0-9]", "zfill": 10}' -o out.csv
```

## Structure

### add_row_index

*base · transform* · order-sensitive

Add a sequential row number as the first column (the reset_index equivalent).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `name` | new_column | `"row_id"` |  |
| `offset` | int | `0` |  |

```python
broom.add_row_index(name='row_id', offset=1)
```

```bash
databroom clean data.csv --step 'add_row_index={"name": "row_id", "offset": 1}' -o out.csv
```

### clean_columns

*original · transform*

Comprehensive column cleaning with all operations enabled by default.

| Parameter | Kind | Default | Description |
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

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `row_index` | int | `0` |  |
| `drop_promoted_row` | bool | `true` |  |

### remove_n_rows

*original · transform*

Remove the first or last n rows.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `n`* | int | — |  |
| `last` | bool | `false` |  |

### rename_column

*original · transform*

Rename a column while validating the existing and target names.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `old`* | str | — |  |
| `new`* | str | — |  |

### rename_columns

*base · transform*

Rename several variables at once (the resulting names must be unique).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `mapping`* | mapping | — | {current_name: new_name} |

```python
broom.rename_columns(mapping={'Cust ID': 'customer_id', 'Amt': 'amount'})
```

```bash
databroom clean data.csv --step 'rename_columns={"mapping": {"Cust ID": "customer_id", "Amt": "amount"}}' -o out.csv
```

### reorder_columns

*original · transform*

Reorder columns, keeping unspecified columns appended in their original order.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |

### sort_rows

*base · transform*

Sort observations (stable: ties keep their previous order).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `by`* | columns | — | Sort columns, in priority order |
| `descending` | any | `false` | true/false or one value per column |
| `nulls_last` | bool | `true` |  |

```python
broom.sort_rows(by=['customer_id', 'date'], descending=[False, True])
```

```bash
databroom clean data.csv --step 'sort_rows={"by": ["customer_id", "date"], "descending": [false, true]}' -o out.csv
```

### standardize_column_names

*original · transform*

Legacy function - Use clean_columns() instead.

## Integration

### concat

*base · integration*

Stack datasets vertically (rows) or horizontally (columns).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `others`* | datasets | — | Aliases of the datasets to stack, in order |
| `how` | choice (vertical, horizontal) | `"vertical"` |  |
| `align` | choice (strict, union) | `"strict"` | strict: same columns; union: missing columns become missing values |
| `source_column` | new_column | `null` | Column with the origin of each row ('main' or the alias) |

```python
broom.concat(others=['sales_2024'], align='union', source_column='source')
```

```bash
databroom clean data.csv --step 'concat={"others": ["sales_2024"], "align": "union", "source_column": "source"}' -o out.csv
```

### join

*base · integration*

Join with another dataset by keys (missing keys never match); cross join = cartesian product.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `other`* | dataset | — | Alias of the dataset to join with |
| `on` | columns | `null` | Keys with the same name in both |
| `left_on` | columns | `null` | Keys of the current dataset |
| `right_on` | columns | `null` | Keys of the other dataset |
| `how` | choice (inner, left, right, outer, cross, semi, anti) | `"left"` | inner, left, right, outer, cross (Cartesian product), semi, anti |
| `validate` | choice (1:1, 1:m, m:1, m:m) | `"m:m"` | Expected cardinality: 1:1, 1:m, m:1 or m:m (error if not met) |
| `suffix` | str | `"_right"` | Suffix for repeated columns of the other dataset |
| `max_rows` | int | `10000000` | Abort if the result would exceed this many rows (protects against exploding joins) |
| `indicator` | new_column | `null` | Column with both / left_only / right_only |

```python
broom.join(other='clients', on=['client_id'], how='left', validate='m:1')
```

```bash
databroom clean data.csv --step 'join={"other": "clients", "on": ["client_id"], "how": "left", "validate": "m:1"}' -o out.csv
```

## Aggregation

### aggregate

*base · transform*

Group observations and compute aggregated statistics (one row per group, first-appearance order).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `aggs`* | list | — | [{'column', 'func', 'alias', 'weight'}]; func: count, size, nunique, sum, mean, median, min, max, std, var, first, last, n_null, pct_null, pct_rows, weighted_mean |
| `group_by` | columns | `null` | Grouping variables (without them: a single row) |
| `sort_by` | list | `null` | Sort the result by these output columns |
| `descending` | bool | `false` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.aggregate(group_by=['segment'], aggs=[{'column': 'balance', 'func': 'sum'}, {'column': 'client_id', 'func': 'nunique'}, {'column': 'pd', 'func': 'weighted_mean', 'weight': 'balance'}])
```

```bash
databroom clean data.csv --step 'aggregate={"group_by": ["segment"], "aggs": [{"column": "balance", "func": "sum"}, {"column": "client_id", "func": "nunique"}, {"column": "pd", "func": "weighted_mean", "weight": "balance"}]}' -o out.csv
```

### value_counts

*preset · transform*

Frequencies of the values (or combinations) of columns, optionally as percentages

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |
| `normalize` | bool | `false` | Add the 'percent' column |
| `sort` | bool | `true` | Sort from most to least frequent |
| `count_name` | new_column | `"count"` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

Expands into: `aggregate`.

```python
broom.value_counts(columns=['segment'], normalize=True, output='segment_freq')
```

```bash
databroom clean data.csv --step 'value_counts={"columns": ["segment"], "normalize": true, "output": "segment_freq"}' -o out.csv
```

## Time series

### window

*base · transform* · order-sensitive

Values computed within groups keeping every row: group statistics, lags/leads, cumulative and rolling.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `func`* | choice (sum, mean, median, min, max, std, var, count, size, nunique, weighted_mean, shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_sum, rolling_mean, rolling_min, rolling_max) | — | Group statistic (sum, mean, ... keeping every row) or ordered function (shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, rolling_*) |
| `alias` | new_column | `null` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` | Order within each group (stable, nulls last) |
| `periods` | int | `1` | Offset for shift / diff / pct_change (negative = lead) |
| `size` | int | `null` | Window size for rolling_* (rows) |
| `min_periods` | int | `null` | Minimum observations in the window |
| `direction` | choice (backward, forward) | `"backward"` | backward: looking back (past); forward: looking ahead (future) |
| `rank_method` | choice (min, max, dense, first, average) | `"min"` |  |
| `descending` | bool | `false` | Descending order for rank |
| `weight` | column | `null` | Weight for weighted_mean |

```python
broom.window(column='balance', func='shift', group_by=['account'], order_by=['month'], alias='prev')
```

```bash
databroom clean data.csv --step 'window={"column": "balance", "func": "shift", "group_by": ["account"], "order_by": ["month"], "alias": "prev"}' -o out.csv
```

### cumulative_flag

*preset · transform* · order-sensitive

Cumulative indicator: 1 once a condition has happened (or will happen) within a horizon

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `where`* | condition | — |  |
| `alias`* | new_column | — |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `direction` | choice (backward, forward) | `"backward"` | backward: already happened up to this row; forward: will happen from this row on |
| `size` | int | `null` | Horizon in rows (unbounded if omitted) |

Expands into: `derive`, `window`, `select_columns`.

```python
broom.cumulative_flag(where='days_past_due >= 90', alias='bad_next_12', group_by=['account'], order_by=['month'], direction='forward', size=12)
```

```bash
databroom clean data.csv --step 'cumulative_flag={"where": "days_past_due >= 90", "alias": "bad_next_12", "group_by": ["account"], "order_by": ["month"], "direction": "forward", "size": 12}' -o out.csv
```

### date_diff

*preset · transform*

Time elapsed between two dates in days, weeks, calendar months or years

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `start`* | column | — |  |
| `end`* | column | — |  |
| `alias`* | new_column | — |  |
| `unit` | choice (days, weeks, months, years) | `"days"` |  |

Expands into: `derive`.

```python
broom.date_diff(start='open_date', end='default_date', alias='months_to_default', unit='months')
```

```bash
databroom clean data.csv --step 'date_diff={"start": "open_date", "end": "default_date", "alias": "months_to_default", "unit": "months"}' -o out.csv
```

### lag

*preset · transform* · order-sensitive

Previous value (lag) within groups following an order

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `periods` | int | `1` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |

Expands into: `window`.

```python
broom.lag(column='balance', group_by=['account'], order_by=['month'])
```

```bash
databroom clean data.csv --step 'lag={"column": "balance", "group_by": ["account"], "order_by": ["month"]}' -o out.csv
```

### lead

*preset · transform* · order-sensitive

Next value (lead) within groups following an order

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `periods` | int | `1` |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |

Expands into: `window`.

```python
broom.lead(column='status', group_by=['account'], order_by=['month'], periods=12)
```

```bash
databroom clean data.csv --step 'lead={"column": "status", "group_by": ["account"], "order_by": ["month"], "periods": 12}' -o out.csv
```

### time_window_flag

*preset · transform*

Flag observations whose date falls inside a horizon relative to a reference date

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `date`* | column | — | Event date |
| `reference`* | column | — | Reference date (e.g. observation date) |
| `alias`* | new_column | — |  |
| `start` | int | `0` | Start of the horizon relative to the reference |
| `end` | int | `12` | End of the horizon relative to the reference |
| `unit` | choice (days, weeks, months) | `"months"` |  |
| `closed` | choice (both, left, right, neither) | `"right"` | Included endpoints; (start, end] by default |

Expands into: `derive`.

```python
broom.time_window_flag(date='default_date', reference='obs_date', start=0, end=12, alias='default_12m')
```

```bash
databroom clean data.csv --step 'time_window_flag={"date": "default_date", "reference": "obs_date", "start": 0, "end": 12, "alias": "default_12m"}' -o out.csv
```

## Transformation

### derive

*base · transform*

Create or replace variables from expressions (arithmetic, math, dates, text, conditions).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `expressions`* | mapping | — | {column: expression}; each expression may use the columns created before it |
| `zero_division` | choice (null, inf, error) | `"null"` | Division by zero: null (missing), inf (IEEE) or error |

```python
broom.derive(expressions={'margin': '(revenue - cost) / revenue', 'big': 'revenue > 1000'})
```

```bash
databroom clean data.csv --step 'derive={"expressions": {"margin": "(revenue - cost) / revenue", "big": "revenue > 1000"}}' -o out.csv
```

### one_hot

*base · transform*

Indicator (dummy) variables: one 0/1 column per category (sorted); the source column is dropped.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `columns`* | columns | — |  |
| `prefix` | any | `null` | Prefix (text or {column: prefix}); the column name by default |
| `separator` | str | `"_"` |  |
| `drop_first` | bool | `false` |  |
| `dtype` | choice (int, bool) | `"int"` |  |

```python
broom.one_hot(columns=['segment'], prefix='seg')
```

```bash
databroom clean data.csv --step 'one_hot={"columns": ["segment"], "prefix": "seg"}' -o out.csv
```

### apply_factor

*preset · transform*

Adjustment factors: multiply (or divide) a magnitude by a coefficient or a factor column

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `factor`* | any | — | Number or name of the column with the factor |
| `alias` | new_column | `null` |  |
| `operation` | choice (multiply, divide) | `"multiply"` |  |

Expands into: `derive`.

```python
broom.apply_factor(column='exposure', factor='ccf', alias='ead')
```

```bash
databroom clean data.csv --step 'apply_factor={"column": "exposure", "factor": "ccf", "alias": "ead"}' -o out.csv
```

### bin_values

*preset · transform*

Classify a numeric variable into intervals (pd.cut); values outside the edges are missing

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `edges`* | list | — | Increasing edges, e.g. [0, 30, 60, 90] |
| `labels` | list | `null` |  |
| `alias` | new_column | `null` |  |
| `right` | bool | `true` | Right-closed intervals (a, b] |
| `include_lowest` | bool | `true` |  |

Expands into: `derive`.

```python
broom.bin_values(column='days_past_due', edges=[0, 30, 60, 90, 9999], labels=['0-30', '31-60', '61-90', '90+'])
```

```bash
databroom clean data.csv --step 'bin_values={"column": "days_past_due", "edges": [0, 30, 60, 90, 9999], "labels": ["0-30", "31-60", "61-90", "90+"]}' -o out.csv
```

### case_when

*preset · transform*

Conditional classification: first matching rule wins (np.select / CASE WHEN)

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `alias`* | new_column | — |  |
| `rules`* | list | — | [{'when': condition, 'then': value \| {'column': c} \| {'expr': e}}, ...] |
| `default` | any | `null` | Value when no rule matches (missing if omitted) |

Expands into: `derive`.

```python
broom.case_when(alias='risk', rules=[{'when': 'score < 500', 'then': 'high'}, {'when': 'score < 700', 'then': 'medium'}], default='low')
```

```bash
databroom clean data.csv --step 'case_when={"alias": "risk", "rules": [{"when": "score < 500", "then": "high"}, {"when": "score < 700", "then": "medium"}], "default": "low"}' -o out.csv
```

### clip_values

*preset · transform*

Limits and restrictions: cap values to [lower, upper]

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `lower` | any | `null` | Number or column (no limit if omitted) |
| `upper` | any | `null` | Number or column (no limit if omitted) |
| `alias` | new_column | `null` |  |

Expands into: `derive`.

```python
broom.clip_values(column='pd', lower=0.0003, upper=1.0)
```

```bash
databroom clean data.csv --step 'clip_values={"column": "pd", "lower": 0.0003, "upper": 1.0}' -o out.csv
```

### cumulative_sum

*preset · transform* · order-sensitive

Accumulate magnitudes (running total) within groups

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `group_by` | columns | `null` |  |
| `order_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |
| `direction` | choice (backward, forward) | `"backward"` |  |

Expands into: `window`.

```python
broom.cumulative_sum(column='payment', group_by=['loan'], order_by=['date'])
```

```bash
databroom clean data.csv --step 'cumulative_sum={"column": "payment", "group_by": ["loan"], "order_by": ["date"]}' -o out.csv
```

### discount_cashflow

*preset · transform*

Present value of future flows: amount / (1 + rate) ** periods (or continuous exp(-rate * t))

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `amount`* | any | — | Column or number |
| `rate`* | any | — | Rate per period: column or number (0.05 = 5 %) |
| `periods`* | any | — | Number of periods: column or number |
| `alias`* | new_column | — |  |
| `method` | choice (periodic, continuous) | `"periodic"` |  |

Expands into: `derive`.

```python
broom.discount_cashflow(amount='recovery', rate=0.12, periods='years_to_recovery', alias='pv_recovery')
```

```bash
databroom clean data.csv --step 'discount_cashflow={"amount": "recovery", "rate": 0.12, "periods": "years_to_recovery", "alias": "pv_recovery"}' -o out.csv
```

### flag

*preset · transform*

Indicator variable: 1 when the condition holds, 0 otherwise

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `where`* | condition | — |  |
| `alias`* | new_column | — |  |
| `true_value` | any | `1` |  |
| `false_value` | any | `0` |  |

Expands into: `derive`.

```python
broom.flag(where='days_past_due >= 90', alias='default_flag')
```

```bash
databroom clean data.csv --step 'flag={"where": "days_past_due >= 90", "alias": "default_flag"}' -o out.csv
```

### math_transform

*preset · transform*

Mathematical functions: ceil, floor, round, abs, sqrt, log, log10, exp, power

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `column`* | column | — |  |
| `function`* | choice (ceil, floor, round, abs, sqrt, log, log10, exp, power) | — |  |
| `alias` | new_column | `null` |  |
| `digits` | int | `0` | Decimals for round |
| `exponent` | float | `null` | Exponent for power |

Expands into: `derive`.

```python
broom.math_transform(column='months', function='ceil', alias='months_up')
```

```bash
databroom clean data.csv --step 'math_transform={"column": "months", "function": "ceil", "alias": "months_up"}' -o out.csv
```

### ratio

*preset · transform*

Ratios, rates and proportions: numerator / denominator * scale (zero divisor -> missing)

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `numerator`* | any | — | Column (text) or number |
| `denominator`* | any | — | Column (text) or number |
| `alias`* | new_column | — |  |
| `scale` | float | `1.0` | Multiplier, e.g. 100 for percentages |
| `zero_division` | choice (null, inf, error) | `"null"` |  |

Expands into: `derive`.

```python
broom.ratio(numerator='defaults', denominator='accounts', alias='default_rate', scale=100)
```

```bash
databroom clean data.csv --step 'ratio={"numerator": "defaults", "denominator": "accounts", "alias": "default_rate", "scale": 100}' -o out.csv
```

### weighted_average

*preset · transform*

Weighted average sum(x * w) / sum(w), per group or kept on every row

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `value`* | column | — |  |
| `weight`* | column | — |  |
| `group_by` | columns | `null` |  |
| `alias` | new_column | `null` |  |
| `keep_rows` | bool | `false` | True: keep the granularity (transform) |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

Expands into: `aggregate`.

```python
broom.weighted_average(value='rate', weight='balance', group_by=['portfolio'])
```

```bash
databroom clean data.csv --step 'weighted_average={"value": "rate", "weight": "balance", "group_by": ["portfolio"]}' -o out.csv
```

## Validation

### reconcile

*base · validation*

Reconcile records with another source by keys: presence on each side and value differences.

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `other`* | dataset | — | Dataset to reconcile with |
| `keys`* | columns | — | Keys (same names in both, unless right_keys) |
| `right_keys` | columns | `null` | Keys of the other dataset if they differ |
| `compare` | columns | `null` | Columns to compare (the common ones by default) |
| `tolerance` | float | `0.0` | Tolerated absolute difference (numeric) |
| `relative` | bool | `false` | Tolerance relative to the other dataset's value |
| `mode` | choice (detail, mismatches, summary) | `"detail"` |  |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.reconcile(other='system_b', keys=['account'], compare=['balance'], tolerance=0.01, mode='summary', output='reconciliation')
```

```bash
databroom clean data.csv --step 'reconcile={"other": "system_b", "keys": ["account"], "compare": ["balance"], "tolerance": 0.01, "mode": "summary", "output": "reconciliation"}' -o out.csv
```

### validate

*base · validation*

Evaluate data-quality and consistency rules (uniqueness, completeness, domains, formats, ...).

| Parameter | Kind | Default | Description |
|---|---|---|---|
| `checks`* | list | — | List of rules {'type': ..., ...}; types: not_null, completeness, unique, in_set, range, regex, dtype, rule, temporal_order, monotonic, compare, referential |
| `mode` | choice (flag, failures, summary) | `"flag"` | flag: one indicator per row; failures: rows that fail; summary: statistics per rule |
| `group_by` | columns | `null` | Break the summary down by these variables |
| `prefix` | str | `"chk_"` | Prefix of the indicator columns |
| `output` | str | `null` | Store the result as a named dataset and keep the current data unchanged |

```python
broom.validate(checks=[{'type': 'unique', 'columns': ['loan_id']}, {'type': 'not_null', 'columns': ['balance', 'rate']}, {'type': 'range', 'column': 'rate', 'min': 0, 'max': 1}, {'type': 'compare', 'a': 'pd_model', 'b': 'pd_recalc', 'tolerance': 1e-06}], mode='summary', output='validation_report')
```

```bash
databroom clean data.csv --step 'validate={"checks": [{"type": "unique", "columns": ["loan_id"]}, {"type": "not_null", "columns": ["balance", "rate"]}, {"type": "range", "column": "rate", "min": 0, "max": 1}, {"type": "compare", "a": "pd_model", "b": "pd_recalc", "tolerance": 1e-06}], "mode": "summary", "output": "validation_report"}' -o out.csv
```

## Expression language

Used by `filter_rows`, `derive`, `case_when`, `flag`, the `validate` rules and the presets.
It is parsed against a syntax whitelist (no `eval`/`exec`): operators `+ - * / // % **`,
comparisons, `and` / `or` / `not` (also `&`, `|`, `~`), `x in [..]`, `a if c else b`,
columns by name, in backticks (`` `Total amount` ``) or with `col("...")`.

Semantics shared by every engine and language: a comparison with a missing value is false;
division by zero gives missing (`zero_division="null"`), infinity (`"inf"`) or an error
(`"error"`); `%` takes the sign of the divisor; `round` rounds half to even on `x * 10**n`.

| Function | Arguments | Description |
|---|---|---|
| `abs` | 1 | Absolute value |
| `add_days` | 2 | Add n days (n an integer literal) |
| `add_months` | 2 | Add n calendar months, clamping to month end (n an integer literal) |
| `between` | 3 | lo <= x <= hi (both endpoints included) |
| `ceil` | 1 | Round up |
| `clip` | 3 | Limit x to the interval [lo, hi]; use None to skip a limit |
| `coalesce` | 2+ | First non-null value |
| `concat` | 2+ | Concatenate texts (null if any is null) |
| `contains` | 2 | Contains the literal text (case-sensitive) |
| `day` | 1 | Day of the month |
| `days_between` | 2 | Days between two dates: days_between(start, end), ignoring time |
| `endswith` | 2 | Ends with the text |
| `exp` | 1 | Exponential |
| `floor` | 1 | Round down |
| `format_date` | 2 | Date as text with a strftime format: format_date(x, "%Y-%m") |
| `greatest` | 2+ | Row-wise maximum ignoring nulls |
| `if_else` | 3 | if_else(condition, if_true, if_false) |
| `is_null` | 1 | Missing value (null or NaN) |
| `isin` | 2 | Membership in a list: isin(x, [a, b]) |
| `least` | 2+ | Row-wise minimum ignoring nulls |
| `length` | 1 | Text length |
| `log` | 1 | Natural logarithm (null if the argument is <= 0) |
| `log10` | 1 | Base-10 logarithm (null if the argument is <= 0) |
| `lower` | 1 | Lowercase |
| `matches` | 2 | Matches the regular expression (search) |
| `month` | 1 | Month (1-12) |
| `month_end` | 1 | Last day of the month (no time) |
| `month_start` | 1 | First day of the month (no time) |
| `months_between` | 2 | Calendar month difference: (year2-year1)*12 + (month2-month1) |
| `not_null` | 1 | Value present |
| `power` | 2 | Power: power(x, y) = x ** y |
| `quarter` | 1 | Quarter (1-4) |
| `round` | 1-2 | Round to n decimals (half to even, like numpy) |
| `sqrt` | 1 | Square root (null if the argument is negative) |
| `startswith` | 2 | Starts with the text |
| `strip` | 1 | Remove leading and trailing spaces |
| `upper` | 1 | Uppercase |
| `year` | 1 | Year |
| `col` | 1 | Column reference by name: col("Name with spaces") |
| `date` | 1 | Date literal: date("2024-01-31") or date("2024-01-31 10:30:00") |

**Condition DSL** (JSON, handy in the GUI and in pipelines): `{"column": c, "op": op, "value": v}`, `{"column": c, "op": op, "value_column": c2}`, `{"all": [...]}`, `{"any": [...]}`, `{"not": ...}`, `{"expr": "..."}`; a list means `all`. Operators: `==`, `!=`, `>`, `>=`, `<`, `<=`, `in`, `not_in`, `between`, `is_null`, `not_null`, `contains`, `startswith`, `endswith`, `matches`.

## Accepted values

- Aggregations (`aggregate`): `count`, `size`, `nunique`, `sum`, `mean`, `median`, `min`, `max`, `std`, `var`, `first`, `last`, `n_null`, `pct_null`, `pct_rows`, `weighted_mean`.
- Window functions (`window`): `sum`, `mean`, `median`, `min`, `max`, `std`, `var`, `count`, `size`, `nunique`, `weighted_mean`, `shift`, `diff`, `pct_change`, `cumsum`, `cummax`, `cummin`, `cumcount`, `rank`, `rolling_sum`, `rolling_mean`, `rolling_min`, `rolling_max`.
- Validation rules (`validate`): `not_null`, `completeness`, `unique`, `in_set`, `range`, `regex`, `dtype`, `rule`, `temporal_order`, `monotonic`, `compare`, `referential`. Every rule accepts `name` and `max_failed_pct` (tolerated percentage of failures).

