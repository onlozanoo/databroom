# databroom/cli/commands.py

import typer
from typing import Optional, Dict, Any, Annotated
from rich.console import Console
from .config import CLEANING_OPERATIONS, MESSAGES
from .operations import OperationApplier, parse_operation_flags_and_params
from .utils import (
    validate_input_file, 
    validate_output_file,
    validate_engine,
    load_dataframe,
    show_engine_info,
    show_fallback_notice,
    save_input_as_parquet,
    save_dataframe,
    generate_and_save_code,
    show_dataframe_info,
    show_processing_summary
)

console = Console()

def clean_command(
    # Input
    input_file: Annotated[str, typer.Argument(help="[bold cyan]Input file path[/bold cyan] ([green]CSV, Excel, JSON[/green])")],

    # Output Options
    output_file: Annotated[Optional[str], typer.Option("--output-file", "-o",
                                                      help=r"[bold blue]\[OUTPUT][/bold blue] Output file path for cleaned data")] = None,
    output_code: Annotated[Optional[str], typer.Option("--output-code", "-c",
                                                      help=r"[bold blue]\[OUTPUT][/bold blue] Output file path for generated code")] = None,
    lang: Annotated[str, typer.Option("--lang", "-l",
                                     help=r"[bold blue]\[OUTPUT][/bold blue] Code generation language ([green]py, python, r[/green])")] = "py",
    pipeline_file: Annotated[Optional[str], typer.Option("--pipeline-file",
                                                        help=r"[bold blue]\[OUTPUT][/bold blue] Path to save the cleaning pipeline as JSON for reuse. This allows you to save the sequence of operations applied to your data, which can be loaded and executed later using the 'run' command.")] = None,



    # Engine Options
    engine: Annotated[str, typer.Option("--engine", "-e",
                                       help=r"[bold magenta]\[ENGINE][/bold magenta] DataFrame engine: [green]auto[/green] (pick from file size), [green]pandas[/green] or [green]polars[/green]")] = "auto",
    polars_threshold_mb: Annotated[Optional[float], typer.Option("--polars-threshold-mb",
                                                                help=r"[bold magenta]\[ENGINE][/bold magenta] File size (MB) from which auto mode uses polars [dim]default: 50[/dim]")] = None,
    save_parquet: Annotated[bool, typer.Option("--save-parquet",
                                              help=r"[bold magenta]\[ENGINE][/bold magenta] Also save the input data as Parquet for faster future loads")] = False,
    parquet_path: Annotated[Optional[str], typer.Option("--parquet-path",
                                                       help=r"[bold magenta]\[ENGINE][/bold magenta] Where --save-parquet writes [dim]default: input name with .parquet[/dim]")] = None,
    # Behavior Options
    verbose: Annotated[bool, typer.Option("--verbose", "-v",
                                         help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Show detailed processing information")] = False,
    quiet: Annotated[bool, typer.Option("--quiet", "-q",
                                       help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Suppress non-essential output")] = False,
    show_info: Annotated[bool, typer.Option("--info",
                                           help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Show DataFrame information before and after processing")] = False,

    # NEW SIMPLIFIED CLEANING OPERATIONS
    clean_all: Annotated[bool, typer.Option("--clean-all",
                                           help=r"[bold green]\[SMART CLEAN][/bold green] Clean everything: columns + rows with all operations enabled")] = False,
    clean_columns: Annotated[bool, typer.Option("--clean-columns",
                                               help=r"[bold green]\[SMART CLEAN][/bold green] Clean column names: snake_case + remove accents + remove empty")] = False,
    clean_rows: Annotated[bool, typer.Option("--clean-rows",
                                            help=r"[bold green]\[SMART CLEAN][/bold green] Clean row data: snake_case + remove accents + remove empty")] = False,

    # ADVANCED COLUMN OPTIONS
    no_snakecase_cols: Annotated[bool, typer.Option("--no-snakecase-cols",
                                                    help=r"[bold red]\[ADVANCED][/bold red] Disable snake_case conversion for column names")] = False,
    no_remove_accents_cols: Annotated[bool, typer.Option("--no-remove-accents-cols",
                                                        help=r"[bold red]\[ADVANCED][/bold red] Keep accents in column names")] = False,
    no_remove_empty_cols: Annotated[bool, typer.Option("--no-remove-empty-cols",
                                                      help=r"[bold red]\[ADVANCED][/bold red] Keep empty columns")] = False,

    # ADVANCED ROW OPTIONS
    no_clean_text: Annotated[bool, typer.Option("--no-clean-text",
                                               help=r"[bold red]\[ADVANCED][/bold red] Disable text cleaning in row values")] = False,
    no_remove_accents_vals: Annotated[bool, typer.Option("--no-remove-accents-vals",
                                                        help=r"[bold red]\[ADVANCED][/bold red] Keep accents in text values")] = False,
    no_snakecase: Annotated[bool, typer.Option("--no-snakecase",
                                              help=r"[bold red]\[ADVANCED][/bold red] Keep original text case and spaces (no snake_case)")] = False,
    no_remove_empty_rows: Annotated[bool, typer.Option("--no-remove-empty-rows",
                                                      help=r"[bold red]\[ADVANCED][/bold red] Keep empty rows")] = False,

    # LEGACY OPERATIONS (for backward compatibility)
    remove_empty_cols: Annotated[bool, typer.Option("--remove-empty-cols",
                                                   help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: Remove empty columns (use --clean-columns instead)")] = False,
    remove_empty_rows: Annotated[bool, typer.Option("--remove-empty-rows",
                                                   help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: Remove empty rows (use --clean-rows instead)")] = False,
    standardize_column_names: Annotated[bool, typer.Option("--standardize-column-names",
                                                          help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: snake_case columns (use --clean-columns instead)")] = False,
    normalize_column_names: Annotated[bool, typer.Option("--normalize-column-names",
                                                        help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: Remove accents from columns (use --clean-columns instead)")] = False,
    normalize_values: Annotated[bool, typer.Option("--normalize-values",
                                                  help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: Remove accents from values (use --clean-rows instead)")] = False,
    standardize_values: Annotated[bool, typer.Option("--standardize-values",
                                                    help=r"[bold yellow]\[LEGACY][/bold yellow] Legacy: Clean text values (use --clean-rows instead)")] = False,
    promote_headers: Annotated[bool, typer.Option("--promote-headers",
                                                 help=r"[bold green]\[NEW][/bold green] Promote first row to become column headers and remove it")] = False,

    # STRUCTURE & COLUMN MANAGEMENT
    rename_column: Annotated[bool, typer.Option("--rename-column",
                                                help=r"[bold cyan]\[STRUCTURE][/bold cyan] Rename a column to a new label")] = False,
    rename_column_old: Annotated[Optional[str], typer.Option("--rename-column-old",
                                                             help=r"[bold cyan]\[STRUCTURE][/bold cyan] Existing column name to rename")] = None,
    rename_column_new: Annotated[Optional[str], typer.Option("--rename-column-new",
                                                             help=r"[bold cyan]\[STRUCTURE][/bold cyan] Target column name")] = None,

    reorder_columns: Annotated[bool, typer.Option("--reorder-columns",
                                                  help=r"[bold cyan]\[STRUCTURE][/bold cyan] Reorder columns; unspecified columns stay at the end")] = False,
    reorder_columns_list: Annotated[Optional[str], typer.Option("--reorder-columns-list",
                                                                help=r"[bold cyan]\[STRUCTURE][/bold cyan] Comma-separated list describing the desired leading column order")] = None,

    drop_columns: Annotated[bool, typer.Option("--drop-columns",
                                               help=r"[bold cyan]\[STRUCTURE][/bold cyan] Drop selected columns")] = False,
    drop_columns_list: Annotated[Optional[str], typer.Option("--drop-columns-list",
                                                             help=r"[bold cyan]\[STRUCTURE][/bold cyan] Comma-separated list of columns to drop")] = None,

    keep_columns: Annotated[bool, typer.Option("--keep-columns",
                                               help=r"[bold cyan]\[STRUCTURE][/bold cyan] Keep only the listed columns in order")] = False,
    keep_columns_list: Annotated[Optional[str], typer.Option("--keep-columns-list",
                                                             help=r"[bold cyan]\[STRUCTURE][/bold cyan] Comma-separated list of columns to retain")] = None,

    # PARAMETERS
    empty_threshold: Annotated[float, typer.Option("--empty-threshold",
                                                  help=r"[bold blue]\[PARAMS][/bold blue] Threshold for removing empty columns/rows (0.9 = 90% missing) [dim]default: 0.9[/dim]")] = 0.9,
    remove_empty_cols_threshold: Annotated[float, typer.Option("--remove-empty-cols-threshold",
                                                              help=r"[bold yellow]\[LEGACY PARAMS][/bold yellow] Legacy parameter (use --empty-threshold instead)")] = 0.9,
    promote_headers_row_index: Annotated[int, typer.Option("--promote-headers-row-index",
                                                          help=r"[bold blue]\[PARAMS][/bold blue] Row index to promote as headers (0=first row) [dim]default: 0[/dim]")] = 0,
    promote_headers_drop_row: Annotated[bool, typer.Option("--promote-headers-drop-row/--promote-headers-keep-row",
                                                          help=r"[bold blue]\[PARAMS][/bold blue] Drop the promoted row after setting as headers [dim]default: drop (True)[/dim]")] = True
):
    """
    [bold]Clean DataFrame with smart operations and generate executable code.[/bold]

    [green]QUICK START:[/green]
    • [blue]--clean-all[/blue]     → Does everything (recommended for most cases)
    • [blue]--clean-columns[/blue] → Only clean column names (snake_case + remove accents + remove empty)
    • [blue]--clean-rows[/blue]    → Only clean row data (snake_case + remove accents + remove empty)

    [green]ADVANCED:[/green] Use --no-* flags to disable specific operations:
    • [red]--no-snakecase[/red]         → Keep original text case and spaces (rows)
    • [red]--no-snakecase-cols[/red]    → Keep original column name case and spaces
    • [red]--no-remove-accents-vals[/red] → Keep accents in text values
    • [red]--no-remove-empty-cols[/red]   → Keep empty columns

    [green]OUTPUT:[/green] Use [blue]--output-file[/blue] to save cleaned data, [blue]--output-code[/blue]
    to generate Python/R scripts that reproduce the cleaning pipeline, and [blue]--pipeline-file[/blue]
    to save the cleaning pipeline as JSON for reuse.

    

    [dim]Legacy individual operations (--remove-empty-cols, etc.) still work but --clean-* is recommended.[/dim]
    """

    # Initial validations
    if not validate_input_file(input_file):
        raise typer.Exit(1)

    if not validate_engine(engine):
        raise typer.Exit(1)

    if output_file and not validate_output_file(output_file):
        raise typer.Exit(1)

    if not output_file and not output_code:
        console.print("No output specified. Use --output-file or --output-code", style="yellow")
        console.print("Processing will continue but results won't be saved.", style="dim")

    # Load data
    if verbose:
        console.print(f"Loading data from: {input_file}")

    janitor = load_dataframe(input_file, engine=engine, polars_threshold_mb=polars_threshold_mb)
    if janitor is None:
        raise typer.Exit(1)

    if (verbose or show_info) and not quiet:
        show_engine_info(janitor)
    # Always shown (even with --quiet): the user should know a temp Parquet was created
    show_fallback_notice(janitor, input_file)

    if save_parquet:
        save_input_as_parquet(janitor, input_file, parquet_path)

    # Show initial info if requested
    if show_info and not quiet:
        show_dataframe_info(janitor.get_df(), "Original DataFrame")

    # Handle new smart operations first
    if clean_all or clean_columns or clean_rows:
        # Use new smart operations
        if verbose:
            selected_ops = []
            if clean_all: selected_ops.append('clean_all')
            if clean_columns: selected_ops.append('clean_columns')
            if clean_rows: selected_ops.append('clean_rows')
            console.print(f"Smart operations: {selected_ops}")
            console.print(f"Parameters: empty_threshold={empty_threshold}")

        # Apply smart operations
        if clean_all:
            janitor.clean_all()
        else:
            if clean_columns:
                janitor.clean_columns(
                    remove_empty=not no_remove_empty_cols,
                    empty_threshold=empty_threshold,
                    snake_case=not no_snakecase_cols,
                    remove_accents=not no_remove_accents_cols
                )
            if clean_rows:
                janitor.clean_rows(
                    remove_empty=not no_remove_empty_rows,
                    clean_text=not no_clean_text,
                    remove_accents=not no_remove_accents_vals,
                    snakecase=not no_snakecase
                )

        operations_applied = True

    else:
        # Fallback to legacy operations
        operation_flags = {
            'remove_empty_cols': remove_empty_cols,
            'remove_empty_rows': remove_empty_rows,
            'standardize_column_names': standardize_column_names,
            'normalize_column_names': normalize_column_names,
            'normalize_values': normalize_values,
            'standardize_values': standardize_values,
            'promote_headers': promote_headers,
            'rename_column': rename_column,
            'reorder_columns': reorder_columns,
            'drop_columns': drop_columns,
            'keep_columns': keep_columns
        }

        operation_params = {
            'remove_empty_cols_threshold': remove_empty_cols_threshold,
            'threshold': empty_threshold,
            'promote_headers_row_index': promote_headers_row_index,
            'promote_headers_drop_promoted_row': promote_headers_drop_row,
            'rename_column_old': rename_column_old,
            'rename_column_new': rename_column_new,
            'reorder_columns_columns': reorder_columns_list,
            'drop_columns_columns': drop_columns_list,
            'keep_columns_columns': keep_columns_list
        }

        if verbose:
            selected_ops = [op for op, enabled in operation_flags.items() if enabled]
            console.print(f"Legacy operations: {selected_ops}")
            if operation_params:
                console.print(f"Parameters: {operation_params}")

        # Apply legacy operations
        applier = OperationApplier(janitor, verbose=verbose)
        operations_applied = applier.apply_operations(operation_flags, operation_params)

    if not operations_applied and not quiet:
        console.print(MESSAGES['no_operations'], style="yellow")

    success = True

    # Save pipeline if requested
    if pipeline_file:
        if verbose:
            console.print(f"Saving pipeline to: {pipeline_file}")

        success_pipeline = janitor.save_pipeline(pipeline_file)

        if success_pipeline:
            if not quiet:
                console.print(f"Pipeline saved successfully to: {pipeline_file}", style="green")
                if operations_applied:
                    console.print(f"Pipeline contains {len(janitor.get_history())} operations", style="blue")
        else:
            console.print(f"Failed to save pipeline to: {pipeline_file}", style="red")
            success = False

    if show_info and not quiet:
        show_dataframe_info(janitor.get_df(), "Cleaned DataFrame")

    # Save cleaned data
    if output_file:
        if not save_dataframe(janitor.get_df(), output_file):
            success = False

    # Generate and save code
    if output_code and operations_applied:
        if not generate_and_save_code(janitor, output_code, lang, data_file=input_file):
            success = False

    # Show summary
    if operations_applied and not quiet:
        if 'applier' in locals():
            summary = applier.get_summary()
            show_processing_summary(summary)
        else:
            console.print("Operations completed successfully", style="green")

    # Final message
    if not quiet:
        if success and (output_file or output_code):
            console.print(MESSAGES['success'], style="green bold")
        elif operations_applied:
            console.print("Processing completed (no output files specified)", style="green")

    # Exit code
    raise typer.Exit(0 if success else 1)

def run_command(
    # Input
    input_file: Annotated[str, typer.Argument(help="[bold cyan]Input file path[/bold cyan] ([green]CSV, Excel, JSON[/green])")],
    pipeline_file: Annotated[str, typer.Argument(help="[bold cyan]Pipeline JSON file path[/bold cyan]")],

    # Output Options
    output_file: Annotated[Optional[str], typer.Option("--output-file", "-o",
                                                      help=r"[bold blue]\[OUTPUT][/bold blue] Output file path for processed data")] = None,
    output_code: Annotated[Optional[str], typer.Option("--output-code", "-c",
                                                      help=r"[bold blue]\[OUTPUT][/bold blue] Output file path for generated code")] = None,
    lang: Annotated[str, typer.Option("--lang", "-l",
                                     help=r"[bold blue]\[OUTPUT][/bold blue] Code generation language ([green]py, python, r[/green])")] = "py",


    # Engine Options
    engine: Annotated[str, typer.Option("--engine", "-e",
                                       help=r"[bold magenta]\[ENGINE][/bold magenta] DataFrame engine: [green]auto[/green] (pick from file size), [green]pandas[/green] or [green]polars[/green]")] = "auto",
    polars_threshold_mb: Annotated[Optional[float], typer.Option("--polars-threshold-mb",
                                                                help=r"[bold magenta]\[ENGINE][/bold magenta] File size (MB) from which auto mode uses polars [dim]default: 50[/dim]")] = None,
    save_parquet: Annotated[bool, typer.Option("--save-parquet",
                                              help=r"[bold magenta]\[ENGINE][/bold magenta] Also save the input data as Parquet for faster future loads")] = False,
    parquet_path: Annotated[Optional[str], typer.Option("--parquet-path",
                                                       help=r"[bold magenta]\[ENGINE][/bold magenta] Where --save-parquet writes [dim]default: input name with .parquet[/dim]")] = None,
    # Behavior Options
    verbose: Annotated[bool, typer.Option("--verbose", "-v",
                                         help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Show detailed processing information")] = False,
    quiet: Annotated[bool, typer.Option("--quiet", "-q",
                                       help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Suppress non-essential output")] = False,
    show_info: Annotated[bool, typer.Option("--info",
                                           help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Show DataFrame information before and after processing")] = False
):
    """
    [bold]Run a saved cleaning pipeline on DataFrame and generate executable code.[/bold]

    Load a previously saved pipeline JSON file and apply all operations to the input data.
    This allows you to reproduce cleaning workflows consistently across different datasets.

    [green]USAGE:[/green]
    • Load input data and pipeline, then apply all operations in sequence
    • Generate code that reproduces the exact cleaning pipeline
    • Save the processed data to various formats

    [green]OUTPUT:[/green] Use [blue]--output-file[/blue] to save processed data and [blue]--output-code[/blue]
    to generate Python/R scripts that reproduce the pipeline.

    [dim]The pipeline file should be a JSON file saved from a previous cleaning session.[/dim]
    """
    
    # Initial validations
    if not validate_input_file(input_file):
        raise typer.Exit(1)

    if not validate_engine(engine):
        raise typer.Exit(1)

    # Validate pipeline file
    if not validate_input_file(pipeline_file):
        raise typer.Exit(1)

    if output_file and not validate_output_file(output_file):
        raise typer.Exit(1)

    if not output_file and not output_code:
        console.print("No output specified. Use --output-file or --output-code", style="yellow")
        console.print("Processing will continue but results won't be saved.", style="dim")

    # Load data
    if verbose:
        console.print(f"Loading data from: {input_file}")

    janitor = load_dataframe(input_file, engine=engine, polars_threshold_mb=polars_threshold_mb)
    if janitor is None:
        raise typer.Exit(1)

    if (verbose or show_info) and not quiet:
        show_engine_info(janitor)
    # Always shown (even with --quiet): the user should know a temp Parquet was created
    show_fallback_notice(janitor, input_file)

    if save_parquet:
        save_input_as_parquet(janitor, input_file, parquet_path)

    # Show initial info if requested
    if show_info and not quiet:
        show_dataframe_info(janitor.get_df(), "Original DataFrame")

    # Load and execute pipeline
    if verbose:
        console.print(f"Loading pipeline from: {pipeline_file}")

    try:
        # Load pipeline
        loaded_history = janitor.load_pipeline(pipeline_file)
        if not loaded_history:
            console.print(f"Failed to load pipeline from: {pipeline_file}", style="red")
            raise typer.Exit(1)

        if verbose:
            console.print(f"Loaded pipeline with {len(loaded_history)} operations")

        # Execute pipeline
        if verbose:
            console.print("Executing pipeline operations...")

        janitor.pipeline.run_pipeline(pipeline_file, loaded_history)

        operations_applied = len(loaded_history) > 0

    except Exception as e:
        console.print(f"Error executing pipeline: {e}", style="red")
        raise typer.Exit(1)

    if not operations_applied and not quiet:
        console.print("No operations found in pipeline", style="yellow")

    # Mostrar info final si se solicita
    if show_info and not quiet:
        show_dataframe_info(janitor.get_df(), "Processed DataFrame")

    # Save results
    success = True

    # Guardar datos procesados
    if output_file:
        if not save_dataframe(janitor.get_df(), output_file):
            success = False

    # Generate and save code
    if output_code and operations_applied:
        if not generate_and_save_code(janitor, output_code, lang, data_file=input_file):
            success = False

    # Show summary
    if operations_applied and not quiet:
        console.print(f"Pipeline executed successfully with {len(loaded_history)} operations", style="green")

    # Final message
    if not quiet:
        if success and (output_file or output_code):
            console.print(MESSAGES['success'], style="green bold")
        elif operations_applied:
            console.print("Processing completed (no output files specified)", style="green")

    # Exit code
    raise typer.Exit(0 if success else 1)


def convert_command(
    input_file: Annotated[str, typer.Argument(help="[bold cyan]Input file path[/bold cyan] ([green]CSV, Excel, JSON, Parquet[/green])")],
    output_file: Annotated[Optional[str], typer.Option("--output-file", "-o",
                                                      help=r"[bold blue]\[OUTPUT][/bold blue] Output .parquet path [dim]default: input name with .parquet[/dim]")] = None,
    compression: Annotated[str, typer.Option("--compression",
                                            help=r"[bold blue]\[OUTPUT][/bold blue] Parquet compression ([green]zstd, snappy, gzip, lz4, brotli, none[/green])")] = "zstd",
    engine: Annotated[str, typer.Option("--engine", "-e",
                                       help=r"[bold magenta]\[ENGINE][/bold magenta] [green]auto[/green], [green]pandas[/green] or [green]polars[/green] (polars streams large CSVs)")] = "auto",
    polars_threshold_mb: Annotated[Optional[float], typer.Option("--polars-threshold-mb",
                                                                help=r"[bold magenta]\[ENGINE][/bold magenta] File size (MB) from which auto mode uses polars [dim]default: 50[/dim]")] = None,
    quiet: Annotated[bool, typer.Option("--quiet", "-q",
                                       help=r"[bold yellow]\[BEHAVIOR][/bold yellow] Suppress non-essential output")] = False,
):
    """
    [bold]Convert a data file to Parquet[/bold] for much faster future loads.

    Parquet is columnar and compressed: it is usually several times smaller than
    CSV/JSON and loads in a fraction of the time. Large CSVs are streamed with
    polars, so they don't need to fit in memory.
    """
    from databroom.core import file_io
    from databroom.core.engine import format_size

    if not validate_input_file(input_file):
        raise typer.Exit(1)
    if not validate_engine(engine):
        raise typer.Exit(1)
    if compression.lower() not in file_io.PARQUET_COMPRESSIONS:
        console.print(f"Unsupported compression: {compression}. Use one of: {', '.join(file_io.PARQUET_COMPRESSIONS)}", style="red")
        raise typer.Exit(1)

    try:
        if not quiet:
            console.print(f"Converting [cyan]{input_file}[/cyan] to Parquet...")
        output = file_io.convert_to_parquet(
            input_file,
            output_file,
            engine=engine,
            compression=compression,
            threshold_mb=polars_threshold_mb,
        )
    except Exception as e:
        console.print(f"Error converting file: {e}", style="red")
        raise typer.Exit(1)

    if not quiet:
        import os
        size_in = os.path.getsize(input_file)
        size_out = os.path.getsize(output)
        ratio = f" ({size_out / size_in:.0%} of the original)" if size_in else ""
        console.print(f"Parquet saved to: [green]{output}[/green]")
        console.print(f"Size: {format_size(size_in)} -> {format_size(size_out)}{ratio}", style="blue")
        console.print(f"Load it next time with: [green]databroom clean[/green] [cyan]{output}[/cyan] ...", style="dim")
    raise typer.Exit(0)


# Additional command to show available operations
def list_operations():
    """[bold green]List all available cleaning operations grouped by category[/bold green]"""
    from rich.table import Table
    from rich.panel import Panel
    from rich.columns import Columns
    
    # Main operations table
    operations_table = Table(title="[bold magenta]Available Cleaning Operations[/bold magenta]", show_header=True)
    operations_table.add_column("[bold]Operation[/bold]", style="cyan", no_wrap=True)
    operations_table.add_column("[bold]CLI Flag[/bold]", style="green")
    operations_table.add_column("[bold]Parameters[/bold]", style="yellow")
    operations_table.add_column("[bold]Description[/bold]", style="white")
    
    for op_name, op_config in CLEANING_OPERATIONS.items():
        params = list(op_config['params'].keys()) if op_config['params'] else []
        param_str = ", ".join(params) if params else "None"
        
        operations_table.add_row(
            op_name,
            f"--{op_config['cli_flag']}",
            param_str,
            op_config['help']
        )
    
    # Tables by groups
    output_options = Table(title=r"[bold blue]\[OUTPUT] Options[/bold blue]", show_header=True, border_style="blue")
    output_options.add_column("[bold]Flag[/bold]", style="green")
    output_options.add_column("[bold]Description[/bold]", style="white")
    output_options.add_row("[green]--output-file, -o[/green]", "Save cleaned DataFrame")
    output_options.add_row("[green]--output-code, -c[/green]", "Generate executable code")
    output_options.add_row("[green]--lang, -l[/green]", "Code language ([cyan]py, r[/cyan])")
    output_options.add_row("[green]--save-parquet[/green]", "Also save the input as Parquet")
    
    behavior_options = Table(title=r"[bold yellow]\[BEHAVIOR] Options[/bold yellow]", show_header=True, border_style="yellow")
    behavior_options.add_column("[bold]Flag[/bold]", style="green")
    behavior_options.add_column("[bold]Description[/bold]", style="white")
    behavior_options.add_row("[green]--verbose, -v[/green]", "Show detailed information")
    behavior_options.add_row("[green]--quiet, -q[/green]", "Suppress output")
    behavior_options.add_row("[green]--info[/green]", "Show DataFrame statistics")
    behavior_options.add_row("[green]--engine, -e[/green]", "auto / pandas / polars")
    behavior_options.add_row("[green]--polars-threshold-mb[/green]", "Auto switch size (default 50)")
    
    params_options = Table(title=r"[bold red]\[PARAMS] Options[/bold red]", show_header=True, border_style="red")
    params_options.add_column("[bold]Flag[/bold]", style="green")
    params_options.add_column("[bold]Description[/bold]", style="white")
    params_options.add_row("[green]--remove-empty-cols-threshold[/green]", "Threshold for column removal ([dim]0.0-1.0[/dim])")
    
    # Show all
    console.print(operations_table)
    console.print("\n")
    
    # Mostrar opciones en columnas
    console.print(Columns([output_options, behavior_options, params_options]))
    
    console.print(f"\n[bold magenta]Total operations available:[/bold magenta] [green]{len(CLEANING_OPERATIONS)}[/green]")
    console.print("[bold yellow]Use multiple flags to chain operations together![/bold yellow]")
    console.print("\n[bold cyan]Quick Examples:[/bold cyan]")
    console.print("  [dim]# Smart clean everything (recommended)[/dim]")
    console.print("  [green]databroom clean[/green] [cyan]data.csv[/cyan] [blue]--clean-all --output-file clean.csv[/blue]")
    console.print()
    console.print("  [dim]# Column cleaning with code generation[/dim]")
    console.print("  [green]databroom clean[/green] [cyan]messy.xlsx[/cyan] [blue]--clean-columns[/blue] \\")
    console.print("                    [blue]--output-code script.py --verbose[/blue]")
    console.print()
    console.print("  [dim]# Advanced options with R output[/dim]")
    console.print("  [green]databroom clean[/green] [cyan]dataset.json[/cyan] [blue]--clean-rows[/blue] [red]--empty-threshold 0.7 --no-snakecase[/red] \\")
    console.print("                    [blue]--output-code analysis.R --lang r[/blue]")
    console.print()
    console.print("  [dim]# Convert a file to Parquet for faster future loads[/dim]")
    console.print("  [green]databroom convert[/green] [cyan]big_data.csv[/cyan] [blue]-o big_data.parquet[/blue]")
    console.print()
    console.print("[bold green]Tip:[/bold green] Use [yellow]--help[/yellow] on any command for detailed examples and documentation!")

# Function for testing and debugging
def show_available_operations():
    """Debug function to show loaded operations"""
    console.print("Loaded Operations:")
    for op_name, config in CLEANING_OPERATIONS.items():
        console.print(f"  {op_name}: {config['help']}")
        if config['params']:
            for param, info in config['params'].items():
                console.print(f"    - {param}: {info['type'].__name__} = {info['default']}")

def gui_command(
    port: Annotated[Optional[int], typer.Option("--port", "-p", help="Port number for Streamlit server (default: 8501)")] = None,
    no_browser: Annotated[bool, typer.Option("--no-browser", help="Don't automatically open browser")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show detailed server output")] = False,
    max_upload_mb: Annotated[Optional[int], typer.Option("--max-upload-mb",
                                                         help="Largest file the GUI accepts, in MB (default: 10240 = 10 GB, env DATABROOM_MAX_UPLOAD_MB). Streamlit's own default is 200 MB.")] = None
):
    """
    [bold magenta]Launch Streamlit GUI[/bold magenta] for interactive data cleaning.
    
    The GUI provides a user-friendly interface where you can:
    
    [bold cyan]Features:[/bold cyan]
    • [green]Drag & drop file upload[/green] (CSV, Excel, JSON, Parquet)
    • [magenta]Automatic pandas/polars engine[/magenta] based on file size
    • [blue]Live preview[/blue] of cleaning operations
    • [yellow]Interactive parameter tuning[/yellow] with sliders and inputs  
    • [magenta]Real-time code generation[/magenta] (Python/R)
    • [cyan]One-click download[/cyan] of cleaned data and generated code
    • [green]Operation history tracking[/green] with undo functionality
    
    [bold yellow]Supported Operations:[/bold yellow]
    • Remove empty rows/columns with custom thresholds
    • Standardize and normalize column names
    • Clean and normalize text values
    • Handle missing data with multiple strategies
    
    [bold red]Requirements:[/bold red]
    • Streamlit must be installed: [dim]pip install streamlit[/dim]
    • Web browser for interface access
    
    [bold green]Usage Tips:[/bold green]
    • The GUI runs on [link]http://localhost:8501[/link] by default
    • Use [bold]Ctrl+C[/bold] in terminal to stop the server
    • All operations are reversible through the interface
    • Generated code is immediately downloadable
    
    [bold cyan]Examples:[/bold cyan]
    
        [dim]# Launch GUI on default port[/dim]
        [green]databroom gui[/green]
        
        [dim]# Use custom port[/dim]
        [green]databroom gui[/green] [blue]--port 8502[/blue]
        
        [dim]# Launch without opening browser[/dim]
        [green]databroom gui[/green] [red]--no-browser[/red]
        
        [dim]# Show detailed server logs[/dim]
        [green]databroom gui[/green] [yellow]--verbose[/yellow]
        
        [dim]# Accept files up to 20 GB (default 10 GB; Streamlit's own default is 200 MB)[/dim]
        [green]databroom gui[/green] [blue]--max-upload-mb 20480[/blue]
    """
    import subprocess
    import sys
    import os
    from pathlib import Path
    
    from databroom.gui.launcher import DEFAULT_PORT, get_max_upload_mb, streamlit_command

    # Configure port and upload limit
    server_port = port or DEFAULT_PORT
    try:
        upload_limit_mb = get_max_upload_mb(max_upload_mb)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    
    console.print("[bold magenta]Launching Databroom GUI...[/bold magenta]")
    
    # Find the GUI file path
    try:
        # Buscar el archivo de la GUI
        from databroom.gui.launcher import APP_PATH as gui_path
        
        if not gui_path.exists():
            console.print("[red]GUI file not found![/red]")
            console.print(f"Expected path: {gui_path}")
            raise typer.Exit(1)
        
        console.print("[green]Starting Streamlit server...[/green]")
        if not no_browser:
            console.print("[dim]The GUI will open in your default web browser.[/dim]")
        else:
            console.print("[dim]Browser auto-open disabled. Navigate manually to the URL below.[/dim]")
        
        console.print(f"[yellow]URL:[/yellow] [link]http://localhost:{server_port}[/link]")
        console.print(f"[yellow]Upload limit:[/yellow] {upload_limit_mb:,} MB per file [dim](--max-upload-mb to change; uploads are held in RAM)[/dim]")
        console.print("[yellow]Tip:[/yellow] Use [bold]Ctrl+C[/bold] to stop the GUI server\n")

        # Configure Streamlit arguments (includes --server.maxUploadSize)
        streamlit_args = streamlit_command(server_port, headless=no_browser, max_upload_mb=upload_limit_mb)
        
        # Execute Streamlit
        try:
            if verbose:
                console.print("[dim]Streamlit command:[/dim]")
                console.print("[dim]" + " ".join(streamlit_args) + "[/dim]\n")
                subprocess.run(streamlit_args, check=True)
            else:
                # Redirect stdout if not verbose for clean output
                with open(os.devnull, 'w') as devnull:
                    subprocess.run(streamlit_args, check=True, stdout=devnull, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as e:
            console.print(f"[red]Error launching GUI: {e}[/red]")
            raise typer.Exit(1)
        except KeyboardInterrupt:
            console.print("\n[yellow]GUI server stopped by user[/yellow]")
            raise typer.Exit(0)
            
    except ImportError:
        console.print("[red]Streamlit not installed![/red]")
        console.print("Install with: [bold]pip install streamlit[/bold]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        raise typer.Exit(1)

if __name__ == "__main__":
    # For direct testing
    list_operations()
