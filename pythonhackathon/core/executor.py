"""
Safe Query Executor Module
Executes structured JSON query plans against a pure-Python Dataset.

SAFETY GUARANTEES:
- Zero dynamic code execution (no exec / eval anywhere).
- Only allow-listed operations are performed.
- Column names are validated against the Dataset schema before execution.
- Output row count and execution duration are bounded.
"""

from __future__ import annotations

import math
import statistics
import threading
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from core.charts import generate_chart
from core.dataset import Dataset
from core.profiler import profile_dataset
from core.summarizer import generate_summary

MAX_RESULT_ROWS = 500
EXECUTION_TIMEOUT_SEC = 15


class ExecutionError(Exception):
    """Raised when a query plan cannot be executed safely."""


class ExecutionResult:
    """Structured result returned by execute_plan."""

    def __init__(
        self,
        answer: str,
        columns: Optional[List[str]] = None,
        rows: Optional[List[List[Any]]] = None,
        total_rows: int = 0,
        scalar: Any = None,
        operation: str = "unknown",
        explanation: str = "",
        work_shown: str = "",
        chart_spec: Optional[Dict[str, Any]] = None,
        chart_b64: Optional[str] = None,
    ):
        self.answer = answer
        self.columns = columns
        self.rows = rows
        self.total_rows = total_rows
        self.scalar = scalar
        self.operation = operation
        self.explanation = explanation
        self.work_shown = work_shown
        self.chart_spec = chart_spec
        self.chart_b64 = chart_b64

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "answer": self.answer,
            "operation": self.operation,
            "explanation": self.explanation,
            "work_shown": self.work_shown,
            "table": None,
            "scalar": None,
            "chart_spec": self.chart_spec,
            "chart_b64": self.chart_b64,
        }
        if self.columns is not None and self.rows is not None and len(self.rows) > 0:
            shown = self.rows[:MAX_RESULT_ROWS]
            result["table"] = {
                "columns": self.columns,
                "rows": [["" if v is None else str(v) for v in r] for r in shown],
                "total_rows": self.total_rows or len(self.rows),
                "shown_rows": len(shown),
            }
        if self.scalar is not None:
            sv = self.scalar
            if isinstance(sv, float) and (math.isnan(sv) or math.isinf(sv)):
                sv = None
            result["scalar"] = sv
        return result


def execute_plan(plan: Dict[str, Any], dataset: Dataset) -> ExecutionResult:
    """Execute a structured query plan safely against a Dataset."""
    op = plan.get("operation", "unknown")
    explanation = plan.get("explanation", "")

    handlers = {
        "shape": _handle_shape,
        "describe": _handle_describe,
        "missing": _handle_missing,
        "count": _handle_aggregate,
        "sum": _handle_aggregate,
        "mean": _handle_aggregate,
        "min": _handle_aggregate,
        "max": _handle_aggregate,
        "median": _handle_aggregate,
        "std": _handle_aggregate,
        "filter": _handle_filter,
        "top_n": _handle_top_n,
        "bottom_n": _handle_top_n,
        "sort": _handle_sort,
        "unique": _handle_unique,
        "group_agg": _handle_group_agg,
        "search": _handle_search,
        "duplicates": _handle_duplicates,
        "summary": _handle_summary,
        "correlation": _handle_correlation,
        "chart": _handle_chart,
    }

    handler = handlers.get(op)
    if handler is None:
        return ExecutionResult(
            answer=f"I could not understand the operation `{op}`. Try asking for totals, averages, filters, top rows, or charts.",
            operation=op,
            explanation=explanation,
            work_shown=f"plan.operation = {op!r}  # unrecognised",
        )

    return _run_with_timeout(handler, plan, dataset, explanation)


def _apply_optional_filter(plan: Dict[str, Any], dataset: Dataset) -> tuple[List[Dict[str, Any]], str]:
    """Filter dataset rows if filter_col/filter_op/filter_val are set in the plan."""
    fcol = plan.get("filter_col")
    fop = plan.get("filter_op")
    fval = plan.get("filter_val")
    if not fcol or not fop or fcol not in dataset.columns:
        return dataset.rows, ""

    dtype = dataset.dtypes.get(fcol, "text")
    is_num = dtype in ("integer", "float")
    filtered: List[Dict[str, Any]] = []

    for row in dataset.rows:
        val = row.get(fcol)
        if val is None:
            continue
        if is_num:
            try:
                nv = float(val)
                tv = float(fval)
            except (TypeError, ValueError):
                continue
            ok = (
                (fop == "==" and abs(nv - tv) < 1e-9)
                or (fop == "!=" and abs(nv - tv) >= 1e-9)
                or (fop == ">" and nv > tv)
                or (fop == ">=" and nv >= tv)
                or (fop == "<" and nv < tv)
                or (fop == "<=" and nv <= tv)
            )
            if ok:
                filtered.append(row)
        elif dtype == "boolean":
            tv_bool = fval if isinstance(fval, bool) else str(fval).lower() in ("true", "yes", "1")
            if (fop == "==" and bool(val) == tv_bool) or (fop == "!=" and bool(val) != tv_bool):
                filtered.append(row)
        else:
            sv = str(val).lower()
            tv_str = str(fval).lower()
            ok = (
                (fop == "==" and sv == tv_str)
                or (fop == "!=" and sv != tv_str)
                or (fop == "contains" and tv_str in sv)
                or (fop == "isin" and sv in [str(x).lower() for x in (fval if isinstance(fval, list) else [fval])])
                or (fop == ">" and str(val) > str(fval))
                or (fop == "<" and str(val) < str(fval))
            )
            if ok:
                filtered.append(row)

    note = f" (where `{fcol}` {fop} `{fval}`)"
    return filtered, note


def _rows_to_table(rows: List[Dict[str, Any]], columns: List[str]) -> List[List[Any]]:
    return [["" if r.get(c) is None else r.get(c) for c in columns] for r in rows]


def _handle_shape(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    rows, cols = dataset.shape
    answer = f"The dataset **{dataset.filename}** has **{rows:,} rows** and **{cols} columns**."
    return ExecutionResult(
        answer=answer,
        columns=["Metric", "Value"],
        rows=[
            ["Rows", f"{rows:,}"],
            ["Columns", f"{cols}"],
            ["Numeric Columns", f"{len(dataset.numeric_columns())}"],
            ["Categorical / Boolean Columns", f"{len(dataset.categorical_columns())}"],
            ["Date Columns", f"{len(dataset.datetime_columns())}"],
        ],
        total_rows=5,
        operation="shape",
        explanation=explanation,
        work_shown=f"df.shape  # -> ({rows}, {cols})",
    )


def _handle_describe(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    profile = profile_dataset(dataset)
    table_rows: List[List[Any]] = []
    for ci in profile["columns"]:
        st = ci.get("stats") or {}
        if ci["dtype_label"] in ("integer", "float"):
            detail = f"mean={_fmt(st.get('mean'))}, min={_fmt(st.get('min'))}, max={_fmt(st.get('max'))}"
        elif ci["dtype_label"] == "datetime":
            detail = f"{st.get('min', '')} -> {st.get('max', '')}"
        else:
            detail = f"top='{st.get('most_common', '—')}' ({st.get('most_common_count', 0)})"
        table_rows.append([ci["name"], ci["dtype_label"], ci["unique"], ci["missing"], detail])

    return ExecutionResult(
        answer=f"Statistical schema of **{dataset.filename}** ({profile['num_rows']:,} rows × {profile['num_cols']} columns):",
        columns=["Column", "Type", "Unique", "Missing", "Summary"],
        rows=table_rows,
        total_rows=len(table_rows),
        operation="describe",
        explanation=explanation,
        work_shown="df.describe(include='all').T",
    )


def _handle_missing(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    total_rows, _ = dataset.shape
    missing_rows: List[List[Any]] = []
    for col in dataset.columns:
        miss = sum(1 for r in dataset.rows if r.get(col) is None)
        if miss > 0:
            pct = round(miss / total_rows * 100, 2) if total_rows else 0.0
            missing_rows.append([col, miss, f"{pct}%"])

    if not missing_rows:
        return ExecutionResult(
            answer="✅ No missing values found in the dataset!",
            operation="missing",
            explanation=explanation,
            work_shown="df.isnull().sum()  # all zeros",
        )

    return ExecutionResult(
        answer=f"Found **{len(missing_rows)} column(s)** with missing values:",
        columns=["Column", "Missing Count", "Missing %"],
        rows=missing_rows,
        total_rows=len(missing_rows),
        operation="missing",
        explanation=explanation,
        work_shown="df.isnull().sum()[lambda s: s > 0]",
    )


def _compute_stat(vals: List[float], op: str) -> Optional[float]:
    if not vals:
        return None
    if op == "count":
        return float(len(vals))
    if op == "sum":
        return sum(vals)
    if op == "mean":
        return statistics.mean(vals)
    if op == "min":
        return min(vals)
    if op == "max":
        return max(vals)
    if op == "median":
        return statistics.median(vals)
    if op == "std":
        return statistics.stdev(vals) if len(vals) > 1 else 0.0
    return None


def _handle_aggregate(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    op = plan["operation"]
    rows, filter_note = _apply_optional_filter(plan, dataset)
    cols = [c for c in (plan.get("columns") or []) if c in dataset.columns]

    if op == "count" and not cols:
        return ExecutionResult(
            answer=f"Count of matching rows{filter_note}: **{len(rows):,}**.",
            scalar=len(rows),
            operation="count",
            explanation=explanation,
            work_shown=f"len(df)  # -> {len(rows)}",
        )

    target_cols = [c for c in cols if dataset.dtypes.get(c) in ("integer", "float") or op == "count"]
    if not target_cols:
        target_cols = dataset.numeric_columns()

    if not target_cols:
        return ExecutionResult(
            answer="No numeric columns found to compute this operation.",
            operation=op,
            explanation=explanation,
            work_shown=f"df.select_dtypes(include='number').{op}()",
        )

    if len(target_cols) == 1:
        col = target_cols[0]
        if op == "count":
            cnt = sum(1 for r in rows if r.get(col) is not None)
            return ExecutionResult(
                answer=f"Non-null count of **{col}**{filter_note} is **{cnt:,}**.",
                scalar=cnt,
                operation="count",
                explanation=explanation,
                work_shown=f"df['{col}'].count()  # -> {cnt}",
            )
        vals = [float(r[col]) for r in rows if r.get(col) is not None]
        if not vals:
            return ExecutionResult(
                answer=f"No non-null numeric values found for **{col}**{filter_note}.",
                operation=op,
                explanation=explanation,
                work_shown=f"df['{col}'].{op}()  # empty",
            )
        scalar = round(_compute_stat(vals, op) or 0.0, 4)
        return ExecutionResult(
            answer=f"The **{op}** of **{col}**{filter_note} is **{_fmt(scalar)}** (across {len(vals):,} records).",
            scalar=scalar,
            operation=op,
            explanation=explanation,
            work_shown=f"df['{col}'].{op}()  # -> {scalar}",
        )

    table_rows: List[List[Any]] = []
    for col in target_cols:
        if op == "count":
            val: Any = sum(1 for r in rows if r.get(col) is not None)
        else:
            vals = [float(r[col]) for r in rows if r.get(col) is not None]
            stat_v = _compute_stat(vals, op)
            val = _fmt(round(stat_v, 4)) if stat_v is not None else "N/A"
        table_rows.append([col, val])

    return ExecutionResult(
        answer=f"The **{op}** for each numeric column{filter_note}:",
        columns=["Column", op.capitalize()],
        rows=table_rows,
        total_rows=len(table_rows),
        operation=op,
        explanation=explanation,
        work_shown=f"df[{target_cols!r}].{op}()",
    )


def _handle_filter(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    fcol = plan.get("filter_col")
    fop = plan.get("filter_op")
    fval = plan.get("filter_val")

    if not fcol or fcol not in dataset.columns:
        return ExecutionResult(
            answer=f"Column `{fcol}` not found in this dataset.",
            operation="filter",
            explanation=explanation,
            work_shown="# Column not found",
        )

    allowed_ops = {"==", "!=", ">", ">=", "<", "<=", "contains", "isin"}
    if fop not in allowed_ops:
        return ExecutionResult(
            answer=f"Unsupported filter operator `{fop}`.",
            operation="filter",
            explanation=explanation,
            work_shown="# Unsupported operator",
        )

    filtered, _ = _apply_optional_filter(plan, dataset)
    count = len(filtered)
    return ExecutionResult(
        answer=f"Found **{count:,} row(s)** where `{fcol}` {fop} `{fval}`.",
        columns=dataset.columns if count > 0 else None,
        rows=_rows_to_table(filtered, dataset.columns) if count > 0 else None,
        total_rows=count,
        operation="filter",
        explanation=explanation,
        work_shown=f"df[df['{fcol}'] {fop} {fval!r}]  # -> {count} rows",
    )


def _handle_top_n(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    n = int(plan.get("n") or 5)
    op = plan.get("operation", "top_n")
    ascending = plan.get("ascending")
    if ascending is None:
        ascending = op == "bottom_n"

    rows, filter_note = _apply_optional_filter(plan, dataset)
    sort_col = plan.get("sort_col")
    if not sort_col or sort_col not in dataset.columns:
        nums = dataset.numeric_columns()
        sort_col = nums[0] if nums else None

    if sort_col:
        is_num = dataset.dtypes.get(sort_col) in ("integer", "float")
        non_null = [r for r in rows if r.get(sort_col) is not None]
        non_null.sort(
            key=lambda r: float(r[sort_col]) if is_num else str(r[sort_col]).lower(),
            reverse=not ascending,
        )
        ordered = non_null + [r for r in rows if r.get(sort_col) is None]
    else:
        ordered = list(rows)

    sliced = ordered[:n]
    direction = "lowest" if ascending else "highest"

    chart_spec = None
    if sort_col and dataset.dtypes.get(sort_col) in ("integer", "float") and sliced:
        label_col = next((c for c in dataset.columns if c != sort_col and dataset.dtypes.get(c) == "text"), dataset.columns[0])
        chart_rows = [(i, r) for i, r in enumerate(sliced) if r.get(sort_col) is not None]
        if chart_rows:
            chart_spec = {
                "type": "bar",
                "title": f"{'Bottom' if ascending else 'Top'} {len(chart_rows)} by {sort_col}",
                "x_label": label_col,
                "y_label": sort_col,
                "labels": [str(r.get(label_col, f"Row {i + 1}")) for i, r in chart_rows],
                "datasets": [{"label": sort_col, "data": [round(float(r[sort_col]), 2) for _, r in chart_rows]}],
            }

    return ExecutionResult(
        answer=f"Here are the **{op.replace('_', ' ')} {n}** rows{filter_note}" + (f" by **{sort_col}** ({direction}):" if sort_col else ":"),
        columns=dataset.columns,
        rows=_rows_to_table(sliced, dataset.columns),
        total_rows=len(sliced),
        operation=op,
        explanation=explanation,
        work_shown=f"df.sort_values('{sort_col}', ascending={ascending}).head({n})" if sort_col else f"df.head({n})",
        chart_spec=chart_spec,
    )


def _handle_sort(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    sort_col = plan.get("sort_col")
    ascending = True if plan.get("ascending") is None else bool(plan.get("ascending"))
    if not sort_col or sort_col not in dataset.columns:
        return ExecutionResult(
            answer=f"Column `{sort_col}` not found for sorting.",
            operation="sort",
            explanation=explanation,
            work_shown="# Column not found",
        )

    is_num = dataset.dtypes.get(sort_col) in ("integer", "float")
    non_null = [r for r in dataset.rows if r.get(sort_col) is not None]
    non_null.sort(
        key=lambda r: float(r[sort_col]) if is_num else str(r[sort_col]).lower(),
        reverse=not ascending,
    )
    ordered = non_null + [r for r in dataset.rows if r.get(sort_col) is None]
    direction = "ascending" if ascending else "descending"
    return ExecutionResult(
        answer=f"Dataset sorted by **{sort_col}** ({direction}):",
        columns=dataset.columns,
        rows=_rows_to_table(ordered, dataset.columns),
        total_rows=len(ordered),
        operation="sort",
        explanation=explanation,
        work_shown=f"df.sort_values('{sort_col}', ascending={ascending})",
    )


def _handle_unique(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    cols = [c for c in (plan.get("columns") or []) if c in dataset.columns]
    if not cols:
        rows = [
            [c, len({str(r[c]) for r in dataset.rows if r.get(c) is not None})]
            for c in dataset.columns
        ]
        return ExecutionResult(
            answer="Unique value counts for all columns:",
            columns=["Column", "Unique Count"],
            rows=rows,
            total_rows=len(rows),
            operation="unique",
            explanation=explanation,
            work_shown="df.nunique()",
        )

    col = cols[0]
    counts = Counter(str(r[col]) for r in dataset.rows if r.get(col) is not None)
    total = sum(counts.values()) or 1
    ordered = counts.most_common(50)
    table_rows = [[val, cnt, f"{cnt / total * 100:.1f}%"] for val, cnt in ordered]

    chart_spec = {
        "type": "doughnut" if len(ordered) <= 8 else "bar",
        "title": f"Distribution of {col}",
        "labels": [k for k, _ in ordered[:15]],
        "datasets": [{"label": "Count", "data": [c for _, c in ordered[:15]]}],
    }
    return ExecutionResult(
        answer=f"**{len(counts):,}** unique value(s) in `{col}`:",
        columns=[col, "Count", "Share"],
        rows=table_rows,
        total_rows=len(counts),
        operation="unique",
        explanation=explanation,
        work_shown=f"df['{col}'].value_counts()  # {len(counts)} unique",
        chart_spec=chart_spec,
    )


def _handle_group_agg(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    group_by = plan.get("group_by")
    agg_func = (plan.get("agg_func") or "sum").lower()
    if agg_func not in {"sum", "mean", "count", "min", "max", "median", "std"}:
        agg_func = "sum"

    if not group_by or group_by not in dataset.columns:
        return ExecutionResult(
            answer=f"Group-by column `{group_by}` not found.",
            operation="group_agg",
            explanation=explanation,
            work_shown="# Column not found",
        )

    rows, filter_note = _apply_optional_filter(plan, dataset)
    cols = [c for c in (plan.get("columns") or []) if c in dataset.columns]
    num_cols = [c for c in cols if dataset.dtypes.get(c) in ("integer", "float") or agg_func == "count"]
    if not num_cols and agg_func != "count":
        all_nums = [c for c in dataset.numeric_columns() if c != group_by]
        num_cols = all_nums[:1]

    if not num_cols and agg_func != "count":
        return ExecutionResult(
            answer="No numeric columns available for aggregation.",
            operation="group_agg",
            explanation=explanation,
            work_shown="# No numeric columns",
        )

    if agg_func == "count":
        counts = Counter(str(r[group_by]) for r in rows if r.get(group_by) is not None)
        ordered = counts.most_common()
        table_rows = [[k, cnt] for k, cnt in ordered]
        chart_spec = {
            "type": "bar",
            "title": f"Count by {group_by}",
            "x_label": group_by,
            "y_label": "Count",
            "labels": [k for k, _ in ordered[:18]],
            "datasets": [{"label": "Count", "data": [c for _, c in ordered[:18]]}],
        }
        return ExecutionResult(
            answer=f"**Count** of rows grouped by **{group_by}**{filter_note}:",
            columns=[group_by, "Count"],
            rows=table_rows,
            total_rows=len(table_rows),
            operation="group_agg",
            explanation=explanation,
            work_shown=f"df.groupby('{group_by}').size().sort_values(ascending=False)",
            chart_spec=chart_spec,
        )

    metric = num_cols[0]
    groups: Dict[str, List[float]] = defaultdict(list)
    group_counts: Counter[str] = Counter()
    for r in rows:
        gk = r.get(group_by)
        if gk is None:
            continue
        gk_str = str(gk)
        group_counts[gk_str] += 1
        if r.get(metric) is not None:
            groups[gk_str].append(float(r[metric]))

    computed: List[tuple[str, int, float]] = []
    for gk_str, cnt in group_counts.items():
        vals = groups.get(gk_str, [])
        if vals:
            stat_v = _compute_stat(vals, agg_func) or 0.0
            computed.append((gk_str, cnt, round(stat_v, 4)))

    computed.sort(key=lambda item: item[2], reverse=True)
    metric_label = f"{agg_func.upper()}({metric})"
    table_rows = [[g, cnt, _fmt(val)] for g, cnt, val in computed]

    chart_spec = {
        "type": "bar",
        "title": f"{metric_label} by {group_by}",
        "x_label": group_by,
        "y_label": metric_label,
        "labels": [g for g, _, _ in computed[:18]],
        "datasets": [{"label": metric_label, "data": [round(val, 2) for _, _, val in computed[:18]]}],
    } if computed else None

    top_note = f" Highest: **{computed[0][0]}** ({_fmt(computed[0][2])})." if computed else ""
    return ExecutionResult(
        answer=f"**{agg_func.capitalize()}** of `{metric}` grouped by **{group_by}**{filter_note}.{top_note}",
        columns=[group_by, "Records", metric_label],
        rows=table_rows,
        total_rows=len(table_rows),
        operation="group_agg",
        explanation=explanation,
        work_shown=f"df.groupby('{group_by}')['{metric}'].{agg_func}().sort_values(ascending=False)",
        chart_spec=chart_spec,
    )


def _handle_search(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    cols = [c for c in (plan.get("columns") or []) if c in dataset.columns] or dataset.columns
    fcol = plan.get("filter_col")
    fval = plan.get("filter_val")
    if fcol and fval and fcol in dataset.columns:
        fv = str(fval).lower()
        matches = [r for r in dataset.rows if fv in str(r.get(fcol, "")).lower()]
        return ExecutionResult(
            answer=f"Found **{len(matches):,} row(s)** matching `{fval}` in `{fcol}`:",
            columns=dataset.columns,
            rows=_rows_to_table(matches, dataset.columns),
            total_rows=len(matches),
            operation="search",
            explanation=explanation,
            work_shown=f"df[df['{fcol}'].str.contains('{fval}', case=False)]",
        )

    preview = dataset.rows[:50]
    return ExecutionResult(
        answer=f"Showing the first {len(preview)} rows across selected columns:",
        columns=cols,
        rows=_rows_to_table(preview, cols),
        total_rows=len(dataset.rows),
        operation="search",
        explanation=explanation,
        work_shown=f"df[{cols!r}].head(50)",
    )


def _handle_duplicates(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    dups = dataset.duplicate_rows()
    if not dups:
        return ExecutionResult(
            answer="✅ No duplicate rows found in the dataset.",
            operation="duplicates",
            explanation=explanation,
            work_shown="df.duplicated().sum()  # 0",
        )
    return ExecutionResult(
        answer=f"Found **{len(dups):,} duplicate row(s)** (including repeated copies):",
        columns=dataset.columns,
        rows=_rows_to_table(dups, dataset.columns),
        total_rows=len(dups),
        operation="duplicates",
        explanation=explanation,
        work_shown=f"df[df.duplicated(keep=False)]  # {len(dups)} rows",
    )


def _handle_summary(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    summary = generate_summary(dataset)
    return ExecutionResult(
        answer=summary["text"],
        operation="summary",
        explanation=explanation,
        work_shown="df.describe(); df.isnull().sum(); df.duplicated().sum()",
    )


def _handle_correlation(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    x_col = plan.get("x_col")
    y_col = plan.get("y_col")
    if not x_col or not y_col or x_col not in dataset.columns or y_col not in dataset.columns:
        return ExecutionResult(
            answer="Correlation requires two valid numeric columns.",
            operation="correlation",
            explanation=explanation,
            work_shown="# Insufficient numeric columns",
        )
    pairs = [
        (float(r[x_col]), float(r[y_col]))
        for r in dataset.rows
        if r.get(x_col) is not None and r.get(y_col) is not None
    ]
    if len(pairs) < 3:
        return ExecutionResult(
            answer=f"Not enough paired values between `{x_col}` and `{y_col}` to calculate correlation.",
            operation="correlation",
            explanation=explanation,
            work_shown=f"df['{x_col}'].corr(df['{y_col}'])",
        )

    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in pairs)
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    r_val = round(num / den, 4) if den > 0 else 0.0
    strength = "strong" if abs(r_val) >= 0.7 else "moderate" if abs(r_val) >= 0.4 else "weak"
    direction = "positive" if r_val >= 0 else "negative"

    chart_spec, _, _ = generate_chart(
        {"chart_type": "scatter", "x_col": x_col, "y_col": y_col},
        dataset,
    )
    return ExecutionResult(
        answer=(
            f"Pearson correlation between **{x_col}** and **{y_col}** is "
            f"**r = {r_val:.3f}** (*{strength} {direction}* relationship across {len(pairs):,} records)."
        ),
        scalar=r_val,
        columns=["Metric", "Value"],
        rows=[
            ["Sample Size (n)", f"{len(pairs):,}"],
            [f"Mean {x_col}", _fmt(mx)],
            [f"Mean {y_col}", _fmt(my)],
            ["Pearson r", f"{r_val:.4f}"],
        ],
        total_rows=4,
        operation="correlation",
        explanation=explanation,
        work_shown=f"df['{x_col}'].corr(df['{y_col}'])  # -> {r_val:.4f}",
        chart_spec=chart_spec,
    )


def _handle_chart(plan: Dict, dataset: Dataset, explanation: str) -> ExecutionResult:
    rows, filter_note = _apply_optional_filter(plan, dataset)
    spec, svg_b64, work = generate_chart(plan, dataset, rows_override=rows)
    title = spec.get("title", "Chart")
    return ExecutionResult(
        answer=f"📊 **{title}**{filter_note}",
        operation="chart",
        explanation=explanation,
        work_shown=work,
        chart_spec=spec,
        chart_b64=svg_b64,
    )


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


def _run_with_timeout(handler, plan, dataset, explanation) -> ExecutionResult:
    result_holder: List[ExecutionResult] = []
    error_holder: List[Exception] = []

    def target() -> None:
        try:
            result_holder.append(handler(plan, dataset, explanation))
        except Exception as exc:
            error_holder.append(exc)

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(EXECUTION_TIMEOUT_SEC)

    if t.is_alive():
        return ExecutionResult(
            answer="⏱️ Query timed out. Try a more specific question.",
            operation=plan.get("operation", "unknown"),
            explanation=explanation,
            work_shown="# Execution exceeded timeout",
        )
    if error_holder:
        exc = error_holder[0]
        return ExecutionResult(
            answer=f"❌ Execution error: {exc}",
            operation=plan.get("operation", "unknown"),
            explanation=explanation,
            work_shown=f"# Error: {exc}",
        )
    return result_holder[0] if result_holder else ExecutionResult(
        answer="No result returned.",
        operation="unknown",
        explanation=explanation,
    )
