"""
Ask Your Data — Vercel Python Serverless API Handler
Pure Python standard-library HTTP handler compatible with Vercel (@vercel/python)
and local ThreadingHTTPServer (via app.py).
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import threading
import uuid
from collections import OrderedDict
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.dataset import Dataset
from core.executor import execute_plan
from core.planner import build_plan
from core.profiler import profile_dataset
from core.summarizer import generate_summary
from core.validator import MAX_FILE_SIZE_BYTES, validate_csv

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MB request cap
MAX_CACHED_SESSIONS = 48
_SAFE_SESSION_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

_SESSION_LOCK = threading.Lock()
_SESSION_STORE: "OrderedDict[str, Tuple[str, str, Dataset]]" = OrderedDict()  # session_id -> (filename, csv_text, Dataset)

SAMPLE_CATALOG: List[Dict[str, str]] = [
    {
        "filename": "sales_records.csv",
        "title": "Sales Performance",
        "icon": "🛒",
        "description": "305 regional transactions with revenue, units, discounts & ratings",
    },
    {
        "filename": "student_marks.csv",
        "title": "Student Marks",
        "icon": "📚",
        "description": "155 student exam scores across 7 subjects, attendance & grades",
    },
    {
        "filename": "hospital_inventory.csv",
        "title": "Hospital Inventory",
        "icon": "🏥",
        "description": "200 medical supplies with stock levels, reorder alerts & expiry dates",
    },
    {
        "filename": "weather_log.csv",
        "title": "Weather Log",
        "icon": "🌤️",
        "description": "1,095 daily station readings for temperature, humidity & rainfall",
    },
]


def _valid_session_id(session_id: Optional[str]) -> Optional[str]:
    """Ensure session_id is a safe identifier with no path-traversal characters."""
    if not session_id or not isinstance(session_id, str):
        return None
    cleaned = session_id.strip()
    return cleaned if _SAFE_SESSION_RE.match(cleaned) else None


def _has_server_llm_key() -> bool:
    return any(
        os.environ.get(var, "").strip()
        for var in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY")
    )


def _store_dataset(session_id: str, filename: str, csv_text: str, dataset: Optional[Dataset] = None) -> None:
    safe_id = _valid_session_id(session_id)
    if not safe_id:
        return
    ds = dataset or Dataset.from_csv_text(csv_text, filename=filename)
    with _SESSION_LOCK:
        _SESSION_STORE[safe_id] = (filename, csv_text, ds)
        _SESSION_STORE.move_to_end(safe_id)
        while len(_SESSION_STORE) > MAX_CACHED_SESSIONS:
            _SESSION_STORE.popitem(last=False)
    try:
        meta_path = os.path.join(tempfile.gettempdir(), f"ayd_{safe_id}.json")
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump({"filename": filename, "csv_text": csv_text}, f)
    except Exception:
        pass


def _load_dataset(
    session_id: Optional[str],
    csv_text: Optional[str] = None,
    filename: Optional[str] = None,
) -> Optional[Dataset]:
    """Load Dataset from bounded in-memory cache, /tmp, or stateless csv_text fallback."""
    safe_id = _valid_session_id(session_id)

    if safe_id:
        with _SESSION_LOCK:
            cached = _SESSION_STORE.get(safe_id)
            if cached is not None:
                _SESSION_STORE.move_to_end(safe_id)
                return cached[2]

        try:
            meta_path = os.path.join(tempfile.gettempdir(), f"ayd_{safe_id}.json")
            if os.path.exists(meta_path):
                with open(meta_path, "r", encoding="utf-8") as f:
                    payload = json.load(f)
                stored_name = payload.get("filename") or filename or "dataset.csv"
                stored_text = payload.get("csv_text") or ""
                if stored_text:
                    ds = Dataset.from_csv_text(stored_text, filename=stored_name)
                    with _SESSION_LOCK:
                        _SESSION_STORE[safe_id] = (stored_name, stored_text, ds)
                        _SESSION_STORE.move_to_end(safe_id)
                        while len(_SESSION_STORE) > MAX_CACHED_SESSIONS:
                            _SESSION_STORE.popitem(last=False)
                    return ds
        except Exception:
            pass

    # Stateless serverless fallback (essential when Vercel routes across cold instances)
    if csv_text and isinstance(csv_text, str) and csv_text.strip():
        fname = os.path.basename(str(filename or "dataset.csv")) or "dataset.csv"
        ds = Dataset.from_csv_text(csv_text, filename=fname)
        if safe_id:
            _store_dataset(safe_id, fname, csv_text, dataset=ds)
        return ds

    return None


def _parse_multipart_file(content_type: str, body: bytes) -> Tuple[Optional[str], Optional[bytes]]:
    """Parse uploaded file bytes from multipart/form-data without deprecated cgi module."""
    raw_msg = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
        + body
    )
    msg = BytesParser(policy=email_policy).parsebytes(raw_msg)
    if not msg.is_multipart():
        return None, None
    for part in msg.iter_parts():
        disp = part.get("Content-Disposition", "")
        if "filename=" in disp or part.get_param("name", header="Content-Disposition") == "file":
            fname = part.get_filename() or "upload.csv"
            payload = part.get_payload(decode=True)
            if payload is not None:
                return os.path.basename(fname), payload
    return None, None


def _collect_sample_values(dataset: Dataset) -> Dict[str, List[str]]:
    """Collect low-cardinality categorical values for entity-aware query parsing."""
    samples: Dict[str, List[str]] = {}
    for col in dataset.categorical_columns():
        uniq = {str(r[col]) for r in dataset.rows if r.get(col) is not None}
        if 1 <= len(uniq) <= 45:
            samples[col] = sorted(uniq)
    return samples


def _build_markdown_export(messages: List[Dict[str, Any]], summary: str, filename: str) -> str:
    lines = [f"# Ask Your Data — Export ({filename})\n"]
    if summary:
        lines.append("## Executive Summary\n")
        lines.append(summary)
        lines.append("\n---\n")
    if messages:
        lines.append("## Conversation History\n")
        for m in messages:
            role = m.get("role", "user")
            text = m.get("text") or m.get("content") or ""
            prefix = "**You:**" if role == "user" else "**Assistant:**"
            lines.append(f"{prefix}\n{text}\n")
    return "\n".join(lines)


def _build_text_export(messages: List[Dict[str, Any]], summary: str, filename: str) -> str:
    lines = [f"ASK YOUR DATA — EXPORT ({filename})", "=" * 48]
    if summary:
        lines.append("\nEXECUTIVE SUMMARY")
        lines.append("-" * 24)
        plain = re.sub(r"[*#`]", "", summary)
        lines.append(plain)
        lines.append("")
    if messages:
        lines.append("CONVERSATION HISTORY")
        lines.append("-" * 24)
        for m in messages:
            role = m.get("role", "user")
            text = m.get("text") or m.get("content") or ""
            prefix = "You:" if role == "user" else "Assistant:"
            lines.append(f"{prefix} {text}\n")
    return "\n".join(lines)


class handler(BaseHTTPRequestHandler):
    """Vercel serverless and local HTTP handler for Ask Your Data."""

    server_version = "AskYourDataPython/2.0"

    def log_message(self, format: str, *args: Any) -> None:
        logger.info("%s - %s", self.address_string(), format % args)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, content: str, content_type: str = "text/plain; charset=utf-8") -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid Content-Length header.")
        if length < 0:
            raise ValueError("Invalid Content-Length.")
        if length > MAX_BODY_BYTES:
            raise OverflowError("Request payload exceeds the 5 MB limit.")
        return self.rfile.read(length) if length > 0 else b""

    def _read_json(self) -> Dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {
                "status": "ok",
                "service": "ask-your-data",
                "runtime": "python",
                "python_version": sys.version.split()[0],
                "llm_configured": _has_server_llm_key(),
            })
            return

        if path == "/api/samples":
            self._send_json(200, {"samples": SAMPLE_CATALOG})
            return

        if path.startswith("/api/samples/"):
            fname = os.path.basename(unquote(path[len("/api/samples/"):]))
            allowed = {s["filename"] for s in SAMPLE_CATALOG}
            if fname not in allowed:
                self._send_json(404, {"error": f"Sample dataset '{fname}' not found."})
                return
            sample_path = os.path.join(ROOT, "sample_data", fname)
            if not os.path.exists(sample_path):
                self._send_json(404, {"error": f"Sample file '{fname}' is missing on server."})
                return
            with open(sample_path, "r", encoding="utf-8") as f:
                self._send_text(200, f.read(), "text/csv; charset=utf-8")
            return

        if path == "/api/sample_questions":
            sid = (query.get("session_id") or [""])[0]
            ds = _load_dataset(sid)
            if ds is None:
                self._send_json(404, {"error": "Session not found."})
                return
            prof = profile_dataset(ds)
            self._send_json(200, {"questions": prof["suggested_questions"]})
            return

        self._send_json(404, {"error": f"Endpoint '{path}' not found."})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        try:
            if path == "/api/upload":
                self._handle_upload()
            elif path == "/api/ask":
                self._handle_ask()
            elif path == "/api/summary":
                self._handle_summary()
            elif path == "/api/explore":
                self._handle_explore()
            elif path == "/api/export":
                self._handle_export()
            else:
                self._send_json(404, {"error": f"Endpoint '{path}' not found."})
        except OverflowError as exc:
            self._send_json(413, {"error": str(exc), "error_code": "PAYLOAD_TOO_LARGE"})
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON request body.", "error_code": "BAD_JSON"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc), "error_code": "VALIDATION_ERROR"})
        except Exception as exc:
            logger.exception("Unhandled error on %s", path)
            self._send_json(500, {"error": f"Internal server error: {exc}", "error_code": "INTERNAL"})

    def _handle_upload(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        raw_body = self._read_body()

        filename = "upload.csv"
        file_bytes: Optional[bytes] = None

        if "multipart/form-data" in content_type.lower():
            parsed_name, parsed_bytes = _parse_multipart_file(content_type, raw_body)
            if parsed_bytes is None:
                self._send_json(400, {"error": "No CSV file found in form upload.", "error_code": "NO_FILE"})
                return
            filename = parsed_name or "upload.csv"
            file_bytes = parsed_bytes
        else:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            sample_name = body.get("sample")
            if sample_name:
                fname = os.path.basename(str(sample_name))
                allowed = {s["filename"] for s in SAMPLE_CATALOG}
                if fname not in allowed:
                    self._send_json(404, {"error": f"Unknown sample '{fname}'."})
                    return
                sample_path = os.path.join(ROOT, "sample_data", fname)
                with open(sample_path, "rb") as f:
                    file_bytes = f.read()
                filename = fname
            else:
                csv_text = body.get("csv_text") or ""
                filename = os.path.basename(str(body.get("filename") or "upload.csv"))
                file_bytes = csv_text.encode("utf-8")

        val_result = validate_csv(file_bytes, filename)
        if not val_result.valid:
            self._send_json(400, {"error": val_result.error, "error_code": val_result.error_code})
            return

        csv_text = val_result.text or ""
        dataset = Dataset.from_csv_text(
            csv_text,
            filename=filename,
            delimiter=val_result.delimiter,
            encoding=val_result.encoding or "utf-8",
        )
        profile = profile_dataset(dataset)
        session_id = str(uuid.uuid4())
        _store_dataset(session_id, filename, csv_text, dataset=dataset)

        self._send_json(200, {
            "session_id": session_id,
            "filename": filename,
            "profile": profile,
            "validation": val_result.to_dict(),
            "csv_text": csv_text,
        })

    def _handle_ask(self) -> None:
        body = self._read_json()
        session_id = body.get("session_id")
        question = (body.get("question") or "").strip()
        context = body.get("context")
        csv_text = body.get("csv_text")
        filename = body.get("filename")
        api_key = body.get("api_key")
        provider = body.get("provider")

        if not question:
            self._send_json(400, {"error": "Please enter a question."})
            return
        if len(question) > 600:
            self._send_json(400, {"error": "Question is too long (max 600 characters)."})
            return

        dataset = _load_dataset(session_id, csv_text=csv_text, filename=filename)
        if dataset is None:
            self._send_json(404, {"error": "Session expired. Please upload your CSV again."})
            return

        sample_values = _collect_sample_values(dataset)
        plan = build_plan(
            question=question,
            columns=dataset.columns,
            dtypes=dataset.dtypes,
            context=context,
            sample_values=sample_values,
            api_key=api_key,
            provider=provider,
        )
        exec_result = execute_plan(plan, dataset)
        result_dict = exec_result.to_dict()
        result_dict["plan"] = plan
        result_dict["question"] = question
        result_dict["planner_mode"] = plan.get("planner_mode", "python-rule-engine")
        self._send_json(200, result_dict)

    def _handle_summary(self) -> None:
        body = self._read_json()
        dataset = _load_dataset(
            body.get("session_id"),
            csv_text=body.get("csv_text"),
            filename=body.get("filename"),
        )
        if dataset is None:
            self._send_json(404, {"error": "Session expired. Please upload your CSV again."})
            return
        summary = generate_summary(dataset)
        self._send_json(200, summary)

    def _handle_explore(self) -> None:
        body = self._read_json()
        dataset = _load_dataset(
            body.get("session_id"),
            csv_text=body.get("csv_text"),
            filename=body.get("filename"),
        )
        if dataset is None:
            self._send_json(404, {"error": "Session expired. Please upload your CSV again."})
            return

        try:
            page = int(body.get("page") or 1)
            page_size = int(body.get("page_size") or 50)
        except (TypeError, ValueError):
            raise ValueError("Invalid pagination parameters.")

        result = dataset.explore(
            search=str(body.get("search") or ""),
            sort_col=body.get("sort_col"),
            sort_dir=str(body.get("sort_dir") or "asc"),
            filter_col=body.get("filter_col"),
            filter_val=str(body.get("filter_val") or ""),
            page=page,
            page_size=page_size,
        )
        self._send_json(200, result)

    def _handle_export(self) -> None:
        body = self._read_json()
        fmt = str(body.get("format") or "markdown").lower()
        messages = body.get("messages") or []
        if not isinstance(messages, list):
            messages = []
        summary_text = str(body.get("summary") or "")
        dataset = _load_dataset(
            body.get("session_id"),
            csv_text=body.get("csv_text"),
            filename=body.get("filename"),
        )
        if dataset is None:
            self._send_json(404, {"error": "Session expired. Please upload your CSV again."})
            return

        raw_base = os.path.splitext(os.path.basename(dataset.filename))[0]
        base_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw_base).strip("_") or "dataset"
        if fmt == "csv":
            content = dataset.to_csv(deduplicate=False)
            mime, ext = "text/csv", "csv"
        elif fmt == "cleaned_csv":
            content = dataset.to_csv(deduplicate=True)
            mime, ext = "text/csv", "csv"
        elif fmt == "markdown":
            content = _build_markdown_export(messages, summary_text, dataset.filename)
            mime, ext = "text/markdown", "md"
        elif fmt == "txt":
            content = _build_text_export(messages, summary_text, dataset.filename)
            mime, ext = "text/plain", "txt"
        else:
            self._send_json(400, {"error": f"Unsupported export format '{fmt}'."})
            return

        self._send_json(200, {
            "content": content,
            "mime": mime,
            "filename": f"{base_name}_export.{ext}",
        })
