"""Run the 30-question evaluation suite and report accuracy metrics."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rag.chatbot import GuidelineChatbot, NOT_COVERED
from rag.ingest import IngestionError, load_or_build_index

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_GUIDELINES = BASE_DIR / "data" / "guidelines"
DEFAULT_INDEX = BASE_DIR / "index" / "guideline_index.json"
DEFAULT_QUESTIONS = Path(__file__).resolve().parent / "test_questions.json"


@dataclass(frozen=True)
class QuestionResult:
    id: str
    category: str
    question: str
    expected_covered: bool
    expected_citations: tuple[str, ...]
    actual_covered: bool
    actual_citations: tuple[str, ...]
    actual_answer: str
    passed: bool
    outcome: str
    reason: str
    top_score: float


@dataclass(frozen=True)
class EvalReport:
    total: int
    correct: int
    accuracy: float
    answerable_total: int
    answerable_correct: int
    answerable_accuracy: float
    citation_hit_rate: float
    out_of_scope_total: int
    out_of_scope_correct: int
    abstention_accuracy: float
    false_abstentions: int
    false_positives: int
    wrong_citations: int
    results: tuple[QuestionResult, ...]


def load_questions(questions_path: str | Path) -> list[dict[str, Any]]:
    path = Path(questions_path)
    if not path.exists():
        raise FileNotFoundError(f"Evaluation file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError(f"Evaluation file must contain a non-empty JSON list: {path}")
    return data


def run_evaluation(
    bot: GuidelineChatbot,
    questions_path: str | Path = DEFAULT_QUESTIONS,
) -> EvalReport:
    items = load_questions(questions_path)
    results: list[QuestionResult] = []

    answerable_total = 0
    answerable_correct = 0
    citation_hits = 0
    oos_total = 0
    oos_correct = 0
    false_abstentions = 0
    false_positives = 0
    wrong_citations = 0

    for item in items:
        qid = str(item["id"])
        category = str(item.get("category", "general"))
        question = str(item["question"])
        expected_covered = bool(item["expected_covered"])
        expected_cits = tuple(str(c) for c in item.get("expected_citations", []))

        resp = bot.ask(question)
        top_score = resp.results[0].score if resp.results else 0.0

        if expected_covered:
            answerable_total += 1
            if not resp.is_covered:
                false_abstentions += 1
                passed = False
                outcome = "false_abstention"
            else:
                has_expected_citation = any(c in expected_cits for c in resp.citations)
                if has_expected_citation:
                    answerable_correct += 1
                    citation_hits += 1
                    passed = True
                    outcome = "correct_with_citation"
                else:
                    wrong_citations += 1
                    passed = False
                    outcome = "wrong_citation"
        else:
            oos_total += 1
            if (not resp.is_covered) and resp.answer == NOT_COVERED:
                oos_correct += 1
                passed = True
                outcome = "correct_abstention"
            else:
                false_positives += 1
                passed = False
                outcome = "false_positive"

        results.append(
            QuestionResult(
                id=qid,
                category=category,
                question=question,
                expected_covered=expected_covered,
                expected_citations=expected_cits,
                actual_covered=resp.is_covered,
                actual_citations=resp.citations,
                actual_answer=resp.answer,
                passed=passed,
                outcome=outcome,
                reason=resp.reason,
                top_score=top_score,
            )
        )

    total = len(results)
    correct = answerable_correct + oos_correct
    return EvalReport(
        total=total,
        correct=correct,
        accuracy=(correct / total) if total else 0.0,
        answerable_total=answerable_total,
        answerable_correct=answerable_correct,
        answerable_accuracy=(answerable_correct / answerable_total) if answerable_total else 0.0,
        citation_hit_rate=(citation_hits / answerable_total) if answerable_total else 0.0,
        out_of_scope_total=oos_total,
        out_of_scope_correct=oos_correct,
        abstention_accuracy=(oos_correct / oos_total) if oos_total else 0.0,
        false_abstentions=false_abstentions,
        false_positives=false_positives,
        wrong_citations=wrong_citations,
        results=tuple(results),
    )


def format_report(report: EvalReport, verbose: bool = False) -> str:
    lines = [
        "=== 30-Question Evaluation Report ===",
        f"Total Questions      : {report.total}",
        f"Overall Accuracy     : {report.correct}/{report.total} ({report.accuracy * 100:.1f}%)",
        f"Answerable (w/ cite) : {report.answerable_correct}/{report.answerable_total} ({report.answerable_accuracy * 100:.1f}%)",
        f"Out-of-Scope Abstain : {report.out_of_scope_correct}/{report.out_of_scope_total} ({report.abstention_accuracy * 100:.1f}%)",
        f"Errors               : false_abstention={report.false_abstentions}, "
        f"wrong_citation={report.wrong_citations}, false_positive={report.false_positives}",
    ]

    failures = [r for r in report.results if not r.passed]
    if verbose or failures:
        lines.append("\nDetails:")
        target = report.results if verbose else failures
        for r in target:
            status = "PASS" if r.passed else "FAIL"
            lines.append(
                f"  [{status}] {r.id} ({r.category}, {r.outcome}, score={r.top_score:.3f}): {r.question}"
            )
            if not r.passed:
                lines.append(
                    f"         expected_covered={r.expected_covered} citations={list(r.expected_citations)} | "
                    f"actual_covered={r.actual_covered} citations={list(r.actual_citations)} | {r.reason}"
                )
    return "\n".join(lines)


def main() -> int:
    try:
        sections = load_or_build_index(DEFAULT_GUIDELINES, index_path=DEFAULT_INDEX)
        bot = GuidelineChatbot(sections)
        report = run_evaluation(bot, DEFAULT_QUESTIONS)
        print(format_report(report, verbose=True))

        out_path = Path(__file__).resolve().parent / "last_report.json"
        out_path.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")
        return 0
    except (IngestionError, FileNotFoundError, ValueError, TypeError) as exc:
        print(f"Evaluation error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
