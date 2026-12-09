"""
Fallback Rule-Based Intent Parser
Converts natural-language questions into structured JSON query plans
without requiring any LLM API. Supports follow-up context and entity-aware filtering.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

AGG_PATTERNS: List[Tuple[str, str]] = [
    (r"\baverage\b|\bavg\b|\bmean\b", "mean"),
    (r"\btotal\b|\bsum\b|\badd up\b|\boverall\b|\bcombined\b", "sum"),
    (r"\bhow many\b|\bnumber of\b|\btally\b|\bcount\b", "count"),
    (r"\bminimum\b|\blowest\b|\bsmallest\b|\bmin\b", "min"),
    (r"\bmaximum\b|\bhighest\b|\blargest\b|\bbiggest\b|\bmax\b", "max"),
    (r"\bmedian\b", "median"),
    (r"\bstandard deviation\b|\bstd dev\b|\bstd\b|\bvariance\b", "std"),
]

CHART_PATTERNS: List[Tuple[str, str]] = [
    (r"\bbar chart\b|\bbar graph\b|\bbar plot\b", "bar"),
    (r"\bline chart\b|\bline graph\b|\bline plot\b|\btrend\b|\bover time\b|\bmonthly\b", "line"),
    (r"\bpie chart\b|\bpie graph\b|\bdoughnut\b", "pie"),
    (r"\bhistogram\b|\bdistribution\b|\bfrequency\b", "histogram"),
    (r"\bscatter\b|\bscatterplot\b|\bcorrelation plot\b", "scatter"),
]

TOP_N_PATTERN = re.compile(r"\b(top|best|first|leading|highest)\s+(\d+)\b", re.IGNORECASE)
BOTTOM_N_PATTERN = re.compile(r"\b(bottom|worst|last|lowest|smallest)\s+(\d+)\b", re.IGNORECASE)

SORT_TRIGGER_WORDS = re.compile(r"\bsort(?:ed)?\b|\border(?:ed)?\b|\brank(?:ed)?\b|\barrange\b", re.IGNORECASE)

SORT_PATTERNS = [
    r"\bsort(?:ed)?(?:\s+\w+)*\s+by\s+([a-zA-Z0-9_ ]+?)(?:\s+(?:asc|desc|ascending|descending)\b|$)",
    r"\border(?:ed)?(?:\s+\w+)*\s+by\s+([a-zA-Z0-9_ ]+?)(?:\s+(?:asc|desc|ascending|descending)\b|$)",
    r"\brank(?:ed)?(?:\s+\w+)*\s+by\s+([a-zA-Z0-9_ ]+?)(?:\s+(?:asc|desc|ascending|descending)\b|$)",
]

GROUP_BY_PATTERNS = [
    r"\bper\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
    r"\bby\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
    r"\bacross\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
    r"\bfor\s+each\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
    r"\bgroup(?:ed)?\s+by\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
    r"\bbreakdown\s+by\s+([a-zA-Z0-9_ ]+?)(?:\?|$|\s+(?:as|in|for|where|with|and)\b)",
]

FILTER_SYMBOL_PATTERNS: List[Tuple[str, str]] = [
    (r"([a-zA-Z0-9_ ]+?)\s*>=\s*\$?([^\s,;]+)", ">="),
    (r"([a-zA-Z0-9_ ]+?)\s*<=\s*\$?([^\s,;]+)", "<="),
    (r"([a-zA-Z0-9_ ]+?)\s*!=\s*\$?([^\s,;]+)", "!="),
    (r"([a-zA-Z0-9_ ]+?)\s*==\s*\$?([^\s,;]+)", "=="),
    (r"([a-zA-Z0-9_ ]+?)\s*(?<![<>!=])=(?!=)\s*(['\"]?[^,;?]+?['\"]?)(?:\?|$)", "=="),
    (r"([a-zA-Z0-9_ ]+?)\s*>\s*\$?([^\s,;]+)", ">"),
    (r"([a-zA-Z0-9_ ]+?)\s*<\s*\$?([^\s,;]+)", "<"),
]

FILTER_WORD_PATTERNS: List[Tuple[str, str]] = [
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:is\s+)?greater\s+than\s+or\s+equal\s+to\s+\$?([^\s,?]+)", ">="),
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:is\s+)?less\s+than\s+or\s+equal\s+to\s+\$?([^\s,?]+)", "<="),
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:is\s+)?(?:greater\s+than|more\s+than|above|over)\s+\$?([^\s,?]+)", ">"),
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:is\s+)?(?:less\s+than|below|under)\s+\$?([^\s,?]+)", "<"),
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:contains|includes)\s+(['\"]?[^,?]+?['\"]?)(?:\?|$)", "contains"),
    (r"\bwhere\s+([a-zA-Z0-9_ ]+?)\s+(?:is|=|equals)\s+(['\"]?[^,?]+?['\"]?)(?:\?|$)", "=="),
]


def parse_question(
    question: str,
    columns: List[str],
    context: Optional[Dict[str, Any]] = None,
    dtypes: Optional[Dict[str, str]] = None,
    sample_values: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """Parse a natural-language question into a structured query plan."""
    q = question.strip()
    q_lower = q.lower()
    col_map = {c.lower(): c for c in columns}
    dtypes = dtypes or {}

    plan: Dict[str, Any] = {
        "operation": "unknown",
        "columns": [],
        "group_by": None,
        "filter_col": None,
        "filter_op": None,
        "filter_val": None,
        "n": None,
        "sort_col": None,
        "ascending": None,
        "chart_type": None,
        "x_col": None,
        "y_col": None,
        "agg_func": None,
        "confidence": 0.5,
        "explanation": "",
    }

    if context:
        q_lower = _apply_context(q_lower, context)

    # Detect implicit entity filter from sample categorical values if present
    implicit_filter = _detect_entity_filter(q_lower, sample_values)
    explicit_filter = _detect_filter(q_lower, col_map)
    chosen_filter = explicit_filter or implicit_filter

    # 1. Special meta operations
    if re.search(r"\b(how many rows|how many columns|shape|dimension|size of dataset|rows and columns)\b", q_lower):
        return {**plan, "operation": "shape", "confidence": 0.95, "explanation": "Show dataset row and column counts."}

    if re.search(r"\b(missing|null|nan|empty|blank|na values?)\b", q_lower):
        return {**plan, "operation": "missing", "confidence": 0.92, "explanation": "Inspect columns for missing values."}

    if re.search(r"\bexecutive summary\b|\bsummari[sz]e\b|\boverview\b|\bgenerate.*summary\b|\bgive.*summary\b", q_lower):
        return {**plan, "operation": "summary", "confidence": 0.92, "explanation": "Generate executive summary."}

    if re.search(r"\b(describe|info|schema|column.*types?|dtype|data types?)\b", q_lower):
        return {**plan, "operation": "describe", "confidence": 0.90, "explanation": "Describe column types and summary statistics."}

    if re.search(r"\b(duplicate|dupe)\b", q_lower):
        return {**plan, "operation": "duplicates", "confidence": 0.92, "explanation": "Detect duplicate rows."}

    if re.search(r"\bcorrelat(?:ion|ed)\b|\brelationship between\b", q_lower) and "plot" not in q_lower and "scatter" not in q_lower:
        num_cols = [c for c in _find_all_columns(q_lower, col_map) if _is_numeric(c, dtypes)]
        if len(num_cols) < 2:
            all_nums = [c for c in columns if _is_numeric(c, dtypes)]
            num_cols = (num_cols + [c for c in all_nums if c not in num_cols])[:2]
        if len(num_cols) >= 2:
            return {
                **plan,
                "operation": "correlation",
                "x_col": num_cols[0],
                "y_col": num_cols[1],
                "columns": num_cols[:2],
                "confidence": 0.88,
                "explanation": f"Compute Pearson correlation between {num_cols[0]} and {num_cols[1]}.",
            }

    if re.search(r"\b(unique|distinct)\b", q_lower):
        col = _find_best_column(q_lower, col_map)
        return {
            **plan,
            "operation": "unique",
            "columns": [col] if col else [],
            "confidence": 0.86,
            "explanation": f"Show unique values{' in ' + col if col else ''}.",
        }

    # 2. Chart detection
    chart_type = _detect_chart(q_lower)
    is_plot_request = bool(re.search(r"\bplot\b|\bchart\b|\bgraph\b|\bvisuali[sz]e?\b", q_lower))
    if chart_type or is_plot_request:
        ct = chart_type or "bar"
        x_col, y_col = _detect_chart_axes(q_lower, col_map, dtypes, ct)
        agg_func = _detect_agg(q_lower) or "sum"
        res = {
            **plan,
            "operation": "chart",
            "chart_type": ct,
            "x_col": x_col,
            "y_col": y_col,
            "agg_func": agg_func,
            "columns": [c for c in (x_col, y_col) if c],
            "confidence": 0.90 if chart_type else 0.78,
            "explanation": f"Generate {ct} chart.",
        }
        if chosen_filter:
            res.update(chosen_filter)
            res["operation"] = "chart"
        return res

    # 3. Top-N / Bottom-N
    top_m = TOP_N_PATTERN.search(q_lower)
    bot_m = BOTTOM_N_PATTERN.search(q_lower)
    if top_m or bot_m:
        m = top_m or bot_m
        assert m is not None
        op_name = "top_n" if top_m else "bottom_n"
        asc = op_name == "bottom_n"
        n = min(100, max(1, int(m.group(2))))
        sort_col = _find_best_column(q_lower, col_map, skip_phrase=m.group(0), dtypes=dtypes, prefer_numeric=True)
        res = {
            **plan,
            "operation": op_name,
            "n": n,
            "sort_col": sort_col,
            "ascending": asc,
            "confidence": 0.90,
            "explanation": f"Return {op_name.replace('_', ' ')} {n} rows" + (f" by {sort_col}" if sort_col else "") + ".",
        }
        if chosen_filter:
            res.update({k: v for k, v in chosen_filter.items() if k != "operation"})
        return res

    # 4. Explicit Sort
    sort_col = _detect_sort(q_lower, col_map)
    if sort_col and not re.search(r"\baverage\b|\bsum\b|\btotal\b|\bmean\b|\bcount\b|\bhow many\b|\bper\b", q_lower):
        ascending = not bool(re.search(r"\bdescending\b|\bdesc\b|\bhighest\b|\bbiggest\b|\blargest\b", q_lower))
        return {
            **plan,
            "operation": "sort",
            "sort_col": sort_col,
            "ascending": ascending,
            "confidence": 0.86,
            "explanation": f"Sort rows by {sort_col} ({'ascending' if ascending else 'descending'}).",
        }

    # 5. Aggregation + optional Group-By
    agg_func = _detect_agg(q_lower)
    group_col = _detect_group_by(q_lower, col_map, exclude=[chosen_filter["filter_col"]] if chosen_filter else None)

    if agg_func and group_col:
        num_col = _find_numeric_column(q_lower, col_map, dtypes, exclude=[group_col])
        res = {
            **plan,
            "operation": "group_agg",
            "group_by": group_col,
            "agg_func": agg_func,
            "columns": [num_col] if num_col else [],
            "confidence": 0.90,
            "explanation": f"Compute {agg_func} of {num_col or 'rows'} grouped by {group_col}.",
        }
        if chosen_filter and chosen_filter.get("filter_col") != group_col:
            res.update({k: v for k, v in chosen_filter.items() if k != "operation"})
        return res

    if agg_func:
        num_col = _find_numeric_column(q_lower, col_map, dtypes)
        res = {
            **plan,
            "operation": agg_func,
            "columns": [num_col] if num_col else [],
            "confidence": 0.84,
            "explanation": f"Compute {agg_func}{' of ' + num_col if num_col else ''}.",
        }
        if chosen_filter:
            res.update({k: v for k, v in chosen_filter.items() if k != "operation"})
        return res

    if group_col:
        res = {
            **plan,
            "operation": "group_agg",
            "group_by": group_col,
            "agg_func": "count",
            "columns": [],
            "confidence": 0.82,
            "explanation": f"Count rows grouped by {group_col}.",
        }
        if chosen_filter and chosen_filter.get("filter_col") != group_col:
            res.update({k: v for k, v in chosen_filter.items() if k != "operation"})
        return res

    # 6. Explicit or entity filter
    if chosen_filter:
        return {**plan, **chosen_filter}

    # 7. Generic show / search
    if re.search(r"\bshow\b|\blist\b|\bdisplay\b|\bfetch\b|\bget\b|\bsearch\b|\bfind\b", q_lower):
        cols = _find_all_columns(q_lower, col_map)
        return {
            **plan,
            "operation": "search",
            "columns": cols or list(columns[:6]),
            "confidence": 0.60,
            "explanation": "Show matching rows.",
        }

    # 8. Column-specific fallback
    matched = _find_all_columns(q_lower, col_map)
    if matched:
        col = matched[0]
        if _is_numeric(col, dtypes):
            return {**plan, "operation": "mean", "columns": [col], "confidence": 0.65, "explanation": f"Summarize {col}."}
        return {**plan, "operation": "unique", "columns": [col], "confidence": 0.65, "explanation": f"Inspect values of {col}."}

    return {**plan, "operation": "describe", "confidence": 0.35, "explanation": "Showing statistical overview of the dataset."}


def _is_numeric(col: str, dtypes: Dict[str, str]) -> bool:
    dt = str(dtypes.get(col, "")).lower()
    return dt in ("integer", "float", "int64", "float64", "number")


def _apply_context(q: str, context: Dict[str, Any]) -> str:
    pronouns = re.compile(r"\b(it|that|this|them|those|they|the same)\b", re.I)
    if pronouns.search(q):
        prev_cols = list(context.get("columns") or [])
        if context.get("group_by") and context["group_by"] not in prev_cols:
            prev_cols.append(context["group_by"])
        if prev_cols:
            q += " " + " ".join(str(c) for c in prev_cols[:2])
    return q


def _detect_chart(q: str) -> Optional[str]:
    for pattern, ctype in CHART_PATTERNS:
        if re.search(pattern, q, re.I):
            return ctype
    return None


def _detect_chart_axes(
    q: str,
    col_map: Dict[str, str],
    dtypes: Dict[str, str],
    chart_type: str,
) -> Tuple[Optional[str], Optional[str]]:
    matched = _find_all_columns(q, col_map)
    if chart_type == "histogram":
        return (matched[0] if matched else None), None
    if len(matched) >= 2:
        c1, c2 = matched[0], matched[1]
        if chart_type in ("bar", "pie") and _is_numeric(c1, dtypes) and not _is_numeric(c2, dtypes):
            return c2, c1
        return c1, c2
    if len(matched) == 1:
        c1 = matched[0]
        if _is_numeric(c1, dtypes) and chart_type in ("bar", "line", "pie"):
            return None, c1
        return c1, None
    return None, None


def _detect_agg(q: str) -> Optional[str]:
    for pattern, func in AGG_PATTERNS:
        if re.search(pattern, q, re.I):
            return func
    return None


def _detect_group_by(
    q: str,
    col_map: Dict[str, str],
    exclude: Optional[List[str]] = None,
) -> Optional[str]:
    exclude_set = set(exclude or [])
    has_sort_trigger = bool(SORT_TRIGGER_WORDS.search(q))
    for pattern in GROUP_BY_PATTERNS:
        if has_sort_trigger and pattern.startswith(r"\bby\s+"):
            continue
        m = re.search(pattern, q, re.I)
        if m:
            phrase = m.group(1).strip().rstrip("?.,!")
            col = _resolve_column(phrase, col_map)
            if col and col not in exclude_set:
                return col
    return None


def _detect_sort(q: str, col_map: Dict[str, str]) -> Optional[str]:
    for pattern in SORT_PATTERNS:
        m = re.search(pattern, q, re.I)
        if m:
            phrase = m.group(1).strip().rstrip("?.,!")
            col = _resolve_column(phrase, col_map)
            if col:
                return col
    return None


def _detect_filter(q: str, col_map: Dict[str, str]) -> Optional[Dict[str, Any]]:
    for pattern, op in FILTER_WORD_PATTERNS + FILTER_SYMBOL_PATTERNS:
        m = re.search(pattern, q, re.I)
        if m:
            col_phrase = m.group(1).strip()
            val_phrase = m.group(2).strip().rstrip("?.,!")
            col = _resolve_column(col_phrase, col_map)
            if col:
                val = _cast_value(val_phrase)
                return {
                    "operation": "filter",
                    "filter_col": col,
                    "filter_op": op,
                    "filter_val": val,
                    "columns": [col],
                    "confidence": 0.87,
                    "explanation": f"Filter rows where {col} {op} {val!r}.",
                }
    return None


def _detect_entity_filter(
    q_lower: str,
    sample_values: Optional[Dict[str, List[str]]],
) -> Optional[Dict[str, Any]]:
    if not sample_values:
        return None
    candidates: List[Tuple[int, str, str]] = []
    for col, vals in sample_values.items():
        for v in vals:
            v_str = str(v).strip()
            if len(v_str) < 2:
                continue
            if re.search(rf"\b{re.escape(v_str.lower())}\b", q_lower):
                candidates.append((len(v_str), col, v_str))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    _, col, val = candidates[0]
    return {
        "operation": "filter",
        "filter_col": col,
        "filter_op": "==",
        "filter_val": val,
        "columns": [col],
        "confidence": 0.80,
        "explanation": f"Filter rows where {col} == {val!r}.",
    }


def _resolve_column(phrase: str, col_map: Dict[str, str]) -> Optional[str]:
    p = phrase.lower().strip()
    if p in col_map:
        return col_map[p]
    p_under = p.replace(" ", "_")
    if p_under in col_map:
        return col_map[p_under]
    for lc, orig in sorted(col_map.items(), key=lambda x: -len(x[0])):
        lc_space = lc.replace("_", " ")
        if lc in p or lc_space in p or (len(p) >= 3 and p in lc):
            return orig
    return None


def _find_best_column(
    q: str,
    col_map: Dict[str, str],
    skip_phrase: str = "",
    dtypes: Optional[Dict[str, str]] = None,
    prefer_numeric: bool = False,
) -> Optional[str]:
    search_q = q.replace(skip_phrase.lower(), "") if skip_phrase else q
    matched = _find_all_columns(search_q, col_map)
    if not matched:
        return None
    if prefer_numeric and dtypes:
        for col in matched:
            if _is_numeric(col, dtypes):
                return col
    return matched[0]


def _find_numeric_column(
    q: str,
    col_map: Dict[str, str],
    dtypes: Dict[str, str],
    exclude: Optional[List[str]] = None,
) -> Optional[str]:
    exclude_set = set(exclude or [])
    matched = _find_all_columns(q, col_map)
    for col in matched:
        if col not in exclude_set and _is_numeric(col, dtypes):
            return col
    for col in matched:
        if col not in exclude_set:
            return col
    return None


def _find_all_columns(q: str, col_map: Dict[str, str]) -> List[str]:
    q_lower = q.lower()
    found: List[Tuple[int, int, str]] = []
    seen: set[str] = set()

    for lc, orig in sorted(col_map.items(), key=lambda x: -len(x[0])):
        variants = [lc, lc.replace("_", " "), lc.replace(" ", "_")]
        for variant in variants:
            m = re.search(rf"\b{re.escape(variant)}s?\b", q_lower)
            if m and orig not in seen:
                found.append((m.start(), -len(variant), orig))
                seen.add(orig)
                break
        if orig not in seen:
            for variant in variants:
                pos = q_lower.find(variant)
                if pos >= 0:
                    found.append((pos, -len(variant), orig))
                    seen.add(orig)
                    break

    found.sort(key=lambda x: (x[0], x[1]))
    return [col for _, _, col in found]


def _cast_value(v: str) -> Any:
    v = v.strip("'\"")
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        pass
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    return v
