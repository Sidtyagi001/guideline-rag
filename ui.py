"""Zero-dependency local web UI server for the annotation guideline RAG chatbot."""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import threading
import webbrowser
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import urlparse

from eval.run_eval import run_evaluation
from rag.chatbot import GuidelineChatbot
from rag.ingest import (
    IngestionError,
    SUPPORTED_EXTENSIONS,
    load_or_build_index,
    parse_guideline_file,
)

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
DEFAULT_GUIDELINES_DIR = BASE_DIR / "data" / "guidelines"
DEFAULT_UPLOADS_DIR = BASE_DIR / "data" / "uploaded_guidelines"
DEFAULT_INDEX_PATH = BASE_DIR / "index" / "guideline_index.json"
DEFAULT_EVAL_PATH = BASE_DIR / "eval" / "test_questions.json"
DEFAULT_PORT = 8842
PORT_SCAN_LIMIT = 20
MAX_REQUEST_BYTES = 16 * 1024 * 1024  # 16 MB cap for base64 file uploads
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _sanitize_filename(raw_name: str) -> str:
    """Keep only a safe single-segment filename with a supported extension."""
    base = Path(raw_name).name.strip()
    cleaned = SAFE_NAME_RE.sub("_", base).strip(" ._")
    if not cleaned:
        raise ValueError("Invalid filename.")
    suffix = Path(cleaned).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        exts = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{suffix}'. Supported: {exts}")
    return cleaned


class AppState:
    """Thread-safe holder for the active chatbot and read-only corpus metadata."""

    def __init__(
        self,
        guidelines_dir: Path,
        index_path: Path,
        eval_path: Path,
        uploads_dir: Path | None = None,
    ) -> None:
        self.guidelines_dir = guidelines_dir
        self.uploads_dir = uploads_dir
        self.index_path = index_path
        self.eval_path = eval_path
        self._lock = threading.Lock()
        self.bot = self._build_bot(rebuild=False)

    def _extra_dirs(self) -> list[Path]:
        if self.uploads_dir is not None:
            return [self.uploads_dir]
        return []

    def _build_bot(self, rebuild: bool) -> GuidelineChatbot:
        sections = load_or_build_index(
            self.guidelines_dir,
            index_path=self.index_path,
            rebuild=rebuild,
            extra_dirs=self._extra_dirs(),
        )
        return GuidelineChatbot(sections)

    def reindex(self) -> int:
        with self._lock:
            self.bot = self._build_bot(rebuild=True)
            return len(self.bot.sections)

    def add_uploaded_file(self, filename: str, content_b64: str) -> dict[str, Any]:
        """Save a copy of an uploaded guideline file into uploads_dir (never guidelines_dir)."""
        if self.uploads_dir is None:
            raise ValueError("File uploads are disabled in this server instance.")

        safe_name = _sanitize_filename(filename)
        try:
            raw_bytes = base64.b64decode(content_b64, validate=True)
        except Exception as exc:
            raise ValueError(f"Invalid base64 file content: {exc}") from exc
        if not raw_bytes:
            raise ValueError("Uploaded file is empty.")

        with self._lock:
            self.uploads_dir.mkdir(parents=True, exist_ok=True)
            dest = (self.uploads_dir / safe_name).resolve()
            if self.uploads_dir.resolve() not in dest.parents:
                raise ValueError("Invalid destination filename.")

            # Validate parseability before keeping the file so bad uploads never break the index.
            tmp_dest = dest.with_suffix(dest.suffix + ".tmp")
            tmp_dest.write_bytes(raw_bytes)
            try:
                # Rename without extra suffix so parser inspects real extension.
                temp_named = self.uploads_dir / f".__validate__{safe_name}"
                tmp_dest.replace(temp_named)
                parsed = parse_guideline_file(temp_named)
                temp_named.replace(dest)
            except Exception as exc:
                for p in (tmp_dest, self.uploads_dir / f".__validate__{safe_name}"):
                    if p.exists():
                        p.unlink(missing_ok=True)
                raise IngestionError(f"Could not parse '{safe_name}': {exc}") from exc

            self.bot = self._build_bot(rebuild=True)
            return {
                "status": "ok",
                "filename": safe_name,
                "sections_added": len(parsed),
                "total_sections": len(self.bot.sections),
            }

    def remove_uploaded_file(self, filename: str) -> dict[str, Any]:
        """Remove an uploaded copy from uploads_dir (original guidelines_dir is never touched)."""
        if self.uploads_dir is None:
            raise ValueError("File uploads are disabled in this server instance.")
        safe_name = _sanitize_filename(filename)
        with self._lock:
            target = (self.uploads_dir / safe_name).resolve()
            if self.uploads_dir.resolve() not in target.parents or not target.is_file():
                raise FileNotFoundError(f"Uploaded file not found: {safe_name}")
            target.unlink()
            self.bot = self._build_bot(rebuild=True)
            return {"status": "ok", "removed": safe_name, "total_sections": len(self.bot.sections)}

    def get_sections_payload(self) -> dict[str, Any]:
        with self._lock:
            sections = list(self.bot.sections)
        uploads_resolved = self.uploads_dir.resolve() if self.uploads_dir else None
        docs_map: dict[str, dict[str, Any]] = {}
        for sec in sections:
            is_uploaded = False
            if uploads_resolved is not None:
                try:
                    is_uploaded = uploads_resolved in Path(sec.source_path).resolve().parents
                except OSError:
                    is_uploaded = False
            doc = docs_map.setdefault(
                sec.doc_name,
                {
                    "doc_name": sec.doc_name,
                    "doc_title": sec.doc_title,
                    "source_type": sec.source_type,
                    "is_uploaded": is_uploaded,
                    "sections": [],
                },
            )
            doc["sections"].append(
                {
                    "chunk_id": sec.chunk_id,
                    "section_id": sec.section_id,
                    "heading": sec.heading,
                    "citation": sec.citation,
                    "full_citation": sec.full_citation,
                    "source_type": sec.source_type,
                    "text": sec.text,
                }
            )
        return {
            "guidelines_dir": str(self.guidelines_dir.resolve()),
            "document_count": len(docs_map),
            "section_count": len(sections),
            "read_only": True,
            "supported_formats": sorted(SUPPORTED_EXTENSIONS),
            "documents": list(docs_map.values()),
        }

    def ask(self, question: str) -> dict[str, Any]:
        with self._lock:
            bot = self.bot
        resp = bot.ask(question)
        return {
            "query": resp.query,
            "answer": resp.answer,
            "is_covered": resp.is_covered,
            "citations": list(resp.citations),
            "reason": resp.reason,
            "results": [
                {
                    "citation": r.section.citation,
                    "heading": r.section.heading,
                    "doc_name": r.section.doc_name,
                    "section_id": r.section.section_id,
                    "source_type": r.section.source_type,
                    "score": r.score,
                    "bm25": r.bm25,
                    "idf_coverage": r.idf_coverage,
                    "char_sim": r.char_sim,
                    "matched_terms": list(r.matched_terms),
                }
                for r in resp.results
            ],
        }

    def evaluate(self) -> dict[str, Any]:
        with self._lock:
            bot = self.bot
        report = run_evaluation(bot, self.eval_path)
        return asdict(report)


STATIC_CONTENT_TYPES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


def make_handler(state: AppState) -> type[BaseHTTPRequestHandler]:
    """Create an HTTP request handler bound to the given AppState."""

    class GuidelineRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, filename: str, content_type: str) -> None:
            target = (WEB_DIR / filename).resolve()
            if WEB_DIR.resolve() not in target.parents or not target.is_file():
                self._send_json({"error": "Static asset not found."}, HTTPStatus.NOT_FOUND)
                return
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                return {}
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header.") from exc
            if length < 0 or length > MAX_REQUEST_BYTES:
                raise ValueError("Request body exceeds allowed size (16 MB).")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid JSON body: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object.")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                if path in STATIC_CONTENT_TYPES:
                    filename, ctype = STATIC_CONTENT_TYPES[path]
                    self._send_static(filename, ctype)
                    return
                if path == "/api/health":
                    self._send_json({"status": "ok", "app": "guideline-rag"})
                    return
                if path == "/api/sections":
                    self._send_json(state.get_sections_payload())
                    return
                if path == "/api/eval":
                    self._send_json(state.evaluate())
                    return
                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except (IngestionError, FileNotFoundError, ValueError, TypeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:  # pragma: no cover
                self._send_json({"error": f"Internal server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                if path == "/api/ask":
                    payload = self._read_json_body()
                    question = payload.get("question")
                    if not isinstance(question, str):
                        self._send_json(
                            {"error": "Field 'question' must be a string."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    self._send_json(state.ask(question))
                    return
                if path == "/api/upload":
                    payload = self._read_json_body()
                    filename = payload.get("filename")
                    content_b64 = payload.get("content_base64")
                    if not isinstance(filename, str) or not isinstance(content_b64, str):
                        self._send_json(
                            {"error": "Fields 'filename' and 'content_base64' must be strings."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    self._send_json(state.add_uploaded_file(filename, content_b64))
                    return
                if path == "/api/remove-upload":
                    payload = self._read_json_body()
                    filename = payload.get("filename")
                    if not isinstance(filename, str):
                        self._send_json(
                            {"error": "Field 'filename' must be a string."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    self._send_json(state.remove_uploaded_file(filename))
                    return
                if path == "/api/reindex":
                    count = state.reindex()
                    self._send_json({"status": "ok", "section_count": count})
                    return
                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except (ValueError, IngestionError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:  # pragma: no cover
                self._send_json({"error": f"Internal server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    return GuidelineRequestHandler


class SafeHTTPServer(ThreadingHTTPServer):
    """HTTP server that fails loudly if the port is already occupied."""

    allow_reuse_address = False


def create_server(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    guidelines_dir: Path = DEFAULT_GUIDELINES_DIR,
    index_path: Path = DEFAULT_INDEX_PATH,
    eval_path: Path = DEFAULT_EVAL_PATH,
    uploads_dir: Path | None = DEFAULT_UPLOADS_DIR,
) -> ThreadingHTTPServer:
    """Instantiate the ThreadingHTTPServer without starting its loop."""
    state = AppState(guidelines_dir, index_path, eval_path, uploads_dir=uploads_dir)
    return SafeHTTPServer((host, port), make_handler(state))


def _is_same_app_running(host: str, port: int) -> bool:
    """Return True if this Guideline RAG UI server is already listening on host:port."""
    try:
        with urlrequest.urlopen(f"http://{host}:{port}/api/health", timeout=0.6) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return isinstance(data, dict) and data.get("app") == "guideline-rag"
    except (urlerror.URLError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False


def serve(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    guidelines_dir: Path = DEFAULT_GUIDELINES_DIR,
    index_path: Path = DEFAULT_INDEX_PATH,
    eval_path: Path = DEFAULT_EVAL_PATH,
    open_browser: bool = True,
    auto_port: bool = True,
    uploads_dir: Path | None = DEFAULT_UPLOADS_DIR,
) -> int:
    """Start the local web UI server and serve until interrupted."""
    server: ThreadingHTTPServer | None = None
    last_err: OSError | None = None
    attempts = range(port, port + PORT_SCAN_LIMIT + 1) if (auto_port and port != 0) else [port]

    for candidate in attempts:
        if candidate != 0 and _is_same_app_running(host, candidate):
            url = f"http://{host}:{candidate}"
            print(f"Guideline RAG UI is already running at {url}")
            if open_browser:
                webbrowser.open(url)
            return 0
        try:
            server = create_server(
                host,
                candidate,
                guidelines_dir,
                index_path,
                eval_path,
                uploads_dir=uploads_dir,
            )
            if candidate != port:
                print(f"Port {port} is busy; using free port {candidate} instead.")
            break
        except IngestionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except OSError as exc:
            last_err = exc
            continue

    if server is None:
        print(
            f"Error: Could not bind to http://{host}:{port} — {last_err}",
            file=sys.stderr,
        )
        return 1

    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}"
    print(f"Guideline RAG UI running at {url}")
    print("Supported sources: .md, .txt, .pdf, .docx, .html/.htm (Claude artifacts), .json")
    print("Original guideline files are read-only and never modified.")
    print("Press Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the local web UI for the guideline RAG chatbot.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Port to bind (default: {DEFAULT_PORT}).")
    parser.add_argument(
        "--strict-port",
        action="store_true",
        help="Fail instead of selecting the next free port when busy.",
    )
    parser.add_argument(
        "--guidelines",
        type=Path,
        default=DEFAULT_GUIDELINES_DIR,
        help="Read-only guideline directory (default: data/guidelines).",
    )
    parser.add_argument(
        "--uploads",
        type=Path,
        default=DEFAULT_UPLOADS_DIR,
        help="Separate folder for uploaded source copies (default: data/uploaded_guidelines).",
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=DEFAULT_INDEX_PATH,
        help="Separate JSON index file path (default: index/guideline_index.json).",
    )
    parser.add_argument(
        "--questions",
        type=Path,
        default=DEFAULT_EVAL_PATH,
        help="Evaluation JSON path (default: eval/test_questions.json).",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically.")
    args = parser.parse_args(argv)
    return serve(
        host=args.host,
        port=args.port,
        guidelines_dir=args.guidelines,
        index_path=args.index,
        eval_path=args.questions,
        open_browser=not args.no_browser,
        auto_port=not args.strict_port,
        uploads_dir=args.uploads,
    )


if __name__ == "__main__":
    raise SystemExit(main())
