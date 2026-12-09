"""
CSV Validator Module
Validates uploaded CSV files for type, size, encoding, structure, and content.
Pure Python standard library implementation for fast serverless cold starts.
"""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional

MAX_FILE_SIZE_BYTES = 4 * 1024 * 1024  # 4 MB (Vercel body-safe)
MAX_ROWS = 50_000
MAX_COLUMNS = 200
MIN_ROWS = 1
SUPPORTED_ENCODINGS = ["utf-8-sig", "utf-8", "cp1252", "latin-1", "iso-8859-1", "ascii"]
SUPPORTED_DELIMITERS = [",", ";", "\t", "|"]


class ValidationError(Exception):
    """Raised when CSV validation fails."""

    def __init__(self, message: str, code: str = "VALIDATION_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


class ValidationResult:
    """Encapsulates the result of a validation pass."""

    def __init__(
        self,
        valid: bool,
        error: Optional[str] = None,
        error_code: Optional[str] = None,
        encoding: Optional[str] = None,
        delimiter: Optional[str] = None,
        num_rows: int = 0,
        num_cols: int = 0,
        warnings: Optional[List[str]] = None,
        text: Optional[str] = None,
    ):
        self.valid = valid
        self.error = error
        self.error_code = error_code
        self.encoding = encoding
        self.delimiter = delimiter
        self.num_rows = num_rows
        self.num_cols = num_cols
        self.warnings = warnings or []
        self.text = text

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "error": self.error,
            "error_code": self.error_code,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "num_rows": self.num_rows,
            "num_cols": self.num_cols,
            "warnings": self.warnings,
        }


def decode_csv_bytes(raw_bytes: bytes) -> tuple[Optional[str], Optional[str]]:
    """Detect and decode CSV bytes cleanly without external dependencies."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        try:
            return raw_bytes.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError:
            pass

    for enc in ("utf-8", "cp1252", "latin-1", "iso-8859-1"):
        try:
            return raw_bytes.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return None, None


def detect_delimiter(sample_text: str) -> str:
    """Detect CSV delimiter using csv.Sniffer, falling back to first-line counts."""
    snippet = sample_text[:4096]
    try:
        dialect = csv.Sniffer().sniff(snippet, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        first_line = snippet.splitlines()[0] if snippet.splitlines() else ""
        counts = {d: first_line.count(d) for d in SUPPORTED_DELIMITERS}
        best = max(counts, key=lambda k: counts[k])
        return best if counts[best] > 0 else ","


def validate_csv(file_bytes: bytes, filename: str) -> ValidationResult:
    """
    Perform full validation of a CSV file:
      1. Filename extension (.csv)
      2. File size (<= 4 MB)
      3. Encoding detection & decoding
      4. Delimiter detection
      5. CSV parsing & structure checks
      6. Duplicate/empty column names & row-length warnings
    """
    warnings: List[str] = []

    if not filename or not filename.lower().endswith(".csv"):
        return ValidationResult(
            valid=False,
            error=f"Only .csv files are accepted. '{filename}' is not a CSV file.",
            error_code="INVALID_EXTENSION",
        )

    file_size = len(file_bytes)
    if file_size == 0:
        return ValidationResult(
            valid=False,
            error="The uploaded file is empty. Please upload a CSV file with data.",
            error_code="EMPTY_FILE",
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        size_mb = file_size / (1024 * 1024)
        return ValidationResult(
            valid=False,
            error=(
                f"File size ({size_mb:.1f} MB) exceeds the 4 MB limit. "
                "Please upload a smaller file or trim rows."
            ),
            error_code="FILE_TOO_LARGE",
        )

    text, detected_encoding = decode_csv_bytes(file_bytes)
    if text is None:
        return ValidationResult(
            valid=False,
            error="Cannot decode the file. Please save it as UTF-8 and re-upload.",
            error_code="ENCODING_ERROR",
        )

    if text.startswith("\ufeff"):
        text = text[1:]

    if "\x00" in text:
        text = text.replace("\x00", "")
        warnings.append("Null bytes were stripped from the file.")

    delimiter = detect_delimiter(text)

    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = list(reader)
    except csv.Error as exc:
        return ValidationResult(
            valid=False,
            error=f"CSV parsing failed: {exc}. Check that the file is a valid CSV.",
            error_code="PARSE_ERROR",
        )

    rows = [r for r in rows if any(cell.strip() for cell in r)]
    if not rows:
        return ValidationResult(
            valid=False,
            error="The CSV file has no data rows after removing blank lines.",
            error_code="NO_DATA",
        )

    header = rows[0]
    data_rows = rows[1:]

    if not header or all(not c.strip() for c in header):
        return ValidationResult(
            valid=False,
            error="The CSV header row appears to be empty.",
            error_code="EMPTY_HEADER",
        )

    if len(header) > MAX_COLUMNS:
        return ValidationResult(
            valid=False,
            error=f"Too many columns ({len(header)}). Maximum allowed is {MAX_COLUMNS}.",
            error_code="TOO_MANY_COLUMNS",
        )

    if len(data_rows) < MIN_ROWS:
        return ValidationResult(
            valid=False,
            error="The CSV file contains a header but no data rows.",
            error_code="NO_DATA_ROWS",
        )

    if len(data_rows) > MAX_ROWS:
        warnings.append(
            f"File has {len(data_rows):,} rows; only the first {MAX_ROWS:,} will be processed."
        )

    lower_cols = [c.strip().lower() for c in header]
    seen: set[str] = set()
    duplicates: List[str] = []
    for col in lower_cols:
        if col and col in seen:
            duplicates.append(col)
        seen.add(col)
    if duplicates:
        warnings.append(
            f"Duplicate column names detected: {', '.join(duplicates)}. "
            "They will be auto-renamed."
        )

    empty_col_count = sum(1 for c in header if not c.strip())
    if empty_col_count:
        warnings.append(
            f"{empty_col_count} column(s) have empty names and will be auto-named."
        )

    expected_len = len(header)
    irregular = sum(1 for r in data_rows if len(r) != expected_len)
    if irregular > 0:
        pct = irregular / len(data_rows) * 100
        warnings.append(
            f"{irregular} row(s) ({pct:.1f}%) have a different number of columns than the header. "
            "They will be normalized safely."
        )

    return ValidationResult(
        valid=True,
        encoding=detected_encoding,
        delimiter=delimiter,
        num_rows=min(len(data_rows), MAX_ROWS),
        num_cols=len(header),
        warnings=warnings,
        text=text,
    )


def sanitize_column_names(columns: List[str]) -> List[str]:
    """De-duplicate and sanitize column names."""
    seen: Dict[str, int] = {}
    result: List[str] = []
    for i, col in enumerate(columns):
        clean = col.strip() if col and col.strip() else f"col_{i}"
        if clean in seen:
            seen[clean] += 1
            result.append(f"{clean}_{seen[clean]}")
        else:
            seen[clean] = 0
            result.append(clean)
    return result
