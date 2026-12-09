"""End-to-end HTTP handler integration tests for api.index and app.LocalDevHandler."""

import io
import json
import unittest
from typing import Any, Dict, Tuple

from app import LocalDevHandler


class _MockSocket:
    def __init__(self, raw_request: bytes):
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args: Any, **kwargs: Any):
        return self._rfile if "r" in mode else self._wfile

    def sendall(self, data: bytes) -> None:
        self._wfile.write(data)


def _invoke(method: str, path: str, body: bytes = b"", headers: Dict[str, str] | None = None) -> Tuple[int, Dict[str, str], bytes]:
    hdrs = dict(headers or {})
    if body and "Content-Length" not in hdrs:
        hdrs["Content-Length"] = str(len(body))
    hdrs.setdefault("Host", "127.0.0.1:8000")

    head_lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in hdrs.items()]
    raw_req = ("\r\n".join(head_lines) + "\r\n\r\n").encode("latin-1") + body

    sock = _MockSocket(raw_req)
    LocalDevHandler(sock, ("127.0.0.1", 55555), None)
    raw_resp = sock._wfile.getvalue()

    header_blob, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    status_line, *resp_hdr_lines = header_blob.decode("latin-1").split("\r\n")
    status_code = int(status_line.split(" ")[1])
    resp_headers: Dict[str, str] = {}
    for line in resp_hdr_lines:
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    return status_code, resp_headers, resp_body


class TestHTTPHandler(unittest.TestCase):
    def test_health_samples_and_static_frontend(self):
        status, hdrs_h, body = _invoke("GET", "/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body)
        self.assertEqual(health["runtime"], "python")
        self.assertIn("llm_configured", health)
        self.assertEqual(hdrs_h.get("x-content-type-options"), "nosniff")

        status_s, _, body_s = _invoke("GET", "/api/samples")
        self.assertEqual(status_s, 200)
        self.assertEqual(len(json.loads(body_s)["samples"]), 4)

        status_html, hdrs_html, html_body = _invoke("GET", "/")
        self.assertEqual(status_html, 200)
        self.assertIn("text/html", hdrs_html.get("content-type", ""))
        self.assertIn(b"Ask", html_body)

        status_css, hdrs_css, _ = _invoke("GET", "/style.css")
        self.assertEqual(status_css, 200)
        self.assertIn("text/css", hdrs_css.get("content-type", ""))

    def test_session_id_path_traversal_rejected_and_json_paste_upload(self):
        # Malicious session_id must not traverse filesystem; returns clean 404
        s_bad, _, _ = _invoke(
            "POST",
            "/api/summary",
            body=json.dumps({"session_id": "../../etc/passwd"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s_bad, 404)

        # Paste CSV JSON upload works end-to-end
        s_paste, _, b_paste = _invoke(
            "POST",
            "/api/upload",
            body=json.dumps({
                "filename": "pasted.csv",
                "csv_text": "dept,budget\nEngineering,120000\nDesign,80000\n",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s_paste, 200)
        up = json.loads(b_paste)
        self.assertEqual(up["profile"]["completeness_pct"], 100.0)

    def test_multipart_upload_and_error_handling(self):
        boundary = "----TestBoundary123"
        csv_bytes = b"city,sales\nMumbai,450\nDelhi,300\n"
        multipart = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="cities.csv"\r\n'
            f"Content-Type: text/csv\r\n\r\n"
        ).encode("utf-8") + csv_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        status, _, resp = _invoke(
            "POST",
            "/api/upload",
            body=multipart,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        self.assertEqual(status, 200)
        data = json.loads(resp)
        self.assertEqual(data["filename"], "cities.csv")
        self.assertEqual(data["profile"]["num_rows"], 2)

        # Reject invalid extension
        bad_mp = multipart.replace(b'filename="cities.csv"', b'filename="cities.txt"')
        bad_status, _, bad_resp = _invoke(
            "POST",
            "/api/upload",
            body=bad_mp,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        self.assertEqual(bad_status, 400)
        self.assertEqual(json.loads(bad_resp)["error_code"], "INVALID_EXTENSION")

    def test_full_sample_workflow_and_stateless_fallback(self):
        for sample_name in ("sales_records.csv", "student_marks.csv", "hospital_inventory.csv", "weather_log.csv"):
            s_up, _, b_up = _invoke(
                "POST",
                "/api/upload",
                body=json.dumps({"sample": sample_name}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(s_up, 200, f"Failed sample {sample_name}")
            up = json.loads(b_up)
            self.assertGreater(up["profile"]["num_rows"], 50)

        # Detailed workflow on sales_records.csv
        _, _, b_up = _invoke(
            "POST",
            "/api/upload",
            body=json.dumps({"sample": "sales_records.csv"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        up = json.loads(b_up)
        sid = up["session_id"]
        csv_text = up["csv_text"]

        s2, _, b2 = _invoke(
            "POST",
            "/api/ask",
            body=json.dumps({"session_id": sid, "question": "What is the total revenue per region?"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s2, 200)
        ask = json.loads(b2)
        self.assertIsNotNone(ask["table"])
        self.assertIsNotNone(ask["chart_spec"])

        # Stateless cold-lambda fallback (unknown session_id + csv_text)
        s3, _, b3 = _invoke(
            "POST",
            "/api/ask",
            body=json.dumps({
                "session_id": "cold-instance-id",
                "csv_text": csv_text,
                "filename": "sales_records.csv",
                "question": "Show top 5 products by revenue",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s3, 200)
        self.assertEqual(len(json.loads(b3)["table"]["rows"]), 5)

        # Explorer endpoint
        s4, _, b4 = _invoke(
            "POST",
            "/api/explore",
            body=json.dumps({"session_id": sid, "search": "Mumbai", "page": 1, "page_size": 10}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s4, 200)
        self.assertGreater(json.loads(b4)["total_rows"], 0)

        # Summary & Export
        s5, _, b5 = _invoke(
            "POST",
            "/api/summary",
            body=json.dumps({"session_id": sid}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s5, 200)
        self.assertGreaterEqual(len(json.loads(b5)["sections"]), 6)

        s6, _, b6 = _invoke(
            "POST",
            "/api/export",
            body=json.dumps({"session_id": sid, "format": "cleaned_csv"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(s6, 200)
        self.assertIn("region", json.loads(b6)["content"])


if __name__ == "__main__":
    unittest.main()
