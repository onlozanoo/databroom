# Guía para añadir operaciones en Databroom

Las operaciones se declaran una sola vez en el **registro** (`src/databroom/core/registry.py`). A partir de
esa declaración quedan disponibles automáticamente en:

- la API (`broom.<operación>(...)` y `broom.apply("<operación>", ...)`);
- los pipelines JSON (guardar, cargar, reejecutar, `step_back`);
- el CLI (`--step '<operación>={...}'`, `databroom list`);
- la GUI (panel *Catálogo de operaciones*, formulario generado desde los parámetros);
- la documentación (`python tools/gen_docs.py`).

Antes de añadir una operación nueva, comprueba si se puede resolver con las existentes. El diccionario
de operaciones es un catálogo de cobertura, no una estructura obligatoria. Muchas necesidades son
**presets** de operaciones base, sobre todo de `derive`, que usa el motor de expresiones.

## 1. ¿Preset u operación base?

| Si la operación… | Usa |
|---|---|
| es una fórmula o condición sobre columnas | un **preset** que se expanda en `derive` / `case_when` |
| combina operaciones existentes | un **preset** con varias operaciones en `expand` |
| necesita una lógica de datos nueva (agrupaciones, cruces, reorganización) | una **operación base** |

### Preset (caso habitual)

```python
# src/databroom/core/ops/transformation.py
from databroom.core.registry import Param, preset

preset(
    "margin",
    category="transformation",
    summary="Margin: (revenue - cost) / revenue",
    params=[Param("revenue", "column"), Param("cost", "column"), Param("alias", "new_column", default="margin")],
    expand=lambda p: [("derive", {"expressions": {
        p["alias"]: f"({quote_column(p['revenue'])} - {quote_column(p['cost'])}) / {quote_column(p['revenue'])}"}})],
    example={"revenue": "sales", "cost": "cost"},
)
```

Al expandirse en operaciones base, un preset no necesita backends ni emisores propios: pandas, polars,
Broom, R y SQL usan el código de esas operaciones.

### Operación base

1. **Implementación espejo** en `core/backends/pandas/<familia>.py` y `core/backends/polars/<familia>.py`,
   con el mismo nombre, la misma firma y la misma semántica: faltantes = null y NaN, orden de filas
   definido, mismas reglas de empate.
2. **Operación pública** en `core/ops/<familia>.py` con el decorador `@operation`:

   ```python
   from databroom.core.registry import Param, operation
   from databroom.core.ops._common import backend, require_columns

   @operation(
       category="cleaning",
       params=[Param("columns", "columns"), Param("width", "int", default=5, min=1)],
       example={"columns": ["code"], "width": 8},
   )
   def pad_codes(df, columns, width=5):
       """Left-pad codes with zeros."""
       return backend(df, "table").pad_codes(df, columns, width)
   ```

   - Los `Param` definen tipo (`column`, `columns`, `int`, `float`, `bool`, `choice`, `mapping`, `list`,
     `condition`, `expression`, `dataset`, `datasets`, ...), valor por defecto y ayuda. El registro valida
     y normaliza los parámetros **antes** de ejecutar, con los mismos mensajes en ambos motores.
   - Los parámetros deben ser serializables a JSON. Los otros conjuntos de datos se pasan por alias
     (`Param("other", "dataset")`).
   - `supports_output=True` añade el parámetro `output` (guardar el resultado como dataset).
   - `resolve=` registra en el historial detalles que dependen de los datos y que necesitan los
     generadores de código (por ejemplo, las categorías de `one_hot`).
   - `kind=VALIDATION` / `INTEGRATION` clasifica la operación.
3. **Importa el módulo** en `core/ops/__init__.py` si es una familia nueva.
4. **Emisores de código**: en `generators/emitters/{pandas,polars,r,tsql}.py` registra un manejador con
   `@emitter.handles("pad_codes")`.
   - pandas y polars suelen copiar la función del backend (`_inline(state, T.pad_codes)`), lo que
     garantiza la equivalencia.
   - Si un lenguaje no puede reproducir la semántica, lanza `Unsupported("motivo")`. Nunca generes
     código aproximado.
   - El emisor Broom no necesita cambios.

### Guía interactiva

Toda operación necesita una guía en `src/databroom/core/guides.py`: título, *qué hace*, *cuándo usarla* y uno o
más escenarios que se ejecuten sobre una de las tablas de ejemplo (`DATA`). La pestaña **🎓 Aprende** de la
GUI y `databroom list <operación> --demo` la muestran.

```python
Guide("pad_codes", "Rellenar códigos con ceros",
      "Rellena los códigos con ceros a la izquierda hasta un ancho fijo.",
      "Para homologar códigos numéricos guardados como texto.",
      "prestamos", [S("Ancho 8", {"columns": ["client_id"], "width": 8})], ["loan_id", "client_id"]),
```

- Usa `fails=True` en un escenario que muestre a propósito un error de validación.
- Usa `datasets=[...]` si la operación lee otro dataset de ejemplo (`clients`, `loans_q2`, `system_b`).
- Si un parámetro no tiene `help` en el registro, añade su explicación a `COMMON_PARAM_HELP`.

`tests/core/test_guides.py` comprueba tres cosas:
- que toda operación tenga su guía;
- que todo parámetro esté explicado;
- que cada escenario funcione igual en pandas y polars.

## 2. Pruebas

Añade casos al arnés de equivalencia (`tests/codegen_support.py`) en el archivo de tests de la familia,
siguiendo `tests/core/test_catalog_ops.py`:

- mismo resultado en pandas y polars (`test_engines_agree`);
- el código Broom, pandas y polars generado reproduce el resultado (`test_generated_python_matches_engine`);
- el R se genera sin huecos;
- el T-SQL coincide en SQL Server real si defines `DATABROOM_MSSQL='(localdb)\MSSQLLocalDB'`;
- casos límite (faltantes, datos vacíos, tipos incompatibles) y errores de validación.

Si la operación cubre un ítem del catálogo, actualiza `core/catalog.py`. Después regenera la
documentación con `python tools/gen_docs.py`; `tests/test_docs.py` comprueba que no falte ninguna
operación.

## 3. Compatibilidad

No cambies el identificador ni los parámetros de una operación existente: los pipelines guardados
dejarían de funcionar. Si un renombre es imprescindible, añade la correspondencia en
`registry.LEGACY_ALIASES` y un test con un pipeline antiguo en `tests/fixtures/pipelines/`.
