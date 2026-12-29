<div align="center">

# § Guideline RAG Chatbot

**A local, read-only, multi-format RAG chatbot for annotation guideline documents that answers strictly with cited sections and says `not covered` when unsure.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-0EA5E9?logo=githubpages&logoColor=white)](https://sidtyagi001.github.io/guideline-rag/)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero API Keys](https://img.shields.io/badge/API%20Keys-None%20Required-10B981)](#quick-start)
[![Eval Accuracy](https://img.shields.io/badge/30--Q%20Eval-100%25%20(30%2F30)-2563EB)](#30-question-evaluation-report)
[![Formats](https://img.shields.io/badge/Sources-MD%20%7C%20TXT%20%7C%20PDF%20%7C%20DOCX%20%7C%20HTML%20%7C%20JSON-6D28D9)](#supported-document-formats)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B)](LICENSE)

[**Live Demo**](https://sidtyagi001.github.io/guideline-rag/) •
[Quick Start](#quick-start) •
[Screenshot](#screenshot) •
[Features](#key-features) •
[Usage](#usage-examples) •
[Evaluation](#30-question-evaluation-report) •
[FAQ](#faq)

</div>

---

## What It Does

**Guideline RAG Chatbot** is an open-source, zero-API-key Python tool (local Web UI + CLI + interactive browser demo) that performs **Retrieval-Augmented Generation (RAG)** over annotation guideline documents—including **Markdown (`.md`), plain text (`.txt`), Word (`.docx`), Claude artifact exports (`.html`, `.htm`, `.json`), and PDF (`.pdf`, local version)**.

Every answer quotes **exact guideline sections with inline citations** (for example, `[entity_labeling.md §1.1]`). When a question is ambiguous or out of scope, it strictly responds **`not covered`** instead of hallucinating.

- **Try it in your browser:** [sidtyagi001.github.io/guideline-rag](https://sidtyagi001.github.io/guideline-rag/) runs the **real Python engine** via Pyodide — no install required.
- **No API keys or paid services:** Pure Python hybrid retrieval (BM25 + character n-grams + IDF coverage).
- **Read-only by design:** Original guideline files are never modified (verified by SHA-256 tests locally).
- **Built-in benchmark:** Includes a 30-question evaluation suite (**30/30 accuracy**, **0 false positives**).

---

## Who It Helps

- **Annotation QA leads** verifying tricky edge cases with verbatim rule quotes during adjudication.
- **Privacy & PII reviewers** running offline Q&A over confidential labeling specs without cloud APIs.
- **New annotators** onboarding onto NER, sentiment, and redaction guidelines with fast, cited lookup.
- **ML & eval engineers** inspecting BM25/IDF retrieval scores or attaching a custom LLM via `answer_hook`.

---

## Screenshot

![Guideline RAG Chatbot local Web UI showing a cross-document cited answer, retrieval score table, and out-of-scope not covered abstention](docs/screenshots/ui-chat.png)

> **Local Web UI (`http://127.0.0.1:8842`):** Grounded Q&A over the 3 bundled sample guidelines (`entity_labeling.md`, `sentiment_rules.md`, `pii_redaction.md`, **22 sections total**) with clickable citation pills, expandable retrieval scores, cross-document retrieval, and strict **`not covered`** abstention.

---

## Key Features

- **Strict Grounding & Abstention:** Quotes relevant rules with inline section citations (`[filename §section_id]`). Returns **`not covered`** whenever `bm25 < 1.45`, `score < 0.27`, or `idf_coverage < 0.34`.
- **Multi-Format & Mixed-Source Ingestion:** Load `.md`, `.markdown`, `.txt`, `.docx`, `.html`/`.htm`, `.json`, and `.pdf` (local version) together in one workspace.
- **Hybrid Local Retrieval (Pure Python):** Combines BM25 (`k1=1.4`, `b=0.72`), `3×` heading boosting, IDF-weighted coverage, domain aliases, and character 3–4 n-gram similarity.
- **Cross-Document Citations:** Cites up to two strongly matching sections when a rule spans multiple files (e.g., postal codes in both `pii_redaction.md §1.2` and `entity_labeling.md §1.3`).
- **Interactive Local Web UI:** Clickable citation pills with source drawer, `+ Add Source` multi-file upload, `Show scores` debug table, live `Run 30-Q Eval` modal, and smart port fallback (`8842–8862`).
- **Interactive Browser Demo (`demo/`):** Static GitHub Pages site running the real pure-Python modules in Pyodide, with live threshold sliders, in-memory file upload (`.md`, `.txt`, `.docx`, `.html`, `.json`), and dark/light themes.
- **Optional LLM Hook:** Plug in OpenAI, Anthropic, Ollama, or any custom model via `GuidelineChatbot(..., answer_hook=fn)` while keeping deterministic retrieval and citations.
- **Read-Only Safety:** Generated indexes (`index/`) and uploaded copies (`data/uploaded_guidelines/`) are stored separately; `rag/ingest.py` refuses to write indexes inside the source directory.

---

## Supported Document Formats

| Format | Extensions | Parser | Browser Demo | Citation Style |
| --- | --- | --- | --- | --- |
| **Markdown** | `.md`, `.markdown` | Built-in heading parser | Yes | `file.md §1.2` |
| **Plain Text** | `.txt` | Built-in UTF-8 reader | Yes | `file.txt §S1` |
| **Word** | `.docx` | `python-docx` (stdlib XML fallback) | Yes (stdlib fallback) | `file.docx §1.1` |
| **HTML / Claude Artifacts** | `.html`, `.htm` | `BeautifulSoup` (stdlib fallback) | Yes (stdlib fallback) | `artifact.html §1.1` |
| **Structured JSON** | `.json` | Built-in JSON flattener | Yes | `artifact.json §1.1` |
| **PDF** | `.pdf` | `pypdf` (with `PyMuPDF` fallback) | Local version only | `file.pdf §p1` / `§1.2` |

> **Zero-dependency core:** Every format except `.pdf` works with Python stdlib only. For `.pdf`, install `pypdf` (or `pymupdf`) locally.

---

## How It Works

```mermaid
flowchart LR
    A["Guideline Sources<br/>(MD, TXT, DOCX, HTML, JSON, PDF*)"] -->|Read-only parser| B["Section Chunker<br/>(rag/ingest.py)"]
    B -->|Separate cache| C["JSON Index<br/>(index/guideline_index.json)"]
    Q["User Question<br/>(Demo, Web UI, or CLI)"] --> D["Hybrid Retriever<br/>BM25 + Char N-gram + IDF Coverage"]
    B --> D
    D --> E{"Confidence Gate<br/>score / BM25 / IDF cov"}
    E -->|Below threshold| F["not covered<br/>(+ reason in debug mode)"]
    E -->|Above threshold| G["Grounded Answer<br/>+ Clickable Citations"]
```

Scoring formula (`rag/retriever.py`):

```text
combined = 0.50 * bm25_norm + 0.30 * idf_coverage + 0.20 * char_ngram_cosine
```

---

## Quick Start

### Option 1: Try Online (No Install)
Open the [**Live Browser Demo**](https://sidtyagi001.github.io/guideline-rag/) (runs the real Python engine in WebAssembly via Pyodide).

### Option 2: Run Locally
**Prerequisites:** Python **3.9+** (3.10+ recommended). Optional for PDF support: `pip install pypdf`.

```bash
git clone https://github.com/Sidtyagi001/guideline-rag.git
cd guideline-rag
python ui.py
```

Or use the one-click launchers:
- **Windows:** `start_ui.bat`
- **macOS / Linux:** `chmod +x start_ui.sh && ./start_ui.sh`

Your browser opens to **`http://127.0.0.1:8842`**. If that port is busy with another app, `ui.py` automatically picks the next free port in `8842–8862`.

---

## Usage Examples

### CLI Modes
```bash
# Interactive terminal chat (default)
python cli.py

# Single one-shot question
python cli.py ask "What are the rules for zip codes?"

# Show retrieval scores and abstention reasons
python cli.py --debug ask "How should sarcasm be labeled?"

# Run the 30-question evaluation report
python cli.py eval --verbose

# Launch Web UI without opening a browser
python cli.py ui --port 8842 --no-browser

# Rebuild the separate JSON index
python cli.py reindex

# Query your own read-only guideline directory
python cli.py --guidelines /path/to/guidelines --index ./index/custom.json ask "Your question"
```

### Optional LLM Hook (Python API)
```python
from rag.ingest import load_or_build_index
from rag.chatbot import GuidelineChatbot

def my_llm_hook(question, matched_results):
    context = "\n\n".join(f"[{r.section.citation}] {r.section.text}" for r in matched_results)
    return f"Synthesized answer from:\n{context}"

sections = load_or_build_index("data/guidelines", index_path="index/guideline_index.json")
bot = GuidelineChatbot(sections, answer_hook=my_llm_hook)
print(bot.ask("How should honorific titles be handled?").answer)
```

---

## 30-Question Evaluation Report

Dataset: [`eval/test_questions.json`](eval/test_questions.json) — 30 curated questions over the 3 bundled sample documents (**22 sections**): **22 answerable** and **8 out-of-scope**.

| Metric | Result |
| --- | --- |
| **Total Questions** | 30 |
| **Overall Accuracy** | **30 / 30 (100.0%)** |
| **Answerable (with expected citation)** | **22 / 22 (100.0%)** |
| **Out-of-Scope Abstention (`not covered`)** | **8 / 8 (100.0%)** |
| False Abstentions | 0 |
| Wrong Citations | 0 |
| False Positives | 0 |

Re-run it anytime:
```bash
python -m eval.run_eval
```

---

## Tests

There are **21 automated unit and integration tests** across `tests/test_rag.py` and `tests/test_ui.py` covering retrieval, citations, `not covered` abstention, multi-format parsing, HTTP APIs, upload validation, smart port handling, and SHA-256 input immutability.

```bash
python -m unittest discover -s tests -v
```

*(Note: Two test helpers in `tests/test_ui.py` generate sample `.docx` and `.pdf` fixtures using `python-docx` and `pymupdf`. Without those optional packages installed, 19/21 tests pass and those 2 fixture tests error on import.)*

---

## Project Structure

```text
guideline-rag/
├── demo/                        # Static GitHub Pages showcase + Pyodide live demo
│   ├── index.html               # Landing page, interactive demo, docs & comparison
│   ├── styles.css               # Responsive light/dark theme (down to 360px)
│   ├── app.js                   # Pyodide loader, chat, uploads, eval modal & sliders
│   ├── assets/ui-chat.png       # Screenshot used by the demo page
│   └── py/                      # Bundled copies of rag/, eval/, and sample guidelines
├── .github/workflows/pages.yml  # GitHub Pages deployment workflow for demo/
├── ui.py                        # Local HTTP server + REST API + smart port handling
├── cli.py                       # CLI: chat, ask, eval, reindex, ui
├── start_ui.bat                 # Windows one-click launcher
├── start_ui.sh                  # macOS / Linux / Git Bash launcher
├── rag/
│   ├── ingest.py                # Read-only multi-format parser + SHA-256 + JSON index
│   ├── retriever.py             # Hybrid BM25 + char n-gram + IDF-coverage retriever
│   └── chatbot.py               # Grounded extractive answerer + 'not covered' abstention
├── web/                         # Local Web UI frontend (served by ui.py)
├── data/guidelines/             # Sample read-only guidelines (22 sections across 3 docs)
├── eval/                        # 30-question benchmark dataset & runner
├── tests/                       # 21 unit & integration tests
├── docs/screenshots/ui-chat.png # Local Web UI screenshot
├── LICENSE                      # MIT License
└── README.md
```

---

## Known Limitations

1. **Small curated benchmark:** 30/30 accuracy on 3 short sample guidelines does not guarantee identical accuracy on large, noisy enterprise guidelines.
2. **Lexical retrieval (no dense embeddings):** Heavy paraphrasing with unseen synonyms outside the domain alias table may trigger conservative `not covered` abstentions.
3. **Extractive answers by default:** Returns cited sentences rather than free-form LLM prose (attach `answer_hook` locally if prose synthesis is needed).
4. **No OCR for scanned PDFs:** Image-only PDFs without embedded selectable text are rejected cleanly with an error.
5. **Browser demo limits:** `.pdf` parsing, persistent disk caching, `answer_hook` LLM calls, and local folder SHA-256 checks are **local version only**.
6. **English-oriented tokenization:** Stopwords, suffix stripping, and alias rules are English-focused.
7. **No multi-turn memory:** Each question is retrieved independently; avoid pronouns like *"what about exceptions to that?"* without naming the topic.

---

## FAQ

**How do I run Guideline RAG without OpenAI or API keys?**  
Open the [live browser demo](https://sidtyagi001.github.io/guideline-rag/), or run `python ui.py` locally. No API key, GPU, or cloud account is required.

**How does it prevent hallucinations?**  
Every query must pass three thresholds (`min_score=0.27`, `min_bm25=1.45`, `min_idf_coverage=0.34`). Anything below returns **`not covered`** with zero fabricated citations.

**Does indexing or uploading modify my original files?**  
No. Original files in `data/guidelines/` (or `--guidelines`) are strictly read-only. Local indexes are stored in `index/` and local uploads go to `data/uploaded_guidelines/`. In the browser demo, uploads live only in memory for the current session.

**Can I connect an LLM later?**  
Yes, locally. Pass an `answer_hook` callback into `GuidelineChatbot(sections, answer_hook=my_fn)` to synthesize responses strictly from the retrieved, cited sections.

---

## License

Released under the [MIT License](LICENSE) © 2026 [Sidtyagi001](https://github.com/Sidtyagi001).
