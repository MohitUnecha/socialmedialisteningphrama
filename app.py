from __future__ import annotations

import argparse
import json
import mimetypes
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from intel import fetch_policy_intel, integration_status
from help_agent import answer_help_chat
from router import process_posts
from sheet_export import csv_pack_bytes, reviewer_tsv, sheet_export_payload, sheet_tabs
from utils import (
    DATA_PATH,
    RESPONSE_BANK_PATH,
    ROOT,
    _is_own_post,
    ensure_output_dirs,
    has_run,
    load_env_file,
    list_output_files,
    load_posts,
    load_response_bank,
    mark_run_started,
    normalize_post,
    read_json,
    reset_outputs,
    setup_logging,
)


STATIC_ROOT = ROOT / "static"

# Lazy-import Google Sheets server (only if google libs are installed)
try:
    import google_sheets_server as _gsheets
    GOOGLE_SHEETS_AVAILABLE = True
except ImportError:
    _gsheets = None  # type: ignore
    GOOGLE_SHEETS_AVAILABLE = False


API_ENDPOINTS = [
    {
        "method": "GET",
        "path": "/api/health",
        "description": "Check whether the local triage server is running.",
    },
    {
        "method": "GET",
        "path": "/api/state",
        "description": "Return input metadata, response categories, output counts, and existing decisions.",
    },
    {
        "method": "GET",
        "path": "/api/results",
        "description": "Return the current output files and summary.",
    },
    {
        "method": "GET",
        "path": "/api/export/sheet-data",
        "description": "Return Google Sheets-ready tab data for the current user's own spreadsheet.",
    },
    {
        "method": "GET",
        "path": "/api/export/reviewer.tsv",
        "description": "Download/copy the reviewer queue as tab-separated data for Google Sheets.",
    },
    {
        "method": "GET",
        "path": "/api/export/google-sheets-pack.zip",
        "description": "Download all Google Sheets tabs as CSV files.",
    },
    {
        "method": "POST",
        "path": "/api/process",
        "description": "Run classification, response matching, routing, file output, and logging.",
    },
    {
        "method": "POST",
        "path": "/api/process-upload",
        "description": "Run triage against uploaded JSON posts from the browser.",
    },
    {
        "method": "POST",
        "path": "/api/reset",
        "description": "Clear generated output JSON files while keeping folder structure.",
    },
    {
        "method": "POST",
        "path": "/api/intel",
        "description": "Fetch generic policy intelligence with Tavily when configured.",
    },
    {
        "method": "POST",
        "path": "/api/chat",
        "description": "Ask the Help GPT about queue decisions using conversation memory and current output context.",
    },
]


def summarize_output_files(outputs: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_destination: dict[str, int] = {}
    by_platform: dict[str, int] = {}
    safety_flags: dict[str, int] = {}
    escalation_types: dict[str, int] = {}
    escalation_priorities: dict[str, int] = {}
    ai_review: dict[str, int] = {"eligible": 0, "skipped": 0, "attempted": 0, "successful": 0, "failed": 0}
    confidence_total = 0.0
    confidence_count = 0

    for item in outputs:
        payload = item.get("payload") or {}
        status = str(payload.get("status") or "Unknown")
        category = str(payload.get("category") or "unknown")
        destination = str(payload.get("destination") or item.get("folder") or "Unknown")
        platform = str(payload.get("platform") or "Unknown")

        by_status[status] = by_status.get(status, 0) + 1
        by_category[category] = by_category.get(category, 0) + 1
        by_destination[destination] = by_destination.get(destination, 0) + 1
        by_platform[platform] = by_platform.get(platform, 0) + 1

        confidence = payload.get("confidence")
        if isinstance(confidence, (int, float)):
            confidence_total += float(confidence)
            confidence_count += 1

        for flag in payload.get("safety_flags") or []:
            safety_flags[str(flag)] = safety_flags.get(str(flag), 0) + 1
        policy = payload.get("ai_review_policy") or {}
        if policy.get("eligible"):
            ai_review["eligible"] += 1
        else:
            ai_review["skipped"] += 1
        reviews = payload.get("ai_reviews") or []
        ai_review["attempted"] += len(reviews)
        ai_review["successful"] += len([review for review in reviews if review.get("ok")])
        ai_review["failed"] += len([review for review in reviews if review and not review.get("ok")])
        advice = payload.get("escalation_advice") or {}
        if advice:
            escalation_type = str(advice.get("escalation_type") or "Human review required")
            priority = str(advice.get("priority") or "Medium")
            escalation_types[escalation_type] = escalation_types.get(escalation_type, 0) + 1
            escalation_priorities[priority] = escalation_priorities.get(priority, 0) + 1

    total = len(outputs)
    escalated = by_destination.get("Escalations", 0)
    top_category = max(by_category.items(), key=lambda item: item[1])[0] if by_category else "n/a"
    automation_rate = round(((total - escalated) / total) * 100, 1) if total else 0
    escalation_rate = round((escalated / total) * 100, 1) if total else 0
    average_confidence = round((confidence_total / confidence_count) * 100, 1) if confidence_count else 0
    return {
        "total": total,
        "routed_to_sprinklr": total - escalated,
        "escalated": escalated,
        "automation_rate": automation_rate,
        "escalation_rate": escalation_rate,
        "average_confidence": average_confidence,
        "top_category": top_category,
        "by_status": by_status,
        "by_category": by_category,
        "by_destination": by_destination,
        "by_platform": by_platform,
        "safety_flags": safety_flags,
        "escalation_types": escalation_types,
        "escalation_priorities": escalation_priorities,
        "ai_review": ai_review,
    }


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return path.name


def current_state() -> dict[str, Any]:
    outputs = list_output_files()
    response_bank = load_response_bank(RESPONSE_BANK_PATH)
    return {
        "input_path": _display_path(DATA_PATH),
        "response_bank_path": _display_path(RESPONSE_BANK_PATH),
        "post_count": len(load_posts(DATA_PATH)),
        "responses": sorted(response_bank.keys()),
        "response_bank": response_bank,
        "outputs": outputs,
        "summary": summarize_output_files(outputs),
        "api_endpoints": API_ENDPOINTS,
        "integrations": integration_status(),
    }


def run_batch(input_path: Path, response_bank_path: Path, limit: int | None, use_ai: bool, reset: bool) -> dict[str, Any]:
    logger = setup_logging()
    if reset:
        reset_outputs()
    posts = load_posts(input_path, limit=limit)
    response_bank = load_response_bank(response_bank_path)
    logger.info("Starting triage run | posts=%s | use_ai=%s", len(posts), use_ai)
    mark_run_started()
    result = process_posts(posts, response_bank, use_ai=use_ai, logger=logger)
    logger.info("Finished triage run | summary=%s", result["summary"])

    # Auto-sync to Google Sheets if connected
    if GOOGLE_SHEETS_AVAILABLE and _gsheets.is_connected():
        try:
            sync_result = _gsheets.sync_sheet(sheet_tabs())
            result["google_sheet"] = sync_result
            logger.info("Auto-synced to Google Sheets | action=%s | url=%s",
                        sync_result.get("action"), sync_result.get("sheet_url"))
        except Exception as exc:
            logger.warning("Google Sheets auto-sync failed | error=%s", exc)
            result["google_sheet"] = {"error": str(exc)}

    return result


def run_uploaded_batch(raw_posts: list[dict[str, Any]], limit: int | None, use_ai: bool, reset: bool) -> dict[str, Any]:
    logger = setup_logging()
    if reset:
        reset_outputs()
    if not isinstance(raw_posts, list):
        raise ValueError("Uploaded JSON must be an array of posts.")
    # Filter out our own company posts before normalization
    external_posts = [r for r in raw_posts if not _is_own_post(r)]
    posts = [normalize_post(record, index) for index, record in enumerate(external_posts)]
    if limit:
        posts = posts[:limit]
    response_bank = load_response_bank(RESPONSE_BANK_PATH)
    logger.info("Starting uploaded triage run | posts=%s | use_ai=%s", len(posts), use_ai)
    mark_run_started()
    result = process_posts(posts, response_bank, use_ai=use_ai, logger=logger)
    result["source"] = {"type": "uploaded_json", "post_count": len(posts)}
    logger.info("Finished uploaded triage run | summary=%s", result["summary"])

    # Auto-sync to Google Sheets if connected
    if GOOGLE_SHEETS_AVAILABLE and _gsheets.is_connected():
        try:
            sync_result = _gsheets.sync_sheet(sheet_tabs())
            result["google_sheet"] = sync_result
            logger.info("Auto-synced to Google Sheets | action=%s", sync_result.get("action"))
        except Exception as exc:
            logger.warning("Google Sheets auto-sync failed | error=%s", exc)
            result["google_sheet"] = {"error": str(exc)}

    return result


class TriageRequestHandler(BaseHTTPRequestHandler):
    server_version = "TriageAgent/1.0"

    def _json_response(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _text_response(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _download_response(self, content_type: str, body: bytes, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self) -> None:
        route = urlparse(self.path).path
        if route == "/":
            self._serve_static("index.html")
            return
        if route == "/api/health":
            self._json_response(200, {"ok": True, "service": "triage_agent"})
            return
        if route == "/api/state":
            self._json_response(200, current_state())
            return
        if route == "/api/results":
            outputs = list_output_files()
            self._json_response(200, {"outputs": outputs, "summary": summarize_output_files(outputs)})
            return
        if route == "/api/export/sheet-data":
            self._json_response(200, sheet_export_payload())
            return
        if route == "/api/export/reviewer.tsv":
            self._download_response(
                "text/tab-separated-values; charset=utf-8",
                reviewer_tsv().encode("utf-8"),
                "asteron_reviewer_view.tsv",
            )
            return
        if route == "/api/export/google-sheets-pack.zip":
            self._download_response(
                "application/zip",
                csv_pack_bytes(),
                "asteron_google_sheets_export.zip",
            )
            return
        if route == "/api/google/status":
            status = _gsheets.get_status() if GOOGLE_SHEETS_AVAILABLE else {
                "connected": False, "state": "idle", "error": ""
            }
            self._json_response(200, status)
            return
        if route == "/api/google/script":
            code = _gsheets.APPS_SCRIPT_CODE if GOOGLE_SHEETS_AVAILABLE else ""
            self._json_response(200, {"code": code})
            return
        if route == "/api/google/check":
            result = _gsheets.check_connection() if GOOGLE_SHEETS_AVAILABLE else {"ok": False, "error": "Module unavailable"}
            self._json_response(200, result)
            return
        if route == "/viewer":
            self._serve_static("viewer.html")
            return
        if route == "/api/viewer/data":
            outputs = list_output_files()
            self._json_response(200, {
                "tabs":    sheet_tabs(),
                "summary": summarize_output_files(outputs),
            })
            return
        if route.startswith("/static/"):
            self._serve_static(route.removeprefix("/static/"))
            return
        self._json_response(404, {"error": "Not found"})

    def do_HEAD(self) -> None:
        route = urlparse(self.path).path
        if route == "/":
            path = STATIC_ROOT / "index.html"
            body_length = path.stat().st_size if path.exists() else 0
            self.send_response(200 if path.exists() else 404)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(body_length))
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        route = urlparse(self.path).path
        if route == "/api/process":
            try:
                body = self._read_json_body()
                limit = body.get("limit")
                limit = int(limit) if limit else None
                result = run_batch(
                    input_path=DATA_PATH,
                    response_bank_path=RESPONSE_BANK_PATH,
                    limit=limit,
                    use_ai=bool(body.get("use_ai", False)),
                    reset=bool(body.get("reset_output", True)),
                )
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        if route == "/api/process-upload":
            try:
                body = self._read_json_body()
                limit = body.get("limit")
                limit = int(limit) if limit else None
                raw_posts = body.get("posts")
                if not isinstance(raw_posts, list):
                    raise ValueError("Request body must include posts as a JSON array.")
                result = run_uploaded_batch(
                    raw_posts=raw_posts,
                    limit=limit,
                    use_ai=bool(body.get("use_ai", False)),
                    reset=bool(body.get("reset_output", True)),
                )
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        if route == "/api/reset":
            try:
                reset_outputs()
                self._json_response(200, current_state())
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        if route == "/api/intel":
            try:
                body = self._read_json_body()
                max_results = body.get("max_results")
                max_results = int(max_results) if max_results else None
                result = fetch_policy_intel(query=body.get("query"), max_results=max_results)
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        if route == "/api/google/save-url":
            if not GOOGLE_SHEETS_AVAILABLE:
                self._json_response(503, {"error": "Module not available."})
                return
            try:
                body = self._read_json_body()
                url  = str(body.get("url") or "").strip()
                if not url.startswith("https://script.google.com"):
                    raise ValueError("That doesn't look like a Google Apps Script URL. It should start with https://script.google.com")
                _gsheets.save_web_app_url(url)
                self._json_response(200, {"ok": True, **_gsheets.get_status()})
            except Exception as exc:
                self._json_response(400, {"error": str(exc)})
            return
        if route == "/api/google/set-target":
            if not GOOGLE_SHEETS_AVAILABLE:
                self._json_response(503, {"error": "Module not available."})
                return
            try:
                body = self._read_json_body()
                url  = str(body.get("url") or "").strip()
                if "docs.google.com/spreadsheets" not in url:
                    raise ValueError("That doesn't look like a Google Sheets URL.")
                result = _gsheets.save_target_sheet(url)
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(400, {"error": str(exc)})
            return
        if route == "/api/google/sync":
            if not GOOGLE_SHEETS_AVAILABLE:
                self._json_response(503, {"error": "Module not available."})
                return
            try:
                result = _gsheets.sync_sheet(sheet_tabs())
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        if route == "/api/google/disconnect":
            if GOOGLE_SHEETS_AVAILABLE:
                _gsheets.disconnect()
            self._json_response(200, {"ok": True})
            return
        if route == "/api/chat":
            try:
                body = self._read_json_body()
                messages = body.get("messages") or []
                if not isinstance(messages, list):
                    raise ValueError("messages must be a list.")
                outputs = list_output_files()
                result = answer_help_chat(
                    messages=messages,
                    selected_post_id=body.get("selected_post_id"),
                    outputs=outputs,
                    summary=summarize_output_files(outputs),
                    integrations=integration_status(),
                )
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(500, {"error": str(exc)})
            return
        self._json_response(404, {"error": "Not found"})

    def log_message(self, format: str, *args: Any) -> None:
        setup_logging().info("web | " + format, *args)

    def _serve_static(self, relative: str) -> None:
        path = (STATIC_ROOT / relative).resolve()
        if not str(path).startswith(str(STATIC_ROOT.resolve())) or not path.exists() or not path.is_file():
            self._json_response(404, {"error": "Not found"})
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._text_response(200, content_type, path.read_bytes())


def find_available_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex((host, port)) != 0:
                return port
    raise RuntimeError(f"No available port found from {preferred} to {preferred + 19}")


def serve(host: str, port: int) -> None:
    ensure_output_dirs()
    reset_outputs()  # Always start fresh — clear any stale output from previous runs
    actual_port = find_available_port(host, port)
    server = ThreadingHTTPServer((host, actual_port), TriageRequestHandler)
    print(f"Social Media Response Triage Agent running at http://{host}:{actual_port}", flush=True)
    server.serve_forever()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Social Media Response Triage Agent POC")
    parser.add_argument("--input", type=Path, default=DATA_PATH)
    parser.add_argument("--response-bank", type=Path, default=RESPONSE_BANK_PATH)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--use-ai", action="store_true", help="Use optional Groq review when a key is configured.")
    parser.add_argument("--reset-output", action="store_true", help="Clear existing output JSON files before processing.")
    parser.add_argument("--serve", action="store_true", help="Start the local browser UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--print-json", action="store_true", help="Print full run JSON instead of a compact summary.")
    return parser.parse_args()


def main() -> int:
    load_env_file()
    args = parse_args()
    if args.serve:
        serve(args.host, args.port)
        return 0

    result = run_batch(args.input, args.response_bank, args.limit, args.use_ai, args.reset_output)
    if args.print_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(result["summary"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
