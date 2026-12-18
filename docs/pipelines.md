# Pipelines

Un pipeline es la lista reproducible de operaciones aplicadas a un conjunto de datos. Se guarda en JSON,
se vuelve a ejecutar sobre los mismos datos u otros, y sirve de base para generar código.

## Formato (versión 2)

```json
{
  "format": "databroom-pipeline",
  "version": 2,
  "databroom_version": "0.6.0",
  "datasets": {
    "clients": {"path": "clients.csv", "file_type": "csv", "read_options": {}}
  },
  "steps": [
    {"function": "normalize_keys", "args": [], "kwargs": {"columns": ["client_id"]}},
    {"function": "join", "args": [], "kwargs": {"other": "clients", "on": ["client_id"], "validate": "m:1"}},
    {"function": "validate", "args": [], "kwargs": {
      "checks": [{"type": "unique", "columns": ["loan_id"]}], "mode": "summary", "output": "report"}}
  ]
}
```

- `steps`: cada paso conserva la estructura de la versión 1 (`function`, `args`, `kwargs`). Los
  parámetros son JSON: condiciones y fórmulas como texto o DSL, y otros conjuntos de datos por alias.
- `datasets`: origen de los conjuntos usados por alias (cruces, concatenaciones, conciliaciones,
  integridad referencial). Las rutas relativas se resuelven desde la carpeta del archivo de pipeline.
  Los datasets producidos por los pasos (`output=...`) no se guardan: se recrean al ejecutar.

## Compatibilidad con versiones anteriores

Los pipelines de databroom <= 0.4 son una lista de pasos. Se cargan y ejecutan sin cambios: `migrate()`
los convierte en memoria a la versión 2. Los identificadores y parámetros de las 15 operaciones
originales no han cambiado. Un renombre futuro se registraría en `registry.LEGACY_ALIASES`.

## Uso

```python
from databroom import Broom

broom = Broom.from_file("loans.csv").add_dataset("clients", "clients.csv")
broom.normalize_keys(["client_id"]).join("clients", on=["client_id"], validate="m:1")
broom.save_pipeline("pipeline.json")

other = Broom.from_file("loans_2025.csv")
other.run_pipeline(path="pipeline.json")          # recarga clients.csv desde el pipeline
other.add_dataset("clients", "clients_2025.csv")   # o regístralo antes para usar otro archivo
```

```bash
databroom clean loans.csv --dataset clients=clients.csv \
  --step 'normalize_keys={"columns": ["client_id"]}' \
  --step 'join={"other": "clients", "on": ["client_id"], "validate": "m:1"}' \
  --pipeline-file pipeline.json -o clean.csv
databroom run loans_2025.csv pipeline.json --dataset clients=clients_2025.csv -o clean_2025.csv -c script.sql -l sql
```

En la GUI: pestaña *History & Pipeline* → *Run Saved Pipeline*. Registra antes en el panel *Datasets
adicionales* los datasets que el pipeline necesite.

## Historial, trazabilidad y reversibilidad

- Cada paso queda en el historial con sus parámetros normalizados, la hora, la forma antes y después,
  el porcentaje de faltantes y el esquema (columnas y tipos) antes y después. Algunas operaciones
  también registran detalles que dependen de los datos (por ejemplo, las categorías de `one_hot`).
  El esquema y los detalles se usan para generar el código y no se guardan en el JSON.
- `step_back()` deshace el último paso, también los datasets que produjo. `reset()` vuelve a los datos
  originales.
- Los parámetros se validan antes de ejecutar: un error no modifica los datos ni el historial.

## Editar el historial y reanudar la ejecución (0.8)

Las interfaces que guardan los pasos fuera de un `Broom` (por ejemplo, Databroom GUI, que los guarda en el
manifiesto del proyecto) trabajan sobre la lista de pasos con estas funciones:

- `databroom.core.history`: `insert_step`, `replace_step`, `move_step`, `set_enabled`, `remove_step` y
  `truncate`. Nunca modifican la lista recibida: devuelven un `HistoryChange` con la lista nueva y
  `first_affected`, el primer paso cuyo resultado puede cambiar. Los estados tras `steps[:first_affected]`
  siguen siendo válidos. `first_difference(antes, después)` calcula ese índice para dos listas cualesquiera.
  Un paso puede llevar claves propias de la interfaz (un id, una etiqueta): se conservan y no se comparan.
- `run_steps(broom, steps, start=k)` reanuda desde un estado ya calculado (el que deja `steps[:k]`), sin
  volver a ejecutar desde la fuente. Los pasos con `"enabled": false` se conservan pero no se ejecutan.
- `check_steps(datos, steps, start=0, sample_rows=1000)` ejecuta los pasos sobre una copia de las primeras
  filas e informa, paso a paso, `ok`, `error` (con el mensaje), `disabled` o `not_run`, junto con las
  columnas y tipos que deja cada uno. Se detiene en el primer error, igual que `run_steps`; los pasos que
  fallan solo se informan, nunca se borran. Con `sample_rows=None` usa todas las filas; sobre una muestra, un
  paso que depende de los valores puede comportarse distinto con los datos completos (`sampled`).

```python
from databroom import Broom
from databroom.core import history
from databroom.core.execution import check_steps, run_steps

steps = [...]                                        # pasos del pipeline v2
change = history.move_step(steps, 3, 1)
report = check_steps(Broom.from_file("ventas.csv"), change.steps)
if report.ok:
    kept = run_steps(Broom.from_file("ventas.csv"), steps, until=change.first_affected)
    state = run_steps(kept, change.steps, start=change.first_affected)
```

## Ediciones manuales (`edit_cells`, 0.8)

`edit_cells` guarda correcciones puntuales como un paso más del pipeline. Cada cambio es
`{"row": posición, "column": nombre, "old": valor anterior, "new": valor nuevo}`: `row` es la posición
(desde 0) en los datos que recibe el paso y `old` el valor que tenía la celda al editarla. Si al volver a
ejecutar el paso la celda ya no tiene `old` (se cambió un paso anterior o el archivo de origen), el paso se
detiene con un error en lugar de cambiar la celda equivocada. Los valores conservan el tipo de la columna
(números, `true`/`false`, fechas en texto ISO, texto) y `null` vacía la celda; en pandas, una columna entera
que recibe un vacío pasa a decimal, como al leer un CSV con blancos.

```json
{"function": "edit_cells", "args": [], "kwargs": {"edits": [
  {"row": 2, "column": "balance", "old": null, "new": 1800.0},
  {"row": 4, "column": "status", "old": "X", "new": "A"}
]}}
```

Se exporta a Broom, pandas, polars y R (el código generado repite la comprobación de `old`); no se traduce a
T-SQL, porque una tabla SQL no tiene un orden de filas estable. Para las interfaces, `databroom.core.ops.editing`
ofrece `cell_value(df, fila, columna)`, que devuelve el valor exacto de una celda como escalar JSON (para
`old`), y `parse_cell_text(df, columna, texto)`, que convierte lo que el usuario escribe o pega al tipo de la
columna (texto vacío = vacío; números con punto decimal; `true/false`, `sí/no`, `1/0`; fechas ISO) o lanza un
error con un mensaje para el usuario. `cell_parser(df, columna)` devuelve esa conversión para muchos valores de
una columna (lee el tipo una sola vez; su atributo `category` es el tipo de la columna).

## Snapshots de entradas secundarias (0.8)

`join`, `concat` y `reconcile` reciben otros datasets por alias. Cuando esa entrada es el resultado de
otros pasos (otro dataset de un proyecto de la GUI, por ejemplo), se congela en un **snapshot**: un
archivo Parquet con su SHA-256, su forma y su esquema (`databroom.core.snapshots`).

```python
from databroom.core.snapshots import write_snapshot, load_snapshot
from databroom.core.execution import run_steps

info = write_snapshot(clientes_df, "snapshots/clientes.parquet")  # SnapshotInfo: path, sha256, rows, columns, schema
broom.add_dataset("clientes", info.path, sha256=info.sha256)       # se comprueba el hash al cargar
run_steps(broom, pasos, datasets={"clientes": info})               # registra los alias antes de ejecutar
```

- `write_snapshot(df, ruta)` escribe primero en un archivo temporal de la misma carpeta y lo mueve a su sitio:
  un fallo nunca deja un snapshot a medias. Las columnas que mezclan tipos se guardan como texto.
- `load_snapshot(ruta, sha256=None, engine=None)` y `verify_snapshot(ruta, sha256)` lanzan `SnapshotError`
  si el archivo falta, no se puede leer o ya no es el que se registró.
- Una fuente de la sección `datasets` puede llevar `"sha256"`: al cargar el pipeline se comprueba y, si el
  archivo cambió, se detiene con un error (`OperationError`) antes de ejecutar ningún paso. Las fuentes sin
  `sha256` se comportan como antes.

```json
"datasets": {"clientes": {"path": "clientes.parquet", "file_type": "parquet", "read_options": {},
                          "sha256": "9f2c…"}}
```

- `run_steps(..., datasets={alias: valor})` / `register_datasets(broom, datasets)` aceptan un DataFrame,
  una ruta, un `SnapshotInfo` o una fuente `{"path", "file_type", "read_options", "sha256"}`. Los alias
  registrados siguen disponibles tras `step_back`, y `check_steps` / `preview_step` los usan.
- El código generado lee el snapshot como cualquier otra fuente Parquet; no repite la comprobación del hash.

## Seguridad

- Las expresiones nunca se evalúan con `eval` / `exec`.
- Un pipeline no puede cargar archivos pickle: hay que registrarlos explícitamente con
  `add_dataset(alias, ruta, trust_pickle=True)`. `trust_pickle` nunca se guarda en el JSON.
