<div align="center">

# § Guideline RAG Chatbot

**A local, read-only, multi-format RAG chatbot for annotation guideline documents that answers strictly with cited sections and says `not covered` when unsure.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero API Keys](https://img.shields.io/badge/API%20Keys-None%20Required-10B981)](#installation--quick-start)
[![Eval Accuracy](https://img.shields.io/badge/30--Q%20Eval-100%25%20(30%2F30)-2563EB)](#30-question-evaluation-report)
[![Formats](https://img.shields.io/badge/Sources-MD%20%7C%20PDF%20%7C%20DOCX%20%7C%20HTML%20%7C%20JSON-6D28D9)](#supported-document-formats)
[![Tests](https://img.shields.io/badge/Tests-21%20Passing-16A34A)](#running-tests)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B)](LICENSE)

[Quick Start](#installation--quick-start) •
[Screenshot](#screenshot) •
[Features](#key-features) •
[Usage Guide](#usage-guide) •
[Evaluation](#30-question-evaluation-report) •
[FAQ](#frequently-asked-questions-faq)

</div>

---

## Quick Answer (TL;DR)

**What is Guideline RAG Chatbot?**  
Guideline RAG Chatbot is a lightweight, open-source Python tool (CLI + local Web UI) that performs **Retrieval-Augmented Generation (RAG)** over annotation guidelines—including **Markdown (`.md`), plain text (`.txt`), PDF (`.pdf`), Word (`.docx`), and Claude artifact exports (`.html`, `.htm`, `.json`)**. Every answer includes **exact section citations** (for example, `[entity_labeling.md §1.1]`). When a question is ambiguous or out of scope, it safely responds **`not covered`** instead of hallucinating.

- **No API keys or paid cloud services required** — runs 100% locally.
- **Read-only by design** — original guideline files are never modified (verified by SHA-256 tests).
- **One-click launch** — includes `start_ui.bat` (Windows) and `start_ui.sh` (macOS/Linux).
- **Built-in benchmark** — includes a 30-question evaluation suite (**30/30 accuracy**, **0 false positives**).

---

## Screenshot

![Guideline RAG Chatbot Web UI showing covered answer with clickable citations, retrieval score breakdown, and out-of-scope not covered abstention](docs/screenshots/ui-chat.png)

> **What you see above:** Grounded Q&A over sample annotation guidelines (`entity_labeling.md`, `sentiment_rules.md`, `pii_redaction.md`) with clickable citation pills, an expandable retrieval score debug table (`Score`, `BM25`, `IDF Cov`, `Char`, `Matched`), cross-document retrieval, and strict **`not covered`** abstention for out-of-scope queries.

---

## Table of Contents

- [Quick Answer (TL;DR)](#quick-answer-tldr)
- [Screenshot](#screenshot)
- [Key Features](#key-features)
- [Supported Document Formats](#supported-document-formats)
- [How It Works (Architecture)](#how-it-works-architecture)
- [Installation & Quick Start](#installation--quick-start)
- [Usage Guide](#usage-guide)
- [30-Question Evaluation Report](#30-question-evaluation-report)
- [Running Tests](#running-tests)
- [Project Structure](#project-structure)
- [Safety & Error Handling](#safety--error-handling)
- [Frequently Asked Questions (FAQ)](#frequently-asked-questions-faq)
- [Known Limitations & Roadmap](#known-limitations--roadmap)
- [License](#license)

---

## Key Features

- **Strict Grounding & Abstention:** Quotes relevant rules with inline section citations (`[filename §section_id]`). Returns **`not covered`** whenever retrieval score, BM25, or IDF-weighted term coverage falls below threshold.
- **Multi-Format & Mixed-Source Ingestion:** Load and query `.md`, `.markdown`, `.txt`, `.pdf`, `.docx`, `.html`/`.htm` (Claude artifacts), and `.json` files together in the same workspace.
- **Read-Only Original File Safety:** Original input files are only ever read. Generated search indexes (`index/`) and UI-uploaded source copies (`data/uploaded_guidelines/`) are stored separately.
- **Interactive Local Web UI:**
  - Clean split-pane chat with clickable **citation pills** that open the exact source section in a side drawer
  - **Scrollable left sidebar** with document type badges (`MD`, `PDF`, `DOCX`, `HTML`, `JSON`, `TXT`) and responsive mobile drawer
  - **+ Add Source** multi-file upload button with automatic validation and reindexing
  - **Show scores** debug toggle exposing BM25, IDF coverage, char n-gram similarity, and matched keywords
  - **Run 30-Q Eval** modal showing live accuracy metrics and per-question `PASS`/`FAIL` status
  - Styled inline code badges and clear `file://` / server-disconnected error guidance
- **Hybrid Local Retrieval (Zero External APIs):** Combines BM25, heading boosting, IDF-weighted coverage, tight domain aliases, and character n-gram similarity in pure Python.
- **Cross-Document Citations:** Automatically cites up to two strongly matching sections when a rule spans multiple files (e.g., postal codes in both `pii_redaction.md §1.2` and `entity_labeling.md §1.3`).
- **Optional LLM Hook:** Plug in any local or cloud LLM via `GuidelineChatbot(..., answer_hook=fn)` without modifying retrieval or evaluation.
- **Smart Port Handling:** Detects if the Guideline RAG UI is already running and opens it cleanly; falls back to the next free port (`8842`–`8862`) if another app occupies the default port.

---

## Supported Document Formats

| Format | Extensions | Parser | Citation Style | Notes |
| --- | --- | --- | --- | --- |
| **Markdown** | `.md`, `.markdown` | Built-in heading parser | `file.md §1.2` | Uses `#`–`####` headings and section numbers |
| **Plain Text** | `.txt` | Built-in UTF-8 reader | `file.txt §S1` | Automatically wraps plain text safely |
| **PDF** | `.pdf` | `pypdf` (with `PyMuPDF` fallback) | `file.pdf §p1` / `§1.2` | Detects numbered subheadings inside pages |
| **Word** | `.docx` | `python-docx` (with stdlib XML fallback) | `file.docx §1.1` | Preserves Heading 1–4 and Title styles |
| **Claude Artifacts / HTML** | `.html`, `.htm` | `BeautifulSoup` (with stdlib fallback) | `artifact.html §1.1` | Strips `<script>`, `<style>`, `<svg>`; keeps headings & text |
| **Structured JSON** | `.json` | Built-in JSON flattener | `artifact.json §1.1` | Handles lists/dicts with `title`/`heading`/`content`/`text` |

> **Zero-dependency core:** `.md`, `.markdown`, `.txt`, `.docx` (via stdlib XML fallback), `.html` (via stdlib `html.parser`), and `.json` work with **Python stdlib only**. For `.pdf` files, install `pypdf` (or `pymupdf`).

---

## How It Works (Architecture)

```mermaid
flowchart LR
    A["Guideline Sources<br/>(MD, TXT, PDF, DOCX, HTML, JSON)"] -->|Read-only parser| B["Section Chunker<br/>(rag/ingest.py)"]
    B -->|Separate cache| C["JSON Index<br/>(index/guideline_index.json)"]
    Q["User Question<br/>(Web UI or CLI)"] --> D["Hybrid Retriever<br/>BM25 + Char N-gram + IDF Coverage"]
    B --> D
    D --> E{"Confidence Check<br/>Score / BM25 / IDF Cov"}
    E -->|Below threshold| F["not covered<br/>(+ reason in debug mode)"]
    E -->|Above threshold| G["Grounded Answer<br/>+ Clickable Citations"]
```

---

## Installation & Quick Start

### Prerequisites
- **Python 3.10+** (tested on Python 3.15.0)
- **No API keys required**
- *(Optional, for PDF support only)* `pip install pypdf` (or `pymupdf`)

### 1. Clone the repository
```bash
git clone https://github.com/Sidtyagi001/guideline-rag.git
cd guideline-rag
```

### 2. Launch the Web UI (Recommended)

**Windows (double-click or run in terminal):**
```powershell
start_ui.bat
```

**macOS / Linux / Git Bash:**
```bash
chmod +x start_ui.sh
./start_ui.sh
```

**Or launch directly with Python:**
```bash
python ui.py
```

Your browser opens automatically to **`http://127.0.0.1:8842`**.

> **Port conflict tip:** If Guideline RAG is already running on `8842`, `ui.py` prints the URL and opens it without crashing. If another application occupies `8842`, it automatically selects the next free port (`8842`–`8862`). Use `--strict-port` to disable auto-fallback.

---

## Usage Guide

### A. Web UI Actions
- **Ask questions:** Type in the composer and press `Enter` (or click a sample prompt in the sidebar).
- **Inspect cited sources:** Click any blue citation pill (e.g., `pii_redaction.md §1.2`) to read the exact verbatim guideline section.
- **Add your own sources:** Click **`+ Add Source (.md, .pdf, .docx, .html)`** to upload one or more guideline files. Copies are saved separately in `data/uploaded_guidelines/`, validated before indexing, and can be removed with `×` without touching original files.
- **Debug retrieval:** Toggle **`Show scores`** to inspect `Score`, `BM25`, `IDF Cov`, `Char`, and `Matched` terms per section.
- **Evaluate accuracy:** Click **`Run 30-Q Eval`** to execute the full 30-question benchmark inside a modal.

### B. CLI Modes
```bash
# Interactive terminal chat (default)
python cli.py

# Single one-shot question
python cli.py ask "What are the rules for zip codes?"

# Show retrieval scores and abstention reasons
python cli.py --debug ask "How should sarcasm be labeled?"

# Run the 30-question evaluation report
python cli.py eval --verbose

# Launch Web UI on a custom port without opening a browser
python cli.py ui --port 8842 --no-browser

# Rebuild the separate JSON index
python cli.py reindex

# Point at your own read-only guideline directory
python cli.py --guidelines /path/to/guidelines --index ./index/custom.json ask "Your question"
```

### C. Optional LLM Generator Hook (Python API)
Want prose synthesis from OpenAI, Anthropic, Ollama, or another model while keeping deterministic citations and abstention?

```python
from rag.ingest import load_or_build_index
from rag.chatbot import GuidelineChatbot

def my_llm_hook(question, matched_results):
    # matched_results contains the top grounded RetrievalResult objects
    context = "\n\n".join(f"[{r.section.citation}] {r.section.text}" for r in matched_results)
    return f"Synthesized answer from:\n{context}"

sections = load_or_build_index("data/guidelines", index_path="index/guideline_index.json")
bot = GuidelineChatbot(sections, answer_hook=my_llm_hook)
print(bot.ask("How should honorific titles be handled?").answer)
```

---

## 30-Question Evaluation Report

Dataset: [`eval/test_questions.json`](eval/test_questions.json) — 30 curated questions over 3 sample annotation guideline documents:
- **22 answerable** (direct rules, paraphrases, synonym variants, edge cases, cross-section rules)
- **8 out-of-scope** (expected exact answer: `not covered`)

| Metric | Result |
| --- | --- |
| **Total Questions** | 30 |
| **Overall Accuracy** | **30 / 30 (100.0%)** |
| **Answerable (with expected citation)** | **22 / 22 (100.0%)** |
| **Out-of-Scope Abstention (`not covered`)** | **8 / 8 (100.0%)** |
| False Abstentions | 0 |
| Wrong Citations | 0 |
| False Positives (hallucinated answers) | 0 |

Run it yourself anytime:
```bash
python -m eval.run_eval
```
*(Note: On the initial run before removing overly aggressive stopword filtering for `"label"`/`"labels"`, accuracy was **29/30 (96.7%)** with Q11 scoring `0.264` vs threshold `0.27`. After fixing that stopword bug, Q11 reached `0.280` and the suite reached **30/30 (100.0%)**. Highest out-of-scope score across Q23–Q30 was `0.182`.)*

---

## Running Tests

Run all **21 automated unit and integration tests** (covering RAG retrieval, citations, `not covered` abstention, multi-format `.md/.pdf/.docx/.html/.json` parsing, HTTP APIs, upload validation, smart port handling, and SHA-256 input immutability):

```bash
python -m unittest discover -s tests -v
```

---

## Project Structure

```text
guideline-rag/
├── ui.py                        # Local HTTP server + REST API + smart port handling
├── cli.py                       # CLI: chat, ask, eval, reindex, ui
├── start_ui.bat                 # Windows one-click launcher
├── start_ui.sh                  # macOS / Linux / Git Bash launcher
├── rag/
│   ├── __init__.py
│   ├── ingest.py                # Read-only multi-format parser + SHA-256 hashing + JSON index
│   ├── retriever.py             # Hybrid BM25 + char n-gram + IDF-coverage retriever
│   └── chatbot.py               # Grounded extractive answerer + 'not covered' abstention
├── web/
│   ├── index.html               # Split-pane Web UI, source drawer, and eval modal
│   ├── styles.css               # Responsive styling + scrollable sidebar + type badges
│   └── app.js                   # Frontend client with apiFetch error handling & uploads
├── data/
│   └── guidelines/              # Read-only sample annotation guidelines (never modified)
│       ├── entity_labeling.md   # NER annotation rules (§1.1–§3.2)
│       ├── sentiment_rules.md   # Sentiment & sarcasm rules (§1.1–§3.2)
│       └── pii_redaction.md     # PII redaction & escalation rules (§1.1–§3.1)
├── eval/
│   ├── test_questions.json      # 30 labeled evaluation questions
│   └── run_eval.py              # Benchmark runner & report formatter
├── tests/
│   ├── test_rag.py              # Core RAG, abstention, error handling & immutability tests
│   └── test_ui.py               # Multi-format (.pdf/.docx/.html/.json) & HTTP API tests
├── docs/
│   └── screenshots/
│       └── ui-chat.png          # Web UI screenshot
├── .gitignore
├── LICENSE                      # MIT License
└── README.md
```

---

## Safety & Error Handling

- **Original files are never modified:** Verified by SHA-256 hashes before and after ingestion, indexing, querying, evaluation, and UI uploads.
- **Separate index & upload directories:** `rag/ingest.py` explicitly refuses to write generated index files inside the read-only guideline directory.
- **Safe upload validation:** Uploaded files are validated for extension, sanitized to single-segment filenames (preventing path traversal), and test-parsed before being saved to `data/uploaded_guidelines/`. Corrupt or empty files are rejected cleanly with HTTP `400`.
- **Resilient index recovery:** Stale or corrupt `index/guideline_index.json` caches are rebuilt automatically from source files.
- **Clear UI error handling:** Detects `file://` direct opening and server disconnects with actionable recovery instructions instead of raw `Failed to fetch` errors.

---

## Frequently Asked Questions (FAQ)

### How do I run a RAG chatbot locally without OpenAI or API keys?
Run `python ui.py` (or `start_ui.bat` on Windows). Guideline RAG uses local hybrid BM25 + character n-gram retrieval with extractive, cited answers—no API key, GPU, or cloud account needed.

### How does the chatbot prevent hallucinations?
Every query must pass three thresholds (`min_score`, `min_bm25`, and `min_idf_coverage`). If a question does not match grounded guideline text strongly enough, the chatbot returns **`not covered`** with zero fabricated citations.

### Can I query PDF, Word (`.docx`), Markdown, and Claude artifact files together?
Yes. Place mixed files inside your guidelines folder or click **`+ Add Source (.md, .pdf, .docx, .html)`** in the Web UI. All supported formats are indexed into one searchable workspace with document-type badges.

### Why did I see `Error: Failed to fetch`?
This happens if the browser page was opened directly as a local `file://` file or if the local server stopped. Launch the server with `start_ui.bat`, `./start_ui.sh`, or `python ui.py` and open `http://127.0.0.1:8842`.

### Does uploading or indexing modify my original guideline documents?
No. Original files in `data/guidelines/` (or any custom `--guidelines` directory) are strictly read-only. Generated indexes go to `index/`, and UI uploads go to `data/uploaded_guidelines/`.

### Can I connect an LLM later?
Yes. Pass an `answer_hook` callback into `GuidelineChatbot(sections, answer_hook=my_fn)` to generate synthesized responses using only the retrieved, cited guideline sections.

---

## Known Limitations & Roadmap

1. **Small curated benchmark:** 100% accuracy on 30 curated sample questions over 3 short Markdown documents does not guarantee identical accuracy on large, noisy enterprise guidelines.
2. **Lexical retrieval (not semantic embeddings):** Heavy paraphrasing with unseen synonyms outside the domain alias table may trigger conservative `not covered` abstentions.
3. **Extractive answers by default:** Returns exact cited sentences rather than free-form LLM prose (attach `answer_hook` if prose synthesis is needed).
4. **No OCR for scanned PDFs:** Image-only PDFs without embedded selectable text are rejected cleanly with a descriptive error.
5. **Static abstention thresholds:** Default thresholds (`min_score=0.27`, `min_idf_coverage=0.34`, `min_bm25=1.45`) are tuned for short sections and may need tuning for very long chapters.
6. **English-oriented tokenization:** Stopwords, stemming, and alias rules are English-focused.
7. **No multi-turn coreference memory:** Each question is retrieved independently; avoid pronouns like *"what about exceptions to that?"* without naming the topic.

---

## License

Released under the [MIT License](LICENSE) © 2026 [Sidtyagi001](https://github.com/Sidtyagi001).
