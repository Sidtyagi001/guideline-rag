"""Automated unit and integration tests for the annotation guideline RAG chatbot."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eval.run_eval import run_evaluation
from rag.chatbot import GuidelineChatbot, NOT_COVERED
from rag.ingest import (
    IngestionError,
    compute_file_hashes,
    load_guidelines,
    load_or_build_index,
    save_index,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_GUIDELINES = PROJECT_ROOT / "data" / "guidelines"
EVAL_QUESTIONS = PROJECT_ROOT / "eval" / "test_questions.json"


class TestGuidelineRAG(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.initial_hashes = compute_file_hashes(SAMPLE_GUIDELINES)
        cls.sections = load_guidelines(SAMPLE_GUIDELINES)
        cls.bot = GuidelineChatbot(cls.sections)

    def test_sample_guidelines_parsed_with_citations(self) -> None:
        self.assertGreaterEqual(len(self.sections), 20)
        citations = {s.citation for s in self.sections}
        self.assertIn("entity_labeling.md §1.1", citations)
        self.assertIn("sentiment_rules.md §2.1", citations)
        self.assertIn("pii_redaction.md §1.1", citations)

    def test_direct_answer_has_valid_citation(self) -> None:
        resp = self.bot.ask("How should honorific titles like Dr. be handled in PER spans?")
        self.assertTrue(resp.is_covered)
        self.assertIn("entity_labeling.md §1.1", resp.citations)
        self.assertIn("[entity_labeling.md §1.1]", resp.answer)

    def test_out_of_scope_returns_not_covered(self) -> None:
        resp = self.bot.ask("What is the best recipe for chocolate chip cookies?")
        self.assertFalse(resp.is_covered)
        self.assertEqual(resp.answer, NOT_COVERED)
        self.assertEqual(resp.citations, ())

    def test_empty_and_punctuation_queries_return_not_covered(self) -> None:
        for query in ("", "   ", "???", "!!! ..."):
            with self.subTest(query=query):
                resp = self.bot.ask(query)
                self.assertFalse(resp.is_covered)
                self.assertEqual(resp.answer, NOT_COVERED)

    def test_non_string_query_raises_type_error(self) -> None:
        with self.assertRaises(TypeError):
            self.bot.ask(None)  # type: ignore[arg-type]

    def test_input_files_are_never_modified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            idx_path = Path(tmp) / "index.json"
            sections = load_or_build_index(SAMPLE_GUIDELINES, index_path=idx_path, rebuild=True)
            bot = GuidelineChatbot(sections)
            _ = bot.ask("How do I redact email addresses?")
            _ = run_evaluation(bot, EVAL_QUESTIONS)
            after_hashes = compute_file_hashes(SAMPLE_GUIDELINES)
            self.assertEqual(self.initial_hashes, after_hashes)

    def test_refuses_to_write_index_inside_input_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / "guidelines"
            gdir.mkdir()
            (gdir / "sample.md").write_text("# Doc\n\n## 1.1 Rule\n\nLabel apples as FRUIT.\n", encoding="utf-8")
            sections = load_guidelines(gdir)
            with self.assertRaises(IngestionError):
                save_index(sections, gdir, gdir / "index.json")

    def test_error_handling_for_bad_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # Missing directory
            with self.assertRaises(IngestionError):
                load_guidelines(tmp_path / "does_not_exist")

            # Empty directory
            empty_dir = tmp_path / "empty_dir"
            empty_dir.mkdir()
            with self.assertRaises(IngestionError):
                load_guidelines(empty_dir)

            # Empty guideline file
            empty_file_dir = tmp_path / "empty_file"
            empty_file_dir.mkdir()
            (empty_file_dir / "blank.md").write_text("   \n", encoding="utf-8")
            with self.assertRaises(IngestionError):
                load_guidelines(empty_file_dir)

            # Invalid UTF-8 file
            bad_utf8_dir = tmp_path / "bad_utf8"
            bad_utf8_dir.mkdir()
            (bad_utf8_dir / "corrupt.md").write_bytes(b"\xff\xfe\x00\x80")
            with self.assertRaises(IngestionError):
                load_guidelines(bad_utf8_dir)

    def test_corrupt_index_rebuilds_automatically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            idx_path = Path(tmp) / "index.json"
            idx_path.write_text("{not valid json", encoding="utf-8")
            sections = load_or_build_index(SAMPLE_GUIDELINES, index_path=idx_path)
            self.assertEqual(len(sections), len(self.sections))

    def test_answer_hook_is_supported(self) -> None:
        def stub_hook(query: str, matches) -> str:
            return f"Custom answer based on {matches[0].section.citation}."

        custom_bot = GuidelineChatbot(self.sections, answer_hook=stub_hook)
        resp = custom_bot.ask("How should phone numbers be redacted?")
        self.assertTrue(resp.is_covered)
        self.assertTrue(resp.answer.startswith("Custom answer based on"))
        self.assertIn("pii_redaction.md §1.1", resp.citations)

    def test_thirty_question_eval_accuracy(self) -> None:
        report = run_evaluation(self.bot, EVAL_QUESTIONS)
        self.assertEqual(report.total, 30)
        self.assertGreaterEqual(report.accuracy, 0.90)
        self.assertEqual(report.false_positives, 0)


if __name__ == "__main__":
    unittest.main()
