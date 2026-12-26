"""Pure-Python hybrid retriever combining BM25, char n-grams, and heading boost."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from .ingest import Section

TOKEN_RE = re.compile(r"[a-z0-9]+(?:['’-][a-z0-9]+)?")

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
        "can", "could", "did", "do", "does", "for", "from", "get", "had", "has",
        "have", "how", "i", "if", "in", "into", "is", "it", "its", "just", "may",
        "me", "might", "must", "my", "no", "not", "of", "on", "only", "or",
        "our", "should", "so", "some", "such", "than", "that", "the", "their",
        "them", "then", "there", "these", "they", "this", "those", "to", "too",
        "under", "up", "us", "was", "we", "were", "what", "when", "where",
        "which", "who", "whom", "why", "will", "with", "would", "you", "your",
        "guideline", "guidelines", "rule", "rules", "say", "says", "tell",
        "handle", "handled", "annotate", "annotated", "annotating", "annotation",
        "annotator", "annotators", "treat", "treated", "mark", "marked", "tag",
        "tagged",
    }
)

# Tight, domain-relevant aliases to bridge common wording variants without
# accidentally matching unrelated out-of-scope questions.
TERM_ALIASES: dict[str, str] = {
    "abbreviation": "acronym",
    "abbreviations": "acronym",
    "addr": "address",
    "bank": "bank",
    "birthday": "birth",
    "birth": "birth",
    "dob": "birth",
    "cc": "card",
    "credit": "card",
    "debit": "card",
    "cvv": "card",
    "passcode": "secret",
    "passcodes": "secret",
    "otp": "secret",
    "otps": "secret",
    "password": "secret",
    "passwords": "secret",
    "token": "secret",
    "tokens": "secret",
    "credential": "secret",
    "credentials": "secret",
    "api": "api",
    "apikey": "secret",
    "zip": "postal",
    "zipcode": "postal",
    "postcode": "postal",
    "mask": "redact",
    "masked": "redact",
    "masking": "redact",
    "hide": "redact",
    "remove": "redact",
    "censor": "redact",
    "redact": "redact",
    "redacted": "redact",
    "redacting": "redact",
    "redaction": "redact",
    "misspell": "typo",
    "misspelled": "typo",
    "misspelling": "typo",
    "misspellings": "typo",
    "spelling": "typo",
    "typo": "typo",
    "typos": "typo",
    "irony": "sarcasm",
    "ironic": "sarcasm",
    "sarcastic": "sarcasm",
    "sarcasm": "sarcasm",
    "overlap": "nested",
    "overlapping": "nested",
    "nested": "nested",
    "nesting": "nested",
    "star": "star",
    "stars": "star",
    "rating": "star",
    "ratings": "star",
    "score": "star",
    "ssn": "gov",
    "passport": "gov",
    "license": "gov",
    "driver": "driver",
    "government": "gov",
    "phone": "phone",
    "telephone": "phone",
    "mobile": "phone",
    "cell": "phone",
    "number": "number",
    "company": "org",
    "companies": "org",
    "corporation": "org",
    "organization": "org",
    "organizations": "org",
    "org": "org",
    "university": "org",
    "universities": "org",
    "agency": "org",
    "agencies": "org",
    "person": "per",
    "people": "per",
    "individual": "per",
    "individuals": "per",
    "honorific": "honorific",
    "title": "title",
    "titles": "title",
    "city": "loc",
    "cities": "loc",
    "country": "loc",
    "countries": "loc",
    "state": "loc",
    "location": "loc",
    "locations": "loc",
    "gpe": "gpe",
    "geopolitical": "gpe",
    "product": "prod",
    "products": "prod",
    "software": "prod",
    "model": "prod",
    "currency": "money",
    "dollar": "money",
    "dollars": "money",
    "eur": "money",
    "monetary": "money",
    "percentage": "percent",
    "percentages": "percent",
    "percent": "percent",
    "agreement": "f1",
    "iaa": "f1",
    "inter-annotator": "f1",
    "adjudication": "adjudicate",
    "adjudicate": "adjudicate",
    "escalate": "escalate",
    "escalation": "escalate",
    "slack": "slack",
    "emoji": "emoji",
    "emojis": "emoji",
    "emoticon": "emoji",
    "emoticons": "emoji",
    "non-english": "language",
    "foreign": "language",
    "spanish": "language",
    "french": "language",
    "multilingual": "language",
    "language": "language",
    "languages": "language",
    "hypothetical": "hypothetical",
    "conditional": "hypothetical",
    "negation": "negation",
    "negative": "negative",
    "positive": "positive",
    "neutral": "neutral",
    "mixed": "mixed",
    "compare": "comparative",
    "comparing": "comparative",
    "comparison": "comparative",
    "comparative": "comparative",
    "competitor": "comparative",
    "brand": "brand",
    "ticker": "ticker",
    "stock": "ticker",
    "url": "url",
    "urls": "url",
    "website": "url",
    "domain": "domain",
    "domains": "domain",
    "email": "email",
    "emails": "email",
    "handle": "username",
    "handles": "username",
    "username": "username",
    "usernames": "username",
    "medical": "medical",
    "diagnosis": "medical",
    "diagnoses": "medical",
    "prescription": "medical",
    "prescriptions": "medical",
    "patient": "medical",
    "celebrity": "public",
    "famous": "public",
    "politician": "public",
    "figure": "public",
    "figures": "public",
    "raw": "raw",
    "delete": "delete",
    "modify": "modify",
    "edit": "modify",
    "original": "original",
    "untouched": "original",
    "source": "source",
    "retention": "retention",
    "partial": "partial",
    "partially": "partial",
    "pre-redacted": "partial",
    "xxxx": "partial",
    "possessive": "possessive",
    "apostrophe": "possessive",
    "department": "department",
    "departments": "department",
    "suffix": "suffix",
    "suffixes": "suffix",
    "llc": "suffix",
    "inc": "suffix",
    "ltd": "suffix",
    "date": "date",
    "dates": "date",
    "time": "time",
    "times": "time",
    "clock": "time",
    "relative": "relative",
    "yesterday": "relative",
    "tomorrow": "relative",
    "hedging": "hedge",
    "hedge": "hedge",
    "question": "question",
    "questions": "question",
    "pre-purchase": "question",
    "laugh": "laugh",
    "laughing": "laugh",
    "lol": "laugh",
    "review": "review",
    "reviews": "review",
    "flag": "flag",
    "flags": "flag",
    "span": "span",
    "spans": "span",
    "longest": "longest",
    "flat": "flat",
    "generic": "generic",
    "version": "version",
    "boundary": "boundary",
    "boundaries": "boundary",
    "batch": "batch",
    "batches": "batch",
    "threshold": "threshold",
    "minimum": "threshold",
    "days": "day",
    "business": "business",
    "street": "street",
    "apartment": "apartment",
    "residential": "residential",
    "home": "residential",
    "headquarters": "headquarters",
    "store": "store",
    "privacy": "privacy",
    "security": "security",
    "screenshot": "screenshot",
    "screenshots": "screenshot",
    "bug": "bug",
    "unlabelable": "unlabelable",
    "punctuation": "punctuation",
    "empty": "empty",
    "missing": "missing",
    "ambiguous": "ambiguous",
    "unsure": "unsure",
    "uncertain": "unsure",
    "conflict": "disagree",
    "disagree": "disagree",
    "disagreement": "disagree",
    "anonymous": "anonymous",
    "fictional": "fictional",
    "real": "real",
    "exact": "exact",
    "double": "double",
    "twice": "double",
    "both": "both",
    "same": "same",
    "lead": "lead",
    "route": "route",
    "routed": "route",
    "exempt": "exempt",
    "skip": "skip",
    "skipped": "skip",
}


def _stem(word: str) -> str:
    """Apply lightweight, predictable English suffix stripping."""
    if len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("ers") and len(word) > 5:
        return word[:-3]
    if word.endswith("ed") and len(word) > 4:
        return word[:-2]
    if word.endswith("es") and len(word) > 4 and word[-3] in "sxzho":
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def tokenize(text: str, keep_stopwords: bool = False) -> list[str]:
    """Tokenize, normalize, apply tight aliases, and optionally strip stopwords."""
    normalized: list[str] = []
    for raw in TOKEN_RE.findall(text.lower()):
        cleaned = raw.replace("’", "'").strip("'-")
        if not cleaned or len(cleaned) < 2:
            continue
        if cleaned.endswith("'s"):
            cleaned = cleaned[:-2]
        if not keep_stopwords and cleaned in STOPWORDS:
            continue

        canonical = TERM_ALIASES.get(cleaned)
        if canonical is None:
            stemmed = _stem(cleaned)
            canonical = TERM_ALIASES.get(stemmed, stemmed)
        if not keep_stopwords and canonical in STOPWORDS:
            continue
        normalized.append(canonical)
    return normalized


def _char_ngram_counts(text: str, n_range: tuple[int, int] = (3, 4)) -> Counter[str]:
    """Build character n-gram counts for robust partial/typo matching."""
    compact = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    counts: Counter[str] = Counter()
    for n in range(n_range[0], n_range[1] + 1):
        if len(compact) < n:
            continue
        for idx in range(len(compact) - n + 1):
            gram = compact[idx : idx + n]
            if gram.strip():
                counts[gram] += 1
    return counts


def _cosine_similarity(left: Counter[str], right: Counter[str], right_norm: float) -> float:
    """Compute cosine similarity between two sparse counters."""
    if not left or right_norm == 0.0:
        return 0.0
    left_norm = math.sqrt(sum(v * v for v in left.values()))
    if left_norm == 0.0:
        return 0.0
    # Iterate over the smaller counter for speed.
    if len(left) > len(right):
        left, right = right, left
    dot = sum(val * right[k] for k, val in left.items() if k in right)
    return dot / (left_norm * right_norm)


@dataclass(frozen=True)
class RetrievalResult:
    """Scored section match returned by HybridRetriever."""

    section: Section
    score: float
    bm25: float
    char_sim: float
    coverage: float
    idf_coverage: float
    matched_terms: tuple[str, ...]
    exact_token_hits: int


class HybridRetriever:
    """BM25 + char n-gram retriever with heading boosting and coverage signals."""

    def __init__(
        self,
        sections: Sequence[Section],
        k1: float = 1.4,
        b: float = 0.72,
        heading_boost: int = 3,
    ) -> None:
        if not sections:
            raise ValueError("Cannot build retriever with an empty section list.")

        self.sections: list[Section] = list(sections)
        self.k1 = k1
        self.b = b
        self.heading_boost = heading_boost

        self._doc_term_freqs: list[Counter[str]] = []
        self._doc_raw_tokens: list[set[str]] = []
        self._doc_lengths: list[int] = []
        self._doc_ngrams: list[Counter[str]] = []
        self._doc_ngram_norms: list[float] = []
        self._doc_freq: Counter[str] = Counter()

        for sec in self.sections:
            boosted_heading = " ".join([sec.heading] * self.heading_boost)
            combined_text = f"{sec.doc_title} {boosted_heading} {sec.text}"
            tokens = tokenize(combined_text)
            tf = Counter(tokens)
            self._doc_term_freqs.append(tf)
            self._doc_lengths.append(len(tokens))

            raw_words = set(TOKEN_RE.findall(combined_text.lower()))
            self._doc_raw_tokens.append(raw_words)

            for term in tf:
                self._doc_freq[term] += 1

            ngrams = _char_ngram_counts(f"{sec.heading} {sec.text}")
            self._doc_ngrams.append(ngrams)
            self._doc_ngram_norms.append(math.sqrt(sum(v * v for v in ngrams.values())))

        self._num_docs = len(self.sections)
        self._avg_len = sum(self._doc_lengths) / max(self._num_docs, 1)
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (self._num_docs - df + 0.5) / (df + 0.5))
            for term, df in self._doc_freq.items()
        }
        # Weight for unknown query terms (penalizes out-of-scope questions).
        self._unknown_idf = math.log(1.0 + (self._num_docs + 0.5) / 0.5)

    def _bm25_score(self, query_terms: list[str], doc_idx: int) -> float:
        tf = self._doc_term_freqs[doc_idx]
        doc_len = self._doc_lengths[doc_idx]
        denom_norm = self.k1 * (1.0 - self.b + self.b * (doc_len / max(self._avg_len, 1.0)))
        score = 0.0
        for term in query_terms:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = self._idf.get(term, 0.0)
            score += idf * ((freq * (self.k1 + 1.0)) / (freq + denom_norm))
        return score

    def search(self, query: str, top_k: int = 3) -> list[RetrievalResult]:
        """Rank guideline sections for a natural-language query."""
        cleaned_query = (query or "").strip()
        if not cleaned_query or top_k <= 0:
            return []

        q_tokens = tokenize(cleaned_query)
        unique_q = list(dict.fromkeys(q_tokens))
        if not unique_q:
            return []

        raw_q_words = {
            w for w in TOKEN_RE.findall(cleaned_query.lower())
            if len(w) >= 2 and w not in STOPWORDS
        }
        q_ngrams = _char_ngram_counts(cleaned_query)
        total_q_idf = sum(self._idf.get(t, self._unknown_idf) for t in unique_q)

        # Compute raw BM25 scores first so we can normalize gently without
        # inflating weak single-word collisions.
        bm25_scores = [self._bm25_score(unique_q, i) for i in range(self._num_docs)]
        # Max possible BM25 ceiling scales roughly with sum of term IDFs.
        bm25_ceiling = max(total_q_idf * 1.45, 1.0)

        results: list[RetrievalResult] = []
        for idx, sec in enumerate(self.sections):
            tf = self._doc_term_freqs[idx]
            matched = tuple(t for t in unique_q if t in tf)
            coverage = len(matched) / len(unique_q)
            matched_idf = sum(self._idf.get(t, 0.0) for t in matched)
            idf_coverage = matched_idf / max(total_q_idf, 1e-9)

            bm25_raw = bm25_scores[idx]
            bm25_norm = min(bm25_raw / bm25_ceiling, 1.0)
            char_sim = _cosine_similarity(q_ngrams, self._doc_ngrams[idx], self._doc_ngram_norms[idx])

            exact_hits = len(raw_q_words & self._doc_raw_tokens[idx])

            # Combined score blends lexical precision (BM25), coverage, and char similarity.
            combined = 0.50 * bm25_norm + 0.30 * idf_coverage + 0.20 * char_sim

            results.append(
                RetrievalResult(
                    section=sec,
                    score=round(combined, 4),
                    bm25=round(bm25_raw, 4),
                    char_sim=round(char_sim, 4),
                    coverage=round(coverage, 4),
                    idf_coverage=round(idf_coverage, 4),
                    matched_terms=matched,
                    exact_token_hits=exact_hits,
                )
            )

        results.sort(key=lambda r: (r.score, r.idf_coverage, r.bm25), reverse=True)
        return results[:top_k]
