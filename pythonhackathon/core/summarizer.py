"""
Executive Summary Generator
Produces a structured executive summary of the Dataset:
  - Shape & completeness overview
  - Numeric totals, averages, min/max
  - Top categories per categorical column
  - Missing-data report
  - Duplicate row count
  - Trend detection (first third vs last third)
  - IQR anomaly/outlier detection
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Any, Dict, List

from core.dataset import Dataset
from core.profiler import _quantile


def _fmt(v: Any) -> str:
    if v is None:
        return "N/A"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return "N/A"
        if abs(v - round(v)) < 1e-9:
            return f"{int(round(v)):,}"
        if abs(v) >= 1000:
            return f"{v:,.2f}"
        return f"{v:,.4g}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def generate_summary(dataset: Dataset) -> Dict[str, Any]:
    """Generate a comprehensive multi-section executive summary."""
    rows, cols = dataset.shape
    sections: List[Dict[str, Any]] = []

    total_cells = rows * cols
    total_missing = sum(
        1 for r in dataset.rows for c in dataset.columns if r.get(c) is None
    )
    completeness = ((total_cells - total_missing) / total_cells * 100) if total_cells else 100.0

    overview_lines = [
        f"- **Rows:** {rows:,}",
        f"- **Columns:** {cols} ({len(dataset.numeric_columns())} numeric, {len(dataset.categorical_columns())} categorical/boolean, {len(dataset.datetime_columns())} date)",
        f"- **Data completeness:** {completeness:.1f}%",
    ]
    sections.append({"title": "📋 Overview", "content": "\n".join(overview_lines)})

    # 2. Numeric summary
    num_cols = dataset.numeric_columns()
    numeric_lines: List[str] = []
    numeric_stats: Dict[str, Any] = {}
    for col in num_cols[:10]:
        vals = [float(r[col]) for r in dataset.rows if r.get(col) is not None]
        if not vals:
            continue
        s_total = sum(vals)
        s_mean = statistics.mean(vals)
        s_min = min(vals)
        s_max = max(vals)
        s_std = statistics.stdev(vals) if len(vals) > 1 else 0.0
        numeric_lines.append(
            f"- **{col}**: total={_fmt(s_total)}, avg={_fmt(s_mean)}, min={_fmt(s_min)}, max={_fmt(s_max)}"
        )
        numeric_stats[col] = {
            "sum": round(s_total, 4),
            "mean": round(s_mean, 4),
            "min": round(s_min, 4),
            "max": round(s_max, 4),
            "std": round(s_std, 4),
        }
    sections.append({
        "title": "🔢 Numeric Summary",
        "content": "\n".join(numeric_lines) or "No numeric columns detected.",
    })

    # 3. Top categories
    cat_cols = dataset.categorical_columns()
    cat_lines: List[str] = []
    for col in cat_cols[:5]:
        vals = [str(r[col]) for r in dataset.rows if r.get(col) is not None]
        if not vals:
            continue
        vc = Counter(vals).most_common(5)
        cat_lines.append(f"**{col}** (top values):")
        for val, cnt in vc:
            pct = (cnt / rows * 100) if rows else 0.0
            cat_lines.append(f"  - {val}: {cnt:,} ({pct:.1f}%)")
    sections.append({
        "title": "🏷️ Top Categories",
        "content": "\n".join(cat_lines) or "No categorical columns detected.",
    })

    # 4. Missing data
    missing_counts: Dict[str, int] = {}
    for col in dataset.columns:
        miss = sum(1 for r in dataset.rows if r.get(col) is None)
        if miss > 0:
            missing_counts[col] = miss

    missing_lines: List[str] = []
    if not missing_counts:
        missing_lines.append("✅ No missing values detected.")
    else:
        missing_lines.append(
            f"**{len(missing_counts)} column(s)** have missing values "
            f"({total_missing:,} cells, {total_missing / total_cells * 100:.1f}% of all data):"
        )
        for col, cnt in missing_counts.items():
            pct = (cnt / rows * 100) if rows else 0.0
            missing_lines.append(f"  - **{col}**: {cnt:,} missing ({pct:.1f}%)")
    sections.append({"title": "🔍 Missing Data", "content": "\n".join(missing_lines)})

    # 5. Duplicates
    dup_count = dataset.duplicate_count()
    dup_content = (
        f"⚠️ **{dup_count:,} duplicate row(s)** found ({dup_count / rows * 100:.1f}%)."
        if dup_count and rows
        else "✅ No duplicate rows."
    )
    sections.append({"title": "🔁 Duplicates", "content": dup_content})

    # 6. Trends
    trend_lines: List[str] = []
    for col in num_cols[:5]:
        vals = [float(r[col]) for r in dataset.rows if r.get(col) is not None]
        if len(vals) < 10:
            continue
        third = max(1, len(vals) // 3)
        first_mean = statistics.mean(vals[:third])
        last_mean = statistics.mean(vals[-third:])
        if abs(first_mean) < 1e-9:
            continue
        pct_change = (last_mean - first_mean) / abs(first_mean) * 100
        if abs(pct_change) > 10:
            direction = "📈 increasing" if pct_change > 0 else "📉 decreasing"
            sign = "+" if pct_change > 0 else ""
            trend_lines.append(
                f"- **{col}** appears {direction} ({sign}{pct_change:.1f}% from first to last third)."
            )
    sections.append({
        "title": "📈 Trends",
        "content": "\n".join(trend_lines) or "No sharp monotonic trends across row order.",
    })

    # 7. Anomalies & Outliers
    anomaly_lines: List[str] = []
    for col in num_cols[:8]:
        vals = sorted(float(r[col]) for r in dataset.rows if r.get(col) is not None)
        if len(vals) < 4:
            continue
        q1 = _quantile(vals, 0.25)
        q3 = _quantile(vals, 0.75)
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lo = q1 - 1.5 * iqr
        hi = q3 + 1.5 * iqr
        outliers = sum(1 for v in vals if v < lo or v > hi)
        if outliers > 0:
            anomaly_lines.append(
                f"- **{col}**: {outliers} potential outlier(s) (outside [{_fmt(lo)}, {_fmt(hi)}])."
            )
    for col in dataset.columns:
        miss = missing_counts.get(col, 0)
        if rows and (miss / rows) > 0.5:
            anomaly_lines.append(f"- **{col}** is over 50% missing — consider dropping or imputing.")

    sections.append({
        "title": "⚠️ Anomalies & Outliers",
        "content": "\n".join(anomaly_lines) or "✅ No significant statistical anomalies detected.",
    })

    text_parts = [f"# Executive Summary — {dataset.filename}\n"]
    for sec in sections:
        text_parts.append(f"## {sec['title']}\n{sec['content']}\n")

    return {
        "text": "\n".join(text_parts),
        "sections": sections,
        "stats": {
            "rows": rows,
            "cols": cols,
            "completeness_pct": round(completeness, 1),
            "numeric": numeric_stats,
            "missing_cols": missing_counts,
            "duplicate_count": dup_count,
        },
    }
