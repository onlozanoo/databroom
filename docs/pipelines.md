# Pipelines

Un pipeline es la lista reproducible de operaciones aplicadas a un conjunto de datos. Se guarda en JSON,
se vuelve a ejecutar sobre los mismos datos u otros, y sirve de base para generar código.

## Formato (versión 2)

```json
{
  "format": "databroom-pipeline",
  "version": 2,
  "databroom_version": "0.5.0",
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

## Seguridad

- Las expresiones nunca se evalúan con `eval` / `exec`.
- Un pipeline no puede cargar archivos pickle: hay que registrarlos explícitamente con
  `add_dataset(alias, ruta, trust_pickle=True)`. `trust_pickle` nunca se guarda en el JSON.
