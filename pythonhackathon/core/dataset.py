"""
Pure-Python Typed Dataset Model
Parses CSV text into strongly-typed columns and provides safe tabular operations
without requiring heavy C-extension libraries.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
from typing import Any, Dict, List, Optional, Tuple

from core.validator import MAX_ROWS, detect_delimiter, sanitize_column_names

_NULL_TOKENS = {"", "null", "none", "na", "n/a", "nan", "nil", "-"}
_BOOL_TRUE = {"true", "yes"}
_BOOL_FALSE = {"false", "no"}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%b %d, %Y",
    "%B %d, %Y",
    "%Y-%m",
)


def parse_number(raw: str) -> Optional[float]:
    """Parse integers, floats, currency, percentages, and accounting negatives."""
    s = raw.strip()
    if not s or s.lower() in _NULL_TOKENS:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    if s.endswith("%"):
        s = s[:-1].strip()
    for sym in ("$", "€", "£", "₹", "¥"):
        s = s.replace(sym, "")
    s = s.replace(",", "").strip()
    if not s:
        return None
    try:
        val = float(s)
        if math.isnan(val) or math.isinf(val):
            return None
        return -val if negative else val
    except ValueError:
        return None


def parse_bool(raw: str) -> Optional[bool]:
    s = raw.strip().lower()
    if s in _BOOL_TRUE:
        return True
    if s in _BOOL_FALSE:
        return False
    return None


def parse_date(raw: str) -> Optional[dt.date]:
    s = raw.strip()
    if not s or s.lower() in _NULL_TOKENS:
        return None
    if len(s) > 10 and s.endswith("Z"):
        s = s[:-1]
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _infer_dtype(values: List[str]) -> str:
    non_empty = [v.strip() for v in values if v.strip() and v.strip().lower() not in _NULL_TOKENS]
    if not non_empty:
        return "text"

    n = len(non_empty)
    if sum(1 for v in non_empty if parse_bool(v) is not None) / n >= 0.9:
        return "boolean"

    parsed_nums = [parse_number(v) for v in non_empty]
    num_hits = [x for x in parsed_nums if x is not None]
    if len(num_hits) / n >= 0.85:
        if all(abs(x - round(x)) < 1e-9 for x in num_hits) and not any("." in v for v in non_empty):
            return "integer"
        return "float"

    if sum(1 for v in non_empty if parse_date(v) is not None) / n >= 0.85:
        return "datetime"

    return "text"


class Dataset:
    """In-memory typed representation of a CSV dataset."""

    def __init__(
        self,
        filename: str,
        columns: List[str],
        dtypes: Dict[str, str],
        raw_rows: List[Dict[str, str]],
        rows: List[Dict[str, Any]],
        delimiter: str = ",",
        encoding: str = "utf-8",
    ):
        self.filename = filename
        self.columns = columns
        self.dtypes = dtypes
        self.raw_rows = raw_rows
        self.rows = rows
        self.delimiter = delimiter
        self.encoding = encoding

    @property
    def shape(self) -> Tuple[int, int]:
        return (len(self.rows), len(self.columns))

    def numeric_columns(self) -> List[str]:
        return [c for c in self.columns if self.dtypes.get(c) in ("integer", "float")]

    def categorical_columns(self) -> List[str]:
        return [c for c in self.columns if self.dtypes.get(c) in ("text", "boolean")]

    def datetime_columns(self) -> List[str]:
        return [c for c in self.columns if self.dtypes.get(c) == "datetime"]

    def duplicate_count(self) -> int:
        seen: set[Tuple[Any, ...]] = set()
        dups = 0
        for row in self.raw_rows:
            key = tuple(row.get(c, "") for c in self.columns)
            if key in seen:
                dups += 1
            else:
                seen.add(key)
        return dups

    def duplicate_rows(self) -> List[Dict[str, Any]]:
        counts: Dict[Tuple[Any, ...], int] = {}
        for row in self.raw_rows:
            key = tuple(row.get(c, "") for c in self.columns)
            counts[key] = counts.get(key, 0) + 1
        return [
            self.rows[i]
            for i, row in enumerate(self.raw_rows)
            if counts[tuple(row.get(c, "") for c in self.columns)] > 1
        ]

    def to_csv(self, deduplicate: bool = False) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(self.columns)
        seen: set[Tuple[str, ...]] = set()
        for row in self.raw_rows:
            vals = tuple(row.get(c, "") for c in self.columns)
            if deduplicate:
                if vals in seen:
                    continue
                seen.add(vals)
            writer.writerow(vals)
        return buf.getvalue()

    def explore(
        self,
        search: str = "",
        sort_col: Optional[str] = None,
        sort_dir: str = "asc",
        filter_col: Optional[str] = None,
        filter_val: str = "",
        page: int = 1,
        page_size: int = 50,
    ) -> Dict[str, Any]:
        """Search, filter, sort, and paginate rows for the interactive Data Explorer."""
        indices = list(range(len(self.rows)))

        if filter_col and filter_col in self.columns and filter_val != "":
            fv_low = filter_val.lower()
            indices = [
                i for i in indices
                if fv_low in str(self.raw_rows[i].get(filter_col, "")).lower()
            ]

        if search:
            q = search.lower()
            indices = [
                i for i in indices
                if any(q in str(self.raw_rows[i].get(c, "")).lower() for c in self.columns)
            ]

        if sort_col and sort_col in self.columns:
            dtype = self.dtypes.get(sort_col, "text")
            reverse = sort_dir.lower() == "desc"

            non_null = [i for i in indices if self.rows[i].get(sort_col) is not None]
            nulls = [i for i in indices if self.rows[i].get(sort_col) is None]

            def _key(idx: int) -> Any:
                v = self.rows[idx][sort_col]
                if dtype in ("integer", "float"):
                    return float(v)
                return str(v).lower()

            non_null.sort(key=_key, reverse=reverse)
            indices = non_null + nulls

        total = len(indices)
        page_size = max(1, min(200, page_size))
        total_pages = max(1, math.ceil(total / page_size))
        page = max(1, min(total_pages, page))
        start = (page - 1) * page_size
        end = start + page_size

        page_rows = [
            [self.raw_rows[i].get(c, "") for c in self.columns]
            for i in indices[start:end]
        ]

        return {
            "columns": self.columns,
            "dtypes": self.dtypes,
            "rows": page_rows,
            "total_rows": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    @classmethod
    def from_csv_text(
        cls,
        text: str,
        filename: str = "dataset.csv",
        delimiter: Optional[str] = None,
        encoding: str = "utf-8",
    ) -> "Dataset":
        cleaned = text.lstrip("\ufeff").replace("\x00", "")
        delim = delimiter or detect_delimiter(cleaned)
        reader = csv.reader(io.StringIO(cleaned), delimiter=delim)
        raw_lines = [r for r in reader if any(cell.strip() for cell in r)]
        if len(raw_lines) < 2:
            raise ValueError("CSV must contain a header row and at least one data row.")

        columns = sanitize_column_names(raw_lines[0])
        num_cols = len(columns)
        data_lines = raw_lines[1:MAX_ROWS + 1]

        raw_rows: List[Dict[str, str]] = []
        col_values: Dict[str, List[str]] = {c: [] for c in columns}

        for line in data_lines:
            padded = line[:num_cols] + [""] * max(0, num_cols - len(line))
            rec: Dict[str, str] = {}
            for col, cell in zip(columns, padded):
                val = cell.strip()
                rec[col] = val
                col_values[col].append(val)
            raw_rows.append(rec)

        dtypes = {col: _infer_dtype(col_values[col]) for col in columns}

        typed_rows: List[Dict[str, Any]] = []
        for rec in raw_rows:
            t_rec: Dict[str, Any] = {}
            for col in columns:
                raw = rec[col]
                if not raw or raw.lower() in _NULL_TOKENS:
                    t_rec[col] = None
                    continue
                dtype = dtypes[col]
                if dtype == "integer":
                    num = parse_number(raw)
                    t_rec[col] = int(round(num)) if num is not None else None
                elif dtype == "float":
                    t_rec[col] = parse_number(raw)
                elif dtype == "boolean":
                    t_rec[col] = parse_bool(raw)
                elif dtype == "datetime":
                    d = parse_date(raw)
                    t_rec[col] = d.isoformat() if d else raw
                else:
                    t_rec[col] = raw
            typed_rows.append(t_rec)

        return cls(
            filename=filename,
            columns=columns,
            dtypes=dtypes,
            raw_rows=raw_rows,
            rows=typed_rows,
            delimiter=delim,
            encoding=encoding,
        )
