"""
Spanish translations of the GUI texts.

Keys are the English source texts passed to ``t()`` in ``databroom/gui``. A
test checks that every one of them has an entry here (or in ``es_content``).
"""

# flake8: noqa: E501

MESSAGES = {
    # ----------------------------------------------------------------------
    # App, welcome screen and language
    # ----------------------------------------------------------------------
    "DataFrame cleaning assistant with one-click code export":
        "Asistente de limpieza de DataFrames con exportación de código en un clic",
    "Home": "Inicio",
    "Learn": "Aprende",
    "First time here? In the **Learn** tab you can try every operation on sample data, without loading any file.":
        "¿Primera vez? En la pestaña **Aprende** puedes probar cada operación con datos de ejemplo, sin cargar "
        "ningún archivo.",
    """
## Welcome to Databroom! 🧹

Upload a data file using the sidebar to get started with cleaning your DataFrame.

### Supported Operations:
- **Structure Operations** - Fix data format issues (promote headers, etc.)
- **Column Operations** - Clean column names and remove empty columns
- **Row Operations** - Clean row data and remove empty rows
- **Complete Cleaning** - Apply all operations with one click
- **Operation catalog** - Selection, cleaning, joins, aggregation, time series, transformations and validation

### Supported File Types:
- CSV and delimited text files (`.csv`, `.tsv`, `.txt`) - comma, semicolon, tab, pipe or a custom separator
- Excel files (`.xlsx`, `.xls`)
- JSON files (`.json`)
- Parquet files (`.parquet`)
- Pickle files (`.pkl`) - only after confirming you trust the file

### Features:
- **Interactive GUI** - Visual data cleaning with live preview
- **Code Generation** - Export reproducible Databroom, pandas, polars, R and SQL Server code
- **History Tracking** - Undo operations and track cleaning steps
- **One-click Export** - Download cleaned data and generated scripts
- **Automatic engine** - pandas for small files, polars for large ones (≥ 50 MB)
- **Parquet conversion** - Convert any file to Parquet for much faster future loads
""": """
## ¡Bienvenido a Databroom! 🧹

Carga un archivo de datos desde la barra lateral para empezar a limpiar tu DataFrame.

### Operaciones disponibles:
- **Operaciones de estructura** - Corrige problemas de formato (usar una fila como cabecera, etc.)
- **Operaciones de columnas** - Limpia los nombres de columna y elimina columnas vacías
- **Operaciones de filas** - Limpia los valores y elimina filas vacías
- **Limpieza completa** - Aplica todas las operaciones con un clic
- **Catálogo de operaciones** - Selección, limpieza, cruces, agregación, series temporales, transformaciones y validación

### Tipos de archivo admitidos:
- Archivos CSV y de texto delimitado (`.csv`, `.tsv`, `.txt`) - coma, punto y coma, tabulador, barra vertical o un separador personalizado
- Archivos Excel (`.xlsx`, `.xls`)
- Archivos JSON (`.json`)
- Archivos Parquet (`.parquet`)
- Archivos pickle (`.pkl`) - solo después de confirmar que confías en el archivo

### Características:
- **Interfaz interactiva** - Limpieza visual de datos con vista previa en vivo
- **Generación de código** - Exporta código reproducible de Databroom, pandas, polars, R y SQL Server
- **Historial** - Deshaz operaciones y sigue cada paso de limpieza
- **Exportación en un clic** - Descarga los datos limpios y los scripts generados
- **Motor automático** - pandas para archivos pequeños, polars para los grandes (≥ 50 MB)
- **Conversión a Parquet** - Convierte cualquier archivo a Parquet para cargarlo mucho más rápido la próxima vez
""",

    # ----------------------------------------------------------------------
    # Controls (step back / reset)
    # ----------------------------------------------------------------------
    "Step Back": "Deshacer",
    "Undo last operation": "Deshacer la última operación",
    "No operations to undo": "No hay operaciones que deshacer",
    "Stepped back to previous state": "Se volvió al estado anterior",
    "Cannot step back: {error}": "No se puede deshacer: {error}",
    "Reset all changes": "Descartar todos los cambios",
    "Reset to Original": "Volver al original",
    "Reset DataFrame to original state": "Devolver el DataFrame a su estado original",
    "Reset to original state": "Datos devueltos a su estado original",
    "Reload with latest code": "Recargar con el código más reciente",
    "Reload Broom": "Recargar Broom",
    "Recreate Broom instance with latest operations": "Crear de nuevo la instancia de Broom con las operaciones más recientes",
    "Broom reloaded with latest operations!": "¡Broom recargado con las operaciones más recientes!",
    "All new operations are now available": "Todas las operaciones nuevas ya están disponibles",
    "Error reloading Broom: {error}": "Error al recargar Broom: {error}",

    # ----------------------------------------------------------------------
    # Additional datasets and pickle consent
    # ----------------------------------------------------------------------
    "Pickle files can execute arbitrary code when they are loaded. Only open pickle files that you created yourself or that come from a source you trust.":
        "Los archivos pickle pueden ejecutar código arbitrario al cargarse. Abre solo archivos pickle creados por "
        "ti o que provengan de una fuente de confianza.",
    "I trust the source of this pickle file": "Confío en el origen de este archivo pickle",
    "Additional datasets": "Datasets adicionales",
    "Register other tables by alias for joins, concatenations, reconciliations and referential integrity checks.":
        "Registra otras tablas por alias para cruces, concatenaciones, conciliaciones e integridad referencial.",
    "File": "Archivo",
    "Register dataset": "Registrar dataset",
    "Dataset '{alias}' registered ({rows} × {cols})": "Dataset '{alias}' registrado ({rows} × {cols})",
    "Registered": "Registrados",
    "output of a step": "resultado de un paso",
    "source": "fuente",
    "No datasets registered.": "Sin datasets registrados.",

    # ----------------------------------------------------------------------
    # File upload and import
    # ----------------------------------------------------------------------
    "Data Upload": "Carga de datos",
    "Choose a file": "Elige un archivo",
    "Upload CSV / TXT / TSV, Excel, JSON, Parquet or pickle files (pickle only after confirming you trust it). Text files are read as delimited data and their separator is detected. Files of 50 MB or more are processed with polars automatically. Uploads are held in memory; start the GUI with `databroom gui --max-upload-mb N` to change the size limit.":
        "Carga archivos CSV / TXT / TSV, Excel, JSON, Parquet o pickle (pickle solo tras confirmar que confías en "
        "él). Los archivos de texto se leen como datos delimitados y su separador se detecta automáticamente. Los "
        "archivos de 50 MB o más se procesan con polars automáticamente. Los archivos cargados se guardan en "
        "memoria; inicia la GUI con `databroom gui --max-upload-mb N` para cambiar el límite de tamaño.",
    "Loaded: {name}": "Cargado: {name}",
    "{rows} rows × {cols} cols": "{rows} filas × {cols} columnas",
    "Re-configure Import": "Reconfigurar la importación",
    "Import Settings": "Opciones de importación",
    "Confirm that you trust the file to read it.": "Confirma que confías en el archivo para leerlo.",
    "Data Preview (First {n} rows)": "Vista previa (primeras {n} filas)",
    "Load Data": "Cargar datos",
    "Error generating preview: {error}": "Error al generar la vista previa: {error}",
    "Tip: Try changing the Separator or Encoding options above.":
        "Consejo: prueba a cambiar arriba el separador o la codificación.",
    "{size} → Auto picks **{engine}** ({reason})": "{size} → Auto elige **{engine}** ({reason})",
    "Engine": "Motor",
    "Auto (by file size)": "Auto (según el tamaño del archivo)",
    "pandas": "pandas",
    "polars": "polars",
    "pandas is used for small files and polars for large ones (≥ 50 MB). Override it here if you need a specific engine.":
        "pandas se usa para archivos pequeños y polars para los grandes (≥ 50 MB). Cámbialo aquí si necesitas "
        "un motor concreto.",
    "Separator": "Separador",
    "Comma (,)": "Coma (,)",
    "Semicolon (;)": "Punto y coma (;)",
    "Tab": "Tabulador",
    "Pipe (|)": "Barra vertical (|)",
    "Space": "Espacio",
    "Custom...": "Personalizado...",
    "Character between the values of a row. It is detected from the first lines of the file.":
        "Carácter que separa los valores de una fila. Se detecta a partir de las primeras líneas del archivo.",
    "Custom separator": "Separador personalizado",
    "A single character, for example ~ or ^. Type \\t for tab.":
        "Un solo carácter, por ejemplo ~ o ^. Escribe \\t para el tabulador.",
    "Type the separator: a single character (\\t for tab).":
        "Escribe el separador: un solo carácter (\\t para el tabulador).",
    "Encoding": "Codificación",
    "Sheet": "Hoja",
    "Data loaded successfully!": "¡Datos cargados correctamente!",
    "Error loading final data: {error}": "Error al cargar los datos: {error}",
    "Engine: **{engine}**": "Motor: **{engine}**",
    "**Polars couldn't read this file directly**, so it was read with pandas and converted to a temporary Parquet file. Processing continues on polars.":
        "**Polars no pudo leer este archivo directamente**, así que se leyó con pandas y se convirtió a un "
        "archivo Parquet temporal. El procesamiento continúa con polars.",
    "Reason: `{reason}`": "Motivo: `{reason}`",
    "Save the Parquet below and upload it next time: it loads much faster.":
        "Guarda el Parquet de abajo y cárgalo la próxima vez: se carga mucho más rápido.",
    "Save this Parquet": "Guardar este Parquet",
    "Convert to Parquet": "Convertir a Parquet",
    "Parquet files are smaller and load much faster. Download one to reuse it next time.":
        "Los archivos Parquet ocupan menos y se cargan mucho más rápido. Descarga uno para reutilizarlo la "
        "próxima vez.",
    "Data to convert": "Datos a convertir",
    "Original file": "Archivo original",
    "Current (cleaned) data": "Datos actuales (limpios)",
    "Converting to Parquet...": "Convirtiendo a Parquet...",
    "Error converting to Parquet: {error}": "Error al convertir a Parquet: {error}",
    "Ready: {name} ({size})": "Listo: {name} ({size})",
    "Download Parquet": "Descargar Parquet",

    # ----------------------------------------------------------------------
    # Sidebar operations
    # ----------------------------------------------------------------------
    "Cleaning Operations": "Operaciones de limpieza",
    "Targeted Operations": "Operaciones específicas",
    "Choose specific cleaning operations by category": "Elige operaciones de limpieza concretas por categoría",
    "Are you sure you want to apply all cleaning operations? This will clean both columns and rows.":
        "¿Seguro que quieres aplicar todas las operaciones de limpieza? Se limpiarán columnas y filas.",
    "Yes, Clean All": "Sí, limpiar todo",
    "Cancel": "Cancelar",
    "Clean All": "Limpiar todo",
    "Applies all cleaning operations to both columns and rows":
        "Aplica todas las operaciones de limpieza a columnas y filas",
    "Applied full clean on columns and rows": "Limpieza completa de columnas y filas",
    "Complete cleaning applied!": "¡Limpieza completa aplicada!",
    "Structure Operations": "Operaciones de estructura",
    "Fix data structure and format issues": "Corrige problemas de estructura y formato",
    "Promote Headers": "Usar una fila como cabecera",
    "Load data before promoting headers.": "Carga datos antes de cambiar la cabecera.",
    "Row index to promote (0 = first row)": "Fila que pasa a ser la cabecera (0 = primera fila)",
    "Select which row will become the new header row": "Elige qué fila será la nueva cabecera",
    "Remove promoted row after setting as headers": "Eliminar la fila después de usarla como cabecera",
    "Uncheck if you want to keep the original row in the dataset":
        "Desmárcalo si quieres conservar la fila original en los datos",
    "Apply Promote Headers": "Aplicar cabecera",
    "Please refresh the page - the promote_headers operation requires a page reload.":
        "Recarga la página: la operación promote_headers necesita recargarla.",
    "Tip: Press F5 or refresh your browser to reload the latest code.":
        "Consejo: pulsa F5 o recarga el navegador para cargar el código más reciente.",
    "Promoted row {row} to column headers": "La fila {row} pasó a ser la cabecera",
    "Row {row} promoted to headers!": "¡La fila {row} es ahora la cabecera!",
    "Rename Column": "Renombrar columna",
    "Load data to enable column rename.": "Carga datos para poder renombrar columnas.",
    "Column to rename": "Columna a renombrar",
    "New column name": "Nuevo nombre de la columna",
    "Provide a unique name for the column": "Escribe un nombre único para la columna",
    "Apply Rename": "Aplicar el nuevo nombre",
    "Provide a new column name.": "Escribe un nombre nuevo para la columna.",
    "Renamed column '{old}' to '{new}'": "Columna '{old}' renombrada a '{new}'",
    "Column '{old}' renamed to '{new}'": "Columna '{old}' renombrada a '{new}'",
    "The column order has not changed.": "El orden de las columnas no ha cambiado.",
    "Reordered columns; moved {details}": "Columnas reordenadas; se movió {details}",
    "Reordered columns": "Columnas reordenadas",
    "Drag columns into the desired order. Use the filter to find a column quickly, or the arrows to move it one step or straight to the start/end.":
        "Arrastra las columnas al orden que quieras. Usa el filtro para encontrar una columna rápido, o las "
        "flechas para moverla un puesto o directamente al principio o al final.",
    "Reset": "Restablecer",
    "Apply Reorder": "Aplicar el orden",
    "Reorder Columns": "Reordenar columnas",
    "Load data to reorder columns.": "Carga datos para reordenar las columnas.",
    "Columns reordered": "Columnas reordenadas",
    "Drag column names into the desired order.": "Arrastra los nombres de columna al orden que quieras.",
    "Reset to the current column order": "Volver al orden actual de las columnas",
    "Open a larger editor (handy for wide datasets)": "Abrir un editor más grande (útil con muchas columnas)",
    "Drop Columns": "Eliminar columnas",
    "Load data to drop columns.": "Carga datos para eliminar columnas.",
    "Columns to drop": "Columnas a eliminar",
    "Choose the columns that should be removed from the dataset": "Elige las columnas que se eliminarán de los datos",
    "Apply Drop Columns": "Eliminar las columnas",
    "Select at least one column to drop.": "Selecciona al menos una columna para eliminar.",
    "Dropped columns {columns}": "Columnas eliminadas: {columns}",
    "Dropped columns: {columns}": "Columnas eliminadas: {columns}",
    "Keep Columns": "Conservar columnas",
    "Load data to select columns to keep.": "Carga datos para elegir las columnas a conservar.",
    "Columns to keep (order matters)": "Columnas a conservar (el orden importa)",
    "Only the selected columns will remain; order is preserved as chosen":
        "Solo quedarán las columnas seleccionadas, en el orden elegido",
    "Apply Keep Columns": "Conservar las columnas",
    "Select at least one column to keep.": "Selecciona al menos una columna para conservar.",
    "Kept columns {columns}": "Columnas conservadas: {columns}",
    "Retained columns: {columns}": "Columnas conservadas: {columns}",
    "Column Operations": "Operaciones de columnas",
    "Clean and standardize column names": "Limpia y estandariza los nombres de columna",
    "Clean Columns": "Limpiar columnas",
    "Clean column names: snake_case + remove accents + remove empty":
        "Limpia los nombres de columna: snake_case + sin acentos + sin columnas vacías",
    "Tidied column names": "Nombres de columna limpios",
    "Column names cleaned!": "¡Nombres de columna limpios!",
    "Configure column cleaning options": "Configurar la limpieza de columnas",
    "Column Cleaning Configuration:": "Configuración de la limpieza de columnas:",
    "Empty threshold": "Umbral de vacío",
    "Columns with more missing values will be removed": "Se eliminan las columnas con más valores faltantes",
    "Keep original column case": "Conservar mayúsculas y minúsculas",
    "Don't convert to snake_case": "No convertir a snake_case",
    "Keep accents in columns": "Conservar acentos en las columnas",
    "Don't remove accents from column names": "No quitar los acentos de los nombres de columna",
    "Keep empty columns": "Conservar columnas vacías",
    "Don't remove empty columns": "No eliminar las columnas vacías",
    "Row Operations": "Operaciones de filas",
    "Clean and standardize row data": "Limpia y estandariza los valores de las filas",
    "Clean Rows": "Limpiar filas",
    "Clean row data: snake_case + remove accents + remove empty":
        "Limpia los valores: snake_case + sin acentos + sin filas vacías",
    "Tidied row values": "Valores de las filas limpios",
    "Row data cleaned!": "¡Valores de las filas limpios!",
    "Configure row cleaning options": "Configurar la limpieza de filas",
    "Row Cleaning Configuration:": "Configuración de la limpieza de filas:",
    "Keep original text case": "Conservar mayúsculas y minúsculas del texto",
    "Don't convert values to snake_case": "No convertir los valores a snake_case",
    "Keep accents in values": "Conservar acentos en los valores",
    "Don't remove accents from text values": "No quitar los acentos de los textos",
    "Skip text cleaning": "Omitir la limpieza de texto",
    "Don't clean text values at all": "No limpiar los textos",
    "Keep empty rows": "Conservar filas vacías",
    "Don't remove empty rows": "No eliminar las filas vacías",
    "Remove Empty Rows": "Eliminar filas vacías",
    "Empty Row Threshold": "Umbral de fila vacía",
    "Keep rows properly populated (0.9 = keep dense rows, drop sparse ones)":
        "Conserva las filas bien completas (0.9 = conservar las filas densas, eliminar las dispersas)",
    "Apply Remove Empty Rows": "Eliminar las filas vacías",
    "Removed empty rows (threshold={threshold})": "Filas vacías eliminadas (umbral={threshold})",
    "Empty rows removed!": "¡Filas vacías eliminadas!",

    # Column sorter (frontend texts)
    "Filter columns…": "Filtrar columnas…",
    "No columns match the filter.": "Ninguna columna coincide con el filtro.",
    "Drag to reorder · Alt+↑/↓ moves the focused column": "Arrastra para reordenar · Alt+↑/↓ mueve la columna seleccionada",
    "Column order": "Orden de las columnas",
    "original position": "posición original",
    "Move to first": "Mover al principio",
    "Move up": "Subir",
    "Move down": "Bajar",
    "Move to last": "Mover al final",
    "{n} moved": "{n} movidas",
    "Original order": "Orden original",

    # ----------------------------------------------------------------------
    # Operation catalog form
    # ----------------------------------------------------------------------
    "Operation catalog": "Catálogo de operaciones",
    "Base operations and predefined configurations (presets). The same ones as the API, the CLI and saved pipelines.":
        "Operaciones base y configuraciones predefinidas (presets). Las mismas que la API, el CLI y los "
        "pipelines guardados.",
    "Category": "Categoría",
    "Operation": "Operación",
    "See interactive example": "Ver ejemplo interactivo",
    "Apply": "Aplicar",
    "optional": "opcional",
    "'{param}': register a dataset in the datasets panel first":
        "'{param}': registra primero un dataset en el panel de datasets",

    # ----------------------------------------------------------------------
    # Data tabs
    # ----------------------------------------------------------------------
    "Current Data": "Datos actuales",
    "History & Pipeline": "Historial y pipeline",
    "Data Info": "Información de los datos",
    "Export Code": "Exportar código",
    "Validation & Datasets": "Validación y datasets",
    "Current DataFrame": "DataFrame actual",
    "Rows": "Filas",
    "Columns": "Columnas",
    "Missing %": "% faltantes",
    "Memory Usage": "Memoria usada",
    "Showing the first {shown} of {total} rows. Downloads include every row.":
        "Se muestran las primeras {shown} de {total} filas. Las descargas incluyen todas las filas.",
    "Prepare {format} download": "Preparar la descarga en {format}",
    "Building {format} file...": "Generando el archivo {format}...",
    "Download Cleaned {format}": "Descargar {format} limpio",
    "Large dataset: download files are built on request.":
        "Datos grandes: los archivos de descarga se generan cuando los pides.",
    "Cleaning History": "Historial de limpieza",
    "Run Saved Pipeline": "Ejecutar un pipeline guardado",
    "Upload Pipeline JSON File": "Cargar el archivo JSON del pipeline",
    "Upload a saved pipeline JSON file to run on current data":
        "Carga un pipeline guardado (JSON) para ejecutarlo sobre los datos actuales",
    "Pipeline loaded: {name}": "Pipeline cargado: {name}",
    "Contains {n} operations": "Contiene {n} operaciones",
    "Register these datasets in the sidebar before running it: {names}":
        "Registra estos datasets en la barra lateral antes de ejecutarlo: {names}",
    "Error loading pipeline: {error}": "Error al cargar el pipeline: {error}",
    "Run Pipeline": "Ejecutar pipeline",
    "Execute the loaded pipeline on current data": "Ejecuta el pipeline cargado sobre los datos actuales",
    "Pipeline executed successfully!": "¡Pipeline ejecutado correctamente!",
    "Applied {n} operations": "Se aplicaron {n} operaciones",
    "Error executing pipeline: {error}": "Error al ejecutar el pipeline: {error}",
    "Load data first before running a pipeline": "Carga datos antes de ejecutar un pipeline",
    "Upload a pipeline JSON file to run it": "Carga un archivo JSON de pipeline para ejecutarlo",
    "Save Current Pipeline": "Guardar el pipeline actual",
    "Pipeline filename:": "Nombre del archivo del pipeline:",
    "Name for the pipeline JSON file": "Nombre del archivo JSON del pipeline",
    "Save Pipeline": "Guardar pipeline",
    "Save the current cleaning operations as a reusable pipeline":
        "Guarda las operaciones actuales como un pipeline reutilizable",
    "Pipeline saved as: {name}": "Pipeline guardado como: {name}",
    "Download Pipeline File": "Descargar el archivo del pipeline",
    "Download the pipeline JSON file": "Descarga el archivo JSON del pipeline",
    "Pipeline saved but download preparation failed: {error}":
        "Pipeline guardado, pero falló la preparación de la descarga: {error}",
    "Failed to save pipeline to: {name}": "No se pudo guardar el pipeline en: {name}",
    "Error saving pipeline: {error}": "Error al guardar el pipeline: {error}",
    "Load data first before saving a pipeline": "Carga datos antes de guardar un pipeline",
    "Perform some cleaning operations first to save a pipeline":
        "Aplica primero alguna operación de limpieza para guardar un pipeline",
    "Current Session History": "Historial de la sesión",
    "Technical Details": "Detalles técnicos",
    "No cleaning operations performed yet.": "Todavía no se ha aplicado ninguna operación.",
    "{n} items": "{n} elementos",
    "Data Information": "Información de los datos",
    "`ydata-profiling` is not installed. Please install it to use automatic EDA features.":
        "`ydata-profiling` no está instalado. Instálalo para usar el análisis exploratorio automático.",
    "EDA Report Generated": "Informe exploratorio generado",
    "Regenerate Report": "Generar de nuevo el informe",
    "Generate Data Info": "Generar información de los datos",
    "Generating... This may take a minute for large datasets.":
        "Generando... Puede tardar un minuto con datos grandes.",
    "Large dataset: the report uses a random sample of {n} rows.":
        "Datos grandes: el informe usa una muestra aleatoria de {n} filas.",
    "Error generating report: {error}": "Error al generar el informe: {error}",
    "Export Cleaned Code": "Exportar el código de limpieza",
    "Perform some cleaning operations first to generate exportable code.":
        "Aplica primero alguna operación de limpieza para generar código exportable.",
    "Select programming language:": "Lenguaje de programación:",
    "Choose the language for code generation": "Elige el lenguaje del código generado",
    "Some steps cannot be translated faithfully to this language. The script stops at the first of them instead of producing different results:":
        "Algunos pasos no se pueden traducir fielmente a este lenguaje. El script se detiene en el primero de "
        "ellos en vez de dar resultados distintos:",
    "step {index} `{op}`: {reason}": "paso {index} `{op}`: {reason}",
    "Error generating {language} code: {error}": "Error al generar el código {language}: {error}",
    "Download {language} script": "Descargar el script de {language}",
    "Refresh Code": "Actualizar código",
    "Regenerate the code preview": "Genera de nuevo la vista previa del código",
    "Validation results and datasets": "Resultados de validación y datasets",
    "No named datasets yet. Run a validation with an 'output' name (e.g. mode='summary', output='report') or register datasets in the sidebar.":
        "Todavía no hay datasets con nombre. Ejecuta una validación con un nombre en 'output' (p. ej. "
        "mode='summary', output='report') o registra datasets en la barra lateral.",
    "validation result": "resultado de validación",
    "step output": "resultado de un paso",
    "Checks failed": "Reglas incumplidas",
    "Download CSV": "Descargar CSV",
    "Copy to clipboard: select the table above or download the CSV (the server's clipboard is not your clipboard).":
        "Copiar al portapapeles: selecciona la tabla de arriba o descarga el CSV (el portapapeles del servidor "
        "no es tu portapapeles).",

    # ----------------------------------------------------------------------
    # Learn tab (playground)
    # ----------------------------------------------------------------------
    "Learn: every operation with an interactive example": "Aprende: cada operación con un ejemplo interactivo",
    "Pick an operation, switch scenarios or edit the parameters: the result and the code update instantly. Nothing here changes your data.":
        "Elige una operación, cambia de escenario o edita los parámetros: el resultado y el código se "
        "actualizan al instante. Aquí nada modifica tus datos.",
    "Showing the example of `{name}`.": "Mostrando el ejemplo de `{name}`.",
    "base operation": "operación base",
    "preset": "preset",
    "original": "original",
    "deprecated": "obsoleta",
    "Deprecated operation: kept so that old pipelines keep working. Use `{replacement}`.":
        "Operación obsoleta: se conserva para que los pipelines antiguos sigan funcionando. Usa `{replacement}`.",
    "What it does": "Qué hace",
    "When to use it": "Cuándo usarla",
    "Catalog items covered: {items}": "Cubre del catálogo: {items}",
    "Tips and details": "Consejos y detalles",
    "Scenario": "Escenario",
    "This scenario shows an error on purpose, so you can see how validation protects you.":
        "Este escenario muestra un error a propósito, para que veas cómo te protege la validación.",
    "Data": "Datos",
    "Example: {label}": "Ejemplo: {label}",
    "My data (first {n} rows)": "Mis datos (primeras {n} filas)",
    "Both engines give the same result.": "Ambos motores dan el mismo resultado.",
    "The scenarios use columns of the sample data: adjust the parameters to your columns.":
        "Los escenarios usan columnas de los datos de ejemplo: ajusta los parámetros a tus columnas.",
    "Back to the scenario's values": "Volver a los valores del escenario",
    "This operation has no parameters.": "Esta operación no tiene parámetros.",
    "**Parameters**: change them and watch the result.": "**Parámetros**: cámbialos y observa el resultado.",
    "More optional parameters ({n})": "Más parámetros opcionales ({n})",
    "Input": "Entrada",
    "Result": "Resultado",
    "Result (dataset `{name}`)": "Resultado (dataset `{name}`)",
    "Values changed": "Valores modificados",
    "Your data does not change: the result is stored as dataset `{name}`.":
        "Tus datos no cambian: el resultado se guarda como dataset `{name}`.",
    "🟩 new · 🟨 changed · 🟥 removed · None = missing value":
        "🟩 nuevo · 🟨 modificado · 🟥 eliminado · None = valor faltante",
    "Other datasets used in the example: {names}": "Otros datasets usados en el ejemplo: {names}",
    "**Under the hood**: this preset is a shortcut that runs as:":
        "**Por dentro**: este preset es un atajo que se ejecuta como:",
    "The same step in code": "El mismo paso en código",
    "This is how the step looks in a saved pipeline (.json).": "Así queda el paso en un pipeline guardado (.json).",
    "It does not translate to {language} with the same semantics: {problem}. The exported script stops at this step instead of giving a different result.":
        "No se traduce a {language} con la misma semántica: {problem}. El script exportado se detiene en este "
        "paso en vez de dar otro resultado.",
    "Parameter reference": "Referencia de parámetros",
    "Parameter": "Parámetro",
    "Kind": "Tipo",
    "Description": "Descripción",
    "Load a file in the sidebar to apply this operation to your data.":
        "Carga un archivo en la barra lateral para aplicar esta operación a tus datos.",
    "This original operation is in the sidebar, in its own section.":
        "Esta operación original está en la barra lateral, en su propia sección.",
    "Use this operation on my data": "Usar esta operación con mis datos",
    "Loads the operation and these parameters into the sidebar's «📚 Operation catalog» form, so you can review them and apply them to your data.":
        "Carga la operación y estos parámetros en el formulario «📚 Catálogo de operaciones» de la barra "
        "lateral, para revisarlos y aplicarlos a tus datos.",
    "Done: open «📚 Operation catalog» in the sidebar, review the parameters and press Apply.":
        "Listo: abre «📚 Catálogo de operaciones» en la barra lateral, revisa los parámetros y pulsa Aplicar.",
    "Adjust there: {names} (they used columns or datasets your data does not have).":
        "Ajusta allí: {names} (usaban columnas o datasets que tus datos no tienen).",
}
