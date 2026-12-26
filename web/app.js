(() => {
  const SAMPLE_PROMPTS = [
    "Should honorific titles like Dr. be inside a PER span?",
    "How do I label sarcasm or irony in reviews?",
    "What are the rules for zip codes?",
    "How should OTPs, passwords, and API keys be masked?",
    "What is the label for a cat photo?",
  ];

  const sectionIndex = new Map();
  let showDebug = false;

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

  const sidebarEl = document.querySelector(".sidebar");
  const menuBtn = document.getElementById("menu-btn");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");

  function setSidebarOpen(isOpen) {
    sidebarEl.classList.toggle("open", isOpen);
    sidebarBackdrop.classList.toggle("hidden", !isOpen);
  }

  function appendFormattedText(container, text) {
    const parts = String(text).split(/(`[^`]+`)/g);
    for (const part of parts) {
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        const code = document.createElement("code");
        code.className = "inline-code";
        code.textContent = part.slice(1, -1);
        container.appendChild(code);
      } else {
        container.appendChild(document.createTextNode(part));
      }
    }
  }

  function showError(msg) {
    errorBannerEl.textContent = msg;
    errorBannerEl.classList.remove("hidden");
  }

  function clearError() {
    errorBannerEl.textContent = "";
    errorBannerEl.classList.add("hidden");
  }

  async function apiFetch(url, options) {
    if (window.location.protocol === "file:") {
      throw new Error(
        "This page was opened as a local file. Start the server with start_ui.bat or 'python ui.py' and open http://127.0.0.1:8842."
      );
    }
    let res;
    try {
      res = await fetch(url, options);
    } catch (_err) {
      throw new Error(
        `Cannot reach the local server at ${window.location.origin}. Make sure start_ui.bat or 'python ui.py' is running.`
      );
    }
    let data = {};
    try {
      data = await res.json();
    } catch (_err) {
      throw new Error(`Server returned invalid response (HTTP ${res.status}).`);
    }
    if (!res.ok) {
      throw new Error(data.error || `Request failed (HTTP ${res.status}).`);
    }
    return data;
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
      btn.addEventListener("click", () => {
        setSidebarOpen(false);
        questionInput.value = prompt;
        submitQuestion(prompt);
      });
      samplePromptsEl.appendChild(btn);
    }
  }

  async function loadSections() {
    try {
      const data = await apiFetch("/api/sections");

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
          removeBtn.title = `Remove uploaded copy ${doc.doc_name}`;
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
    } catch (err) {
      showError(err.message);
      corpusStatsEl.textContent = "Load failed";
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || "");
        const commaIdx = result.indexOf(",");
        resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
      };
      reader.onerror = () => reject(new Error(`Failed to read '${file.name}'.`));
      reader.readAsDataURL(file);
    });
  }

  async function handleFileUpload(fileList) {
    if (!fileList || !fileList.length) return;
    clearError();
    uploadBtn.disabled = true;
    const prevText = uploadBtn.textContent;
    uploadBtn.textContent = "Uploading…";

    const errors = [];
    for (const file of fileList) {
      try {
        const contentBase64 = await fileToBase64(file);
        await apiFetch("/api/upload", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ filename: file.name, content_base64: contentBase64 }),
        });
      } catch (err) {
        errors.push(`${file.name}: ${err.message}`);
      }
    }

    fileInput.value = "";
    uploadBtn.disabled = false;
    uploadBtn.textContent = prevText;
    await loadSections();
    if (errors.length) {
      showError(`Upload issue: ${errors.join(" | ")}`);
    }
  }

  async function removeUploadedSource(filename) {
    clearError();
    try {
      await apiFetch("/api/remove-upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename }),
      });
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
      const data = await apiFetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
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
    clearError();
    evalModalEl.classList.remove("hidden");
    evalContentEl.innerHTML = '<p class="muted">Running 30-question evaluation…</p>';
    evalBtn.disabled = true;

    try {
      const report = await apiFetch("/api/eval");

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
        card.innerHTML = `<div class="stat-label"></div><div class="stat-value"></div><div class="stat-sub"></div>`;
        card.querySelector(".stat-label").textContent = s.label;
        card.querySelector(".stat-value").textContent = s.value;
        card.querySelector(".stat-sub").textContent = s.sub;
        grid.appendChild(card);
      }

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
      evalContentEl.innerHTML = "";
      evalContentEl.append(grid, table);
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

  async function reindex() {
    clearError();
    reindexBtn.disabled = true;
    const prev = reindexBtn.textContent;
    reindexBtn.textContent = "…";
    try {
      await apiFetch("/api/reindex", { method: "POST" });
      await loadSections();
    } catch (err) {
      showError(`Reindex error: ${err.message}`);
    } finally {
      reindexBtn.disabled = false;
      reindexBtn.textContent = prev;
    }
  }

  // Event bindings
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
    questionInput.style.height = `${Math.min(questionInput.scrollHeight, 140)}px`;
  });

  debugToggle.addEventListener("change", () => {
    showDebug = debugToggle.checked;
    document.querySelectorAll(".debug-panel").forEach((el) => {
      el.classList.toggle("hidden", !showDebug);
    });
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
  reindexBtn.addEventListener("click", reindex);
  uploadBtn.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => handleFileUpload(fileInput.files));
  drawerCloseBtn.addEventListener("click", closeDrawer);
  menuBtn.addEventListener("click", () => setSidebarOpen(!sidebarEl.classList.contains("open")));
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
  loadSections();
})();
