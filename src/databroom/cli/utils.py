# databroom/cli/utils.py

import os
import warnings
from pathlib import Path
from typing import Optional, Dict, Any
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from databroom.core import engine as eng
from databroom.core import file_io
from databroom.core.broom import Broom
from databroom.generators.base import CodeGenerator
from .config import (
    FILE_TYPE_MAPPING, 
    SUPPORTED_INPUT_FORMATS, 
    SUPPORTED_OUTPUT_FORMATS,
    SUPPORTED_ENGINES,
    SUPPORTED_LANGUAGES,
    MESSAGES
)

console = Console()

def validate_input_file(file_path: str) -> bool:
    """Validates that the input file exists and has a supported format"""
    if not os.path.exists(file_path):
        console.print(MESSAGES['file_not_found'].format(path=file_path), style="red")
        return False
    
    ext = Path(file_path).suffix.lower()
    if ext not in SUPPORTED_INPUT_FORMATS:
        console.print(
            MESSAGES['invalid_format'].format(
                ext=ext, 
                formats=', '.join(SUPPORTED_INPUT_FORMATS)
            ), 
            style="red"
        )
        return False
    
    return True

def validate_output_file(file_path: str) -> bool:
    """Validates that the output file has a supported format"""
    ext = Path(file_path).suffix.lower()
    if ext not in SUPPORTED_OUTPUT_FORMATS:
        console.print(
            MESSAGES['invalid_format'].format(
                ext=ext, 
                formats=', '.join(SUPPORTED_OUTPUT_FORMATS)
            ), 
            style="red"
        )
        return False
    
    # Verify that the parent directory exists
    parent_dir = Path(file_path).parent
    if not parent_dir.exists():
        try:
            parent_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            console.print(f"Cannot create output directory: {e}", style="red")
            return False
    
    return True

def validate_engine(engine: str) -> bool:
    """Validates the --engine option"""
    if engine.lower() not in SUPPORTED_ENGINES:
        console.print(f"Unsupported engine: {engine}. Use one of: {', '.join(SUPPORTED_ENGINES)}", style="red")
        return False
    return True

def load_dataframe(file_path: str, engine: str = "auto",
                   polars_threshold_mb: Optional[float] = None, **kwargs) -> Optional[Broom]:
    """Loads DataFrame using Broom factory methods (engine picked from the file size when 'auto')"""
    if not kwargs.get("trust_pickle"):
        kwargs.pop("trust_pickle", None)
    try:
        with warnings.catch_warnings():
            # The CLI shows its own notice for the Parquet bridge (see show_fallback_notice)
            warnings.simplefilter("ignore", file_io.DatabroomFallbackWarning)
            broom = Broom.from_file(file_path, engine=engine,
                                    polars_threshold_mb=polars_threshold_mb, **kwargs)
        return broom
    except Exception as e:
        console.print(f"Error loading file: {e}", style="red")
        return None

def show_engine_info(broom: Broom):
    """Shows which engine was selected and why"""
    report = broom.load_report
    if report is None:
        return
    detail = report.reason if "threshold" in report.reason else f"{report.size_label}; {report.reason}"
    console.print(f"Engine: [bold cyan]{broom.engine}[/bold cyan] [dim]({detail})[/dim]")

def show_fallback_notice(broom: Broom, input_file: str):
    """Explains the Parquet bridge when polars could not read the input directly"""
    report = broom.load_report
    if report is None or not report.fallback_used:
        return
    text = "\n".join([
        "[bold]Polars could not read the file directly.[/bold]",
        f"[dim]Reason: {report.fallback_reason}[/dim]",
        "",
        "It was read with pandas and converted to a temporary Parquet file, "
        "so processing continues on polars:",
        f"[cyan]{report.temp_parquet_path}[/cyan]",
        "",
        "[bold green]Tip:[/bold green] save it as Parquet to load much faster next time:",
        f"  [green]databroom convert[/green] [cyan]{input_file}[/cyan]",
        "  or add [blue]--save-parquet[/blue] to this command",
    ])
    console.print(Panel(text, title="Parquet bridge used", border_style="yellow", padding=(1, 2)))

def save_input_as_parquet(broom: Broom, input_file: str, target: Optional[str] = None) -> Optional[str]:
    """Saves the loaded input as Parquet (keeps the bridge temp file when one exists)"""
    destination = target or file_io.default_parquet_path(input_file)
    try:
        report = broom.load_report
        if report is not None and report.fallback_used:
            saved = broom.save_temp_parquet(destination)
        else:
            if Path(destination).suffix.lower() not in (".parquet", ".pq"):
                destination = str(Path(destination).with_suffix(".parquet"))
            saved = file_io.write_file(broom.pipeline.df_original, destination)
        console.print(f"Input saved as Parquet: {saved}", style="green")
        return saved
    except Exception as e:
        console.print(f"Error saving Parquet: {e}", style="red")
        return None

def save_dataframe(df, output_path: str) -> bool:
    """Saves a pandas or polars DataFrame based on file extension"""
    try:
        file_io.write_file(df, output_path)
        console.print(MESSAGES['saved_data'].format(path=output_path), style="green")
        return True
        
    except Exception as e:
        console.print(f"Error saving file: {e}", style="red")
        return False

def generate_and_save_code(broom: Broom, output_path: str, language: str,
                           data_file: Optional[str] = None, strict: bool = True) -> bool:
    """Generates and saves code (python/Broom, pandas, polars, R or SQL Server)."""
    from databroom.generators.base import UntranslatableStepError

    try:
        if language.lower() not in SUPPORTED_LANGUAGES:
            console.print(f"Unsupported language: {language}. Use one of: {', '.join(SUPPORTED_LANGUAGES)}",
                          style="red")
            return False
        generator = CodeGenerator(language=language)
        generator.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
        pinned_engine = broom.engine if broom.load_report and broom.load_report.reason.startswith("engine forced") else None
        csv_sep = broom.load_report.separator if broom.load_report else None
        generator.export_code(output_path, data_filename=data_file, engine=pinned_engine, strict=strict,
                              csv_sep=csv_sep)
        console.print(MESSAGES['saved_code'].format(path=output_path), style="green")
        return True
    except UntranslatableStepError as e:
        console.print(f"Cannot generate code: {e}", style="red")
        for index, op, reason in e.problems:
            console.print(f"  step {index} ({op}): {reason}", style="yellow")
        console.print("Use --allow-partial-code to write the script with an explicit stop at those steps.",
                      style="dim")
        return False
    except Exception as e:
        console.print(f"Error generating code: {e}", style="red")
        return False


def parse_step(text: str):
    """'operation' or 'operation={"param": value}' (also 'operation:{...}') -> (operation, params)."""
    import json

    from databroom.core import registry

    text = text.strip()
    name, params = text, {}
    for sep in ("=", ":"):
        if sep in text:
            head, tail = text.split(sep, 1)
            if tail.strip().startswith("{"):
                name = head.strip()
                try:
                    params = json.loads(tail)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON parameters for step '{name}': {exc}") from None
                break
    if not isinstance(params, dict):
        raise ValueError(f"Parameters for step '{name}' must be a JSON object")
    if not registry.exists(name):
        raise ValueError(f"Unknown operation '{name}'. Run 'databroom list' to see the operations")
    return name, params


def apply_steps(broom: Broom, steps, verbose: bool = False) -> bool:
    """Apply --step operations in order; stops at the first error."""
    for text in steps or []:
        try:
            name, params = parse_step(text)
            broom.apply(name, **params)
            if verbose:
                console.print(f"{name} applied - shape {broom.get_df().shape}", style="green")
        except Exception as e:
            console.print(f"Error in step '{text}': {e}", style="red")
            return False
    return True


def register_datasets(broom: Broom, specs, trust_pickle: bool = False) -> bool:
    """--dataset alias=path (repeatable)."""
    for spec in specs or []:
        if "=" not in spec:
            console.print(f"Invalid --dataset '{spec}': use alias=path", style="red")
            return False
        alias, path = (part.strip() for part in spec.split("=", 1))
        if not os.path.exists(path):
            console.print(MESSAGES['file_not_found'].format(path=path), style="red")
            return False
        try:
            options = {"trust_pickle": True} if trust_pickle and path.lower().endswith((".pkl", ".pickle")) else {}
            broom.add_dataset(alias, path, **options)
        except Exception as e:
            console.print(f"Error loading dataset '{alias}': {e}", style="red")
            return False
    return True

def show_dataframe_info(df, title: str = "DataFrame Info"):
    """Displays DataFrame information in table format (pandas or polars)"""
    table = Table(title=title, show_header=True, header_style="bold magenta")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="white")
    
    rows, cols = eng.shape(df)
    table.add_row("Engine", eng.detect_backend(df))
    table.add_row("Shape", f"{rows:,} rows × {cols:,} columns")
    table.add_row("Memory Usage", f"{eng.memory_bytes(df) / 1024**2:.2f} MB")
    table.add_row("Null Values", f"{eng.total_missing(df):,}")
    table.add_row("Duplicate Rows", f"{eng.duplicate_count(df):,}")
    
    dtype_str = ", ".join(f"{count} {dtype}" for dtype, count in eng.dtype_summary(df).items())
    table.add_row("Data Types", dtype_str)
    
    console.print(table)

def show_processing_summary(summary: Dict[str, Any]):
    """Displays processing summary"""
    if not summary['operations_applied']:
        return
    
    # Main panel
    summary_text = f"""
[bold green]Operations Applied:[/bold green] {len(summary['operations_applied'])}
{', '.join(summary['operations_applied'])}

[bold blue]Data Changes:[/bold blue]
Shape: {summary['shape_before']} -> {summary['shape_after']}
Rows: {summary['rows_changed']:+d} ({'+' if summary['rows_changed'] >= 0 else ''}{summary['rows_changed']})
Columns: {summary['cols_changed']:+d} ({'+' if summary['cols_changed'] >= 0 else ''}{summary['cols_changed']})

[bold yellow]Memory:[/bold yellow]
Before: {summary['memory_before'] / 1024**2:.2f} MB
After: {summary['memory_after'] / 1024**2:.2f} MB
Saved: {(summary['memory_before'] - summary['memory_after']) / 1024**2:.2f} MB
    """.strip()
    
    console.print(Panel(
        summary_text,
        title=MESSAGES['summary_title'],
        border_style="green",
        padding=(1, 2)
    ))

def detect_file_type(file_path: str) -> Optional[str]:
    """Detects file type by extension"""
    ext = Path(file_path).suffix.lower()
    return FILE_TYPE_MAPPING.get(ext)

def format_size(size_bytes: int) -> str:
    """Formats file size in readable format"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} TB"