"""Grounded extractive chatbot with explicit citations and 'not covered' abstention."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Sequence

from .ingest import Section
from .retriever import HybridRetriever, RetrievalResult, tokenize

NOT_COVERED = "not covered"

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
AnswerHook = Callable[[str, Sequence[RetrievalResult]], str]


@dataclass(frozen=True)
class ChatResponse:
    """Structured answer returned by GuidelineChatbot."""

    query: str
    answer: str
    is_covered: bool
    citations: tuple[str, ...]
    results: tuple[RetrievalResult, ...]
    reason: str


def _split_evidence_units(text: str) -> list[str]:
    """Split a guideline section into concise sentences or bullet lines."""
    units: list[str] = []
    for raw in SENTENCE_SPLIT_RE.split(text):
        cleaned = raw.strip()
        if cleaned:
            units.append(cleaned)
    return units


def _select_best_sentences(
    query: str,
    section: Section,
    max_sentences: int = 3,
) -> list[str]:
    """Pick the most relevant sentences from a section while keeping original order."""
    units = _split_evidence_units(section.text)
    if len(units) <= max_sentences:
        return units

    q_terms = set(tokenize(query))
    scored: list[tuple[float, int, str]] = []
    for idx, unit in enumerate(units):
        u_terms = set(tokenize(unit))
        overlap = len(q_terms & u_terms)
        # Slightly boost bullet items that define exact tokens/placeholders.
        token_bonus = 0.25 if ("`" in unit or "->" in unit) else 0.0
        # Gentle tie-breaker toward earlier definitional sentences.
        pos_bonus = 0.1 / (idx + 1)
        scored.append((overlap + token_bonus + pos_bonus, idx, unit))

    scored.sort(key=lambda item: item[0], reverse=True)
    chosen = sorted(scored[:max_sentences], key=lambda item: item[1])
    return [item[2] for item in chosen]


class GuidelineChatbot:
    """RAG chatbot that answers strictly from guideline sections or returns 'not covered'."""

    def __init__(
        self,
        sections: Sequence[Section],
        min_score: float = 0.27,
        min_idf_coverage: float = 0.34,
        min_bm25: float = 1.45,
        secondary_ratio: float = 0.78,
        answer_hook: AnswerHook | None = None,
    ) -> None:
        if not sections:
            raise ValueError("GuidelineChatbot requires at least one section.")
        self.sections = list(sections)
        self.retriever = HybridRetriever(sections)
        self.min_score = min_score
        self.min_idf_coverage = min_idf_coverage
        self.min_bm25 = min_bm25
        self.secondary_ratio = secondary_ratio
        self.answer_hook = answer_hook

    def _is_supported(self, query: str, top: RetrievalResult) -> tuple[bool, str]:
        """Decide whether the top retrieved section genuinely covers the query."""
        q_tokens = list(dict.fromkeys(tokenize(query)))
        if not q_tokens:
            return False, "No searchable content terms in query."
        if top.bm25 < self.min_bm25:
            return False, f"BM25 {top.bm25:.2f} below threshold {self.min_bm25:.2f}."
        if top.score < self.min_score:
            return False, f"Score {top.score:.2f} below threshold {self.min_score:.2f}."
        if top.idf_coverage < self.min_idf_coverage:
            return (
                False,
                f"IDF coverage {top.idf_coverage:.2f} below threshold {self.min_idf_coverage:.2f}.",
            )
        # Single-word queries need an exact/alias match in the document text.
        if len(q_tokens) == 1 and not top.matched_terms:
            return False, "Single query term not found in guidelines."
        return True, f"Matched {len(top.matched_terms)}/{len(q_tokens)} key terms."

    def ask(self, query: str, top_k: int = 3) -> ChatResponse:
        """Answer a question with section citations, or return 'not covered'."""
        if not isinstance(query, str):
            raise TypeError("Query must be a string.")
        cleaned = query.strip()
        if not cleaned:
            return ChatResponse(
                query=query,
                answer=NOT_COVERED,
                is_covered=False,
                citations=(),
                results=(),
                reason="Empty query.",
            )

        results = self.retriever.search(cleaned, top_k=max(top_k, 1))
        if not results:
            return ChatResponse(
                query=cleaned,
                answer=NOT_COVERED,
                is_covered=False,
                citations=(),
                results=(),
                reason="No matching sections found.",
            )

        top = results[0]
        supported, reason = self._is_supported(cleaned, top)
        if not supported:
            return ChatResponse(
                query=cleaned,
                answer=NOT_COVERED,
                is_covered=False,
                citations=(),
                results=tuple(results),
                reason=reason,
            )

        # Include a second section only when it is strongly relevant and distinct.
        selected_results: list[RetrievalResult] = [top]
        for candidate in results[1:]:
            if (
                candidate.score >= self.min_score
                and candidate.score >= top.score * self.secondary_ratio
                and candidate.idf_coverage >= self.min_idf_coverage * 0.9
                and candidate.section.chunk_id != top.section.chunk_id
            ):
                selected_results.append(candidate)
                if len(selected_results) == 2:
                    break

        citations = tuple(item.section.citation for item in selected_results)

        if self.answer_hook is not None:
            hook_answer = self.answer_hook(cleaned, selected_results).strip()
            answer = hook_answer if hook_answer else NOT_COVERED
            if answer == NOT_COVERED:
                return ChatResponse(
                    query=cleaned,
                    answer=NOT_COVERED,
                    is_covered=False,
                    citations=(),
                    results=tuple(results),
                    reason="Answer hook abstained.",
                )
            return ChatResponse(
                query=cleaned,
                answer=answer,
                is_covered=True,
                citations=citations,
                results=tuple(results),
                reason=reason,
            )

        blocks: list[str] = []
        for idx, item in enumerate(selected_results):
            max_sents = 3 if idx == 0 else 2
            snippets = _select_best_sentences(cleaned, item.section, max_sentences=max_sents)
            snippet_text = " ".join(snippets)
            blocks.append(f"{snippet_text} [{item.section.citation}]")

        return ChatResponse(
            query=cleaned,
            answer="\n\n".join(blocks),
            is_covered=True,
            citations=citations,
            results=tuple(results),
            reason=reason,
        )
