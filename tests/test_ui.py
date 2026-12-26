"""Automated tests for multi-format ingestion (.pdf, .docx, .html, .json) and UI APIs."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib import error, request

from rag.ingest import compute_file_hashes, load_guidelines, parse_guideline_file
from ui import _is_same_app_running, create_server, serve

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_GUIDELINES = PROJECT_ROOT / "data" / "guidelines"
EVAL_QUESTIONS = PROJECT_ROOT / "eval" / "test_questions.json"


def _make_sample_docx_bytes() -> bytes:
    import docx  # type: ignore[import-untyped]

    doc = docx.Document()
    doc.add_heading("Audio Transcription Guidelines", level=1)
    doc.add_heading("1.1 Speaker Labels", level=2)
    doc.add_paragraph("Label each distinct speaker using sequential tags such as [SPK_1] and [SPK_2].")
    doc.add_heading("1.2 Crosstalk Rules", level=2)
    doc.add_paragraph("Mark overlapping speech segments with the [OVERLAP] tag.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_sample_pdf_bytes() -> bytes:
    import fitz  # type: ignore[import-untyped]

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "Image Bounding Box Rules\n"
        "1.1 Pedestrian Boxes\n"
        "Draw tight rectangular bounding boxes around visible pedestrians including backpacks.\n"
        "Exclude long ground shadows from the bounding box.\n",
    )
    data = pdf.tobytes()
    pdf.close()
    return data


class TestMultiFormatAndWebUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.initial_hashes = compute_file_hashes(SAMPLE_GUIDELINES)
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.uploads_dir = Path(cls._tmpdir.name) / "uploads"
        index_path = Path(cls._tmpdir.name) / "index.json"
        cls.server = create_server(
            host="127.0.0.1",
            port=0,
            guidelines_dir=SAMPLE_GUIDELINES,
            index_path=index_path,
            eval_path=EVAL_QUESTIONS,
            uploads_dir=cls.uploads_dir,
        )
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls._tmpdir.cleanup()

    def _get(self, path: str) -> tuple[int, str]:
        try:
            with request.urlopen(f"{self.base_url}{path}", timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except error.HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode("utf-8")

    def _post_json(self, path: str, payload: bytes) -> tuple[int, dict]:
        req = request.Request(
            f"{self.base_url}{path}",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_static_pages_served(self) -> None:
        for path, snippet in (
            ("/", "Guideline RAG"),
            ("/styles.css", ".app-shell"),
            ("/app.js", "/api/upload"),
        ):
            with self.subTest(path=path):
                status, body = self._get(path)
                self.assertEqual(status, 200)
                self.assertIn(snippet, body)

    def test_sections_endpoint(self) -> None:
        status, raw = self._get("/api/sections")
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertTrue(data["read_only"])
        self.assertIn(".pdf", data["supported_formats"])
        self.assertIn(".docx", data["supported_formats"])
        self.assertIn(".html", data["supported_formats"])
        self.assertEqual(data["document_count"], 3)

    def test_ask_covered_and_not_covered(self) -> None:
        status, data = self._post_json(
            "/api/ask",
            json.dumps({"question": "What are the rules for zip codes?"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["is_covered"])
        self.assertIn("pii_redaction.md §1.2", data["citations"])

        status, oos = self._post_json(
            "/api/ask",
            json.dumps({"question": "How do I bake chocolate cake?"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertFalse(oos["is_covered"])
        self.assertEqual(oos["answer"], "not covered")
        self.assertEqual(oos["citations"], [])

    def test_upload_multiformat_query_and_remove(self) -> None:
        # 1. Upload DOCX
        docx_b64 = base64.b64encode(_make_sample_docx_bytes()).decode("ascii")
        status, res = self._post_json(
            "/api/upload",
            json.dumps({"filename": "audio_rules.docx", "content_base64": docx_b64}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(res["sections_added"], 2)

        # 2. Upload PDF
        pdf_b64 = base64.b64encode(_make_sample_pdf_bytes()).decode("ascii")
        status, res = self._post_json(
            "/api/upload",
            json.dumps({"filename": "bbox_rules.pdf", "content_base64": pdf_b64}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(res["sections_added"], 1)

        # 3. Upload Claude HTML artifact
        artifact_html = (
            "<html><head><title>Escalation</title><style>body{color:red}</style></head>"
            "<body><h1>Claude Artifact Guide</h1>"
            "<h2>1.1 Toxicity Escalation</h2>"
            "<p>Route severe self-harm threats directly to the Trust and Safety queue with priority P0.</p>"
            "<script>console.log('ignore me')</script></body></html>"
        )
        html_b64 = base64.b64encode(artifact_html.encode("utf-8")).decode("ascii")
        status, res = self._post_json(
            "/api/upload",
            json.dumps({"filename": "claude_artifact.html", "content_base64": html_b64}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(res["sections_added"], 1)

        # Query across all 3 newly added formats
        status, ans_docx = self._post_json(
            "/api/ask",
            json.dumps({"question": "How should speaker crosstalk overlap be tagged?"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertTrue(ans_docx["is_covered"])
        self.assertIn("audio_rules.docx", ans_docx["answer"])

        status, ans_pdf = self._post_json(
            "/api/ask",
            json.dumps({"question": "Should ground shadows be included in pedestrian bounding boxes?"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertTrue(ans_pdf["is_covered"])
        self.assertIn("bbox_rules.pdf", ans_pdf["answer"])

        status, ans_html = self._post_json(
            "/api/ask",
            json.dumps({"question": "Where should severe self-harm toxicity threats be routed?"}).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        self.assertTrue(ans_html["is_covered"])
        self.assertIn("claude_artifact.html", ans_html["answer"])

        # Remove uploaded files cleanly
        for fname in ("audio_rules.docx", "bbox_rules.pdf", "claude_artifact.html"):
            st, _ = self._post_json(
                "/api/remove-upload",
                json.dumps({"filename": fname}).encode("utf-8"),
            )
            self.assertEqual(st, 200)

        # Confirm original sample files remain untouched
        self.assertEqual(self.initial_hashes, compute_file_hashes(SAMPLE_GUIDELINES))

    def test_upload_rejects_bad_files(self) -> None:
        status, data = self._post_json(
            "/api/upload",
            json.dumps({"filename": "evil.exe", "content_base64": "AAAA"}).encode("utf-8"),
        )
        self.assertEqual(status, 400)
        self.assertIn("error", data)

        status, data = self._post_json(
            "/api/upload",
            json.dumps({"filename": "broken.pdf", "content_base64": base64.b64encode(b"not a pdf").decode()}).encode("utf-8"),
        )
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_parse_json_artifact_direct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "artifact.json"
            p.write_text(
                json.dumps([{"title": "1.1 Summary Rules", "content": "Keep summaries under 3 sentences."}]),
                encoding="utf-8",
            )
            sections = parse_guideline_file(p)
            self.assertEqual(len(sections), 1)
            self.assertEqual(sections[0].source_type, "json")
            self.assertIn("3 sentences", sections[0].text)

    def test_eval_and_reindex_preserve_inputs(self) -> None:
        status, raw = self._get("/api/eval")
        self.assertEqual(status, 200)
        report = json.loads(raw)
        self.assertEqual(report["total"], 30)
        self.assertEqual(report["correct"], 30)

        status, reidx = self._post_json("/api/reindex", b"{}")
        self.assertEqual(status, 200)
        self.assertEqual(reidx["status"], "ok")

        self.assertEqual(self.initial_hashes, compute_file_hashes(SAMPLE_GUIDELINES))

    def test_error_responses(self) -> None:
        status, body = self._get("/api/does-not-exist")
        self.assertEqual(status, 404)
        self.assertIn("error", json.loads(body))

        status, data = self._post_json("/api/ask", b"{bad json")
        self.assertEqual(status, 400)
        self.assertIn("error", data)

        status, data = self._post_json("/api/ask", json.dumps({"question": 123}).encode("utf-8"))
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_already_running_detection(self) -> None:
        self.assertTrue(_is_same_app_running("127.0.0.1", self.port))
        exit_code = serve(
            host="127.0.0.1",
            port=self.port,
            guidelines_dir=SAMPLE_GUIDELINES,
            index_path=Path(self._tmpdir.name) / "index.json",
            eval_path=EVAL_QUESTIONS,
            open_browser=False,
            uploads_dir=self.uploads_dir,
        )
        self.assertEqual(exit_code, 0)

    def test_mixed_directory_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "rules.md").write_text("# Doc\n\n## 1.1 Rule\n\nAlways keep original text.\n", encoding="utf-8")
            (tdir / "extra.html").write_text("<h2>1.2 HTML Rule</h2><p>Flag ambiguous cases.</p>", encoding="utf-8")
            (tdir / "audio.docx").write_bytes(_make_sample_docx_bytes())
            sections = load_guidelines(tdir)
            types = {s.source_type for s in sections}
            self.assertEqual(types, {"md", "artifact", "docx"})


if __name__ == "__main__":
    unittest.main()
