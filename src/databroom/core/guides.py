"""
Interactive guides: a plain-language explanation and runnable scenarios for every operation.

Each guide explains what an operation does and when to use it. Its scenarios
run the operation on small demo tables where the effect is easy to see. The
GUI's "Learn" tab uses them as a playground: the user switches scenarios,
edits the parameters and sees the result and the equivalent code at once.
Everything here is plain data and pure functions (no Streamlit), so the CLI and
the tests use it too. Texts are written in English; functions that return text
take a ``lang`` argument and translate through :mod:`databroom.i18n`.
"""

import json
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from databroom import i18n
from databroom.core import registry
from databroom.core.catalog import demo_data, demo_datasets

# ---------------------------------------------------------------------------
# Demo tables
# ---------------------------------------------------------------------------


def _panel() -> pd.DataFrame:
    """Two accounts observed over four months; rows are deliberately not sorted."""
    return pd.DataFrame({
        "account": ["A", "A", "A", "A", "B", "B", "B", "B"],
        "month": [3, 1, 4, 2, 2, 1, 4, 3],
        "balance": [900.0, 1000.0, 850.0, 950.0, 510.0, 520.0, 480.0, 500.0],
        "payment": [50.0, 0.0, 50.0, 50.0, 10.0, 0.0, 20.0, 10.0],
        "days_past_due": [95, 0, 120, 30, 0, 0, 0, 15],
    })


def _dates() -> pd.DataFrame:
    return pd.DataFrame({
        "loan_id": [1, 2, 3, 4, 5],
        "open_date": pd.to_datetime(["2023-01-15", "2023-02-28", "2023-06-30", "2024-01-31", "2024-03-10"]),
        "obs_date": pd.to_datetime(["2024-01-31"] * 5),
        "default_date": pd.to_datetime(["2024-03-15", None, "2025-06-01", "2024-01-15", "2024-12-31"]),
    })


def _messy() -> pd.DataFrame:
    return pd.DataFrame({
        " Client Name ": ["  Ana  María ", "JOSÉ PÉREZ", None, "luis-gómez", "Ana María"],
        "Región": ["Norte", "SUR ", None, "norte", "Norte"],
        "Annual Income": [1200.0, 800.0, None, 950.0, 1200.0],
        "Empty Column": [None, None, None, None, None],
    })


def _raw_header() -> pd.DataFrame:
    """A table whose real header is in the first row (typical of Excel exports)."""
    return pd.DataFrame([["loan_id", "client", "balance"], ["1", "Ana", "100"], ["2", "Luis", "250"],
                         ["3", "Eva", "80"]], columns=["column_0", "column_1", "column_2"])


def _report() -> pd.DataFrame:
    """A report with a title row at the top and a total row at the bottom."""
    return pd.DataFrame({"segment": ["Portfolio as of January", "retail", "sme", "corp", "Total"],
                         "balance": [None, 1800.0, 3700.0, 3400.0, 8900.0]})


DATA = {
    "loans": ("Loans", demo_data),
    "panel": ("Monthly panel by account", _panel),
    "dates": ("Loan dates", _dates),
    "text": ("Messy text and names", _messy),
    "header": ("Table with the header in the first row", _raw_header),
    "report": ("Report with title and total rows", _report),
}


def demo_frame(name: str, columns: Optional[List[str]] = None) -> pd.DataFrame:
    df = DATA[name][1]()
    return df[list(columns)].copy() if columns else df


def extra_datasets() -> Dict[str, pd.DataFrame]:
    """Other tables available to joins, concatenations, reconciliations and referential checks."""
    return demo_datasets()


EXTRA_DESCRIPTIONS = {
    "clients": "client master table (client_id key in upper case, no spaces)",
    "loans_q2": "new loans from the second quarter (same columns except rate, pd, ...)",
    "system_b": "the same loans according to another system (one different balance, one missing and one extra)",
}


def extra_description(alias: str, lang: str = i18n.DEFAULT) -> str:
    return i18n.t(EXTRA_DESCRIPTIONS.get(alias, ""), lang) if alias in EXTRA_DESCRIPTIONS else ""

# ---------------------------------------------------------------------------
# Guides
# ---------------------------------------------------------------------------


@dataclass
class Scenario:
    label: str
    params: Dict[str, Any]
    note: str = ""
    fails: bool = False            # the scenario shows an error on purpose


@dataclass
class Guide:
    name: str
    title: str
    what: str
    when: str
    data: str
    scenarios: List[Scenario]
    columns: Optional[List[str]] = None
    tips: List[str] = field(default_factory=list)
    datasets: List[str] = field(default_factory=list)
    replacement: Optional[str] = None   # deprecated operations: what to use instead

    @property
    def spec(self) -> registry.OperationSpec:
        return registry.get(self.name)

    def frame(self) -> pd.DataFrame:
        return demo_frame(self.data, self.columns)

    def data_label(self, lang: str = i18n.DEFAULT) -> str:
        return i18n.t(DATA[self.data][0], lang)

    def translated(self, lang: str) -> "Guide":
        """A copy with the texts in ``lang`` (parameters and data are language independent)."""
        if i18n.normalize(lang) == i18n.DEFAULT:
            return self
        t = partial(i18n.t, lang=lang)
        scenarios = [replace(s, label=t(s.label), note=t(s.note) if s.note else "") for s in self.scenarios]
        return replace(self, title=t(self.title), what=t(self.what), when=t(self.when), scenarios=scenarios,
                       tips=[t(tip) for tip in self.tips])


S = Scenario
LOANS_BASIC = ["loan_id", "client_id", "segment", "balance", "pd", "days_past_due", "status"]
KEYS_TIP = ("' c01' and 'C01' are different keys to a computer. Harmonize them first with normalize_keys "
            "(or transform_text) so they match.")
ORDER_TIP = ("The example rows are not sorted by month: order_by sets the order within each group without "
             "moving the rows.")
EXPR_TIP = ("Expressions: + - * / ** %, comparisons (> >= == !=), and / or / not, 'x in [...]', "
            "between(x, a, b), is_null(x), round, log, sqrt, abs, least, greatest, coalesce, if_else, "
            "year, month, add_months, days_between... Columns with spaces go in `backticks`. Arbitrary code "
            "is never executed.")
OUTPUT_TIP = ("With 'output' the data does not change: the result is stored as a dataset with that name, which "
              "you can use later (join it, export it) or view in the validation tab.")

GUIDES_LIST: List[Guide] = [
    # ------------------------------------------------------------------ selection
    Guide("select_columns", "Select variables",
          "Keeps or removes columns chosen by name, by data type (numeric, text, dates...) or by a pattern "
          "in their name.",
          "To keep only the variables a calculation or a model needs, or to drop every column of a given "
          "type at once.",
          "loans", [
              S("Numeric only", {"dtypes": ["numeric"]},
                "Keeps every numeric column without typing their names."),
              S("Names + type", {"columns": ["loan_id", "segment"], "dtypes": ["datetime"]},
                "The named columns come first, in that order; then the columns of the requested type."),
              S("Drop by pattern", {"pattern": "date$", "mode": "drop"},
                "mode='drop' removes the selection: here, every column whose name ends in 'date'."),
          ], ["loan_id", "client_id", "segment", "obs_date", "default_date", "balance", "pd"],
          tips=["Available types: numeric, integer, float, text, boolean, datetime, category.",
                "The pattern is a regular expression: '^tmp_' = starts with tmp_, 'date$' = ends with date."]),
    Guide("keep_columns", "Keep columns",
          "Keeps only the given columns, in the given order.",
          "When you know exactly which columns you want. To choose by type or pattern use select_columns.",
          "loans", [S("Three columns", {"columns": ["loan_id", "balance", "segment"]},
                      "The result follows the order of the list, not the original one.")], LOANS_BASIC),
    Guide("drop_columns", "Drop columns",
          "Removes the given columns and keeps the rest.",
          "To discard helper variables, sensitive identifiers or columns that will not be used.",
          "loans", [S("Drop two columns", {"columns": ["pd", "status"]})], LOANS_BASIC),
    Guide("filter_rows", "Filter observations",
          "Keeps (or drops) the rows that satisfy a condition written as an expression.",
          "To define the population under analysis: a segment, a balance range, the defaulters, etc.",
          "loans", [
              S("Balance above 1000", {"where": "balance > 1000"},
                "The row with a missing balance does not satisfy the condition: missing values never do."),
              S("List and range", {"where": "segment in ['retail', 'sme'] and between(balance, 500, 3000)"},
                "Combine conditions with and / or. between includes both endpoints."),
              S("Drop defaulters", {"where": "days_past_due >= 90", "keep": False},
                "keep=False drops the rows that satisfy the condition instead of keeping them."),
              S("Rows with missing values", {"where": "is_null(segment) or is_null(balance)"},
                "is_null / not_null select missing values explicitly."),
          ], LOANS_BASIC, tips=[EXPR_TIP]),
    # ------------------------------------------------------------------ cleaning
    Guide("handle_missing", "Handle missing values",
          "Identifies, imputes or excludes missing values (empty, None or NaN) with the chosen strategy.",
          "Before calculating or modelling: decide whether a missing value is dropped, filled with a fixed "
          "value, with a statistic (mean, median, mode) or with the previous / next value.",
          "loans", [
              S("Median by segment + indicator",
                {"strategy": "median", "columns": ["balance"], "group_by": ["segment"], "add_indicator": True},
                "The missing balance (loan 3, retail) takes the retail median. balance_missing marks which "
                "values were imputed."),
              S("Fill with a value", {"strategy": "value", "columns": ["segment"], "value": "no_segment"}),
              S("Drop rows with missing values", {"strategy": "drop_any", "columns": ["balance", "segment"]},
                "drop_any drops the row if any of the columns is missing; drop_all only if all of them are."),
              S("Carry the previous value forward", {"strategy": "ffill", "columns": ["balance"],
                                                     "order_by": ["loan_id"]},
                "ffill copies the last known value; bfill, the next one."),
          ], LOANS_BASIC,
          tips=["Without 'columns' every column is treated.",
                "add_indicator keeps track of what was imputed, useful for audits or for the model."]),
    Guide("drop_duplicates", "Remove duplicates",
          "Removes repeated rows: identical in every column or in the columns that define the key.",
          "So that each client, loan or event appears only once before joining or aggregating.",
          "loans", [
              S("By client, first occurrence", {"subset": ["client_id"]},
                "'C02' appears twice: the first one is kept."),
              S("Keep the most recent", {"subset": ["client_id"], "keep": "last", "order_by": ["month"]},
                "order_by defines which occurrence is the last one (the highest month)."),
              S("Drop every repeated row", {"subset": ["client_id"], "keep": "none"},
                "keep='none' drops every row of the repeated keys."),
          ], ["loan_id", "client_id", "month", "balance"], tips=[KEYS_TIP]),
    Guide("transform_text", "Normalize text",
          "Applies text cleaning steps in order: trim spaces, upper / lower case, remove accents, collapse "
          "spaces, replace and pad with zeros.",
          "To make codes, names or categories written in different ways uniform.",
          "loans", [
              S("Spaces and upper case", {"columns": ["client_id", "segment"], "steps": ["strip", "upper"]}),
              S("Replace", {"columns": ["client_id"], "steps": ["strip", "upper",
                                                              {"replace": {"pattern": "C", "repl": "CLI-"}}]}),
              S("Digits only, zero-padded", {"columns": ["client_id"], "steps": [
                  {"replace": {"pattern": "[^0-9]", "repl": "", "regex": True}}, {"zfill": 5}]},
                "With regex=True the pattern is a regular expression; zfill left-pads with zeros."),
          ], ["loan_id", "client_id", "segment"],
          tips=["Steps: strip, lstrip, rstrip, lower, upper, remove_accents, collapse_spaces, "
                "{'replace': {'pattern', 'repl', 'regex'}}, {'zfill': n}.",
                "Missing values stay missing."]),
    Guide("replace_values", "Replace or recode values",
          "Changes values with a {current value: new value} dictionary, whole values or inside the text.",
          "To fix wrong codes or translate codes into readable labels.",
          "loans", [
              S("Fix a code", {"columns": ["status"], "mapping": {"X": "I"}},
                "Only 'X' changes; the other values are kept."),
              S("Recode with a default value",
                {"columns": ["status"], "mapping": {"A": "Active", "I": "Inactive"}, "unmapped": "default",
                 "default": "Other"},
                "Values without a match ('X') take the default value."),
              S("No match → missing", {"columns": ["status"], "mapping": {"A": "Active"}, "unmapped": "null"}),
              S("Inside the text", {"columns": ["segment"], "mapping": {"retail": "consumer"},
                                    "match": "substring"}),
          ], ["loan_id", "segment", "status"]),
    Guide("clean_rows", "Clean text values (original)",
          "All-round cleaning of the values: removes empty rows, extra spaces and accents, and turns the text "
          "into snake_case.",
          "A quick clean-up of all the text. To choose columns and steps use transform_text.",
          "text", [S("Everything on", {}), S("No snake_case", {"snakecase": False}),
                   S("Keep accents", {"remove_accents": False})]),
    Guide("clean_all", "Full clean-up (original)",
          "Applies clean_columns and clean_rows with their default values: column names and values.",
          "For a first one-click clean-up of a messy table.",
          "text", [S("One click", {})]),
    Guide("normalize_values", "Normalize values (deprecated)",
          "Old version of the text value clean-up.", "Kept for old pipelines.",
          "text", [S("Default", {})], replacement="clean_rows"),
    Guide("standardize_values", "Standardize values (deprecated)",
          "Old version of the value clean-up; 'columns' limits the clean-up to those columns.",
          "Kept for old pipelines.", "text",
          [S("Every column", {}), S("One column", {"columns": ["Región"]})], replacement="clean_rows"),
    Guide("remove_empty_rows", "Remove empty rows (original)",
          "Removes the rows with too many missing values, according to a threshold.",
          "To drop blank or almost empty rows from exported files.",
          "text", [S("Default threshold", {}), S("Stricter", {"threshold": 0.5})],
          tips=["To control exactly which columns must be complete use handle_missing with "
                "strategy='drop_any' or 'drop_all'."]),
    Guide("remove_empty_cols", "Remove empty columns (original)",
          "Removes the columns with too many missing values, according to a threshold.",
          "To discard columns without information.",
          "text", [S("Default threshold", {}), S("Stricter", {"threshold": 0.5})]),
    Guide("edit_cells", "Edit cells by hand",
          "Writes new values in individual cells. Each change remembers the row position, the column and the value "
          "it replaces; if the cell no longer holds that value when the step runs again, the step stops instead of "
          "changing the wrong cell.",
          "For one-off corrections that no rule describes: a typo, a missing value you know, a wrong code.",
          "loans", [
              S("Fill a missing balance", {"edits": [{"row": 2, "column": "balance", "old": None, "new": 1800.0}]},
                "Row 2 (counting from 0) had no balance; old = null records that it was empty."),
              S("Fix a segment and a status", {"edits": [
                  {"row": 6, "column": "segment", "old": None, "new": "retail"},
                  {"row": 4, "column": "status", "old": "X", "new": "A"}]}),
              S("The value changed", {"edits": [{"row": 0, "column": "balance", "old": 999.0, "new": 1100.0}]},
                "The cell holds 1000.0, not 999.0: the step stops so the wrong value is never overwritten.",
                fails=True),
          ], LOANS_BASIC, tips=[
              "Rows are positions in the data the step receives: if an earlier step removes or sorts rows, "
              "the check on the old value stops the step.",
              "Prefer a rule (replace_values, handle_missing) when the same correction applies to many rows.",
          ]),
    # ------------------------------------------------------------------ standardization
    Guide("cast_types", "Convert data types",
          "Converts columns to integer, decimal, text, boolean, date, datetime or category.",
          "When a number arrives as text, a date as text, or a numeric key must be text.",
          "loans", [
              S("Text to number (coerce)", {"types": {"amount_txt": "float"}, "errors": "coerce"},
                "errors='coerce' turns anything that is not a number ('n/a') into a missing value."),
              S("Text to number (raise)", {"types": {"amount_txt": "float"}},
                "With errors='raise' (the default) the operation stops if any value cannot be converted. "
                "That way no data is lost without you noticing.", fails=True),
              S("Number to text and category", {"types": {"loan_id": "str", "status": "category"}}),
          ], ["loan_id", "amount_txt", "status", "balance"],
          tips=["Types: int, float, str, bool, date, datetime, category.",
                "'formats' gives the format of dates written as text, e.g. {'date': '%d/%m/%Y'}."]),
    Guide("date_transform", "Transform dates and periods",
          "Extracts parts of a date (year, month, quarter), formats it as text, moves it to the end or start "
          "of the month, adds periods or computes the difference with another date.",
          "To build periods (YYYY-MM), month-end cut-offs or terms.",
          "dates", [
              S("Month end", {"column": "open_date", "operation": "month_end", "alias": "period_end"}),
              S("Year", {"column": "open_date", "operation": "part", "part": "year", "alias": "open_year"}),
              S("Period YYYY-MM", {"column": "open_date", "operation": "format", "fmt": "%Y-%m",
                                   "alias": "period"}),
              S("Add 3 months", {"column": "open_date", "operation": "add", "n": 3, "unit": "months",
                                 "alias": "plus_3m"},
                "Adding months follows the calendar: 2024-01-31 + 3 months = 2024-04-30."),
              S("Difference in days", {"column": "open_date", "operation": "diff", "other": "obs_date",
                                       "unit": "days", "alias": "age_days"}),
          ], tips=["Without 'alias' the result replaces the original column."]),
    Guide("normalize_keys", "Harmonize identifiers",
          "Puts keys into a single format: text, no spaces, the same case, no accents and, if asked, without "
          "unwanted characters and left-padded with zeros.",
          "Before joining or deduplicating tables whose keys are written differently in each source.",
          "loans", [
              S("Default", {"columns": ["client_id"]}, "' c01' and 'C01' become the same key 'C01'."),
              S("Digits only, 4 positions", {"columns": ["client_id"], "remove": "[^0-9]", "zfill": 4}),
              S("Numeric key to text", {"columns": ["loan_id"], "to_text": True, "zfill": 3}),
          ], ["loan_id", "client_id", "segment"], tips=[KEYS_TIP]),
    # ------------------------------------------------------------------ structure
    Guide("rename_columns", "Rename variables",
          "Renames several columns at once with a {current: new} dictionary.",
          "To standardize naming across sources or adopt the names a model expects.",
          "loans", [S("Two columns", {"mapping": {"pd": "prob_default", "days_past_due": "dpd"}})],
          LOANS_BASIC, tips=["The resulting names must be unique; otherwise the operation stops."]),
    Guide("rename_column", "Rename one column (original)",
          "Renames one column.", "For a one-off change; for several use rename_columns.",
          "loans", [S("pd → prob_default", {"old": "pd", "new": "prob_default"})], LOANS_BASIC),
    Guide("reorder_columns", "Reorder columns (original)",
          "Puts the given columns first; the rest follow in their original order.",
          "To bring the keys and main variables to the front.",
          "loans", [S("Segment and balance first", {"columns": ["segment", "balance"]})], LOANS_BASIC),
    Guide("sort_rows", "Sort observations",
          "Sorts the rows by one or more columns, ascending or descending.",
          "To review extremes, prepare time series or present results.",
          "loans", [
              S("By balance", {"by": ["balance"]}, "Missing values go last."),
              S("Segment and balance descending", {"by": ["segment", "balance"], "descending": [False, True]},
                "One direction per column: segment A-Z and, within each one, balance from highest to lowest."),
              S("Missing values first", {"by": ["balance"], "nulls_last": False}),
          ], LOANS_BASIC, tips=["The sort is stable: ties keep their previous order."]),
    Guide("add_row_index", "Add a row number",
          "Adds a consecutive row number as the first column (like reset_index).",
          "To keep the original order or create a technical identifier.",
          "loans", [S("From 0", {"name": "row_id"}), S("From 1", {"name": "row_id", "offset": 1})],
          ["client_id", "segment", "balance"]),
    Guide("promote_headers", "Use a row as the header (original)",
          "Takes a row as the column names and, by default, removes it from the data.",
          "When a file has its real header in a data row (Excel exports).",
          "header", [S("First row", {}), S("Keep the row", {"drop_promoted_row": False})]),
    Guide("remove_n_rows", "Remove the first or last rows (original)",
          "Removes n rows from the start or the end.",
          "To remove titles, notes or totals that come inside the file.",
          "report", [S("Remove the title", {"n": 1}), S("Remove the total", {"n": 1, "last": True})]),
    Guide("clean_columns", "Clean column names (original)",
          "Normalizes the column names (snake_case, no accents or spaces) and removes empty columns.",
          "When starting with a file whose headers have spaces, accents or capital letters.",
          "text", [S("Everything on", {}), S("Keep empty columns", {"remove_empty": False})]),
    Guide("normalize_column_names", "Normalize column names (deprecated)",
          "Old version of the column name clean-up.", "Kept for old pipelines.",
          "text", [S("Default", {})], replacement="clean_columns"),
    Guide("standardize_column_names", "Standardize column names (deprecated)",
          "Old version of the column name clean-up.", "Kept for old pipelines.",
          "text", [S("Default", {})], replacement="clean_columns"),
    # ------------------------------------------------------------------ integration
    Guide("concat", "Concatenate datasets",
          "Stacks other datasets below (vertical) or beside (horizontal) the current one.",
          "To consolidate periods, portfolios or sources with the same structure.",
          "loans", [
              S("Stack with a source column", {"others": ["loans_q2"], "align": "union",
                                               "source_column": "source"},
                "loans_q2 has no 'pd': with align='union' it becomes missing. 'source' tells where each row "
                "comes from."),
              S("Different columns (strict)", {"others": ["loans_q2"]},
                "With align='strict' (the default) the columns must match; otherwise the operation stops "
                "instead of making up values.", fails=True),
          ], ["loan_id", "segment", "balance", "month", "pd"], datasets=["loans_q2"]),
    Guide("join", "Join datasets",
          "Joins the current dataset with another one by keys: left, inner, right, outer, semi, anti or "
          "Cartesian product.",
          "To bring in information from another source (e.g. the client master) or find records without a "
          "match.",
          "loans", [
              S("Left: bring in client data", {"other": "clients", "on": ["client_id"], "how": "left",
                                               "indicator": "match"},
                "Every loan is kept. Badly written keys (' c01', 'c03 ') find no client: 'match' shows it."),
              S("Inner: matches only", {"other": "clients", "on": ["client_id"], "how": "inner"}),
              S("Anti: loans without a client", {"other": "clients", "on": ["client_id"], "how": "anti"},
                "anti returns the rows without a match: ideal for finding orphans."),
              S("Validate cardinality", {"other": "clients", "on": ["client_id"], "validate": "1:1"},
                "'C02' has two loans, so the relationship is not 1:1 and the operation stops. "
                "Use 'm:1' (many loans per client).", fails=True),
              S("Cartesian product", {"other": "clients", "how": "cross", "max_rows": 1000},
                "Every combination (8 × 4 = 32 rows). max_rows protects against exploding joins."),
          ], ["loan_id", "client_id", "balance"], datasets=["clients"],
          tips=[KEYS_TIP, "Missing keys never match each other."]),
    # ------------------------------------------------------------------ aggregation
    Guide("aggregate", "Group and summarize",
          "Groups the rows and computes statistics per group: one row per group.",
          "To get totals, averages, counts or distinct values by segment, period, etc.",
          "loans", [
              S("Count by segment", {"group_by": ["segment"], "aggs": [{"func": "size"}]},
                "size counts rows (including the group with a missing segment)."),
              S("Statistics", {"group_by": ["segment"], "aggs": [
                  {"column": "balance", "func": "sum"}, {"column": "pd", "func": "mean"},
                  {"column": "pd", "func": "max", "alias": "pd_max"}]}),
              S("Weighted average", {"group_by": ["segment"], "aggs": [
                  {"column": "pd", "func": "weighted_mean", "weight": "balance", "alias": "pd_weighted"}]}),
              S("Table totals", {"aggs": [{"column": "balance", "func": "sum"},
                                          {"column": "client_id", "func": "nunique"},
                                          {"column": "balance", "func": "pct_null"}]},
                "Without group_by you get a single row with the totals."),
              S("As a separate dataset", {"group_by": ["segment"], "aggs": [{"column": "balance", "func": "sum"}],
                                          "output": "balance_by_segment"}, OUTPUT_TIP),
          ], LOANS_BASIC,
          tips=["Functions: count, size, nunique, sum, mean, median, min, max, std, var, first, last, "
                "weighted_mean, n_null, pct_null.",
                "To keep every row and add the group's value use window."]),
    Guide("value_counts", "Frequencies",
          "Counts how many times each value (or combination of values) appears and, if asked, its percentage.",
          "To see the distribution of a categorical variable or the cardinality of a key.",
          "loans", [
              S("By segment", {"columns": ["segment"]}),
              S("With percentage", {"columns": ["segment"], "normalize": True}),
              S("Combinations", {"columns": ["segment", "status"]}),
          ], LOANS_BASIC),
    # ------------------------------------------------------------------ time series
    Guide("window", "Within-group calculations (windows)",
          "Computes one value per row from the rows of its group: group total, previous value, difference, "
          "running total, rank or moving average. No rows are removed.",
          "To compare each observation with its group or with its own past.",
          "panel", [
              S("Total per account", {"column": "balance", "func": "sum", "group_by": ["account"],
                                      "alias": "account_total"},
                "Each row gets the total of its account (like a groupby + transform)."),
              S("Previous month's value", {"column": "balance", "func": "shift", "group_by": ["account"],
                                           "order_by": ["month"], "alias": "prev_balance"}, ORDER_TIP),
              S("Monthly change", {"column": "balance", "func": "diff", "group_by": ["account"],
                                   "order_by": ["month"], "alias": "change"}),
              S("2-month moving average", {"column": "balance", "func": "rolling_mean", "size": 2,
                                           "group_by": ["account"], "order_by": ["month"],
                                           "alias": "ma_2"}),
              S("Rank within the account", {"column": "balance", "func": "rank", "group_by": ["account"],
                                            "descending": True, "alias": "rank"}),
          ], tips=["Group functions: sum, mean, median, min, max, std, var, count, size, nunique, "
                   "weighted_mean. Ordered: shift, diff, pct_change, cumsum, cummax, cummin, cumcount, rank, "
                   "rolling_sum / mean / min / max."]),
    Guide("lag", "Lag (previous value)",
          "Brings the value from earlier periods within each group, following an order.",
          "To compare with the previous month or build past-behaviour variables.",
          "panel", [S("Previous month", {"column": "balance", "group_by": ["account"], "order_by": ["month"]},
                      ORDER_TIP),
                    S("2 months ago", {"column": "balance", "periods": 2, "group_by": ["account"],
                                       "order_by": ["month"], "alias": "balance_lag2"})]),
    Guide("lead", "Lead (next value)",
          "Brings the value from later periods within each group, following an order.",
          "To build target variables: what will happen in the coming periods.",
          "panel", [S("Next month", {"column": "days_past_due", "group_by": ["account"],
                                     "order_by": ["month"]}, ORDER_TIP)]),
    Guide("cumulative_sum", "Accumulate magnitudes",
          "Running sum within each group following an order (or what is left to accumulate).",
          "For cumulative payments, cumulative losses or balances consolidated over time.",
          "panel", [S("Cumulative payments", {"column": "payment", "group_by": ["account"],
                                              "order_by": ["month"]}, ORDER_TIP),
                    S("What is left to pay", {"column": "payment", "group_by": ["account"],
                                              "order_by": ["month"], "direction": "forward",
                                              "alias": "remaining_payments"},
                      "direction='forward' accumulates from the row to the end.")]),
    Guide("cumulative_flag", "Cumulative indicator",
          "Marks with 1 the rows from which a condition has already happened (or the rows where it will "
          "happen within a horizon).",
          "For 'ever 90+ days past due' or for the target variable 'defaults in the next n months'.",
          "panel", [
              S("Ever 90+ days past due", {"where": "days_past_due >= 90", "alias": "ever_90",
                                           "group_by": ["account"], "order_by": ["month"]}),
              S("Defaults in the next 2 months", {"where": "days_past_due >= 90", "alias": "bad_next_2",
                                                  "group_by": ["account"], "order_by": ["month"],
                                                  "direction": "forward", "size": 2}),
          ]),
    Guide("date_diff", "Difference between dates",
          "Time between two dates in calendar days, weeks, months or years.",
          "For terms, ages or time to an event.",
          "dates", [S("Days", {"start": "obs_date", "end": "default_date", "alias": "days_to_default"},
                      "If either date is missing, the result is missing."),
                    S("Months", {"start": "open_date", "end": "obs_date", "alias": "age_months",
                                 "unit": "months"})]),
    Guide("time_window_flag", "Time window",
          "Marks the rows whose date falls within a horizon relative to a reference date.",
          "For 'default within 12 months after the observation' and similar definitions.",
          "dates", [S("Default within 12 months", {"date": "default_date", "reference": "obs_date",
                                                   "start": 0, "end": 12, "alias": "default_12m"},
                      "By default the interval is (start, end]: after the reference and up to 12 months."),
                    S("Both endpoints", {"date": "default_date", "reference": "obs_date", "start": -1,
                                         "end": 12, "closed": "both", "alias": "window"})]),
    # ------------------------------------------------------------------ transformation
    Guide("derive", "Create variables with formulas",
          "Creates or replaces columns from arithmetic, logical, mathematical or date expressions.",
          "For any calculated variable: EAD, expected loss, margins, indicators, etc.",
          "loans", [
              S("EAD and expected loss", {"expressions": {"ead": "balance * ccf",
                                                          "expected_loss": "pd * lgd * ead"}},
                "An expression may use the columns created before it in the same operation."),
              S("Logical indicator", {"expressions": {"high_risk": "pd > 0.1 and days_past_due > 30"}}),
              S("Division by zero → missing", {"expressions": {"x": "balance / (ccf - 1)"}},
                "Where ccf = 1 the divisor is 0 and the result is missing (zero_division='null')."),
              S("Division by zero → error", {"expressions": {"x": "balance / (ccf - 1)"},
                                             "zero_division": "error"}, fails=True),
          ], ["loan_id", "balance", "ccf", "pd", "lgd", "days_past_due"], tips=[EXPR_TIP]),
    Guide("case_when", "Conditional classification",
          "Assigns a value according to rules evaluated in order: the first one that matches wins.",
          "To classify into risk levels, bands or business categories.",
          "loans", [
              S("Risk level", {"alias": "risk", "rules": [{"when": "pd >= 0.2", "then": "high"},
                                                          {"when": "pd >= 0.05", "then": "medium"}],
                               "default": "low"},
                "The loan with pd 0.40 matches both rules: the first one wins ('high')."),
              S("Value from another column", {"alias": "exposure", "rules": [
                  {"when": "status == 'A'", "then": {"column": "balance"}}], "default": 0}),
          ], ["loan_id", "pd", "status", "balance"], tips=[EXPR_TIP]),
    Guide("flag", "Indicator variable",
          "Creates a column with 1 when the condition holds and 0 otherwise.",
          "To mark default, segments or any business condition.",
          "loans", [S("90+ days past due", {"where": "days_past_due >= 90", "alias": "default_flag"}),
                    S("Custom labels", {"where": "segment == 'retail'", "alias": "is_retail",
                                        "true_value": "yes", "false_value": "no"})],
          LOANS_BASIC, tips=[EXPR_TIP]),
    Guide("bin_values", "Classify into intervals",
          "Assigns each numeric value to the interval it falls in, according to given edges.",
          "For days-past-due, balance or score bands.",
          "loans", [S("Days-past-due bands", {"column": "days_past_due", "edges": [0, 30, 90, 9999],
                                              "labels": ["0-30", "31-90", "90+"]},
                      "Intervals (a, b]: 30 falls in '0-30'. include_lowest includes 0."),
                    S("No labels", {"column": "balance", "edges": [0, 1000, 5000]})], LOANS_BASIC),
    Guide("one_hot", "Dummy variables (one-hot)",
          "Creates one 0/1 column per category of a variable.",
          "To use categorical variables in models that need numbers.",
          "loans", [S("Segment", {"columns": ["segment"]}),
                    S("Prefix and drop the first", {"columns": ["segment"], "prefix": "seg", "drop_first": True},
                      "drop_first avoids collinearity in regressions.")],
          ["loan_id", "segment", "status"]),
    Guide("math_transform", "Mathematical functions",
          "Applies a function to a column: logarithm, square root, rounding, ceiling, floor, absolute value, "
          "exponential or power.",
          "To transform skewed variables, round results or compute powers.",
          "loans", [S("Logarithm", {"column": "balance", "function": "log", "alias": "log_balance"}),
                    S("Round", {"column": "pd", "function": "round", "digits": 1, "alias": "pd_1"},
                      "Banker's rounding (half-even): a trailing 5 goes to the nearest even digit, 0.15 → 0.2 "
                      "and 0.05 → 0.0."),
                    S("Power", {"column": "pd", "function": "power", "exponent": 2, "alias": "pd_sq"})],
          ["loan_id", "balance", "pd"]),
    Guide("ratio", "Ratios, rates and proportions",
          "Divides two magnitudes (columns or numbers) and optionally scales the result.",
          "For payment rates, percentages or relative indicators.",
          "panel", [S("Payment rate %", {"numerator": "payment", "denominator": "balance", "alias": "pay_rate",
                                         "scale": 100}),
                    S("Zero denominator", {"numerator": "balance", "denominator": "payment",
                                           "alias": "months_to_pay"},
                      "Where payment = 0 the result is missing instead of infinity or an error.")]),
    Guide("weighted_average", "Weighted average",
          "Computes sum(value × weight) / sum(weight), by group or keeping every row.",
          "For rates or average PD weighted by balance.",
          "loans", [
              S("One row per segment", {"value": "pd", "weight": "balance", "group_by": ["segment"]}),
              S("Keep the rows", {"value": "pd", "weight": "balance", "group_by": ["segment"],
                                  "keep_rows": True, "alias": "segment_wpd"},
                "keep_rows=True adds the group average to every row."),
          ], ["loan_id", "segment", "balance", "pd"],
          tips=["Rows with a missing value or weight are left out."]),
    Guide("discount_cashflow", "Discount cash flows (present value)",
          "Computes the present value: amount / (1 + rate) ^ periods (or with continuous compounding).",
          "For recoveries, expected cash flows or comparisons over time.",
          "loans", [
              S("Rate per loan", {"amount": "balance", "rate": "rate", "periods": "month", "alias": "pv"}),
              S("Fixed 10 % rate", {"amount": "balance", "rate": 0.1, "periods": 2, "alias": "pv"}),
              S("Continuous", {"amount": "balance", "rate": "rate", "periods": "month", "alias": "pv",
                               "method": "continuous"}, "amount × e^(−rate × periods)."),
          ], ["loan_id", "balance", "rate", "month"],
          tips=["amount, rate and periods accept a column or a number."]),
    Guide("apply_factor", "Apply adjustment factors",
          "Multiplies (or divides) a magnitude by a fixed factor or by another column.",
          "For CCF, penalty factors, currency conversion or regulatory adjustments.",
          "loans", [S("EAD = balance × CCF", {"column": "balance", "factor": "ccf", "alias": "ead"}),
                    S("Fixed factor", {"column": "balance", "factor": 1.25, "alias": "stressed"}),
                    S("Divide", {"column": "balance", "factor": 1000, "operation": "divide",
                                 "alias": "balance_k"})], ["loan_id", "balance", "ccf"]),
    Guide("clip_values", "Limits and constraints",
          "Clips the values to a minimum and / or a maximum (fixed or from another column).",
          "To apply regulatory floors (minimum PD), caps or bound extreme values.",
          "loans", [S("PD between 3 % and 50 %", {"column": "pd", "lower": 0.03, "upper": 0.5}),
                    S("Floor only", {"column": "pd", "lower": 0.05, "alias": "pd_floor"})],
          ["loan_id", "pd"]),
    # ------------------------------------------------------------------ validation
    Guide("validate", "Validate quality rules",
          "Evaluates rules without changing the data: uniqueness, completeness, missing values, domains, "
          "ranges, formats, types, business rules, temporal order, monotonicity, calculation comparison and "
          "referential integrity.",
          "To document and measure the quality of the information before using it.",
          "loans", [
              S("Indicator per row", {"checks": [{"type": "not_null", "column": "balance"},
                                                 {"type": "range", "column": "pd", "min": 0, "max": 0.5}],
                                      "mode": "flag"},
                "mode='flag' adds one true / false column per rule: True = passes."),
              S("Failing rows", {"checks": [{"type": "in_set", "column": "status", "values": ["A", "I"]},
                                            {"type": "rule", "expr": "days_past_due < 180",
                                             "name": "dpd_lt_180"}],
                                 "mode": "failures"}),
              S("Summary per rule", {"checks": [{"type": "unique", "columns": ["client_id"]},
                                                {"type": "completeness", "columns": ["balance", "segment"],
                                                 "threshold": 0.9},
                                                {"type": "range", "columns": ["pd"], "min": 0, "max": 0.5}],
                                     "mode": "summary", "output": "quality_report"},
                "Per rule: evaluated, failed, % and whether it passes. " + OUTPUT_TIP),
              S("Referential integrity", {"checks": [{"type": "referential", "columns": ["client_id"],
                                                      "other": "clients"}], "mode": "failures"},
                "Loans whose client does not exist in the master table."),
          ], LOANS_BASIC, datasets=["clients"],
          tips=["Rule types: not_null, completeness, unique, in_set, range, regex, dtype, rule, "
                "temporal_order, monotonic, compare, referential.",
                "Every rule accepts 'name' (its name in the result) and 'max_failed_pct' (tolerance).",
                EXPR_TIP]),
    Guide("reconcile", "Reconcile with another source",
          "Compares record by record with another source by keys: whether it is in both and whether the values "
          "match (with a tolerance).",
          "To reconcile the source system with the model, two cut-offs or two implementations.",
          "loans", [
              S("Detail", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"]},
                "One row per key with both values, whether they match and the difference."),
              S("Mismatches only", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"],
                                    "mode": "mismatches"}),
              S("Summary with tolerance", {"other": "system_b", "keys": ["loan_id"], "compare": ["balance"],
                                           "tolerance": 5, "mode": "summary", "output": "reconciliation"},
                "Differences of up to 5 count as equal. " + OUTPUT_TIP),
          ], ["loan_id", "balance"], datasets=["system_b"]),
]

GUIDES: Dict[str, Guide] = {g.name: g for g in GUIDES_LIST}

# Parameters without their own help text in the registry
COMMON_PARAM_HELP = {
    "alias": "Name of the result column",
    "column": "Column to operate on",
    "columns": "Columns to operate on",
    "group_by": "Compute within each group defined by these columns",
    "order_by": "Order of the rows within each group",
    "output": "Store the result as a dataset with this name and leave the data unchanged",
    "threshold": "Minimum share of non-missing values (0 to 1)",
    "empty_threshold": "Share of missing values from which a column counts as empty",
    "remove_empty": "Remove the empty rows / columns",
    "remove_accents": "Remove accents",
    "snake_case": "Convert to snake_case",
    "snakecase": "Convert the text to snake_case",
    "clean_text": "Remove extra spaces",
    "case": "Upper case (upper), lower case (lower) or unchanged (keep)",
    "strip": "Remove leading and trailing spaces",
    "periods": "How many periods to shift",
    "direction": "backward: looking back (past); forward: looking ahead (future)",
    "operation": "Kind of transformation",
    "part": "Part of the date (operation='part')",
    "unit": "Time unit",
    "other": "Other dataset or column",
    "start": "Start",
    "end": "End",
    "where": "Condition (expression)",
    "true_value": "Value when it holds",
    "false_value": "Value when it does not hold",
    "labels": "Interval labels (one fewer than the edges)",
    "function": "Mathematical function",
    "method": "periodic: (1 + rate) ^ periods; continuous: e^(rate × periods)",
    "count_name": "Name of the count column",
    "how": "Join type",
    "separator": "Separator between prefix and category",
    "drop_first": "Skip the first category",
    "dtype": "Type of the 0/1 columns",
    "nulls_last": "Missing values last",
    "offset": "Number of the first row",
    "name": "Column name",
    "default": "Default value",
    "row_index": "Row (from 0) that holds the names",
    "drop_promoted_row": "Remove that row from the data",
    "n": "Number of rows / periods",
    "last": "True: from the end",
    "old": "Current name",
    "new": "New name",
    "mode": "Shape of the result",
    "rank_method": "How ties are numbered",
    "indicator_suffix": "Suffix of the indicator columns",
    "descending": "Descending order",
    "include_lowest": "Include the lower edge in the first interval",
    "zero_division": "Division by zero: null (missing), inf (infinity) or error",
    "value": "Column with the values",
    "weight": "Column with the weights",
}

PARAM_KIND_LABELS = {
    "column": "column", "columns": "list of columns", "new_column": "new column name",
    "int": "integer", "float": "number", "bool": "yes / no", "choice": "option", "str": "text",
    "mapping": "JSON dictionary", "list": "JSON list", "condition": "condition", "expression": "expression",
    "dataset": "dataset (alias)", "datasets": "datasets (alias)", "any": "value",
}


def get_guide(name: str, lang: str = i18n.DEFAULT) -> Optional[Guide]:
    guide = GUIDES.get(name)
    return guide.translated(lang) if guide else None


def param_help(param: registry.Param, lang: str = i18n.DEFAULT) -> str:
    """Help of a parameter: its own help, else the shared one."""
    own = param.help or ""
    if not own or own.startswith("Store the result"):
        own = COMMON_PARAM_HELP.get(param.name, own)
    return i18n.t(own, lang)


PARAM_TABLE_COLUMNS = ("parameter", "kind", "default", "description")


def param_table(spec: registry.OperationSpec, lang: str = i18n.DEFAULT) -> List[Dict[str, str]]:
    """One row per parameter, keyed by :data:`PARAM_TABLE_COLUMNS`."""
    rows = []
    for p in spec.params:
        if p.required:
            default = i18n.t("required", lang)
        elif p.default is None:
            default = "—"
        else:
            default = json.dumps(p.default, ensure_ascii=False, default=str)
        text = param_help(p, lang)
        if p.choices:
            text = (text + " · " if text else "") + i18n.t("options", lang) + ": " + \
                ", ".join(str(c) for c in p.choices)
        rows.append({"parameter": p.name, "kind": i18n.t(PARAM_KIND_LABELS.get(p.kind, p.kind), lang),
                     "default": default, "description": text})
    return rows


def catalog_items_for(name: str, lang: str = i18n.DEFAULT) -> List[str]:
    """Catalog items ('5. Missing value treatment') that use the operation."""
    from databroom.core.catalog import ITEMS

    return [f"{item.number}. {i18n.t(item.name, lang)}" for item in ITEMS
            if name in item.operations or any(op == name for op, _ in item.steps)]


def expansion(name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Base operations a preset turns into (empty for base operations)."""
    spec = registry.get(name)
    if not spec.is_preset:
        return []
    return [{"function": op, "kwargs": p} for op, p in registry.expand_fully(name, params)]


# ---------------------------------------------------------------------------
# Running a scenario
# ---------------------------------------------------------------------------


@dataclass
class RunResult:
    before: Any
    after: Any = None              # the data after the step (unchanged when output= is used)
    output: Optional[str] = None   # alias of the dataset the step created
    result: Any = None             # what to show as the result (the output dataset, else ``after``)
    error: Optional[str] = None
    broom: Any = None
    params: Dict[str, Any] = field(default_factory=dict)


def _convert(df, engine: str):
    import polars as pl

    from databroom.core import engine as eng

    if engine == "polars":
        return df if isinstance(df, pl.DataFrame) else pl.from_pandas(eng.to_pandas(df))
    return eng.to_pandas(df).copy()


def run(name: str, params: Dict[str, Any], data=None, datasets: Optional[Dict[str, Any]] = None,
        engine: str = "pandas") -> RunResult:
    """Apply one operation to the guide's demo data (or ``data``) without touching anything else."""
    from databroom.core.broom import Broom

    guide = get_guide(name)
    if data is None:
        data = guide.frame() if guide else demo_data()
    if datasets is None:
        datasets = extra_datasets()
    before = _convert(data, engine)
    broom = Broom(_convert(before, engine))
    for alias, frame in datasets.items():
        broom.add_dataset(alias, _convert(frame, engine))
    result = RunResult(before=before, broom=broom, params=dict(params))
    try:
        broom.apply(name, **params)
    except Exception as exc:  # shown to the user: validation and data errors are part of the lesson
        result.error = str(exc) or exc.__class__.__name__
        return result
    result.after = broom.get_df()
    output = params.get("output") if registry.get(name).supports_output else None
    if output:
        result.output = output
        result.result = broom.get_dataset(output)
    else:
        result.result = result.after
    return result


# ---------------------------------------------------------------------------
# What changed
# ---------------------------------------------------------------------------


@dataclass
class FrameDiff:
    new_columns: List[str]
    removed_columns: List[str]
    changed: Optional[pd.DataFrame] = None      # bool mask over ``after`` (same shape) when rows align
    removed_rows: Optional[List[bool]] = None   # mask over ``before``
    added_rows: Optional[List[bool]] = None     # mask over ``after``
    reordered: bool = False
    reshaped: bool = False                       # a new table (aggregation, output dataset...)
    renamed: Dict[str, str] = field(default_factory=dict)   # old name -> new name
    columns_moved: bool = False
    mixed: bool = False                          # rows removed / added and values changed at once

    @property
    def changed_cells(self) -> int:
        return 0 if self.changed is None else int(self.changed.to_numpy().sum())

    def summary(self, before, after, lang: str = i18n.DEFAULT, colors: bool = True) -> List[str]:
        """What changed, one line each. ``colors`` adds where the change is highlighted in the GUI."""
        t = partial(i18n.t, lang=lang)
        names = partial(_names, quote="`" if colors else "")
        lines = []
        rows_before, rows_after = len(before), len(after)
        if self.reshaped:
            lines.append(t("Result with a different structure: {rows} rows × {cols} columns.",
                           rows=rows_after, cols=len(after.columns)))
        if self.renamed:
            q = "`" if colors else ""
            lines.append(t("Renamed columns: {names}",
                           names=", ".join(f"{q}{a}{q} → {q}{b}{q}" for a, b in self.renamed.items())))
        if self.new_columns:
            lines.append(t("New columns: {names}", names=names(self.new_columns)))
        if self.removed_columns and not self.reshaped:
            lines.append(t("Removed columns: {names}", names=names(self.removed_columns)))
        if self.columns_moved:
            lines.append(t("Columns in a different order."))
        if self.mixed:
            lines.append(t("Rows and values changed at once: {before} → {after} rows.",
                           before=rows_before, after=rows_after))
        if self.removed_rows is not None and any(self.removed_rows):
            lines.append(t("Rows removed: {n}", n=sum(self.removed_rows))
                         + (" " + t("(red in the input)") if colors else ""))
        if self.added_rows is not None and any(self.added_rows):
            lines.append(t("New rows: {n}", n=sum(self.added_rows))
                         + (" " + t("(green in the result)") if colors else ""))
        if self.reordered:
            lines.append(t("The same rows, in a different order."))
        if self.changed_cells:
            lines.append(t("Values changed: {n}", n=self.changed_cells)
                         + (" " + t("(yellow)") if colors else ""))
        if not lines:
            lines.append(t("No changes in the data."))
        return lines


def _names(columns: List[str], quote: str = "`") -> str:
    return ", ".join(f"{quote}{c}{quote}" for c in columns)


def _cell_key(value: Any) -> Any:
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.floating, float)) and float(value).is_integer():
        return int(value)
    if isinstance(value, np.generic):
        return value.item()
    return value


def _row_keys(df: pd.DataFrame, columns: List[str]) -> List[tuple]:
    return [tuple(repr(_cell_key(v)) for v in row) for row in df[columns].itertuples(index=False, name=None)]


def _differs(a: pd.Series, b: pd.Series) -> np.ndarray:
    a_null, b_null = a.isna().to_numpy(), b.isna().to_numpy()
    values = [repr(_cell_key(x)) != repr(_cell_key(y)) or type(_cell_key(x)) is not type(_cell_key(y))
              for x, y in zip(a.tolist(), b.tolist())]
    out = np.array(values, dtype=bool) if values else np.zeros(0, dtype=bool)
    return np.where(a_null & b_null, False, out)


def compare_frames(before, after, reshaped: bool = False) -> FrameDiff:
    """Describe what a step changed (pandas or polars frames)."""
    from databroom.core import engine as eng

    before, after = eng.to_pandas(before).reset_index(drop=True), eng.to_pandas(after).reset_index(drop=True)
    before_cols, after_cols = [str(c) for c in before.columns], [str(c) for c in after.columns]
    new_columns = [c for c in after_cols if c not in before_cols]
    removed_columns = [c for c in before_cols if c not in after_cols]
    common = [c for c in after_cols if c in before_cols]
    diff = FrameDiff(new_columns, removed_columns)
    if reshaped:
        diff.reshaped = True
        diff.new_columns = []
        return diff
    before, after = before.set_axis(before_cols, axis=1), after.set_axis(after_cols, axis=1)
    if len(before) == len(after):
        # a removed column whose values reappear under a new name was renamed
        for new in list(new_columns):
            for old in removed_columns:
                if old not in diff.renamed and not _differs(before[old], after[new]).any():
                    diff.renamed[old] = new
                    break
        diff.new_columns = [c for c in new_columns if c not in diff.renamed.values()]
        diff.removed_columns = [c for c in removed_columns if c not in diff.renamed]
    pairs = [(c, c) for c in common] + list(diff.renamed.items())
    if not pairs:
        diff.reshaped = True
        return diff
    order_before = [c for c in before_cols if c in common]
    order_after = [c for c in after_cols if c in common]
    diff.columns_moved = order_before != order_after
    if len(before) == len(after):
        changed = pd.DataFrame(False, index=after.index, columns=after_cols)
        for old, new in pairs:
            changed[new] = _differs(before[old], after[new])
        if changed.to_numpy().any() and Counter(_row_keys(before, common)) == Counter(_row_keys(after, common)):
            diff.reordered = True
        else:
            diff.changed = changed
        return diff
    if removed_columns:
        # rows and columns changed at once: a different table (e.g. aggregation)
        diff.reshaped = True
        return diff
    pool = Counter(_row_keys(after, common))
    removed = []
    for key in _row_keys(before, common):
        if pool[key] > 0:
            pool[key] -= 1
            removed.append(False)
        else:
            removed.append(True)
    pool = Counter(_row_keys(before, common))
    added = []
    for key in _row_keys(after, common):
        if pool[key] > 0:
            pool[key] -= 1
            added.append(False)
        else:
            added.append(True)
    if any(removed) and any(added) and not new_columns:
        # values changed too, so rows cannot be matched reliably
        diff.mixed = True
        return diff
    diff.removed_rows, diff.added_rows = removed, added
    return diff


# ---------------------------------------------------------------------------
# Equivalent code
# ---------------------------------------------------------------------------


def _py(value: Any) -> str:
    return repr(value)


def api_snippet(name: str, params: Dict[str, Any], datasets: List[str]) -> str:
    lines = ["from databroom import Broom", "", 'broom = Broom.from_file("data.csv")']
    lines += [f'broom.add_dataset("{alias}", "{alias}.csv")' for alias in datasets]
    args = ", ".join(f"{k}={_py(v)}" for k, v in params.items())
    lines += [f"broom.{name}({args})", "", "df = broom.get_df()"]
    if registry.get(name).supports_output and params.get("output"):
        lines.append(f'result = broom.get_dataset("{params["output"]}")')
    return "\n".join(lines)


def json_snippet(name: str, params: Dict[str, Any]) -> str:
    return json.dumps({"function": name, "args": [], "kwargs": params}, ensure_ascii=False, indent=2)


def cli_snippet(name: str, params: Dict[str, Any], datasets: List[str]) -> str:
    step = json.dumps(params, ensure_ascii=False)
    parts = ["databroom clean data.csv"]
    parts += [f"--dataset {alias}={alias}.csv" for alias in datasets]
    parts += [f"--step '{name}={step}'" if params else f"--step '{name}'", "--output-file clean.csv"]
    return " \\\n  ".join(parts)


def generated_code(broom) -> Dict[str, Dict[str, Optional[str]]]:
    """{language: {'code': ..., 'problem': ...}} for the steps applied to ``broom``."""
    from databroom.generators.base import LANGUAGE_LABELS, CodeGenerator

    out = {}
    for lang in LANGUAGE_LABELS:
        gen = CodeGenerator(lang)
        gen.load_history(broom.get_history(), datasets=broom.pipeline.datasets.sources())
        try:
            code = gen.generate_code(strict=False)
            problems = gen.problems
        except Exception as exc:  # pragma: no cover - reported, never hidden
            code, problems = None, [(1, "", str(exc))]
        out[lang] = {"code": code, "problem": "; ".join(reason for _, _, reason in problems) or None}
    return out


def datasets_used(name: str, params: Dict[str, Any]) -> List[str]:
    """Dataset aliases the step reads (for the API / CLI snippets)."""
    spec = registry.get(name)
    aliases: List[str] = []
    if spec.dataset_refs:
        try:
            aliases = list(spec.dataset_refs(params))
        except Exception:
            aliases = []
    for p in spec.dataset_params():
        value = params.get(p.name)
        if isinstance(value, str):
            aliases.append(value)
        elif isinstance(value, list):
            aliases.extend(v for v in value if isinstance(v, str))
    return list(dict.fromkeys(aliases))
