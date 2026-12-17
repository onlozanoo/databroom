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

## Seguridad

- Las expresiones nunca se evalúan con `eval` / `exec`.
- Un pipeline no puede cargar archivos pickle: hay que registrarlos explícitamente con
  `add_dataset(alias, ruta, trust_pickle=True)`. `trust_pickle` nunca se guarda en el JSON.
