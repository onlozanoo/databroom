# Guía para añadir nuevas operaciones de limpieza en Databroom

Esta guía explica paso a paso cómo añadir nuevas operaciones de limpieza (`cleaning_ops`) al proyecto Databroom.

## 📋 Resumen del proceso

Para añadir una nueva operación de limpieza a Databroom necesitas hacer cambios en **5 archivos principales**:

1. **`databroom/core/backends/pandas_ops.py` + `polars_ops.py`** - La implementación para cada motor (pandas y polars)
2. **`databroom/core/cleaning_ops.py`** - El dispatcher público (validación + envío al motor correcto)
3. **`databroom/core/broom.py`** - El método wrapper para la API fluida
4. **`databroom/generators/base.py`** - La generación de código R + valores por defecto
5. **`databroom/cli/commands.py`** - Integración CLI (parámetros y flags)
6. **`databroom/gui/components/operations.py`** - Integración GUI (botones y configuración)

> ⚙️ **Dos motores:** Databroom elige pandas (< 50 MB) o polars (≥ 50 MB) al cargar un archivo.
> Toda operación **debe** tener una versión pandas y un espejo polars con el mismo nombre y firma.
> `tests/core/test_backend_parity.py` falla si falta el espejo o si los resultados difieren.

## 🔧 Paso a paso detallado

### **Paso 1: Implementaciones por motor (`backends/pandas_ops.py` y `backends/polars_ops.py`)**

```python
# backends/pandas_ops.py
def tu_operacion(df: pd.DataFrame, param1: tipo = default) -> pd.DataFrame:
    """Descripción corta."""
    result_df = df.copy()
    # Tu lógica pandas aquí
    return result_df

# backends/polars_ops.py  (mismo nombre, misma firma, mismo resultado)
def tu_operacion(df: pl.DataFrame, param1: tipo = default) -> pl.DataFrame:
    """Descripción corta."""
    # Tu lógica polars aquí (con expresiones, sin bucles por fila)
    return df.with_columns(...)
```

Añade también el nombre a `PRIMITIVE_OPERATIONS` en `backends/__init__.py`.
La lógica de texto compartida (acentos, snake_case, listas de columnas) vive en `backends/_text.py`.

### **Paso 1b: Dispatcher público (`cleaning_ops.py`)**

```python
def tu_operacion(df, param1: tipo = default):
    """Descripción que aparece en CLI/GUI."""
    backend = _impl(df)          # valida pandas/polars y elige el módulo
    # validaciones de parámetros comunes a ambos motores aquí
    return backend.tu_operacion(df, param1=param1)
```

**Requisitos:** Validar en el dispatcher (mensajes idénticos para ambos motores), no modificar el DataFrame de entrada, retornar DataFrame. La primera línea del docstring es la ayuda del CLI.

### **Paso 2: Método wrapper (`broom.py`)**

```python
def tu_operacion(self, param1=default):
    """Descripción de la operación."""
    debug_log(f"tu_operacion called with params: param1={param1}", "BROOM")
    self.pipeline.execute_operation('tu_operacion', param1=param1)
    return self
```

**Requisitos:** Mismo nombre, llamar a `execute_operation()`, retornar `self`.

### **Paso 3: Código R y defaults (`base.py`)**

**Añadir defaults para código más limpio:**
```python
self.function_defaults = {
    'tu_operacion': {'param1': default_value}
}
```

**Añadir conversión R en `_python_to_r_operation()`:**
```python
elif func_name == 'tu_operacion':
    param1 = params.get('param1', default)
    return f"r_equivalent_function({param1})"
```

### **Paso 4: Integración CLI (`commands.py`)**

**Añadir parámetros:**
```python
@click.option('--tu-operacion', is_flag=True, help='Descripción')
@click.option('--param1', type=click.INT, default=default, help='Param help')
def clean(tu_operacion: bool, param1: int):
```

**Añadir lógica de ejecución:**
```python
if tu_operacion:
    console.print(f"🔧 Aplicando tu_operacion (param1={param1})")
    broom = broom.tu_operacion(param1=param1)
```

### **Paso 5: Integración GUI (`components/operations.py`)**

**Ubicación**: `databroom/gui/components/operations.py`

**En la función apropiada según el tipo:**
- `_render_structure_operations()` - Para operaciones de estructura 
- `_render_column_operations()` - Para operaciones de columnas
- `_render_row_operations()` - Para operaciones de filas

```python
def _render_tu_operacion():
    """Render tu nueva operación."""
    col1, col2 = st.columns([3, 1])
    
    with col1:
        if st.button("🔧 Tu Operación", key="tu_operacion_btn"):
            # Obtener parámetros y ejecutar
            param1 = st.session_state.get('tu_op_param1', default)
            st.session_state.broom.tu_operacion(param1=param1)
            sync_history()  # Importar de databroom.gui.utils.session
            st.success("✅ Operación aplicada!")
            st.rerun()
    
    with col2:
        if st.button("⚙️", key="config_tu_operacion"):
            st.session_state['show_config'] = not st.session_state.get('show_config', False)
    
    # Configuración
    if st.session_state.get('show_config', False):
        st.session_state['tu_op_param1'] = st.number_input("Parámetro 1", value=default)

# Llamar desde la función principal apropiada:
# _render_tu_operacion()
```

## 🚀 Lo que funciona automáticamente

### ✅ **Automático:**
- **Pipeline**: Carga operaciones dinámicamente
- **Historial**: Se registra automáticamente
- **API programática**: Method chaining funciona inmediatamente

### ⚙️ **Manual:**
- **CLI**: Parámetros y lógica en `commands.py`
- **GUI**: Componentes en `components/operations.py` (estructura modular)
- **Código R**: Equivalente en `base.py`

## 📝 Ejemplo: `promote_headers`

### Implementación resumida:

**1. cleaning_ops.py:**
```python
def promote_headers(df: pd.DataFrame, row_index: int = 0, drop_promoted_row: bool = True) -> pd.DataFrame:
    """Promote a specific row to become the column headers."""
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Input must be a pandas DataFrame")
    if row_index >= len(df):
        raise ValueError(f"row_index out of range")
    
    result_df = df.copy()
    result_df.columns = result_df.iloc[row_index].astype(str).tolist()
    if drop_promoted_row:
        result_df = result_df.drop(result_df.index[row_index]).reset_index(drop=True)
    return result_df
```

**2. broom.py:**
```python
def promote_headers(self, row_index=0, drop_promoted_row=True):
    self.pipeline.execute_operation('promote_headers', 
                                   row_index=row_index, 
                                   drop_promoted_row=drop_promoted_row)
    return self
```

**3. base.py:**
```python
# Defaults
'promote_headers': {'row_index': 0, 'drop_promoted_row': True}

# R conversion
elif func_name == 'promote_headers':
    row_index = params.get('row_index', 0)
    drop_row = params.get('drop_promoted_row', True)
    r_row = row_index + 1  # R is 1-indexed
    remove = "TRUE" if drop_row else "FALSE"
    return f"row_to_names(row_number = {r_row}, remove_row = {remove})"
```

**4. commands.py:**
```python
@click.option('--promote-headers', is_flag=True, help='Promote row to headers')
@click.option('--promote-row-index', type=click.INT, default=0, help='Row index')
def clean(promote_headers: bool, promote_row_index: int):
    if promote_headers:
        broom = broom.promote_headers(row_index=promote_row_index)
```

**5. components/operations.py:**
```python
def _render_promote_headers():
    col1, col2 = st.columns([3, 1])
    with col1:
        if st.button("📌 Promote Headers", key="promote_headers_btn"):
            row_index = st.session_state.get('promote_headers_row_index', 0)
            st.session_state.broom.promote_headers(row_index=row_index)
            sync_history()
            st.success("📌 Headers promoted!")
            st.rerun()
    # Llamada desde _render_structure_operations()
```

## ✅ Checklist de verificación

### **Core Implementation:**
- [ ] Función en `cleaning_ops.py` con validaciones
- [ ] Método wrapper en `broom.py` 
- [ ] Equivalente R y defaults en `base.py`

### **Interfaces:**
- [ ] CLI: Parámetros y lógica en `commands.py`
- [ ] GUI: Componente en `components/operations.py` en sección apropiada

### **Testing:**
- [ ] API programática funciona
- [ ] CLI funciona con parámetros
- [ ] GUI responde correctamente
- [ ] Código Python/R se genera
- [ ] Aparece en `databroom list`

### **Problemas comunes:**
1. **Streamlit caching**: Reiniciar servidor tras añadir operaciones
2. **Nombres inconsistentes**: Mismo nombre en todos los archivos
3. **Defaults inconsistentes**: Valores por defecto deben coincidir
4. **Session state**: Usar `st.session_state` para parámetros GUI
5. **R conversion**: No olvidar equivalente R

## 🎯 Ejemplos de uso final

### Programático:
```python
from databroom.core.broom import Broom
broom = Broom.from_csv("data.csv")
result = broom.promote_headers(row_index=1).clean_columns()
```

### CLI:
```bash
databroom clean data.csv --promote-headers --promote-row-index 1 --output-file clean.csv
```

### GUI:
1. Cargar archivo en sidebar
2. Ir a sección "Structure Operations" 
3. Configurar parámetros con botón ⚙️
4. Hacer clic en "📌 Promote Headers"

**Arquitectura GUI modular:**
- **app.py** (83 líneas): Orchestrador principal
- **components/**: Componentes reutilizables organizados por responsabilidad
- **utils/**: Utilidades (session, styles) compartidas

Con esta guía sistemática y arquitectura modular, añadir operaciones es sencillo, escalable y mantenible. 🧹✨


