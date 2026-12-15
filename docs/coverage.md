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
