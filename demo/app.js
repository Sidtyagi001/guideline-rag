(() => {
  const SAMPLE_PROMPTS = [
    "Should honorific titles like Dr. be inside a PER span?",
    "How do I label sarcasm or irony in reviews?",
    "What are the rules for zip codes?",
    "How should OTPs, passwords, and API keys be masked?",
    "What is the label for a cat photo?",
  ];

  const PY_FILES = [
    ["py/rag/__init__.py", "/app/rag/__init__.py"],
    ["py/rag/ingest.py", "/app/rag/ingest.py"],
    ["py/rag/retriever.py", "/app/rag/retriever.py"],
    ["py/rag/chatbot.py", "/app/rag/chatbot.py"],
    ["py/eval/run_eval.py", "/app/eval/run_eval.py"],
    ["py/eval/test_questions.json", "/app/eval/test_questions.json"],
    ["py/data/guidelines/entity_labeling.md", "/app/data/guidelines/entity_labeling.md"],
    ["py/data/guidelines/sentiment_rules.md", "/app/data/guidelines/sentiment_rules.md"],
    ["py/data/guidelines/pii_redaction.md", "/app/data/guidelines/pii_redaction.md"],
  ];

  const BROWSER_SUPPORTED_EXTS = new Set([".md", ".markdown", ".txt", ".docx", ".html", ".htm", ".json"]);
  const sectionIndex = new Map();
  let pyodide = null;
  let engineReady = false;
  let showDebug = false;

  // DOM references
  const themeToggle = document.getElementById("theme-toggle");
  const engineStatusEl = document.getElementById("engine-status");
  const engineSpinnerEl = document.getElementById("engine-spinner");
  const engineStatusTextEl = document.getElementById("engine-status-text");

  const corpusStatsEl = document.getElementById("corpus-stats");
  const docTreeEl = document.getElementById("doc-tree");
  const samplePromptsEl = document.getElementById("sample-prompts");
  const messagesEl = document.getElementById("messages");
  const welcomeCardEl = document.getElementById("welcome-card");
  const errorBannerEl = document.getElementById("error-banner");
  const chatForm = document.getElementById("chat-form");
  const questionInput = document.getElementById("question-input");
  const sendBtn = document.getElementById("send-btn");
  const clearBtn = document.getElementById("clear-btn");
  const debugToggle = document.getElementById("debug-toggle");
  const thresholdBar = document.getElementById("threshold-bar");
  const minScoreInput = document.getElementById("min-score-input");
  const minBm25Input = document.getElementById("min-bm25-input");
  const minIdfInput = document.getElementById("min-idf-input");
  const minScoreVal = document.getElementById("min-score-val");
  const minBm25Val = document.getElementById("min-bm25-val");
  const minIdfVal = document.getElementById("min-idf-val");
  const resetThresholdsBtn = document.getElementById("reset-thresholds-btn");

  const evalBtn = document.getElementById("eval-btn");
  const reindexBtn = document.getElementById("reindex-btn");
  const uploadBtn = document.getElementById("upload-btn");
  const fileInput = document.getElementById("source-file-input");

  const drawerEl = document.getElementById("section-drawer");
  const drawerCitationEl = document.getElementById("drawer-citation");
  const drawerHeadingEl = document.getElementById("drawer-heading");
  const drawerDocEl = document.getElementById("drawer-doc");
  const drawerTextEl = document.getElementById("drawer-text");
  const drawerCloseBtn = document.getElementById("drawer-close");

  const evalModalEl = document.getElementById("eval-modal");
  const evalContentEl = document.getElementById("eval-content");
  const evalCloseBtn = document.getElementById("eval-close");

  const sidebarEl = document.getElementById("demo-sidebar");
  const menuBtn = document.getElementById("menu-btn");
  const sidebarCloseBtn = document.getElementById("sidebar-close-btn");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");

  // Theme toggle
  themeToggle.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("grag-theme", next);
    } catch (_e) {}
  });

  // Copy buttons in Install section
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.getAttribute("data-copy") || "";
      try {
        await navigator.clipboard.writeText(text);
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => { btn.textContent = prev; }, 1400);
      } catch (_e) {
        btn.textContent = "Select & copy";
      }
    });
  });

  function setStatus(msg, state = "loading") {
    engineStatusTextEl.textContent = msg;
    engineStatusEl.classList.remove("ready", "error");
    if (state === "ready") {
      engineStatusEl.classList.add("ready");
      engineSpinnerEl.classList.add("hidden");
    } else if (state === "error") {
      engineStatusEl.classList.add("error");
      engineSpinnerEl.classList.add("hidden");
    } else {
      engineSpinnerEl.classList.remove("hidden");
    }
  }

  function setControlsEnabled(enabled) {
    questionInput.disabled = !enabled;
    sendBtn.disabled = !enabled;
    evalBtn.disabled = !enabled;
    reindexBtn.disabled = !enabled;
    uploadBtn.disabled = !enabled;
    samplePromptsEl.querySelectorAll("button").forEach((b) => { b.disabled = !enabled; });
  }

  function setSidebarOpen(isOpen) {
    sidebarEl.classList.toggle("open", isOpen);
    sidebarBackdrop.classList.toggle("hidden", !isOpen);
  }

  function showError(msg) {
    errorBannerEl.textContent = msg;
    errorBannerEl.classList.remove("hidden");
  }

  function clearError() {
    errorBannerEl.textContent = "";
    errorBannerEl.classList.add("hidden");
  }

  function appendFormattedText(container, text) {
    const parts = String(text).split(/(`[^`]+`)/g);
    for (const part of parts) {
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        const code = document.createElement("code");
        code.textContent = part.slice(1, -1);
        container.appendChild(code);
      } else {
        container.appendChild(document.createTextNode(part));
      }
    }
  }

  function makeTypeBadge(sourceType) {
    const t = String(sourceType || "md").toLowerCase();
    const span = document.createElement("span");
    span.className = `type-badge type-${t}`;
    span.textContent = t === "artifact" ? "HTML" : t.toUpperCase();
    return span;
  }

  function openSection(citation) {
    const sec = sectionIndex.get(citation);
    if (!sec) {
      showError(`Source section not found for citation: ${citation}`);
      return;
    }
    drawerCitationEl.textContent = sec.citation;
    drawerHeadingEl.textContent = sec.heading;
    drawerDocEl.textContent = sec.doc_name;
    drawerTextEl.innerHTML = "";
    appendFormattedText(drawerTextEl, sec.text);
    drawerEl.classList.remove("hidden");
    setSidebarOpen(false);
  }

  function closeDrawer() {
    drawerEl.classList.add("hidden");
  }

  function renderSamplePrompts() {
    samplePromptsEl.innerHTML = "";
    for (const prompt of SAMPLE_PROMPTS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "prompt-chip";
      btn.textContent = prompt;
      btn.disabled = !engineReady;
      btn.addEventListener("click", () => {
        setSidebarOpen(false);
        questionInput.value = prompt;
        submitQuestion(prompt);
      });
      samplePromptsEl.appendChild(btn);
    }
  }

  async function initPyodide() {
    if (window.location.protocol === "file:") {
      setStatus(
        "Opened as file:// — serve demo/ over HTTP (e.g. python -m http.server) or visit GitHub Pages so Pyodide can load.",
        "error"
      );
      return;
    }
    if (typeof window.loadPyodide !== "function") {
      setStatus(
        "Could not load Pyodide from CDN. Check your internet connection or ad-blocker and reload.",
        "error"
      );
      return;
    }

    try {
      setStatus("Loading Python WebAssembly runtime (Pyodide v0.27)…", "loading");
      pyodide = await window.loadPyodide();

      setStatus("Loading real rag/ modules and sample guidelines…", "loading");
      pyodide.FS.mkdirTree("/app/rag");
      pyodide.FS.mkdirTree("/app/eval");
      pyodide.FS.mkdirTree("/app/data/guidelines");
      pyodide.FS.mkdirTree("/app/data/uploads");

      for (const [relUrl, targetPath] of PY_FILES) {
        const res = await fetch(`./${relUrl}`);
        if (!res.ok) {
          throw new Error(`Failed to fetch ./${relUrl} (HTTP ${res.status})`);
        }
        const text = await res.text();
        pyodide.FS.writeFile(targetPath, text, { encoding: "utf8" });
      }

      await pyodide.runPythonAsync(`
import json, sys
from pathlib import Path
from dataclasses import asdict

if "/app" not in sys.path:
    sys.path.insert(0, "/app")

from rag.ingest import load_guidelines, parse_guideline_file, SUPPORTED_EXTENSIONS
from rag.chatbot import GuidelineChatbot
from eval.run_eval import run_evaluation

GUIDELINES_DIR = Path("/app/data/guidelines")
UPLOADS_DIR = Path("/app/data/uploads")
EVAL_PATH = Path("/app/eval/test_questions.json")

_state = {
    "min_score": 0.27,
    "min_bm25": 1.45,
    "min_idf_coverage": 0.34,
    "sections": [],
    "bot": None,
}

def rebuild_bot():
    secs = load_guidelines(GUIDELINES_DIR, extra_dirs=[UPLOADS_DIR])
    _state["sections"] = secs
    _state["bot"] = GuidelineChatbot(
        secs,
        min_score=_state["min_score"],
        min_bm25=_state["min_bm25"],
        min_idf_coverage=_state["min_idf_coverage"],
    )
    return len(secs)

def set_thresholds(min_score, min_bm25, min_idf_coverage):
    _state["min_score"] = float(min_score)
    _state["min_bm25"] = float(min_bm25)
    _state["min_idf_coverage"] = float(min_idf_coverage)
    _state["bot"] = GuidelineChatbot(
        _state["sections"],
        min_score=_state["min_score"],
        min_bm25=_state["min_bm25"],
        min_idf_coverage=_state["min_idf_coverage"],
    )

def get_sections_json():
    uploads_resolved = UPLOADS_DIR.resolve()
    docs_map = {}
    for sec in _state["sections"]:
        is_uploaded = uploads_resolved in Path(sec.source_path).resolve().parents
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
                "source_type": sec.source_type,
                "text": sec.text,
            }
        )
    return json.dumps({
        "document_count": len(docs_map),
        "section_count": len(_state["sections"]),
        "documents": list(docs_map.values()),
    })

def ask_json(question):
    resp = _state["bot"].ask(str(question))
    return json.dumps({
        "query": resp.query,
        "answer": resp.answer,
        "is_covered": resp.is_covered,
        "citations": list(resp.citations),
        "reason": resp.reason,
        "results": [
            {
                "citation": r.section.citation,
                "heading": r.section.heading,
                "score": r.score,
                "bm25": r.bm25,
                "idf_coverage": r.idf_coverage,
                "char_sim": r.char_sim,
                "matched_terms": list(r.matched_terms),
            }
            for r in resp.results
        ],
    })

def add_upload_bytes(filename, data_bytes):
    import re
    base = Path(filename).name.strip()
    safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip(" ._")
    if not safe:
        raise ValueError("Invalid filename.")
    ext = Path(safe).suffix.lower()
    if ext == ".pdf":
        raise ValueError("PDF parsing requires pypdf/pymupdf and is local version only.")
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'.")
    raw = bytes(data_bytes)
    if not raw:
        raise ValueError("Uploaded file is empty.")
    tmp_path = UPLOADS_DIR / f".__validate__{safe}"
    dest = UPLOADS_DIR / safe
    tmp_path.write_bytes(raw)
    try:
        parsed = parse_guideline_file(tmp_path)
        tmp_path.replace(dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    rebuild_bot()
    return json.dumps({"filename": safe, "sections_added": len(parsed)})

def remove_upload_file(filename):
    target = (UPLOADS_DIR / Path(filename).name).resolve()
    if UPLOADS_DIR.resolve() in target.parents and target.is_file():
        target.unlink()
    rebuild_bot()
    return True

def run_eval_json():
    report = run_evaluation(_state["bot"], EVAL_PATH)
    return json.dumps(asdict(report))

rebuild_bot()
      `);

      engineReady = true;
      setControlsEnabled(true);
      await loadSections();
      setStatus("Ready — running real Python (rag/ingest.py, retriever.py, chatbot.py) inside your browser.", "ready");
    } catch (err) {
      setStatus(`Failed to initialize Pyodide demo: ${err.message}`, "error");
    }
  }

  async function loadSections() {
    if (!pyodide) return;
    const raw = await pyodide.runPythonAsync("get_sections_json()");
    const data = JSON.parse(raw);

    sectionIndex.clear();
    corpusStatsEl.textContent = `${data.document_count} docs · ${data.section_count} sections`;
    docTreeEl.innerHTML = "";

    data.documents.forEach((doc, idx) => {
      const details = document.createElement("details");
      details.className = "doc-group";
      if (idx === 0 || doc.is_uploaded) details.open = true;

      const summary = document.createElement("summary");
      const left = document.createElement("span");
      left.className = "doc-summary-left";
      left.appendChild(makeTypeBadge(doc.source_type));
      const nameSpan = document.createElement("span");
      nameSpan.className = "doc-summary-name";
      nameSpan.textContent = doc.doc_name;
      nameSpan.title = doc.doc_name;
      left.appendChild(nameSpan);

      const right = document.createElement("span");
      right.style.display = "inline-flex";
      right.style.alignItems = "center";
      right.style.gap = "4px";
      const countSpan = document.createElement("span");
      countSpan.className = "doc-count";
      countSpan.textContent = `${doc.sections.length}`;
      right.appendChild(countSpan);

      if (doc.is_uploaded) {
        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "doc-remove-btn";
        removeBtn.title = `Remove ${doc.doc_name}`;
        removeBtn.textContent = "×";
        removeBtn.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          removeUploadedSource(doc.doc_name);
        });
        right.appendChild(removeBtn);
      }

      summary.append(left, right);
      details.appendChild(summary);

      const list = document.createElement("div");
      list.className = "doc-section-list";
      for (const sec of doc.sections) {
        sectionIndex.set(sec.citation, { ...sec, doc_name: doc.doc_name });
        const item = document.createElement("button");
        item.type = "button";
        item.className = "sec-item";
        const num = document.createElement("span");
        num.className = "sec-num";
        num.textContent = `§${sec.section_id}`;
        const title = document.createElement("span");
        title.textContent = sec.heading;
        item.append(num, title);
        item.addEventListener("click", () => openSection(sec.citation));
        list.appendChild(item);
      }

      details.appendChild(list);
      docTreeEl.appendChild(details);
    });
  }

  async function syncThresholds() {
    if (!pyodide) return;
    const ms = Number(minScoreInput.value);
    const mb = Number(minBm25Input.value);
    const mi = Number(minIdfInput.value);
    minScoreVal.textContent = ms.toFixed(2);
    minBm25Val.textContent = mb.toFixed(2);
    minIdfVal.textContent = mi.toFixed(2);
    await pyodide.runPythonAsync(`set_thresholds(${ms}, ${mb}, ${mi})`);
  }

  async function handleFileUpload(fileList) {
    if (!pyodide || !fileList || !fileList.length) return;
    clearError();
    uploadBtn.disabled = true;
    const prev = uploadBtn.textContent;
    uploadBtn.textContent = "Parsing…";

    const errors = [];
    for (const file of fileList) {
      try {
        const dotIdx = file.name.lastIndexOf(".");
        const ext = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : "";
        if (ext === ".pdf") {
          throw new Error("PDF parsing requires pypdf/pymupdf — local version only.");
        }
        if (!BROWSER_SUPPORTED_EXTS.has(ext)) {
          throw new Error(`Unsupported format '${ext}'. Use .md, .txt, .docx, .html, or .json.`);
        }
        const buf = new Uint8Array(await file.arrayBuffer());
        pyodide.globals.set("_upload_name", file.name);
        pyodide.globals.set("_upload_bytes", buf);
        await pyodide.runPythonAsync("add_upload_bytes(_upload_name, _upload_bytes)");
      } catch (err) {
        errors.push(`${file.name}: ${err.message}`);
      }
    }

    fileInput.value = "";
    uploadBtn.disabled = false;
    uploadBtn.textContent = prev;
    await loadSections();
    if (errors.length) {
      showError(errors.join(" | "));
    }
  }

  async function removeUploadedSource(filename) {
    if (!pyodide) return;
    clearError();
    try {
      pyodide.globals.set("_remove_name", filename);
      await pyodide.runPythonAsync("remove_upload_file(_remove_name)");
      await loadSections();
    } catch (err) {
      showError(`Remove error: ${err.message}`);
    }
  }

  function appendUserMessage(text) {
    welcomeCardEl.classList.add("hidden");
    const wrapper = document.createElement("div");
    wrapper.className = "msg msg-user";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;
    wrapper.appendChild(bubble);
    messagesEl.appendChild(wrapper);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function buildDebugPanel(data) {
    const panel = document.createElement("div");
    panel.className = "debug-panel";
    if (!showDebug) panel.classList.add("hidden");

    const reasonLine = document.createElement("div");
    reasonLine.textContent = `covered=${data.is_covered} | ${data.reason}`;
    panel.appendChild(reasonLine);

    if (Array.isArray(data.results) && data.results.length > 0) {
      const table = document.createElement("table");
      table.innerHTML =
        "<thead><tr><th>Section</th><th>Score</th><th>BM25</th><th>IDF Cov</th><th>Char</th><th>Matched</th></tr></thead>";
      const tbody = document.createElement("tbody");
      for (const r of data.results) {
        const tr = document.createElement("tr");
        const cells = [
          r.citation,
          Number(r.score).toFixed(3),
          Number(r.bm25).toFixed(2),
          Number(r.idf_coverage).toFixed(2),
          Number(r.char_sim).toFixed(2),
          (r.matched_terms || []).join(", ") || "—",
        ];
        for (const c of cells) {
          const td = document.createElement("td");
          td.textContent = c;
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      panel.appendChild(table);
    }
    return panel;
  }

  function appendBotMessage(data) {
    const wrapper = document.createElement("div");
    wrapper.className = "msg msg-bot";

    const bubble = document.createElement("div");
    bubble.className = data.is_covered ? "bubble" : "bubble not-covered";

    const header = document.createElement("div");
    header.className = "answer-header";
    const badge = document.createElement("span");
    badge.className = data.is_covered ? "badge badge-safe" : "badge badge-warn";
    badge.textContent = data.is_covered ? "Covered" : "Not covered";
    header.appendChild(badge);
    bubble.appendChild(header);

    const body = document.createElement("div");
    body.className = data.is_covered ? "answer-body" : "answer-body abstain-text";
    if (data.is_covered) {
      appendFormattedText(body, data.answer);
    } else {
      body.textContent = data.answer;
    }
    bubble.appendChild(body);

    if (!data.is_covered && data.reason) {
      const note = document.createElement("div");
      note.className = "reason-note";
      note.textContent = `Reason: ${data.reason}`;
      bubble.appendChild(note);
    }

    if (Array.isArray(data.citations) && data.citations.length > 0) {
      const row = document.createElement("div");
      row.className = "citations-row";
      const label = document.createElement("span");
      label.className = "citations-label";
      label.textContent = "Citations:";
      row.appendChild(label);

      for (const cit of data.citations) {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "citation-pill";
        pill.textContent = cit;
        pill.addEventListener("click", () => openSection(cit));
        row.appendChild(pill);
      }
      bubble.appendChild(row);
    }

    bubble.appendChild(buildDebugPanel(data));
    wrapper.appendChild(bubble);
    messagesEl.appendChild(wrapper);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  async function submitQuestion(rawQuestion) {
    if (!engineReady || !pyodide) return;
    const question = (rawQuestion ?? questionInput.value).trim();
    clearError();
    if (!question) {
      showError("Please enter a question.");
      return;
    }

    appendUserMessage(question);
    questionInput.value = "";
    questionInput.style.height = "auto";
    sendBtn.disabled = true;
    sendBtn.textContent = "…";

    try {
      pyodide.globals.set("_q_text", question);
      const raw = await pyodide.runPythonAsync("ask_json(_q_text)");
      const data = JSON.parse(raw);
      appendBotMessage(data);
    } catch (err) {
      showError(err.message);
    } finally {
      sendBtn.disabled = false;
      sendBtn.textContent = "Ask";
      questionInput.focus();
    }
  }

  async function runEvalModal() {
    if (!engineReady || !pyodide) return;
    clearError();
    evalModalEl.classList.remove("hidden");
    evalContentEl.innerHTML = '<p class="muted">Running 30-question evaluation in Pyodide…</p>';
    evalBtn.disabled = true;

    try {
      const raw = await pyodide.runPythonAsync("run_eval_json()");
      const report = JSON.parse(raw);

      const pct = (v) => `${(v * 100).toFixed(1)}%`;
      const grid = document.createElement("div");
      grid.className = "stats-grid";
      const stats = [
        { label: "Overall Accuracy", value: pct(report.accuracy), sub: `${report.correct}/${report.total} passed` },
        {
          label: "Answerable (w/ cite)",
          value: pct(report.answerable_accuracy),
          sub: `${report.answerable_correct}/${report.answerable_total} matched`,
        },
        {
          label: "Out-of-Scope Abstain",
          value: pct(report.abstention_accuracy),
          sub: `${report.out_of_scope_correct}/${report.out_of_scope_total} abstained`,
        },
        {
          label: "Errors",
          value: String(report.false_abstentions + report.wrong_citations + report.false_positives),
          sub: `FA ${report.false_abstentions} · WC ${report.wrong_citations} · FP ${report.false_positives}`,
        },
      ];
      for (const s of stats) {
        const card = document.createElement("div");
        card.className = "stat-card";
        const l = document.createElement("div");
        l.className = "stat-label";
        l.textContent = s.label;
        const v = document.createElement("div");
        v.className = "stat-value";
        v.textContent = s.value;
        const sub = document.createElement("div");
        sub.className = "stat-sub";
        sub.textContent = s.sub;
        card.append(l, v, sub);
        grid.appendChild(card);
      }

      const wrap = document.createElement("div");
      wrap.className = "table-wrap";
      const table = document.createElement("table");
      table.className = "eval-table";
      table.innerHTML =
        "<thead><tr><th>ID</th><th>Status</th><th>Category</th><th>Question</th><th>Score</th><th>Citations</th></tr></thead>";
      const tbody = document.createElement("tbody");

      for (const r of report.results) {
        const tr = document.createElement("tr");

        const tdId = document.createElement("td");
        tdId.style.fontFamily = "var(--mono)";
        tdId.textContent = r.id;

        const tdStatus = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = r.passed ? "badge badge-safe" : "badge badge-err";
        badge.textContent = r.passed ? "PASS" : "FAIL";
        tdStatus.appendChild(badge);

        const tdCat = document.createElement("td");
        tdCat.textContent = r.category;

        const tdQ = document.createElement("td");
        tdQ.textContent = r.question;

        const tdScore = document.createElement("td");
        tdScore.style.fontFamily = "var(--mono)";
        tdScore.textContent = Number(r.top_score).toFixed(3);

        const tdCit = document.createElement("td");
        if (r.actual_covered && r.actual_citations.length) {
          for (const cit of r.actual_citations) {
            const pill = document.createElement("button");
            pill.type = "button";
            pill.className = "citation-pill";
            pill.textContent = cit;
            pill.style.marginRight = "4px";
            pill.style.marginBottom = "4px";
            pill.addEventListener("click", () => {
              evalModalEl.classList.add("hidden");
              openSection(cit);
            });
            tdCit.appendChild(pill);
          }
        } else {
          tdCit.innerHTML = '<span class="muted">not covered</span>';
        }

        tr.append(tdId, tdStatus, tdCat, tdQ, tdScore, tdCit);
        tbody.appendChild(tr);
      }

      table.appendChild(tbody);
      wrap.appendChild(table);
      evalContentEl.innerHTML = "";
      evalContentEl.append(grid, wrap);
    } catch (err) {
      evalContentEl.innerHTML = "";
      const p = document.createElement("p");
      p.className = "error-banner";
      p.textContent = `Evaluation error: ${err.message}`;
      evalContentEl.appendChild(p);
    } finally {
      evalBtn.disabled = false;
    }
  }

  // Event listeners
  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    submitQuestion();
  });

  questionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitQuestion();
    }
  });

  questionInput.addEventListener("input", () => {
    questionInput.style.height = "auto";
    questionInput.style.height = `${Math.min(questionInput.scrollHeight, 120)}px`;
  });

  debugToggle.addEventListener("change", () => {
    showDebug = debugToggle.checked;
    thresholdBar.classList.toggle("hidden", !showDebug);
    document.querySelectorAll(".debug-panel").forEach((el) => {
      el.classList.toggle("hidden", !showDebug);
    });
  });

  [minScoreInput, minBm25Input, minIdfInput].forEach((el) => {
    el.addEventListener("input", () => { syncThresholds(); });
  });

  resetThresholdsBtn.addEventListener("click", () => {
    minScoreInput.value = "0.27";
    minBm25Input.value = "1.45";
    minIdfInput.value = "0.34";
    syncThresholds();
  });

  clearBtn.addEventListener("click", () => {
    messagesEl.querySelectorAll(".msg").forEach((el) => el.remove());
    welcomeCardEl.classList.remove("hidden");
    clearError();
  });

  evalBtn.addEventListener("click", () => {
    setSidebarOpen(false);
    runEvalModal();
  });

  reindexBtn.addEventListener("click", async () => {
    if (!pyodide) return;
    clearError();
    reindexBtn.disabled = true;
    const prev = reindexBtn.textContent;
    reindexBtn.textContent = "…";
    try {
      await pyodide.runPythonAsync("rebuild_bot()");
      await loadSections();
    } catch (err) {
      showError(`Reindex error: ${err.message}`);
    } finally {
      reindexBtn.disabled = false;
      reindexBtn.textContent = prev;
    }
  });

  uploadBtn.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => handleFileUpload(fileInput.files));
  drawerCloseBtn.addEventListener("click", closeDrawer);
  menuBtn.addEventListener("click", () => setSidebarOpen(true));
  sidebarCloseBtn.addEventListener("click", () => setSidebarOpen(false));
  sidebarBackdrop.addEventListener("click", () => setSidebarOpen(false));
  evalCloseBtn.addEventListener("click", () => evalModalEl.classList.add("hidden"));
  evalModalEl.addEventListener("click", (e) => {
    if (e.target === evalModalEl) evalModalEl.classList.add("hidden");
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDrawer();
      setSidebarOpen(false);
      evalModalEl.classList.add("hidden");
    }
  });

  renderSamplePrompts();
  initPyodide();
})();
