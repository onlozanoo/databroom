# Cobertura funcional del catálogo de operaciones

Este documento compara databroom con el diccionario de 44 operaciones usado en
procesos de validación de modelos. El diccionario es un **catálogo de cobertura
funcional**: no impone una función por operación. Cada ítem se resuelve con una
operación base, un *preset* (configuración predefinida de una operación base) o
una composición reproducible de operaciones.

Leyenda: **D** disponible · **P** parcialmente disponible · **C** componible ·
**N** no disponible.

## 1. Matriz de cobertura inicial (v0.4.1, antes de la ampliación)

| # | Categoría | Operación | Estado | Responsable actual / carencia |
|---|---|---|---|---|
| 1 | Entrada y salida | Importación de datos | P | `core/file_io.read_file` (csv/tsv/txt, excel, json/ndjson, parquet; puente Parquet para polars). Sin pickle |
| 2 | Entrada y salida | Exportación de datos | P | `file_io.write_file`, `Broom.save` / `to_parquet`. Sin portapapeles |
| 3 | Selección | Selección de variables | D | `keep_columns`, `drop_columns` (`backends/pandas_ops`, `polars_ops`). Sin selección por tipo o patrón |
| 4 | Selección | Filtrado de observaciones | N | — |
| 5 | Limpieza | Tratamiento de valores faltantes | P | `remove_empty_rows`, `remove_empty_cols` (solo por umbral). Sin imputación, sin subconjuntos, sin indicadores |
| 6 | Limpieza | Eliminación de duplicados | N | Solo la métrica `engine.duplicate_count` |
| 7 | Limpieza | Normalización de texto | P | `clean_rows` / `normalize_values` (acentos y snake_case sobre todas las columnas). Sin strip/replace por columna |
| 8 | Limpieza | Sustitución de valores | N | — |
| 9 | Estandarización | Conversión de tipos | N | — |
| 10 | Estandarización | Fechas y periodos | N | — |
| 11 | Estandarización | Homologación de identificadores | N | `clean_rows` no permite elegir columnas |
| 12 | Estructuración | Renombramiento de variables | P | `rename_column`, `clean_columns`, `standardize_column_names`. Sin renombrado en bloque |
| 13 | Estructuración | Reorganización de datos | P | `reorder_columns`, `drop_columns`, `promote_headers`, `remove_n_rows`. Sin índice de fila |
| 14 | Estructuración | Ordenamiento de observaciones | N | — |
| 15 | Integración | Concatenación | N | No existe el concepto de múltiples datasets |
| 16 | Integración | Cruce (merge) | N | Ídem |
| 17 | Integración | Producto cartesiano | N | Ídem |
| 18 | Agregación | Agrupación | N | — |
| 19 | Agregación | Estadísticas agregadas | N | Solo el perfilado ydata en la GUI (no es una operación) |
| 20 | Agregación | Frecuencias y cardinalidad | N | Ídem |
| 21 | Agregación | Transformaciones dentro de grupos | N | — |
| 22 | Series temporales | Rezagos y adelantos | N | — |
| 23 | Series temporales | Diferencias temporales | N | — |
| 24 | Series temporales | Ventanas temporales | N | — |
| 25 | Series temporales | Indicadores acumulados | N | — |
| 26 | Transformación | Variables derivadas | N | — |
| 27 | Transformación | Recodificación | N | — |
| 28 | Transformación | Clasificación condicional | N | — |
| 29 | Transformación | Variables indicadoras | N | — |
| 30 | Transformación | Funciones matemáticas | N | — |
| 31 | Transformación | Razones, tasas y proporciones | N | — |
| 32 | Transformación | Promedios ponderados | N | — |
| 33 | Transformación | Descuento de flujos | N | — |
| 34 | Transformación | Factores de ajuste | N | — |
| 35 | Transformación | Acumulación de magnitudes | N | — |
| 36 | Transformación | Límites y restricciones | N | — |
| 37 | Validación | Comparación de resultados | N | — |
| 38 | Validación | Conciliación de registros | N | — |
| 39 | Validación | Cuantificación de discrepancias | N | — |
| 40 | Validación | Verificación de unicidad | N | Solo `engine.duplicate_count` (filas completas) |
| 41 | Validación | Integridad referencial | N | — |
| 42 | Validación | Dominios y formatos | N | — |
| 43 | Validación | Consistencia temporal | N | — |
| 44 | Validación | Evaluación de completitud | P | Métricas `engine.missing_counts` / `percent_missing` en el historial; no es una operación |

Resumen inicial: 1 D, 7 P, 0 C, 36 N.

## 2. Funcionalidades faltantes o incompletas

- **Motor de condiciones y expresiones**: no hay forma serializable de expresar
  filtros, reglas o fórmulas. Lo necesitan el filtrado, la clasificación
  condicional, las variables derivadas, las ventanas temporales y la validación.
- **Múltiples datasets**: no hay registro de datasets secundarios, ni en la API,
  ni en la GUI, ni en el CLI, ni en el JSON de pipeline. Lo necesitan la
  integración, la conciliación y la integridad referencial.
- **Agregación y ventanas**: no hay groupby, agregados, transformaciones por
  grupo, rezagos ni acumulados.
- **Validación**: no hay operaciones que evalúen sin modificar el dataset ni que
  produzcan resultados reutilizables.
- **Generación de código**: solo hay Broom (Python) y R. No hay pandas ni polars
  nativos ni SQL. Las operaciones desconocidas se traducen a comentarios
  `# TODO` en R, lo que genera código silenciosamente distinto.
- **Defectos detectados**:
  - `Broom.run_pipeline` invierte los argumentos al llamar a
    `CleaningPipeline.run_pipeline`.
  - `CodeGenerator.load_history` elimina pasos repetidos en todo el historial,
    lo que rompe la equivalencia.
  - `load_pipeline` devuelve `None` ante un JSON inválido.
  - Las traducciones R de `remove_empty_cols` / `remove_empty_rows` no
    reproducen exactamente el umbral `int(threshold * n)`.
  - El CLI exige una opción escrita a mano por cada operación.

## 3. Matriz de cobertura final

<!-- matrix:start -->

Generada con `python tools/gen_docs.py` (ejecuta cada ejemplo del catálogo en pandas y polars y genera
su código en cada lenguaje). `ok`: se ejecuta / se traduce; `n/a`: entrada-salida (API, CLI, GUI).

| # | Categoría | Operación | Estado | Resuelto por | pandas | polars | Broom | pandas (código) | polars (código) | R | SQL Server |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Entrada y salida | Importación de datos | D | Broom.from_file, Broom.from_pickle, Broom.add_dataset | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2 | Entrada y salida | Exportación de datos | D | Broom.save, Broom.to_parquet, Broom.to_clipboard | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 3 | Selección | Selección de variables | D | select_columns, keep_columns, drop_columns | ok | ok | ok | ok | ok | ok | ok |
| 4 | Selección | Filtrado de observaciones | D | filter_rows | ok | ok | ok | ok | ok | ok | ok |
| 5 | Limpieza | Tratamiento de valores faltantes | D | handle_missing, remove_empty_rows, remove_empty_cols | ok | ok | ok | ok | ok | ok | ok |
| 6 | Limpieza | Eliminación de duplicados | D | drop_duplicates | ok | ok | ok | ok | ok | ok | ok |
| 7 | Limpieza | Normalización de texto | D | transform_text, clean_rows | ok | ok | ok | ok | ok | ok | ok |
| 8 | Limpieza | Sustitución de valores | D | replace_values, case_when | ok | ok | ok | ok | ok | ok | ok |
| 9 | Estandarización | Conversión de tipos de datos | D | cast_types | ok | ok | ok | ok | ok | ok | ok |
| 10 | Estandarización | Transformación de fechas y periodos | D (preset) | date_transform, derive | ok | ok | ok | ok | ok | ok | ok |
| 11 | Estandarización | Homologación de identificadores | D (preset) | normalize_keys, join | ok | ok | ok | ok | ok | ok | ok |
| 12 | Estructuración | Renombramiento de variables | D | rename_columns, rename_column, clean_columns | ok | ok | ok | ok | ok | ok | ok |
| 13 | Estructuración | Reorganización de datos | D | reorder_columns, add_row_index, drop_columns, promote_headers | ok | ok | ok | ok | ok | ok | ok |
| 14 | Estructuración | Ordenamiento de observaciones | D | sort_rows | ok | ok | ok | ok | ok | ok | ok |
| 15 | Integración | Concatenación de conjuntos de datos | D | concat | ok | ok | ok | ok | ok | ok | ok |
| 16 | Integración | Cruce de conjuntos de datos | D | join | ok | ok | ok | ok | ok | ok | ok |
| 17 | Integración | Producto cartesiano | D | join | ok | ok | ok | ok | ok | ok | ok |
| 18 | Agregación | Agrupación de observaciones | D | aggregate | ok | ok | ok | ok | ok | ok | ok |
| 19 | Agregación | Cálculo de estadísticas agregadas | D | aggregate | ok | ok | ok | ok | ok | ok | ok |
| 20 | Agregación | Cálculo de frecuencias y cardinalidad | D (preset) | value_counts, aggregate | ok | ok | ok | ok | ok | ok | ok |
| 21 | Agregación | Transformaciones dentro de grupos | D | window | ok | ok | ok | ok | ok | ok | ok |
| 22 | Series temporales | Generación de rezagos y adelantos | D (preset) | lag, lead, window | ok | ok | ok | ok | ok | ok | ok |
| 23 | Series temporales | Cálculo de diferencias temporales | D (preset) | date_diff | ok | ok | ok | ok | ok | ok | ok |
| 24 | Series temporales | Construcción de ventanas temporales | D (preset) | time_window_flag, filter_rows | ok | ok | ok | ok | ok | ok | ok |
| 25 | Series temporales | Construcción de indicadores acumulados | D (preset) | cumulative_flag, window | ok | ok | ok | ok | ok | ok | ok |
| 26 | Transformación | Construcción de variables derivadas | D | derive | ok | ok | ok | ok | ok | ok | ok |
| 27 | Transformación | Recodificación de variables | D | replace_values | ok | ok | ok | ok | ok | ok | ok |
| 28 | Transformación | Clasificación condicional | D (preset) | case_when, bin_values | ok | ok | ok | ok | ok | ok | ok |
| 29 | Transformación | Creación de variables indicadoras | D | one_hot, flag | ok | ok | ok | ok | ok | ok | ok |
| 30 | Transformación | Aplicación de funciones matemáticas | D (preset) | math_transform, derive | ok | ok | ok | ok | ok | ok | ok |
| 31 | Transformación | Cálculo de razones, tasas y proporciones | D (preset) | ratio | ok | ok | ok | ok | ok | ok | ok |
| 32 | Transformación | Cálculo de promedios ponderados | D (preset) | weighted_average | ok | ok | ok | ok | ok | ok | ok |
| 33 | Transformación | Descuento de flujos financieros | D (preset) | discount_cashflow | ok | ok | ok | ok | ok | ok | ok |
| 34 | Transformación | Aplicación de factores de ajuste | D (preset) | apply_factor | ok | ok | ok | ok | ok | ok | ok |
| 35 | Transformación | Acumulación de magnitudes | D (preset) | cumulative_sum, aggregate | ok | ok | ok | ok | ok | ok | ok |
| 36 | Transformación | Aplicación de límites y restricciones | D (preset) | clip_values | ok | ok | ok | ok | ok | ok | ok |
| 37 | Validación | Comparación de resultados | D | validate | ok | ok | ok | ok | ok | ok | ok |
| 38 | Validación | Conciliación de registros | D | reconcile | ok | ok | ok | ok | ok | ok | ok |
| 39 | Validación | Cuantificación de discrepancias | D | reconcile, validate | ok | ok | ok | ok | ok | ok | ok |
| 40 | Validación | Verificación de unicidad | D | validate | ok | ok | ok | ok | ok | ok | ok |
| 41 | Validación | Verificación de integridad referencial | D | validate | ok | ok | ok | ok | ok | ok | ok |
| 42 | Validación | Validación de dominios y formatos | D | validate | ok | ok | ok | ok | ok | ok | ok |
| 43 | Validación | Validación de consistencia temporal | D | validate | ok | ok | ok | ok | ok | ok | ok |
| 44 | Validación | Evaluación de completitud | D | validate | ok | ok | ok | ok | ok | ok | ok |

<!-- matrix:end -->

Resumen final: **44 de 44** operaciones disponibles (antes: 1 disponible, 7 parciales y 36 no
disponibles). Las 42 operaciones de procesamiento se ejecutan en pandas y en polars con resultados
idénticos y se exportan a Broom, pandas, polars, R y SQL Server. Las 2 operaciones de entrada y salida
se usan desde la API, el CLI y la GUI.

## 4. Limitaciones identificadas

Las limitaciones son de construcciones concretas, no de los ítems del catálogo. Cuando un paso no se
puede traducir con la misma semántica, la generación falla con `UntranslatableStepError` y nombra el paso
y el motivo. Con `strict=False` (CLI `--allow-partial-code`) el script incluye una parada explícita en ese
paso: `raise` en Python, `stop()` en R y `THROW` en SQL. Nunca se genera código silenciosamente distinto.

**SQL Server (T-SQL, 2019+)**

- No traducibles:
  - Expresiones regulares: `matches()`, `regex` en `validate`, `replace` con `regex=True`, `match="regex"`
    y `normalize_keys` con `remove`.
  - Quitar acentos y normalizar espacios: `remove_accents`, `collapse_spaces`, `clean_rows` /
    `normalize_values` / `standardize_values`. Requieren NFKD Unicode y expresiones regulares.
  - `promote_headers`: requeriría SQL dinámico.
  - Convertir decimales a texto (`cast_types` a `str` desde float): Python usa la representación más corta
    del número.
  - Formatos de fecha personalizados en `cast_types`: solo se admite ISO 8601.
  - `zero_division="inf"`: SQL Server no representa infinitos.
  - `nunique` como función de ventana.
  - `mode` agrupado por columnas de texto.
- Orden de filas: las tablas SQL no tienen orden. El script numera las filas al cargar (`[_db_row]`)
  según `sql_order_column` o, si no se indica, según el orden de lectura de SQL Server. Indique la
  columna de orden para operaciones sensibles al orden.
- Resultados que dependen de los datos y se fijan al generar el código (columnas que conserva
  `remove_empty_cols`, categorías de `one_hot`): el script incluye guardas que lanzan `THROW` si otros
  datos producirían un resultado distinto.
- Comparaciones de texto: se usan collation binaria y longitud, porque SQL Server por defecto no
  distingue mayúsculas e ignora espacios finales. En `isin` y en el orden con espacios finales puede
  haber diferencias residuales.
- `round` replica el redondeo al par de numpy. El `ROUND` nativo de SQL Server no se usa.

**R (tidyverse)**

- No traducible: convertir decimales a texto (`cast_types` a `str` desde float). R no reproduce la
  representación de Python.
- El código R se genera para todas las demás operaciones e incluye helpers con la misma semántica
  (moda, relleno con ceros con signo, acumulados que ignoran faltantes, redondeo al par, división
  segura, etc.). En el entorno de desarrollo no había R instalado: la equivalencia del código R se
  verificó por revisión y su generación se prueba, pero **no se ejecuta en los tests**.
- Requiere dplyr >= 1.1 (`pick`, `case_match`, `join_by`, `cross_join`).

**pandas frente a polars (motores)**

- Diferencias de bajo nivel documentadas, que no aparecen en los casos de prueba:
  - Python considera espacios los caracteres `\x1c`-`\x1f` y polars no (afecta a `strip`).
  - Las expresiones regulares siguen la sintaxis de Python en pandas y la de Rust en polars. Por eso
    se rechazan *look-around* y retroreferencias en los patrones.
  - El texto de números muy grandes o muy pequeños puede diferir (`1e+16` frente a
    `10000000000000000`).
  - La inferencia de fechas con formatos mezclados en una misma columna puede diferir.
- pandas no tiene tipo fecha sin hora: las fechas se representan como `datetime64` a medianoche.

**Seguridad**

- No se usa `eval` ni `exec`: las expresiones se analizan con una lista blanca de sintaxis.
- Pickle solo se lee con `trust_pickle=True` (CLI `--trust-pickle`, GUI con confirmación explícita). Un
  archivo de pipeline nunca puede conceder esa confianza y nunca se guarda.

## 5. Decisiones de arquitectura

- **Catálogo frente a estructura**: las 44 operaciones se resuelven con 20 operaciones base nuevas y
  presets, más las 15 originales. Los presets (por ejemplo `discount_cashflow`, `apply_factor`, `ratio`,
  `clip_values`, `case_when` o `bin_values`) se expanden en operaciones base, sobre todo `derive`, y
  comparten un único motor de expresiones.
- **Registro único** (`core/registry.py`): esquema de parámetros serializable, validación antes de
  ejecutar, categoría y tipo (transformación, integración, validación). API, CLI, GUI, pipelines y
  generadores leen el mismo registro. Los métodos de `Broom` se generan desde él.
- **Motor de expresiones** (`core/expr`): IR común. pandas se interpreta, polars se compila y se imprime
  a pandas, polars, R y T-SQL con la misma semántica.
- **Backends espejo** (`core/backends/pandas`, `core/backends/polars`): mismas funciones y semántica.
  El código pandas o polars exportado copia esas funciones, así que reproduce el motor sin depender de
  databroom.
- **Datasets con nombre** (`core/datasets.py`): los pipelines referencian otros conjuntos por alias. El
  parámetro `output` guarda resultados (por ejemplo, informes de validación) como datasets que pueden
  usar los pasos siguientes. `step_back` también los deshace.
- **Validación separada de transformación**: `validate` y `reconcile` no modifican los datos salvo que
  se pida (`mode="flag"`). Producen indicadores por fila, registros que incumplen y estadísticas por
  regla y grupo.
- **Compatibilidad**: el formato de pipeline v2 conserva la estructura de cada paso v1. Los pipelines v1
  (lista de pasos) se migran al cargarlos. Los 15 identificadores originales y sus parámetros no
  cambian, y existe `LEGACY_ALIASES` para futuros renombres.
- **Verificación**:
  - Cada operación se prueba en ambos motores y con el código Broom, pandas y polars generado.
  - El T-SQL se ejecuta contra SQL Server real cuando `DATABROOM_MSSQL` está definido.
  - El catálogo de 44 ítems tiene una prueba de aceptación propia.
