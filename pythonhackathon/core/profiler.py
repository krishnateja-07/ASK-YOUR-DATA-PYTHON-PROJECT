"""
Data Profiler Module
Analyses a Dataset and returns a comprehensive statistical & structural profile:
  - Shape, inferred dtypes, missing values, preview rows
  - Per-column stats (numeric quartiles & IQR outliers, top categories, date range)
  - Anomaly hints (duplicates, outliers, all-null columns, high-cardinality IDs)
  - Context-aware suggested questions
"""

from __future__ import annotations

import datetime as dt
import math
import statistics
from collections import Counter
from typing import Any, Dict, List

from core.dataset import Dataset

MAX_PREVIEW_ROWS = 10
MAX_CATEGORY_VALUES = 10
OUTLIER_IQR_FACTOR = 1.5


def _quantile(sorted_vals: List[float], q: float) -> float:
    """Compute linear-interpolated quantile on a non-empty sorted list."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] * (hi - pos) + sorted_vals[hi] * (pos - lo)


def _numeric_stats(values: List[float]) -> Dict[str, Any]:
    ordered = sorted(values)
    q1 = round(_quantile(ordered, 0.25), 4)
    q3 = round(_quantile(ordered, 0.75), 4)
    iqr = round(q3 - q1, 4)
    lo = q1 - OUTLIER_IQR_FACTOR * iqr
    hi = q3 + OUTLIER_IQR_FACTOR * iqr
    outlier_count = sum(1 for v in ordered if v < lo or v > hi)

    return {
        "count": len(ordered),
        "sum": round(sum(ordered), 4),
        "mean": round(statistics.mean(ordered), 4),
        "std": round(statistics.stdev(ordered), 4) if len(ordered) > 1 else 0.0,
        "min": round(ordered[0], 4),
        "p25": q1,
        "median": round(statistics.median(ordered), 4),
        "p75": q3,
        "max": round(ordered[-1], 4),
        "iqr": iqr,
        "outlier_count": outlier_count,
    }


def _category_stats(values: List[Any]) -> Dict[str, Any]:
    counts = Counter(str(v) for v in values)
    top = counts.most_common(MAX_CATEGORY_VALUES)
    return {
        "unique": len(counts),
        "top_values": {k: cnt for k, cnt in top},
        "most_common": top[0][0] if top else None,
        "most_common_count": top[0][1] if top else 0,
    }


def _datetime_stats(values: List[str]) -> Dict[str, Any]:
    ordered = sorted(str(v) for v in values)
    range_days = None
    try:
        d_min = dt.date.fromisoformat(ordered[0][:10])
        d_max = dt.date.fromisoformat(ordered[-1][:10])
        range_days = (d_max - d_min).days
    except ValueError:
        pass
    return {
        "min": ordered[0] if ordered else None,
        "max": ordered[-1] if ordered else None,
        "unique": len(set(ordered)),
        "range_days": range_days,
    }


def profile_dataset(dataset: Dataset) -> Dict[str, Any]:
    """Generate a full JSON-serialisable profile of the dataset."""
    num_rows, num_cols = dataset.shape
    columns_info: List[Dict[str, Any]] = []
    numeric_cols: List[str] = []
    categorical_cols: List[str] = []
    datetime_cols: List[str] = []
    all_null_cols: List[str] = []
    high_cardinality_cols: List[str] = []

    total_missing = 0
    for col in dataset.columns:
        dtype_label = dataset.dtypes.get(col, "text")
        non_null = [r.get(col) for r in dataset.rows if r.get(col) is not None]
        missing = num_rows - len(non_null)
        total_missing += missing
        missing_pct = round((missing / num_rows) * 100, 2) if num_rows else 0.0

        col_info: Dict[str, Any] = {
            "name": col,
            "dtype": dtype_label,
            "dtype_label": dtype_label,
            "missing": missing,
            "missing_pct": missing_pct,
            "unique": 0,
            "stats": None,
        }

        if not non_null:
            all_null_cols.append(col)
            columns_info.append(col_info)
            continue

        if dtype_label in ("integer", "float"):
            nums = [float(v) for v in non_null]
            col_info["unique"] = len(set(nums))
            col_info["stats"] = _numeric_stats(nums)
            numeric_cols.append(col)
        elif dtype_label == "datetime":
            dt_stats = _datetime_stats([str(v) for v in non_null])
            col_info["unique"] = dt_stats["unique"]
            col_info["stats"] = dt_stats
            datetime_cols.append(col)
        else:
            cat_stats = _category_stats(non_null)
            col_info["unique"] = cat_stats["unique"]
            col_info["stats"] = cat_stats
            categorical_cols.append(col)
            if col_info["unique"] > num_rows * 0.9 and num_rows > 20:
                high_cardinality_cols.append(col)

        columns_info.append(col_info)

    total_cells = num_rows * num_cols
    completeness_pct = round(((total_cells - total_missing) / total_cells) * 100, 1) if total_cells else 100.0

    duplicate_count = dataset.duplicate_count()
    preview_records = dataset.raw_rows[:MAX_PREVIEW_ROWS]

    anomalies: List[str] = []
    if duplicate_count > 0 and num_rows > 0:
        anomalies.append(
            f"{duplicate_count} duplicate row(s) detected ({duplicate_count / num_rows * 100:.1f}%)."
        )
    if all_null_cols:
        anomalies.append(f"Columns with ALL values missing: {', '.join(all_null_cols)}.")
    if high_cardinality_cols:
        anomalies.append(
            f"High-cardinality identifier columns: {', '.join(high_cardinality_cols)}."
        )
    for ci in columns_info:
        if ci.get("stats") and ci["dtype_label"] in ("integer", "float"):
            oc = ci["stats"].get("outlier_count", 0)
            if oc and oc > 0:
                anomalies.append(f"'{ci['name']}' has {oc} potential outlier(s) (IQR method).")

    suggested = _suggest_questions(dataset, numeric_cols, categorical_cols, datetime_cols)

    return {
        "num_rows": num_rows,
        "num_cols": num_cols,
        "completeness_pct": completeness_pct,
        "columns": columns_info,
        "numeric_cols": numeric_cols,
        "categorical_cols": categorical_cols,
        "datetime_cols": datetime_cols,
        "duplicate_count": duplicate_count,
        "all_null_cols": all_null_cols,
        "preview": preview_records,
        "suggested_questions": suggested,
        "anomalies": anomalies,
        "delimiter": dataset.delimiter,
        "encoding": dataset.encoding,
    }


def _suggest_questions(
    dataset: Dataset,
    numeric_cols: List[str],
    categorical_cols: List[str],
    datetime_cols: List[str],
) -> List[str]:
    questions: List[str] = [
        "How many rows and columns are there?",
        "Which columns have missing values?",
    ]

    # Pick meaningful non-ID categorical column if available
    non_id_cats = [
        c for c in categorical_cols
        if len({r.get(c) for r in dataset.rows if r.get(c) is not None}) <= max(25, len(dataset.rows) * 0.4)
        and dataset.dtypes.get(c) == "text"
    ]
    cat = non_id_cats[0] if non_id_cats else (categorical_cols[0] if categorical_cols else None)
    num = numeric_cols[0] if numeric_cols else None
    num2 = numeric_cols[1] if len(numeric_cols) > 1 else num

    if num:
        questions.append(f"What is the average {num}?")
        questions.append(f"Show the top 5 rows by {num}")

    if cat and num:
        questions.append(f"What is the total {num} per {cat}?")
        questions.append(f"Plot {num} by {cat} as a bar chart")

    if datetime_cols and num:
        questions.append(f"Plot {num} over {datetime_cols[0]} as a line chart")
    elif num2 and num2 != num:
        questions.append(f"Show a histogram of {num}")

    # Deduplicate preserving order
    deduped: List[str] = []
    for q in questions:
        if q not in deduped:
            deduped.append(q)
    return deduped[:6]
