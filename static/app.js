/* Chinese Vocab Studio — Frontend Logic */

const state = {
  view: "dashboard",
  lessons: [],
  stats: null,
  selectedLesson: "all",
  // Flashcards
  fcDeck: [],
  fcIndex: 0,
  fcFlipped: false,
  // Quiz
  quizList: [],
  quizIndex: 0,
  quizCorrect: 0,
  quizWrong: 0,
  quizWrongItems: [],
  quizAnswered: false,
  // Typing
  typeList: [],
  typeIndex: 0,
  typeCorrect: 0,
  typeAnswered: false,
  // Vocab cache
  vocabList: [],
  allWordsForQuiz: [],
  // Import preview
  selectedFile: null,
  previewPayload: null,
};

const VIEW_META = {
  dashboard: ["Tổng quan học tập", "Tiến độ từ vựng tiếng Trung & bài học của bạn"],
  flashcards: ["Flashcard SM-2", "Lặp lại ngắt quãng giúp ghi nhớ sâu và lâu quên"],
  quiz: ["Trắc nghiệm nhanh", "Kiểm tra phản xạ Hán tự, Pinyin, nghe & nghĩa Việt"],
  typing: ["Luyện nghe & Gõ", "Gõ Pinyin (không cần dấu thanh) hoặc chữ Hán"],
  vocab: ["Kho từ vựng", "Tìm kiếm, đánh dấu sao, chỉnh sửa & xuất dữ liệu"],
  phrases: ["Cụm từ & Ngữ pháp", "Tổng hợp cụm từ thông dụng, mẫu câu hỏi & ngữ pháp"],
  import: ["Nhập file từ mới", "Thả file PDF, Excel, Word, CSV, TXT, JSON — tự lọc trùng lặp"],
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function stripAccents(str) {
  return String(str ?? "")
    .replace(/ü|ǖ|ǘ|ǚ|ǜ/gi, "u")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .replace(/\s+/g, "")
    .trim();
}

function toast(msg, type = "info") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  $("toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

async function api(url, options = {}) {
  const res = await fetch(url, options);
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    throw new Error((data && data.error) || `Lỗi server (${res.status})`);
  }
  return data;
}

// ── Audio Pronunciation (instant Web Speech zh-CN with server TTS fallback) ──
let currentAudio = null;
function speakChinese(text) {
  const clean = String(text || "").replace(/[（(][^）)]*[）)]/g, "").split("/")[0].trim();
  if (!clean) return;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }
  const url = `/api/tts?text=${encodeURIComponent(clean)}`;
  const audio = new Audio(url);
  currentAudio = audio;
  audio.play().catch(() => {
    // Fallback to browser SpeechSynthesis if offline/server TTS blocked
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = "zh-CN";
      utter.rate = 0.9;
      window.speechSynthesis.speak(utter);
    }
  });
}

// ── Navigation ───────────────────────────────────────────────────────────────
function switchView(viewName, opts = {}) {
  state.view = viewName;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.view === viewName));
  $(`view-${viewName}`).classList.add("active");
  const [title, sub] = VIEW_META[viewName] || ["", ""];
  $("page-title").textContent = title;
  $("page-sub").textContent = sub;

  if (viewName === "dashboard") refreshDashboard();
  if (viewName === "flashcards") {
    if (opts.lesson) $("fc-lesson").value = opts.lesson;
    if (opts.scope) $("fc-scope").value = opts.scope;
    loadFlashcards();
  }
  if (viewName === "quiz") {
    if (opts.lesson) $("quiz-lesson").value = opts.lesson;
    if (state.quizList.length === 0) startQuiz();
  }
  if (viewName === "typing") {
    if (state.typeList.length === 0) startTyping();
  }
  if (viewName === "vocab") loadVocabTable();
  if (viewName === "phrases") loadReference();
  if (viewName === "import") loadImportFolder();
}

// ── Lesson Selectors ─────────────────────────────────────────────────────────
async function refreshLessons() {
  state.lessons = await api("/api/lessons");
  const ids = ["fc-lesson", "quiz-lesson", "type-lesson", "vocab-lesson"];
  ids.forEach((id) => {
    const sel = $(id);
    const prev = sel.value || "all";
    sel.innerHTML = `<option value="all">Tất cả bài học (${state.lessons.reduce((s, l) => s + l.total, 0)} từ)</option>` +
      state.lessons
        .map((l) => `<option value="${escapeHtml(l.lesson)}">${escapeHtml(l.lesson)} (${l.total})</option>`)
        .join("");
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  });
}

// ── Dashboard ────────────────────────────────────────────────────────────────
async function refreshDashboard() {
  const [stats] = await Promise.all([api("/api/stats"), refreshLessons()]);
  state.stats = stats;

  $("stat-total").textContent = stats.total;
  $("stat-lessons-meta").textContent = `${stats.lesson_count} bài học • ${stats.extended_total} từ mở rộng`;
  $("stat-due").textContent = stats.due_today;
  $("stat-mastered").textContent = stats.mastered;
  const pct = stats.total ? Math.round((stats.mastered / stats.total) * 100) : 0;
  $("stat-mastered-pct").textContent = `${pct}% hoàn thành`;
  $("stat-streak").textContent = `${stats.streak} ngày`;
  $("stat-today-meta").textContent = `Hôm nay: ${stats.today_reviews} lượt ôn`;

  $("badge-due").textContent = stats.due_today;
  const pendingCount = (stats.pending_files || []).filter((f) => !f.already_imported).length;
  const bp = $("badge-pending");
  if (pendingCount > 0) {
    bp.textContent = pendingCount;
    bp.classList.remove("hidden");
  } else {
    bp.classList.add("hidden");
  }

  // Gemini status note in import view
  $("ai-status-note").textContent = stats.has_gemini_key
    ? "✅ Đã tìm thấy GEMINI_API_KEY — bạn có thể bật chế độ AI để bóc tách các file PDF/TXT định dạng phức tạp."
    : "ℹ️ Chưa cấu hình GEMINI_API_KEY. App vẫn bóc tách tự động rất tốt các file PDF bảng, Excel, Word, CSV, TXT & JSON.";
  $("import-folder-path").textContent = stats.import_folder;

  // Lessons grid
  $("lessons-grid").innerHTML = state.lessons.map((l) => {
    const p = l.total ? Math.round((l.mastered / l.total) * 100) : 0;
    return `
      <div class="lesson-card" data-lesson="${escapeHtml(l.lesson)}">
        <div class="lesson-title">${escapeHtml(l.lesson)}</div>
        <div class="lesson-topic">${escapeHtml(l.topic || "Tài liệu từ vựng")}</div>
        <div class="lesson-bar"><div class="lesson-bar-fill" style="width:${p}%"></div></div>
        <div class="lesson-meta">
          <span>${l.total} từ (${l.due_count} cần ôn)</span>
          <span><strong>${p}%</strong> thuộc</span>
        </div>
      </div>
    `;
  }).join("");

  document.querySelectorAll(".lesson-card").forEach((card) => {
    card.addEventListener("click", () => {
      switchView("flashcards", { lesson: card.dataset.lesson, scope: "all" });
    });
  });

  // Activity chart
  const chart = $("activity-chart");
  const logs = stats.recent_logs || [];
  if (!logs.length) {
    chart.innerHTML = `<div class="muted small" style="margin:auto">Chưa có lượt ôn tập nào. Hãy bắt đầu lật thẻ Flashcard nhé!</div>`;
  } else {
    const maxVal = Math.max(1, ...logs.map((x) => x.reviews_count));
    chart.innerHTML = logs.map((x) => {
      const h = Math.max(6, Math.round((x.reviews_count / maxVal) * 90));
      const day = x.study_date.slice(5);
      return `
        <div class="activity-col">
          <div class="activity-count">${x.reviews_count}</div>
          <div class="activity-bar" style="height:${h}px"></div>
          <div class="activity-day">${day}</div>
        </div>
      `;
    }).join("");
  }

  // Recent imports
  const ri = $("recent-imports");
  const imports = stats.recent_imports || [];
  ri.innerHTML = imports.length
    ? imports.map((im) => `
      <div class="import-log-item">
        <div>
          <div class="import-log-name">${escapeHtml(im.filename)}</div>
          <div class="muted small">${escapeHtml(im.lesson_label || "")} • ${escapeHtml(im.imported_at)}</div>
        </div>
        <span class="pill pill-jade">+${im.added_words} từ</span>
      </div>
    `).join("")
    : `<div class="muted small">Chưa có lịch sử nhập file.</div>`;
}

// ── Flashcards SM-2 ──────────────────────────────────────────────────────────
async function loadFlashcards() {
  const lesson = $("fc-lesson").value || "all";
  const scope = $("fc-scope").value || "due";
  const ext = $("fc-extended").value || "all";
  const params = new URLSearchParams({ lesson, extended: ext });
  if (scope === "due") params.set("due", "1");
  if (scope === "new") params.set("status", "new");
  if (scope === "learning") params.set("status", "learning");
  if (scope === "favorites") params.set("favorites", "1");

  state.fcDeck = await api(`/api/words?${params.toString()}`);
  state.fcIndex = 0;
  state.fcFlipped = false;
  renderFlashcard();
}

function renderFlashcard() {
  const deck = state.fcDeck;
  if (!deck.length) {
    $("fc-stage").classList.add("hidden");
    $("fc-ratings").classList.add("hidden");
    $("fc-empty").classList.remove("hidden");
    $("fc-counter").textContent = "0 / 0";
    $("fc-progress-fill").style.width = "0%";
    return;
  }
  $("fc-stage").classList.remove("hidden");
  $("fc-ratings").classList.remove("hidden");
  $("fc-empty").classList.add("hidden");

  if (state.fcIndex >= deck.length) state.fcIndex = 0;
  if (state.fcIndex < 0) state.fcIndex = deck.length - 1;
  const word = deck[state.fcIndex];
  const dir = $("fc-direction").value;
  const showPy = $("fc-show-pinyin").checked;

  $("flashcard").classList.toggle("flipped", state.fcFlipped);
  $("fc-counter").textContent = `${state.fcIndex + 1} / ${deck.length}`;
  $("fc-progress-fill").style.width = `${Math.round(((state.fcIndex + 1) / deck.length) * 100)}%`;

  $("fc-front-lesson").textContent = `${word.lesson}${word.is_extended ? " • mở rộng" : ""}`;
  $("fc-fav-btn").textContent = word.is_favorite ? "★" : "☆";
  $("fc-fav-btn").style.color = word.is_favorite ? "var(--gold)" : "";

  const frontText = $("fc-front-text");
  const frontPy = $("fc-front-pinyin");
  if (dir === "zh-vi") {
    frontText.textContent = word.hanzi;
    frontText.classList.remove("vi-mode");
    frontPy.textContent = word.pinyin;
    frontPy.classList.toggle("hidden", !showPy || !word.pinyin);
  } else {
    frontText.textContent = word.meaning;
    frontText.classList.add("vi-mode");
    frontPy.classList.add("hidden");
  }

  $("fc-back-pos").textContent = word.pos || "từ vựng";
  $("fc-back-hanzi").textContent = word.hanzi;
  $("fc-back-pinyin").textContent = word.pinyin || "";
  $("fc-back-meaning").textContent = word.meaning;
  const extra = [word.notes, word.example].filter(Boolean).join(" • ");
  $("fc-back-notes").textContent = extra;
}

async function rateCurrentCard(rating) {
  const word = state.fcDeck[state.fcIndex];
  if (!word) return;
  const updated = await api(`/api/words/${word.id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rating }),
  });
  state.fcDeck[state.fcIndex] = updated;
  if (rating === 1) {
    // Re-queue card slightly later in session
    const moved = state.fcDeck.splice(state.fcIndex, 1)[0];
    const insertAt = Math.min(state.fcDeck.length, state.fcIndex + 2);
    state.fcDeck.splice(insertAt, 0, moved);
    toast("Sẽ nhắc lại từ này sớm!", "info");
  } else if ($("fc-scope").value === "due") {
    state.fcDeck.splice(state.fcIndex, 1);
  } else {
    state.fcIndex += 1;
  }
  state.fcFlipped = false;
  renderFlashcard();
  api("/api/stats").then((s) => {
    $("badge-due").textContent = s.due_today;
  });
}

async function toggleFavCurrent() {
  const word = state.fcDeck[state.fcIndex];
  if (!word) return;
  const updated = await api(`/api/words/${word.id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_favorite: !word.is_favorite }),
  });
  state.fcDeck[state.fcIndex] = updated;
  renderFlashcard();
}

// ── Quiz ─────────────────────────────────────────────────────────────────────
function shuffle(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

async function startQuiz(customWords = null) {
  const lesson = $("quiz-lesson").value || "all";
  const ext = $("quiz-extended").value || "all";
  const maxCount = parseInt($("quiz-count").value, 10) || 20;

  if (!state.allWordsForQuiz.length || !customWords) {
    state.allWordsForQuiz = await api("/api/words");
  }
  let pool = customWords || await api(`/api/words?${new URLSearchParams({ lesson, extended: ext }).toString()}`);
  if (pool.length < 4) {
    pool = state.allWordsForQuiz.slice();
  }
  state.quizList = shuffle(pool).slice(0, Math.min(maxCount, pool.length));
  state.quizIndex = 0;
  state.quizCorrect = 0;
  state.quizWrong = 0;
  state.quizWrongItems = [];
  $("quiz-result").classList.add("hidden");
  $("quiz-box").classList.remove("hidden");
  renderQuizQuestion();
}

function renderQuizQuestion() {
  if (state.quizIndex >= state.quizList.length) {
    $("quiz-box").classList.add("hidden");
    $("quiz-result").classList.remove("hidden");
    const total = state.quizList.length;
    const pct = total ? Math.round((state.quizCorrect / total) * 100) : 0;
    $("quiz-result-summary").textContent = `Bạn đúng ${state.quizCorrect} / ${total} câu (${pct}%).`;
    $("quiz-wrong-list").innerHTML = state.quizWrongItems.map((w) => `
      <div class="wrong-item">
        <div><span class="word-hanzi">${escapeHtml(w.hanzi)}</span> <span class="muted">${escapeHtml(w.pinyin)}</span></div>
        <strong>${escapeHtml(w.meaning)}</strong>
      </div>
    `).join("");
    $("quiz-retry-wrong-btn").classList.toggle("hidden", state.quizWrongItems.length === 0);
    return;
  }

  state.quizAnswered = false;
  const word = state.quizList[state.quizIndex];
  const mode = $("quiz-mode").value;

  $("quiz-progress").textContent = `Câu ${state.quizIndex + 1} / ${state.quizList.length}`;
  $("quiz-score").textContent = `Đúng: ${state.quizCorrect} • Sai: ${state.quizWrong}`;
  $("quiz-feedback").textContent = "";
  $("quiz-next-btn").classList.add("hidden");

  const qEl = $("quiz-question");
  const pyEl = $("quiz-pinyin");
  const labelEl = $("quiz-label");

  if (mode === "zh-vi") {
    labelEl.textContent = "Chọn nghĩa tiếng Việt đúng:";
    qEl.textContent = word.hanzi;
    qEl.classList.remove("vi-mode");
    pyEl.textContent = word.pinyin;
    pyEl.classList.remove("hidden");
  } else if (mode === "vi-zh") {
    labelEl.textContent = "Chọn Hán tự đúng cho nghĩa sau:";
    qEl.textContent = word.meaning;
    qEl.classList.add("vi-mode");
    pyEl.classList.add("hidden");
  } else if (mode === "audio-vi") {
    labelEl.textContent = "Nghe phát âm và chọn nghĩa đúng:";
    qEl.textContent = "🎧";
    qEl.classList.remove("vi-mode");
    pyEl.classList.add("hidden");
    speakChinese(word.hanzi);
  } else {
    labelEl.textContent = "Chọn Pinyin đúng của từ:";
    qEl.textContent = word.hanzi;
    qEl.classList.remove("vi-mode");
    pyEl.classList.add("hidden");
  }

  // Build 4 unique options
  const distractorsPool = state.allWordsForQuiz.filter((w) => {
    if (w.id === word.id) return false;
    if (mode === "zh-vi" || mode === "audio-vi") return w.meaning !== word.meaning;
    if (mode === "zh-py") return w.pinyin && w.pinyin !== word.pinyin;
    return w.hanzi !== word.hanzi;
  });
  const options = shuffle([word, ...shuffle(distractorsPool).slice(0, 3)]);

  $("quiz-options").innerHTML = options.map((opt) => {
    const label = mode === "vi-zh" ? opt.hanzi : mode === "zh-py" ? opt.pinyin : opt.meaning;
    const cls = mode === "vi-zh" ? "quiz-opt hanzi-opt" : "quiz-opt";
    return `<button class="${cls}" data-id="${opt.id}">${escapeHtml(label)}</button>`;
  }).join("");

  document.querySelectorAll(".quiz-opt").forEach((btn) => {
    btn.addEventListener("click", () => handleQuizAnswer(btn, word));
  });
}

async function handleQuizAnswer(btn, correctWord) {
  if (state.quizAnswered) return;
  state.quizAnswered = true;
  const chosenId = parseInt(btn.dataset.id, 10);
  const isCorrect = chosenId === correctWord.id;

  document.querySelectorAll(".quiz-opt").forEach((b) => {
    b.disabled = true;
    if (parseInt(b.dataset.id, 10) === correctWord.id) b.classList.add("correct");
  });

  if (isCorrect) {
    state.quizCorrect += 1;
    $("quiz-feedback").textContent = `✅ Chính xác! ${correctWord.hanzi} (${correctWord.pinyin}) = ${correctWord.meaning}`;
    $("quiz-feedback").style.color = "var(--jade)";
  } else {
    btn.classList.add("wrong");
    state.quizWrong += 1;
    state.quizWrongItems.push(correctWord);
    $("quiz-feedback").textContent = `❌ Chưa đúng! Đáp án: ${correctWord.hanzi} (${correctWord.pinyin}) = ${correctWord.meaning}`;
    $("quiz-feedback").style.color = "var(--danger)";
  }

  speakChinese(correctWord.hanzi);
  $("quiz-next-btn").classList.remove("hidden");

  // Record review in SM-2 silently
  api(`/api/words/${correctWord.id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rating: isCorrect ? 3 : 1 }),
  }).catch(() => {});
}

// ── Typing / Dictation ───────────────────────────────────────────────────────
async function startTyping() {
  const lesson = $("type-lesson").value || "all";
  const words = await api(`/api/words?${new URLSearchParams({ lesson }).toString()}`);
  state.typeList = shuffle(words.filter((w) => ($("type-mode").value === "pinyin" ? w.pinyin : w.hanzi)));
  state.typeIndex = 0;
  state.typeCorrect = 0;
  renderTyping();
}

function renderTyping() {
  if (!state.typeList.length) {
    $("type-question").textContent = "—";
    $("type-meaning-hint").textContent = "Không có từ phù hợp";
    return;
  }
  if (state.typeIndex >= state.typeList.length) {
    toast(`Hoàn thành! Đúng ${state.typeCorrect}/${state.typeList.length} từ.`, "success");
    state.typeIndex = 0;
    state.typeCorrect = 0;
  }
  state.typeAnswered = false;
  const word = state.typeList[state.typeIndex];
  const mode = $("type-mode").value;
  $("type-progress").textContent = `Từ ${state.typeIndex + 1} / ${state.typeList.length}`;
  $("type-score").textContent = `Đúng: ${state.typeCorrect}`;
  $("type-feedback").textContent = "";
  $("type-next-btn").classList.add("hidden");
  $("type-input").value = "";
  $("type-input").focus();

  if (mode === "pinyin") {
    $("type-label").textContent = "Gõ Pinyin (không cần dấu thanh):";
    $("type-question").textContent = word.hanzi;
    $("type-meaning-hint").textContent = word.meaning;
  } else {
    $("type-label").textContent = "Nghe phát âm & gõ đúng chữ Hán:";
    $("type-question").textContent = "🎧";
    $("type-meaning-hint").textContent = word.meaning;
    speakChinese(word.hanzi);
  }
}

function checkTyping(e) {
  e.preventDefault();
  const word = state.typeList[state.typeIndex];
  if (!word || state.typeAnswered) return;
  const mode = $("type-mode").value;
  const userAns = $("type-input").value.trim();
  if (!userAns) return;

  let isOk = false;
  if (mode === "pinyin") {
    const candidates = word.pinyin.split("/").map((p) => stripAccents(p));
    isOk = candidates.includes(stripAccents(userAns));
  } else {
    const candidates = word.hanzi.split("/").map((h) => h.trim());
    isOk = candidates.includes(userAns);
  }
  state.typeAnswered = true;
  if (isOk) {
    state.typeCorrect += 1;
    $("type-feedback").textContent = `✅ Tuyệt vời! ${word.hanzi} — ${word.pinyin} — ${word.meaning}`;
    $("type-feedback").style.color = "var(--jade)";
  } else {
    $("type-feedback").textContent = `❌ Đáp án đúng: ${word.hanzi} — ${word.pinyin} — ${word.meaning}`;
    $("type-feedback").style.color = "var(--danger)";
  }
  speakChinese(word.hanzi);
  $("type-next-btn").classList.remove("hidden");
  api(`/api/words/${word.id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rating: isOk ? 3 : 1 }),
  }).catch(() => {});
}

// ── Vocab Manager ────────────────────────────────────────────────────────────
async function loadVocabTable() {
  const params = new URLSearchParams({
    q: $("vocab-search").value.trim(),
    lesson: $("vocab-lesson").value || "all",
    status: $("vocab-status").value || "all",
    extended: $("vocab-extended").value || "all",
    favorites: $("vocab-fav-only").checked ? "1" : "0",
  });
  const words = await api(`/api/words?${params.toString()}`);
  state.vocabList = words;
  $("vocab-count").textContent = `Hiển thị ${words.length} từ vựng`;

  const statusBadge = {
    new: `<span class="pill">Mới</span>`,
    learning: `<span class="pill pill-gold">Đang học</span>`,
    mastered: `<span class="pill pill-jade">Đã thuộc</span>`,
  };

  $("vocab-tbody").innerHTML = words.map((w) => `
    <tr>
      <td><button class="icon-btn fav-toggle" data-id="${w.id}" data-fav="${w.is_favorite ? 1 : 0}" style="width:28px;height:28px;font-size:0.9rem;color:${w.is_favorite ? "var(--gold)" : ""}">${w.is_favorite ? "★" : "☆"}</button></td>
      <td><span class="word-hanzi">${escapeHtml(w.hanzi)}</span> ${w.is_extended ? '<span class="pill pill-blue" style="font-size:0.68rem">MR</span>' : ""}</td>
      <td>${escapeHtml(w.pinyin)}</td>
      <td class="muted">${escapeHtml(w.pos)}</td>
      <td>${escapeHtml(w.meaning)}${w.notes ? `<div class="muted small">${escapeHtml(w.notes)}</div>` : ""}</td>
      <td class="small muted">${escapeHtml(w.lesson)}</td>
      <td>${statusBadge[w.status] || statusBadge.new}</td>
      <td>
        <div class="row-actions">
          <button class="icon-btn speak-row" data-hanzi="${escapeHtml(w.hanzi)}" style="width:28px;height:28px" title="Nghe">🔊</button>
          <button class="icon-btn edit-row" data-id="${w.id}" style="width:28px;height:28px" title="Sửa">✏️</button>
          <button class="icon-btn del-row" data-id="${w.id}" style="width:28px;height:28px" title="Xóa">🗑️</button>
        </div>
      </td>
    </tr>
  `).join("");

  document.querySelectorAll(".speak-row").forEach((b) => b.addEventListener("click", () => speakChinese(b.dataset.hanzi)));
  document.querySelectorAll(".fav-toggle").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/words/${b.dataset.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_favorite: b.dataset.fav !== "1" }),
    });
    loadVocabTable();
  }));
  document.querySelectorAll(".edit-row").forEach((b) => b.addEventListener("click", () => {
    const w = state.vocabList.find((x) => x.id === parseInt(b.dataset.id, 10));
    if (w) openWordModal(w);
  }));
  document.querySelectorAll(".del-row").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Xóa từ này khỏi kho từ vựng?")) return;
    await api(`/api/words/${b.dataset.id}`, { method: "DELETE" });
    toast("Đã xóa từ vựng.", "success");
    loadVocabTable();
    refreshLessons();
  }));
}

function openWordModal(word = null) {
  $("modal-title").textContent = word ? "Chỉnh sửa từ vựng" : "Thêm từ mới";
  $("wf-id").value = word ? word.id : "";
  $("wf-hanzi").value = word ? word.hanzi : "";
  $("wf-pinyin").value = word ? word.pinyin : "";
  $("wf-pos").value = word ? word.pos : "";
  $("wf-lesson").value = word ? word.lesson : ($("vocab-lesson").value !== "all" ? $("vocab-lesson").value : "Từ mới tự thêm");
  $("wf-meaning").value = word ? word.meaning : "";
  $("wf-notes").value = word ? word.notes : "";
  $("wf-extended").checked = word ? !!word.is_extended : false;
  $("word-modal").classList.remove("hidden");
  $("wf-hanzi").focus();
}

function closeWordModal() {
  $("word-modal").classList.add("hidden");
}

async function submitWordForm(e) {
  e.preventDefault();
  const id = $("wf-id").value;
  const payload = {
    hanzi: $("wf-hanzi").value.trim(),
    pinyin: $("wf-pinyin").value.trim(),
    pos: $("wf-pos").value.trim(),
    lesson: $("wf-lesson").value.trim() || "Từ mới tự thêm",
    meaning: $("wf-meaning").value.trim(),
    notes: $("wf-notes").value.trim(),
    is_extended: $("wf-extended").checked,
  };
  if (id) {
    await api(`/api/words/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    toast("Đã cập nhật từ vựng!", "success");
  } else {
    await api("/api/words", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    toast("Đã thêm từ mới!", "success");
  }
  closeWordModal();
  await refreshLessons();
  loadVocabTable();
}

// ── Phrases & Grammar ────────────────────────────────────────────────────────
async function loadReference() {
  const q = $("phrase-search").value.trim();
  const [phrases, grammar] = await Promise.all([
    api(`/api/phrases?q=${encodeURIComponent(q)}`),
    api("/api/grammar"),
  ]);

  $("phrases-grid").innerHTML = phrases.map((p) => `
    <div class="ref-card">
      <div class="ref-card-head">
        <span class="pill pill-gold">${escapeHtml(p.category)}</span>
        <button class="icon-btn speak-phrase" data-hanzi="${escapeHtml(p.hanzi)}" style="width:28px;height:28px">🔊</button>
      </div>
      <div class="ref-hanzi">${escapeHtml(p.hanzi)}</div>
      <div class="ref-pinyin">${escapeHtml(p.pinyin)}</div>
      <div>${escapeHtml(p.meaning)}</div>
    </div>
  `).join("");
  document.querySelectorAll(".speak-phrase").forEach((b) => b.addEventListener("click", () => speakChinese(b.dataset.hanzi)));

  $("patterns-list").innerHTML = grammar.filter((g) => g.item_type === "pattern").map((g) => `
    <div class="grammar-card">
      <h3>${escapeHtml(g.title)}</h3>
      ${g.pattern ? `<div class="grammar-pattern">${escapeHtml(g.pattern)}</div>` : ""}
      <div>${escapeHtml(g.content)}</div>
    </div>
  `).join("");

  $("grammar-list").innerHTML = grammar.filter((g) => g.item_type === "grammar").map((g) => `
    <div class="grammar-card">
      <h3>${escapeHtml(g.title)}</h3>
      <div>${escapeHtml(g.content)}</div>
    </div>
  `).join("");
}

// ── Import Studio ────────────────────────────────────────────────────────────
async function loadImportFolder() {
  const data = await api("/api/import/folder");
  $("import-folder-path").textContent = data.folder;
  const listEl = $("folder-files-list");
  if (!data.files.length) {
    listEl.innerHTML = `<div class="muted small">Thư mục hiện chưa có file từ mới nào.</div>`;
    return;
  }
  listEl.innerHTML = data.files.map((f) => `
    <div class="folder-file-item">
      <span>📄 ${escapeHtml(f.name)}</span>
      <span class="pill ${f.already_imported ? "pill-jade" : "pill-gold"}">${f.already_imported ? "Đã nhập" : "Chưa nhập"}</span>
    </div>
  `).join("");
}

async function scanImportFolder() {
  toast("Đang quét thư mục import_folder...", "info");
  try {
    const res = await api("/api/import/folder/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dedup_mode: $("import-dedup-mode").value }),
    });
    if (res.total_added > 0) {
      toast(`🎉 Đã cập nhật thêm ${res.total_added} từ mới (bỏ qua ${res.total_skipped} từ trùng)!`, "success");
    } else {
      toast("Không có từ mới nào cần thêm từ thư mục.", "info");
    }
    await Promise.all([loadImportFolder(), refreshDashboard()]);
  } catch (err) {
    toast(err.message, "error");
  }
}

function handlePickedFile(file) {
  state.selectedFile = file;
  const dz = $("dropzone");
  dz.querySelector("h3").textContent = `📄 ${file.name}`;
  dz.querySelector("p").textContent = `${(file.size / 1024).toFixed(1)} KB — Bấm "Phân tích & Xem trước"`;
  $("btn-parse-file").disabled = false;
}

async function parseSelectedFile() {
  if (!state.selectedFile) return;
  const fd = new FormData();
  fd.append("file", state.selectedFile);
  fd.append("default_lesson", $("import-lesson-name").value.trim());
  fd.append("dedup_mode", $("import-dedup-mode").value);
  fd.append("use_ai", $("import-use-ai").checked ? "1" : "0");

  $("btn-parse-file").disabled = true;
  $("btn-parse-file").textContent = "Đang phân tích...";
  try {
    const parsed = await api("/api/import/preview", { method: "POST", body: fd });
    showPreview(parsed);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    $("btn-parse-file").disabled = false;
    $("btn-parse-file").textContent = "Phân tích & Xem trước";
  }
}

async function parsePastedText() {
  const text = $("paste-input").value.trim();
  if (!text) return toast("Hãy dán danh sách từ mới trước.", "error");
  try {
    const parsed = await api("/api/import/preview-text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        default_lesson: $("import-lesson-name").value.trim() || "Từ mới tự dán",
        dedup_mode: $("import-dedup-mode").value,
        use_ai: $("import-use-ai").checked,
      }),
    });
    showPreview(parsed);
  } catch (err) {
    toast(err.message, "error");
  }
}

function showPreview(parsed) {
  state.previewPayload = parsed;
  $("import-preview-panel").classList.remove("hidden");
  $("preview-summary").textContent =
    `File "${parsed.filename}": phát hiện ${parsed.words.length} từ (${parsed.new_count} từ mới, ${parsed.dup_count} từ trùng)` +
    (parsed.phrases?.length ? ` và ${parsed.phrases.length} cụm từ.` : ".");
  $("preview-tbody").innerHTML = parsed.words.map((w, i) => `
    <tr class="${w.is_duplicate ? "dup-row" : ""}">
      <td><input type="checkbox" class="preview-chk" data-idx="${i}" ${w.is_duplicate ? "" : "checked"} /></td>
      <td class="word-hanzi">${escapeHtml(w.hanzi)}</td>
      <td>${escapeHtml(w.pinyin)}</td>
      <td class="muted">${escapeHtml(w.pos)}</td>
      <td>${escapeHtml(w.meaning)}</td>
      <td class="small">${escapeHtml(w.lesson)}</td>
      <td>${w.is_duplicate ? '<span class="pill">Đã có</span>' : '<span class="pill pill-jade">Mới</span>'}</td>
    </tr>
  `).join("");
  $("import-preview-panel").scrollIntoView({ behavior: "smooth" });
}

async function commitPreviewImport() {
  if (!state.previewPayload) return;
  const chosenWords = [];
  document.querySelectorAll(".preview-chk").forEach((chk) => {
    if (chk.checked) chosenWords.push(state.previewPayload.words[parseInt(chk.dataset.idx, 10)]);
  });
  try {
    const res = await api("/api/import/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        words: chosenWords,
        phrases: state.previewPayload.phrases || [],
        filename: state.previewPayload.filename,
        file_hash: state.previewPayload.file_hash,
        dedup_mode: $("import-dedup-mode").value,
        default_lesson: $("import-lesson-name").value.trim(),
      }),
    });
    toast(`✅ Đã thêm ${res.added_words} từ mới & ${res.added_phrases} cụm từ!`, "success");
    $("import-preview-panel").classList.add("hidden");
    $("paste-input").value = "";
    state.previewPayload = null;
    await refreshDashboard();
  } catch (err) {
    toast(err.message, "error");
  }
}

// ── Init & Event Wiring ──────────────────────────────────────────────────────
function initTheme() {
  const saved = localStorage.getItem("cvs-theme");
  if (saved === "dark") {
    document.body.classList.add("dark");
    $("btn-theme").textContent = "☀️ Chế độ sáng";
  }
  $("btn-theme").addEventListener("click", () => {
    const isDark = document.body.classList.toggle("dark");
    localStorage.setItem("cvs-theme", isDark ? "dark" : "light");
    $("btn-theme").textContent = isDark ? "☀️ Chế độ sáng" : "🌙 Chế độ tối";
  });
}

function wireEvents() {
  // Navigation
  document.querySelectorAll(".nav-item").forEach((btn) =>
    btn.addEventListener("click", () => switchView(btn.dataset.view))
  );
  document.querySelectorAll("[data-goto]").forEach((el) =>
    el.addEventListener("click", () => switchView(el.dataset.goto))
  );

  $("quick-scan-btn").addEventListener("click", scanImportFolder);

  // Flashcards
  ["fc-lesson", "fc-scope", "fc-extended"].forEach((id) => $(id).addEventListener("change", loadFlashcards));
  ["fc-direction", "fc-show-pinyin"].forEach((id) => $(id).addEventListener("change", renderFlashcard));
  $("fc-shuffle").addEventListener("click", () => {
    state.fcDeck = shuffle(state.fcDeck);
    state.fcIndex = 0;
    state.fcFlipped = false;
    renderFlashcard();
  });
  $("fc-load-all-btn").addEventListener("click", () => {
    $("fc-scope").value = "all";
    loadFlashcards();
  });
  $("flashcard").addEventListener("click", (e) => {
    if (e.target.closest("button")) return;
    state.fcFlipped = !state.fcFlipped;
    $("flashcard").classList.toggle("flipped", state.fcFlipped);
  });
  $("fc-flip").addEventListener("click", () => {
    state.fcFlipped = !state.fcFlipped;
    $("flashcard").classList.toggle("flipped", state.fcFlipped);
  });
  $("fc-prev").addEventListener("click", () => {
    state.fcIndex -= 1;
    state.fcFlipped = false;
    renderFlashcard();
  });
  $("fc-next").addEventListener("click", () => {
    state.fcIndex += 1;
    state.fcFlipped = false;
    renderFlashcard();
  });
  $("fc-audio-btn").addEventListener("click", () => state.fcDeck[state.fcIndex] && speakChinese(state.fcDeck[state.fcIndex].hanzi));
  $("fc-audio-btn-back").addEventListener("click", () => state.fcDeck[state.fcIndex] && speakChinese(state.fcDeck[state.fcIndex].hanzi));
  $("fc-fav-btn").addEventListener("click", toggleFavCurrent);
  document.querySelectorAll(".rate-btn").forEach((b) =>
    b.addEventListener("click", () => rateCurrentCard(parseInt(b.dataset.rating, 10)))
  );

  // Keyboard shortcuts for flashcards
  document.addEventListener("keydown", (e) => {
    if (state.view !== "flashcards" || e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
    if (e.code === "Space") {
      e.preventDefault();
      state.fcFlipped = !state.fcFlipped;
      $("flashcard").classList.toggle("flipped", state.fcFlipped);
    } else if (["1", "2", "3", "4"].includes(e.key)) {
      rateCurrentCard(parseInt(e.key, 10));
    } else if (e.key.toLowerCase() === "a") {
      state.fcDeck[state.fcIndex] && speakChinese(state.fcDeck[state.fcIndex].hanzi);
    } else if (e.key === "ArrowRight") {
      state.fcIndex += 1;
      state.fcFlipped = false;
      renderFlashcard();
    } else if (e.key === "ArrowLeft") {
      state.fcIndex -= 1;
      state.fcFlipped = false;
      renderFlashcard();
    }
  });

  // Quiz
  $("quiz-start-btn").addEventListener("click", () => startQuiz());
  $("quiz-mode").addEventListener("change", () => startQuiz());
  $("quiz-audio-btn").addEventListener("click", () => state.quizList[state.quizIndex] && speakChinese(state.quizList[state.quizIndex].hanzi));
  $("quiz-next-btn").addEventListener("click", () => {
    state.quizIndex += 1;
    renderQuizQuestion();
  });
  $("quiz-restart-btn").addEventListener("click", () => startQuiz());
  $("quiz-retry-wrong-btn").addEventListener("click", () => startQuiz(state.quizWrongItems));

  // Typing
  $("type-start-btn").addEventListener("click", startTyping);
  $("type-mode").addEventListener("change", startTyping);
  $("type-form").addEventListener("submit", checkTyping);
  $("type-audio-btn").addEventListener("click", () => state.typeList[state.typeIndex] && speakChinese(state.typeList[state.typeIndex].hanzi));
  $("type-skip-btn").addEventListener("click", () => {
    const w = state.typeList[state.typeIndex];
    if (!w) return;
    state.typeAnswered = true;
    $("type-feedback").textContent = `Đáp án: ${w.hanzi} — ${w.pinyin} — ${w.meaning}`;
    $("type-feedback").style.color = "var(--gold)";
    $("type-next-btn").classList.remove("hidden");
  });
  $("type-next-btn").addEventListener("click", () => {
    state.typeIndex += 1;
    renderTyping();
  });

  // Vocab table
  let searchTimer;
  $("vocab-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadVocabTable, 220);
  });
  ["vocab-lesson", "vocab-status", "vocab-extended", "vocab-fav-only"].forEach((id) =>
    $(id).addEventListener("change", loadVocabTable)
  );
  $("btn-add-word").addEventListener("click", () => openWordModal());
  $("modal-close").addEventListener("click", closeWordModal);
  $("modal-cancel").addEventListener("click", closeWordModal);
  $("word-form").addEventListener("submit", submitWordForm);
  $("btn-reset-progress").addEventListener("click", async () => {
    const lesson = $("vocab-lesson").value || "all";
    if (!confirm(`Đặt lại tiến độ học cho "${lesson === "all" ? "TẤT CẢ bài học" : lesson}"?`)) return;
    await api("/api/progress/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lesson }),
    });
    toast("Đã đặt lại tiến độ học.", "success");
    loadVocabTable();
    refreshDashboard();
  });

  // Reference tabs
  document.querySelectorAll(".tab-btn").forEach((b) =>
    b.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((x) => x.classList.remove("active"));
      document.querySelectorAll(".subtab-pane").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      $(`subtab-${b.dataset.subtab}`).classList.add("active");
    })
  );
  $("phrase-search").addEventListener("input", loadReference);

  // Import dropzone
  const dz = $("dropzone");
  const fileInput = $("import-file-input");
  dz.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => fileInput.files[0] && handlePickedFile(fileInput.files[0]));
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files[0]) handlePickedFile(e.dataTransfer.files[0]);
  });
  $("btn-parse-file").addEventListener("click", parseSelectedFile);
  $("btn-parse-paste").addEventListener("click", parsePastedText);
  $("btn-scan-folder").addEventListener("click", scanImportFolder);
  $("btn-commit-import").addEventListener("click", commitPreviewImport);
  $("btn-cancel-preview").addEventListener("click", () => $("import-preview-panel").classList.add("hidden"));
  $("preview-check-all").addEventListener("change", (e) => {
    document.querySelectorAll(".preview-chk").forEach((c) => { c.checked = e.target.checked; });
  });
  const checkUpdate = async () => {
    if (typeof window.__CHECK_APP_UPDATE__ === "function") {
      await window.__CHECK_APP_UPDATE__(true);
      return;
    }
    try {
      const info = await api("/api/version");
      toast(`Bạn đang dùng bản v${info.version} (máy chủ cục bộ).`, "info");
    } catch {
      toast("Không kiểm tra được phiên bản.", "error");
    }
  };
  $("btn-check-update")?.addEventListener("click", checkUpdate);
  $("topbar-update-btn")?.addEventListener("click", checkUpdate);
  $("btn-dismiss-update")?.addEventListener("click", () => $("update-banner")?.classList.add("hidden"));
  $("btn-apply-update")?.addEventListener("click", () => {
    if (typeof window.__APPLY_APP_UPDATE__ === "function") {
      window.__APPLY_APP_UPDATE__();
    }
  });
}

(async function boot() {
  initTheme();
  wireEvents();
  await refreshDashboard();
})();
