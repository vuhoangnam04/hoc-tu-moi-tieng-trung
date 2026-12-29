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
  // AI Reflex
  aiCurrentPrompt: null,
  aiTargetWords: [],
  aiHistory: [],
  // Pronunciation Trainer
  pronTarget: "你好，我很高兴认识你！",
  pronMeta: { pinyin: "nǐ hǎo, wǒ hěn gāoxìng rènshi nǐ!", meaning: "Xin chào, tôi rất vui được làm quen với bạn!" },
  pronLastResult: null,
  pronHistory: [],
  // Cached words dictionary for pinyin lookup
  wordDictMap: new Map(),
};

const POS_CATEGORIES = [
  "danh từ", "động từ", "động-tân", "tính từ", "đại từ", "phó từ", "trợ từ", "trợ đt",
  "lượng từ", "giới từ", "liên từ", "số từ", "phương vị", "thán từ", "hậu tố", "tên riêng",
  "cụm danh từ", "cụm động từ", "cụm tính từ", "cụm từ",
];

const VIEW_META = {
  dashboard: ["Tổng quan học tập", "Tiến độ từ vựng tiếng Trung & bài học của bạn"],
  flashcards: ["Flashcard SM-2", "Lặp lại ngắt quãng giúp ghi nhớ sâu và lâu quên"],
  quiz: ["Trắc nghiệm nhanh", "Kiểm tra phản xạ Hán tự, nghe & nghĩa Việt (không hiện pinyin gợi ý)"],
  typing: ["Luyện nghe & Gõ", "Gõ Pinyin (không cần dấu thanh) hoặc chữ Hán"],
  ai_reflex: ["Luyện phản xạ với AI", "AI đặt câu/hỏi — bạn trả lời bằng giọng nói tiếng Trung"],
  pronunciation: ["Luyện phát âm & Chấm điểm", "Nghe mẫu, đọc lại qua mic và chỉ rõ chữ đọc sai"],
  vocab: ["Kho từ vựng", "Tìm kiếm, lọc theo loại từ/nhóm, chỉnh sửa & xuất dữ liệu"],
  phrases: ["Cụm từ & Ngữ pháp", "Tổng hợp cụm danh từ, cụm động từ, mẫu câu hỏi & ngữ pháp"],
  import: ["Nhập file từ mới", "Thả file PDF, Excel, Word, CSV, TXT, JSON — tự phân loại & lọc trùng"],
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
function speakChinese(text, rate = 0.9) {
  const clean = String(text || "").replace(/[（(][^）)]*[）)]/g, "").split("/")[0].trim();
  if (!clean) return;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }
  if (rate < 0.8 && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(clean);
    utter.lang = "zh-CN";
    utter.rate = rate;
    window.speechSynthesis.speak(utter);
    return;
  }
  const url = `/api/tts?text=${encodeURIComponent(clean)}`;
  const audio = new Audio(url);
  currentAudio = audio;
  audio.play().catch(() => {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = "zh-CN";
      utter.rate = rate;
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
  if (viewName === "ai_reflex") {
    initAIReflexView();
  }
  if (viewName === "pronunciation") {
    if (opts.text) setPronTarget(opts.text, opts.pinyin || "", opts.meaning || "");
    else renderPronDisplay();
  }
  if (viewName === "vocab") loadVocabTable();
  if (viewName === "phrases") loadReference();
  if (viewName === "import") loadImportFolder();
}

// ── Lesson Selectors ─────────────────────────────────────────────────────────
async function refreshLessons() {
  state.lessons = await api("/api/lessons");
  const ids = ["fc-lesson", "quiz-lesson", "type-lesson", "vocab-lesson", "ai-lesson", "pron-lesson"];
  ids.forEach((id) => {
    const sel = $(id);
    if (!sel) return;
    const prev = sel.value || "all";
    sel.innerHTML = `<option value="all">Tất cả bài học (${state.lessons.reduce((s, l) => s + l.total, 0)} từ)</option>` +
      state.lessons
        .map((l) => `<option value="${escapeHtml(l.lesson)}">${escapeHtml(l.lesson)} (${l.total})</option>`)
        .join("");
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  });
  await refreshPosDropdown();
}

async function refreshPosDropdown() {
  const posSel = $("vocab-pos");
  if (!posSel) return;
  const allWords = await api("/api/words");
  state.allWordsForQuiz = allWords;
  state.wordDictMap = new Map();
  const counts = {};
  allWords.forEach((w) => {
    const p = (w.pos || "").trim();
    if (p) counts[p] = (counts[p] || 0) + 1;
    const hz = (w.hanzi || "").split("/")[0].trim();
    if (hz && !state.wordDictMap.has(hz)) state.wordDictMap.set(hz, w);
  });
  const prev = posSel.value || "all";
  const sorted = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  posSel.innerHTML = `<option value="all">Tất cả loại từ / nhóm (${allWords.length})</option>` +
    sorted.map(([p, c]) => `<option value="${escapeHtml(p)}">${escapeHtml(p)} (${c})</option>`).join("");
  if ([...posSel.options].some((o) => o.value === prev)) posSel.value = prev;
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
  const labelEl = $("quiz-label");

  if (mode === "zh-vi") {
    labelEl.textContent = "Chọn nghĩa tiếng Việt đúng:";
    qEl.textContent = word.hanzi;
    qEl.classList.remove("vi-mode");
  } else if (mode === "vi-zh") {
    labelEl.textContent = "Chọn Hán tự đúng cho nghĩa sau:";
    qEl.textContent = word.meaning;
    qEl.classList.add("vi-mode");
  } else if (mode === "audio-vi") {
    labelEl.textContent = "Nghe phát âm và chọn nghĩa đúng:";
    qEl.textContent = "🎧";
    qEl.classList.remove("vi-mode");
    speakChinese(word.hanzi);
  } else {
    labelEl.textContent = "Chọn Pinyin đúng của từ:";
    qEl.textContent = word.hanzi;
    qEl.classList.remove("vi-mode");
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
    pos: ($("vocab-pos") && $("vocab-pos").value) || "all",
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
      <td><span class="pill">${escapeHtml(w.pos || "danh từ")}</span></td>
      <td>${escapeHtml(w.meaning)}${w.notes ? `<div class="muted small">${escapeHtml(w.notes)}</div>` : ""}</td>
      <td class="small muted">${escapeHtml(w.lesson)}</td>
      <td>${statusBadge[w.status] || statusBadge.new}</td>
      <td>
        <div class="row-actions">
          <button class="icon-btn speak-row" data-hanzi="${escapeHtml(w.hanzi)}" style="width:28px;height:28px" title="Nghe">🔊</button>
          <button class="icon-btn pron-row" data-hanzi="${escapeHtml(w.hanzi)}" data-pinyin="${escapeHtml(w.pinyin)}" data-meaning="${escapeHtml(w.meaning)}" style="width:28px;height:28px" title="Luyện phát âm">🎤</button>
          <button class="icon-btn edit-row" data-id="${w.id}" style="width:28px;height:28px" title="Sửa">✏️</button>
          <button class="icon-btn del-row" data-id="${w.id}" style="width:28px;height:28px" title="Xóa">🗑️</button>
        </div>
      </td>
    </tr>
  `).join("");

  document.querySelectorAll(".speak-row").forEach((b) => b.addEventListener("click", () => speakChinese(b.dataset.hanzi)));
  document.querySelectorAll(".pron-row").forEach((b) => b.addEventListener("click", () => {
    switchView("pronunciation", { text: b.dataset.hanzi, pinyin: b.dataset.pinyin, meaning: b.dataset.meaning });
  }));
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
  const catSel = $("phrase-category");
  const selectedCat = (catSel && catSel.value) || "all";
  const [allPhrases, grammar] = await Promise.all([
    api(`/api/phrases?q=${encodeURIComponent(q)}`),
    api("/api/grammar"),
  ]);

  if (catSel) {
    const cats = [...new Set(allPhrases.map((p) => p.category).filter(Boolean))];
    catSel.innerHTML = `<option value="all">Tất cả nhóm cụm từ (${allPhrases.length})</option>` +
      cats.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    if ([...catSel.options].some((o) => o.value === selectedCat)) catSel.value = selectedCat;
  }
  const activeCat = (catSel && catSel.value) || "all";
  const phrases = activeCat === "all" ? allPhrases : allPhrases.filter((p) => p.category === activeCat);

  $("phrases-grid").innerHTML = phrases.map((p) => `
    <div class="ref-card">
      <div class="ref-card-head">
        <span class="pill pill-gold">${escapeHtml(p.category)}</span>
        <div class="row-actions">
          <button class="icon-btn speak-phrase" data-hanzi="${escapeHtml(p.hanzi)}" style="width:28px;height:28px" title="Nghe">🔊</button>
          <button class="icon-btn pron-phrase" data-hanzi="${escapeHtml(p.hanzi)}" data-pinyin="${escapeHtml(p.pinyin)}" data-meaning="${escapeHtml(p.meaning)}" style="width:28px;height:28px" title="Luyện phát âm">🎤</button>
        </div>
      </div>
      <div class="ref-hanzi">${escapeHtml(p.hanzi)}</div>
      <div class="ref-pinyin">${escapeHtml(p.pinyin)}</div>
      <div>${escapeHtml(p.meaning)}</div>
    </div>
  `).join("");
  document.querySelectorAll(".speak-phrase").forEach((b) => b.addEventListener("click", () => speakChinese(b.dataset.hanzi)));
  document.querySelectorAll(".pron-phrase").forEach((b) => b.addEventListener("click", () => {
    switchView("pronunciation", { text: b.dataset.hanzi, pinyin: b.dataset.pinyin, meaning: b.dataset.meaning });
  }));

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
  $("btn-parse-file").textContent = "Đang phân loại...";
  try {
    const parsed = await api("/api/import/preview", { method: "POST", body: fd });
    showPreview(parsed);
    if ($("import-auto-commit")?.checked) {
      await commitPreviewImport();
    }
  } catch (err) {
    toast(err.message, "error");
  } finally {
    $("btn-parse-file").disabled = false;
    $("btn-parse-file").textContent = "Phân tích & Phân loại";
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
    if ($("import-auto-commit")?.checked) {
      await commitPreviewImport();
    }
  } catch (err) {
    toast(err.message, "error");
  }
}

function renderPreviewTables() {
  const parsed = state.previewPayload;
  if (!parsed) return;
  const words = parsed.words || [];
  const phrases = parsed.phrases || [];
  const grammar = parsed.grammar || [];

  const newW = words.filter((w) => !w.is_duplicate).length;
  const dupW = words.length - newW;
  $("preview-summary").textContent =
    `File "${parsed.filename}" đã tự phân loại: ${words.length} từ vựng (${newW} mới, ${dupW} trùng) • ${phrases.length} cụm từ • ${grammar.length} mẫu câu / ngữ pháp.`;

  if ($("ptab-btn-words")) $("ptab-btn-words").textContent = `📚 Kho từ vựng (${words.length})`;
  if ($("ptab-btn-phrases")) $("ptab-btn-phrases").textContent = `💬 Cụm từ thông dụng (${phrases.length})`;
  if ($("ptab-btn-grammar")) $("ptab-btn-grammar").textContent = `📖 Mẫu câu & Ngữ pháp (${grammar.length})`;

  const summaryEl = $("preview-pos-summary");
  if (summaryEl) {
    const counts = {};
    words.forEach((w) => {
      const p = (w.pos || "danh từ").trim();
      counts[p] = (counts[p] || 0) + 1;
    });
    const extraBadges = [];
    if (phrases.length) extraBadges.push(`<span class="pill pill-gold">→ Cụm từ: ${phrases.length}</span>`);
    if (grammar.length) extraBadges.push(`<span class="pill pill-crimson">→ Mẫu câu & Ngữ pháp: ${grammar.length}</span>`);
    summaryEl.innerHTML = extraBadges.join("") + Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => `<span class="pill ${k.startsWith("cụm") ? "pill-gold" : "pill-blue"}">${escapeHtml(k)}: ${v}</span>`)
      .join("");
  }

  // Tab 1: Words
  $("preview-tbody").innerHTML = words.map((w, i) => {
    const curPos = (w.pos || "danh từ").trim();
    const opts = POS_CATEGORIES.includes(curPos) ? POS_CATEGORIES : [curPos, ...POS_CATEGORIES];
    const selectHtml = `<select class="pos-select-inline preview-pos" data-idx="${i}">` +
      opts.map((p) => `<option value="${escapeHtml(p)}" ${p === curPos ? "selected" : ""}>${escapeHtml(p)}</option>`).join("") +
      `</select>`;
    return `
      <tr class="${w.is_duplicate ? "dup-row" : ""}">
        <td><input type="checkbox" class="preview-chk" data-idx="${i}" ${w.is_duplicate ? "" : "checked"} /></td>
        <td class="word-hanzi">${escapeHtml(w.hanzi)}</td>
        <td>${escapeHtml(w.pinyin)}</td>
        <td>${selectHtml}</td>
        <td>${escapeHtml(w.meaning)}</td>
        <td class="small">${escapeHtml(w.lesson)}</td>
        <td>${w.is_duplicate ? '<span class="pill">Đã có</span>' : '<span class="pill pill-jade">Mới</span>'}</td>
        <td><button type="button" class="btn-ghost btn-sm move-to-phrase" data-idx="${i}" title="Chuyển sang mục Cụm từ">→ Cụm từ</button></td>
      </tr>
    `;
  }).join("") || `<tr><td colspan="8" class="muted" style="text-align:center;padding:18px">Không có từ đơn nào.</td></tr>`;

  document.querySelectorAll(".preview-pos").forEach((sel) => {
    sel.addEventListener("change", () => {
      const idx = parseInt(sel.dataset.idx, 10);
      if (words[idx]) words[idx].pos = sel.value;
    });
  });
  document.querySelectorAll(".move-to-phrase").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.idx, 10);
      const [item] = words.splice(idx, 1);
      if (item) {
        phrases.push({ category: item.lesson || "Cụm từ bổ sung", hanzi: item.hanzi, pinyin: item.pinyin || "", meaning: item.meaning });
        parsed.words = words; parsed.phrases = phrases;
        renderPreviewTables();
      }
    });
  });

  // Tab 2: Phrases
  if ($("preview-ph-tbody")) {
    $("preview-ph-tbody").innerHTML = phrases.map((p, i) => `
      <tr>
        <td><input type="checkbox" class="preview-ph-chk" data-idx="${i}" checked /></td>
        <td class="word-hanzi">${escapeHtml(p.hanzi)}</td>
        <td>${escapeHtml(p.pinyin || "")}</td>
        <td><input type="text" class="pos-select-inline preview-ph-cat" data-idx="${i}" value="${escapeHtml(p.category || "Cụm từ bổ sung")}" style="width:155px" /></td>
        <td>${escapeHtml(p.meaning)}</td>
        <td><button type="button" class="btn-ghost btn-sm move-to-word" data-idx="${i}" title="Chuyển sang Kho từ vựng">→ Từ vựng</button></td>
      </tr>
    `).join("") || `<tr><td colspan="6" class="muted" style="text-align:center;padding:18px">Không có cụm từ nào được phát hiện.</td></tr>`;
    document.querySelectorAll(".preview-ph-cat").forEach((inp) => {
      inp.addEventListener("change", () => {
        const idx = parseInt(inp.dataset.idx, 10);
        if (phrases[idx]) phrases[idx].category = inp.value.trim() || "Cụm từ bổ sung";
      });
    });
    document.querySelectorAll(".move-to-word").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.dataset.idx, 10);
        const [item] = phrases.splice(idx, 1);
        if (item) {
          words.push({ hanzi: item.hanzi, pinyin: item.pinyin || "", pos: "cụm từ", meaning: item.meaning, lesson: item.category || "Từ mới", is_duplicate: false });
          parsed.words = words; parsed.phrases = phrases;
          renderPreviewTables();
        }
      });
    });
  }

  // Tab 3: Patterns & Grammar
  if ($("preview-gr-tbody")) {
    $("preview-gr-tbody").innerHTML = grammar.map((g, i) => `
      <tr>
        <td><input type="checkbox" class="preview-gr-chk" data-idx="${i}" checked /></td>
        <td>
          <select class="pos-select-inline preview-gr-type" data-idx="${i}">
            <option value="pattern" ${g.item_type === "pattern" ? "selected" : ""}>Mẫu câu hỏi</option>
            <option value="grammar" ${g.item_type !== "pattern" ? "selected" : ""}>Ngữ pháp / Từ phụ</option>
          </select>
        </td>
        <td><strong>${escapeHtml(g.title)}</strong></td>
        <td class="small">${escapeHtml(g.content)}</td>
      </tr>
    `).join("") || `<tr><td colspan="4" class="muted" style="text-align:center;padding:18px">Không có mẫu câu hỏi hoặc ngữ pháp nào trong file này.</td></tr>`;
    document.querySelectorAll(".preview-gr-type").forEach((sel) => {
      sel.addEventListener("change", () => {
        const idx = parseInt(sel.dataset.idx, 10);
        if (grammar[idx]) grammar[idx].item_type = sel.value;
      });
    });
  }
}

function showPreview(parsed) {
  state.previewPayload = {
    ...parsed,
    words: (parsed.words || []).slice(),
    phrases: (parsed.phrases || []).slice(),
    grammar: (parsed.grammar || []).slice(),
  };
  $("import-preview-panel").classList.remove("hidden");
  renderPreviewTables();
  // Activate first non-empty destination tab
  const firstTab = state.previewPayload.words.length ? "words" : state.previewPayload.phrases.length ? "phrases" : "grammar";
  document.querySelectorAll("[data-ptab]").forEach((b) => b.classList.toggle("active", b.dataset.ptab === firstTab));
  ["words", "phrases", "grammar"].forEach((t) => $(`ptab-${t}`)?.classList.toggle("active", t === firstTab));
  $("import-preview-panel").scrollIntoView({ behavior: "smooth" });
}

async function commitPreviewImport() {
  if (!state.previewPayload) return;
  const chosenWords = [];
  document.querySelectorAll(".preview-chk").forEach((chk) => {
    if (chk.checked) chosenWords.push(state.previewPayload.words[parseInt(chk.dataset.idx, 10)]);
  });
  const chosenPhrases = [];
  const phChks = document.querySelectorAll(".preview-ph-chk");
  if (phChks.length) {
    phChks.forEach((chk) => {
      if (chk.checked) chosenPhrases.push(state.previewPayload.phrases[parseInt(chk.dataset.idx, 10)]);
    });
  } else {
    chosenPhrases.push(...(state.previewPayload.phrases || []));
  }
  const chosenGrammar = [];
  const grChks = document.querySelectorAll(".preview-gr-chk");
  if (grChks.length) {
    grChks.forEach((chk) => {
      if (chk.checked) chosenGrammar.push(state.previewPayload.grammar[parseInt(chk.dataset.idx, 10)]);
    });
  } else {
    chosenGrammar.push(...(state.previewPayload.grammar || []));
  }
  try {
    const res = await api("/api/import/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        words: chosenWords,
        phrases: chosenPhrases,
        grammar: chosenGrammar,
        filename: state.previewPayload.filename,
        file_hash: state.previewPayload.file_hash,
        dedup_mode: $("import-dedup-mode").value,
        default_lesson: $("import-lesson-name").value.trim(),
      }),
    });
    toast(
      `✅ Đã phân loại & lưu: ${res.added_words} từ → Kho từ vựng | ${res.added_phrases || 0} cụm → Cụm từ | ${res.added_grammar || 0} mục → Ngữ pháp!`,
      "success"
    );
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
  $("vocab-lesson").addEventListener("change", loadVocabTable);
  $("vocab-pos")?.addEventListener("change", loadVocabTable);
  $("btn-reclassify-all")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/words/reclassify", { method: "POST" });
      toast(`🏷️ Đã tự phân loại lại ${res.updated} từ & đồng bộ ${res.added_phrases} cụm từ!`, "success");
      await refreshPosDropdown();
      loadVocabTable();
    } catch (err) {
      toast(err.message, "error");
    }
  });
  ["vocab-status", "vocab-extended", "vocab-fav-only"].forEach((id) =>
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
  $("phrase-category")?.addEventListener("change", loadReference);

  // AI Reflex events
  $("ai-toggle-key-btn")?.addEventListener("click", () => $("ai-key-panel").classList.toggle("hidden"));
  $("ai-save-key-btn")?.addEventListener("click", () => {
    const val = $("ai-key-input").value.trim();
    if (!val) return toast("Vui lòng dán API Key.", "error");
    localStorage.setItem("cvs_gemini_key", val);
    updateAIKeyStatus();
    $("ai-key-panel").classList.add("hidden");
    toast("✅ Đã lưu Gemini API Key trên trình duyệt của bạn!", "success");
  });
  $("ai-clear-key-btn")?.addEventListener("click", () => {
    localStorage.removeItem("cvs_gemini_key");
    $("ai-key-input").value = "";
    updateAIKeyStatus();
    toast("Đã xóa API Key.", "info");
  });
  $("ai-new-prompt-btn")?.addEventListener("click", generateAIReflexPrompt);
  $("ai-mode")?.addEventListener("change", generateAIReflexPrompt);
  $("ai-listen-btn")?.addEventListener("click", () => state.aiCurrentPrompt && speakChinese(state.aiCurrentPrompt.zh, 0.9));
  $("ai-listen-slow-btn")?.addEventListener("click", () => state.aiCurrentPrompt && speakChinese(state.aiCurrentPrompt.zh, 0.58));
  $("ai-toggle-hint-btn")?.addEventListener("click", () => {
    $("ai-prompt-py").classList.toggle("hidden");
    $("ai-prompt-vi").classList.toggle("hidden");
  });
  $("ai-mic-btn")?.addEventListener("click", () => toggleSpeechMic("ai"));
  $("ai-answer-form")?.addEventListener("submit", gradeAIReflexAnswer);
  $("ai-clear-history")?.addEventListener("click", () => {
    state.aiHistory = [];
    renderAIHistory();
  });

  // Pronunciation Trainer events
  $("pron-set-btn")?.addEventListener("click", () => {
    const t = $("pron-input").value.trim();
    if (!t) return toast("Hãy nhập từ hoặc câu tiếng Trung.", "error");
    setPronTarget(t);
  });
  $("pron-input")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      $("pron-set-btn").click();
    }
  });
  $("pron-random-word-btn")?.addEventListener("click", pickRandomPronWord);
  $("pron-random-phrase-btn")?.addEventListener("click", pickRandomPronPhrase);
  $("pron-show-pinyin")?.addEventListener("change", renderPronDisplay);
  $("pron-listen-btn")?.addEventListener("click", () => speakChinese(state.pronTarget, 0.9));
  $("pron-listen-slow-btn")?.addEventListener("click", () => speakChinese(state.pronTarget, 0.58));
  $("pron-mic-btn")?.addEventListener("click", () => toggleSpeechMic("pron"));
  $("pron-retry-btn")?.addEventListener("click", () => toggleSpeechMic("pron"));
  $("pron-ai-tip-btn")?.addEventListener("click", askAIPronunciationTip);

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
  $("preview-ph-check-all")?.addEventListener("change", (e) => {
    document.querySelectorAll(".preview-ph-chk").forEach((c) => { c.checked = e.target.checked; });
  });
  $("preview-gr-check-all")?.addEventListener("change", (e) => {
    document.querySelectorAll(".preview-gr-chk").forEach((c) => { c.checked = e.target.checked; });
  });
  document.querySelectorAll("[data-ptab]").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-ptab]").forEach((x) => x.classList.remove("active"));
      ["words", "phrases", "grammar"].forEach((t) => $(`ptab-${t}`)?.classList.remove("active"));
      btn.classList.add("active");
      $(`ptab-${btn.dataset.ptab}`)?.classList.add("active");
    })
  );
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

// ── Shared Speech Recognition (zh-CN) ────────────────────────────────────────
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
let activeRec = null;
let activeRecTarget = null;

function stopActiveMic() {
  if (activeRec) {
    try { activeRec.stop(); } catch {}
    activeRec = null;
  }
  activeRecTarget = null;
  $("ai-mic-btn")?.classList.remove("recording");
  $("pron-mic-btn")?.classList.remove("recording");
  if ($("ai-mic-label")) $("ai-mic-label").textContent = "Bấm để nói tiếng Trung";
  if ($("pron-mic-label")) $("pron-mic-label").textContent = "Bấm để đọc & chấm điểm";
}

function toggleSpeechMic(target) {
  if (activeRec && activeRecTarget === target) {
    stopActiveMic();
    return;
  }
  stopActiveMic();
  if (!SpeechRec) {
    const msg = "Trình duyệt này chưa hỗ trợ nhận diện giọng nói. Hãy mở bằng Chrome, Edge hoặc Safari mới nhất!";
    toast(msg, "error");
    if (target === "ai") $("ai-mic-status").textContent = msg;
    else $("pron-mic-status").textContent = msg;
    return;
  }

  const rec = new SpeechRec();
  rec.lang = "zh-CN";
  rec.interimResults = true;
  rec.maxAlternatives = 5;
  rec.continuous = false;
  activeRec = rec;
  activeRecTarget = target;

  const btn = target === "ai" ? $("ai-mic-btn") : $("pron-mic-btn");
  const lbl = target === "ai" ? $("ai-mic-label") : $("pron-mic-label");
  const st = target === "ai" ? $("ai-mic-status") : $("pron-mic-status");
  btn.classList.add("recording");
  lbl.textContent = "Đang nghe... (bấm để dừng)";
  st.textContent = "🎙 Hãy nói tiếng Trung rõ ràng vào micro...";

  let finalAlts = [];
  let latestInterim = "";

  rec.onresult = (e) => {
    latestInterim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) {
        finalAlts = [];
        for (let j = 0; j < r.length; j++) finalAlts.push(r[j].transcript);
      } else {
        latestInterim += r[0].transcript;
      }
    }
    const preview = (finalAlts[0] || latestInterim || "").trim();
    if (target === "ai" && preview) $("ai-answer-input").value = preview;
    if (preview) st.textContent = `Đang nghe: "${preview}"`;
  };

  rec.onerror = (e) => {
    const reason = e.error === "not-allowed"
      ? "Bạn chưa cấp quyền Micro cho trình duyệt."
      : e.error === "no-speech"
        ? "Chưa nghe thấy giọng nói, hãy bấm lại và nói to hơn."
        : `Lỗi micro: ${e.error}`;
    st.textContent = reason;
    toast(reason, "error");
    stopActiveMic();
  };

  rec.onend = () => {
    const best = finalAlts[0] || latestInterim;
    stopActiveMic();
    if (!best || !best.trim()) {
      st.textContent = "Chưa thu được giọng nói. Thử bấm lại nhé!";
      return;
    }
    if (target === "ai") {
      $("ai-answer-input").value = best.trim();
      st.textContent = `✅ Đã thu: "${best.trim()}" — bấm "Chấm phản xạ" hoặc tự động kiểm tra!`;
    } else {
      st.textContent = `✅ Đã thu: "${best.trim()}"`;
      gradePronunciation(finalAlts.length ? finalAlts : [best.trim()]);
    }
  };

  try {
    rec.start();
  } catch (err) {
    toast("Không mở được micro: " + err.message, "error");
    stopActiveMic();
  }
}

// ── Shared Gemini AI JSON Helper (Flask proxy OR direct browser REST) ────────
function getUserGeminiKey() {
  return (localStorage.getItem("cvs_gemini_key") || "").trim();
}

function updateAIKeyStatus() {
  const key = getUserGeminiKey();
  const badge = $("ai-key-status");
  if (!badge) return;
  if (key) {
    badge.textContent = `Đã lưu key (...${key.slice(-6)})`;
    badge.className = "pill pill-jade";
  } else if (state.stats && state.stats.has_gemini_key) {
    badge.textContent = "Đang dùng key từ file .env";
    badge.className = "pill pill-jade";
  } else {
    badge.textContent = "Chưa nhập key (dùng chế độ mẫu)";
    badge.className = "pill pill-gold";
  }
}

async function callGeminiJSON(prompt) {
  const key = getUserGeminiKey();
  if (!window.__STANDALONE_MODE__) {
    return await api("/api/ai/reflex", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, api_key: key }),
    });
  }
  if (!key) throw new Error("NO_KEY");
  const models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.5-flash-lite"];
  let lastErr = null;
  for (const m of models) {
    try {
      const url = `https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent?key=${encodeURIComponent(key)}`;
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contents: [{ parts: [{ text: prompt }] }],
          generationConfig: { temperature: 0.5, responseMimeType: "application/json" },
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const raw = data?.candidates?.[0]?.content?.parts?.[0]?.text || "";
      const cleaned = raw.replace(/^```(?:json)?\s*|\s*```$/gi, "").trim();
      return JSON.parse(cleaned);
    } catch (e) {
      lastErr = e;
    }
  }
  throw lastErr || new Error("Không gọi được Gemini API");
}

// ── AI Reflex Practice ───────────────────────────────────────────────────────
const OFFLINE_REFLEX_TEMPLATES = [
  { zh: "你好！你叫什么名字？", py: "Nǐ hǎo! Nǐ jiào shénme míngzi?", vi: "Xin chào! Bạn tên là gì?", askType: "tên của bạn", patternHint: "我叫 + [tên của bạn]。", expect: ["叫", "我是", "名字", "我叫"], sample: "你好！我叫小明。", samplePy: "Nǐ hǎo! Wǒ jiào Xiǎomíng.", sampleVi: "Xin chào! Tôi tên là Tiểu Minh." },
  { zh: "你今天忙吗？", py: "Nǐ jīntiān máng ma?", vi: "Hôm nay bạn có bận không?", askType: "hôm nay bạn có bận không", patternHint: "我今天很忙 / 我今天不太忙 / 我不忙。", expect: ["忙", "不忙", "不太忙", "很忙", "还好"], shortOk: ["忙"], sample: "我今天不太忙。", samplePy: "Wǒ jīntiān bú tài máng.", sampleVi: "Hôm nay tôi không bận lắm." },
  { zh: "你家有几口人？", py: "Nǐ jiā yǒu jǐ kǒu rén?", vi: "Nhà bạn có mấy người?", askType: "số thành viên trong gia đình", patternHint: "我家有 + [số lượng] + 口人。", expect: ["一", "二", "两", "三", "四", "五", "六", "七", "八", "九", "十", "口", "人"], sample: "我家有四口人。", samplePy: "Wǒ jiā yǒu sì kǒu rén.", sampleVi: "Nhà tôi có 4 người." },
  { zh: "你喜欢吃什么菜？", py: "Nǐ xǐhuan chī shénme cài?", vi: "Bạn thích ăn món gì?", askType: "món ăn bạn thích", patternHint: "我喜欢吃 + [tên món ăn]。", expect: ["喜欢", "吃", "菜", "饭", "面", "饺子", "包子", "肉", "鱼", "越南", "中国", "不"], sample: "我喜欢吃中国菜。", samplePy: "Wǒ xǐhuan chī Zhōngguó cài.", sampleVi: "Tôi thích ăn món Trung Quốc." },
  { zh: "现在几点了？", py: "Xiànzài jǐ diǎn le?", vi: "Bây giờ là mấy giờ rồi?", askType: "mấy giờ hiện tại", patternHint: "现在 + [giờ] + 点 (+ [phút] + 分 / 半)。", expect: ["点", "半", "分", "一", "二", "两", "三", "四", "五", "六", "七", "八", "九", "十", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"], sample: "现在晚上八点半。", samplePy: "Xiànzài wǎnshang bā diǎn bàn.", sampleVi: "Bây giờ là 8 giờ rưỡi tối." },
  { zh: "你明天想去哪儿？", py: "Nǐ míngtiān xiǎng qù nǎr?", vi: "Ngày mai bạn muốn đi đâu?", askType: "địa điểm bạn muốn đi ngày mai", patternHint: "我明天想去 + [địa điểm]。", expect: ["去", "在", "家", "学校", "医院", "超市", "书店", "饭店", "公司", "电影院", "公园", "不想"], sample: "我明天想去超市买东西。", samplePy: "Wǒ míngtiān xiǎng qù chāoshì mǎi dōngxi.", sampleVi: "Ngày mai tôi muốn đi siêu thị mua đồ." },
  { zh: "你会做饭吗？", py: "Nǐ huì zuòfàn ma?", vi: "Bạn biết nấu cơm không?", askType: "bạn có biết nấu cơm không", patternHint: "我会做饭 / 我不会做饭。", expect: ["会", "不会", "一点", "做饭", "做"], shortOk: ["会"], sample: "我会做一点儿中国菜。", samplePy: "Wǒ huì zuò yìdiǎnr Zhōngguó cài.", sampleVi: "Tôi biết nấu một chút món Trung Quốc." },
  { zh: "你在哪儿工作？", py: "Nǐ zài nǎr gōngzuò?", vi: "Bạn làm việc ở đâu?", askType: "nơi làm việc của bạn", patternHint: "我在 + [nơi làm việc] + 工作。", expect: ["在", "工作", "医院", "学校", "公司", "店", "书店", "家", "银行", "饭店", "不"], sample: "我在医院工作。", samplePy: "Wǒ zài yīyuàn gōngzuò.", sampleVi: "Tôi làm việc ở bệnh viện." },
];

const COMMON_REPLY_CONTEXT = [
  { match: ["很好", "我很好", "还不错", "不错", "挺好的"], desc: "câu trả lời hỏi thăm sức khỏe / tình trạng (dùng cho '你好吗？')" },
  { match: ["谢谢", "谢谢你", "多谢"], desc: "lời cảm ơn" },
  { match: ["不客气", "不用谢", "没关系", "没事"], desc: "lời đáp lại khi ai đó cảm ơn hoặc xin lỗi" },
  { match: ["对不起", "不好意思"], desc: "lời xin lỗi" },
  { match: ["再见", "拜拜", "明天见"], desc: "lời chào tạm biệt" },
  { match: ["你好", "您好", "早上好", "晚上好"], desc: "mới chỉ chào lại chứ chưa trả lời câu hỏi" },
  { match: ["忙", "不忙", "很忙", "不太忙"], desc: "câu trả lời về mức độ bận rộn (dùng cho '你忙吗？')" },
  { match: ["好吃", "很好吃", "非常好吃"], desc: "câu khen món ăn ngon" },
  { match: ["高兴", "很高兴", "认识你很高兴"], desc: "câu bày tỏ vui mừng khi làm quen" },
];

async function initAIReflexView() {
  updateAIKeyStatus();
  const savedKey = getUserGeminiKey();
  if (savedKey && $("ai-key-input")) $("ai-key-input").value = savedKey;
  if (!state.aiCurrentPrompt) await generateAIReflexPrompt();
}

async function generateAIReflexPrompt() {
  const lesson = ($("ai-lesson") && $("ai-lesson").value) || "all";
  const mode = ($("ai-mode") && $("ai-mode").value) || "qa";
  const level = ($("ai-level") && $("ai-level").value) || "HSK 1";

  const pool = await api(`/api/words?${new URLSearchParams({ lesson }).toString()}`);
  const picked = shuffle(pool).slice(0, Math.min(3, pool.length));
  state.aiTargetWords = picked;
  $("ai-target-words").innerHTML = `<span class="small muted">Từ gợi ý:</span>` +
    picked.map((w) => `<span class="pill pill-gold" title="${escapeHtml(w.meaning)}">${escapeHtml(w.hanzi)} (${escapeHtml(w.pinyin)})</span>`).join("");

  $("ai-feedback-box").classList.add("hidden");
  $("ai-answer-input").value = "";
  $("ai-prompt-py").classList.add("hidden");
  $("ai-prompt-vi").classList.add("hidden");

  const modeLabels = {
    qa: "AI đặt câu hỏi cho bạn (hãy trả lời bằng tiếng Trung):",
    sentence: "Hãy đặt 1 câu tiếng Trung sử dụng ít nhất 1 từ gợi ý trên:",
    roleplay: "Tình huống giao tiếp (hãy phản xạ trả lời tự nhiên):",
  };
  $("ai-prompt-role").textContent = modeLabels[mode] || modeLabels.qa;

  const canUseAI = !!getUserGeminiKey() || (!window.__STANDALONE_MODE__ && state.stats?.has_gemini_key);
  if (canUseAI) {
    $("ai-prompt-zh").textContent = "Đang nhờ AI nghĩ câu hỏi...";
    try {
      const targetStr = picked.map((w) => `${w.hanzi} (${w.pinyin}: ${w.meaning})`).join(", ");
      const prompt = `Bạn là giáo viên tiếng Trung giao tiếp (${level}). Hãy tạo 1 bài luyện phản xạ kiểu "${mode}" sử dụng các từ sau: ${targetStr}.
Trả về JSON đúng định dạng:
{
  "zh": "Câu hỏi/tình huống ngắn tự nhiên bằng tiếng Trung giản thể",
  "py": "Pinyin có đầy đủ dấu thanh",
  "vi": "Nghĩa tiếng Việt ngắn gọn",
  "sample": "1 câu trả lời mẫu tự nhiên bằng tiếng Trung",
  "samplePy": "Pinyin câu trả lời mẫu",
  "sampleVi": "Nghĩa câu trả lời mẫu"
}`;
      const res = await callGeminiJSON(prompt);
      state.aiCurrentPrompt = res;
    } catch {
      state.aiCurrentPrompt = pickOfflineReflex(mode, picked);
    }
  } else {
    state.aiCurrentPrompt = pickOfflineReflex(mode, picked);
  }

  $("ai-prompt-zh").textContent = state.aiCurrentPrompt.zh;
  $("ai-prompt-py").textContent = state.aiCurrentPrompt.py || "";
  $("ai-prompt-vi").textContent = state.aiCurrentPrompt.vi || "";
  speakChinese(state.aiCurrentPrompt.zh, 0.9);
}

function pickOfflineReflex(mode, picked) {
  if (mode === "sentence" && picked.length) {
    const w = picked[0];
    return {
      zh: `请用「${w.hanzi}」造一个句子`,
      py: `Qǐng yòng "${w.pinyin}" zào yí gè jùzi.`,
      vi: `Hãy đặt 1 câu với từ "${w.hanzi}" (${w.meaning}).`,
      sample: `我喜欢「${w.hanzi}」这个词。`,
      samplePy: `Wǒ xǐhuan "${w.pinyin}" zhège cí.`,
      sampleVi: `Tôi thích từ "${w.hanzi}".`,
    };
  }
  return shuffle(OFFLINE_REFLEX_TEMPLATES)[0];
}

function describeSpokenAnswer(ans) {
  const clean = ans.replace(/[，。！？、,.!?；;：:“”"'()（）\s]/g, "");
  const auto = autoLookupPinyinMeaning(clean);
  const label = auto.meaning ? `${auto.pinyin ? `${auto.pinyin} — ` : ""}${auto.meaning}` : (auto.pinyin || "");
  return { clean, label };
}

function findMismatchHint(cjk) {
  for (const item of COMMON_REPLY_CONTEXT) {
    if (item.match.some((m) => cjk === m || (m.length >= 2 && cjk.includes(m)))) {
      return item.desc;
    }
  }
  return "";
}

function gradeOfflineReflex(cur, ans, targetWords, mode) {
  const cjk = ans.replace(/[^\u4e00-\u9fff0-9]/g, "");
  const qCjk = (cur.zh || "").replace(/[^\u4e00-\u9fff0-9]/g, "");
  const spoken = describeSpokenAnswer(ans);
  const spokenStr = spoken.label ? `"${ans}" (${spoken.label})` : `"${ans}"`;
  const baseSample = {
    better_zh: cur.sample || cur.zh,
    better_py: cur.samplePy || cur.py || "",
    better_vi: cur.sampleVi || cur.vi || "",
    spoken_pinyin: spoken.label,
  };

  // 1. No Chinese characters at all
  if (!/[\u4e00-\u9fff]/.test(ans)) {
    return {
      score: 0,
      verdict: "❌ Chưa trả lời bằng tiếng Trung",
      feedback: "Bạn chưa nói/gõ chữ Hán nào. Hãy bấm mic và trả lời bằng tiếng Trung nhé.",
      mistakes: "Không phát hiện tiếng Trung trong câu trả lời.",
      ...baseSample,
    };
  }

  // 2. Echoing the question verbatim
  if (qCjk && cjk === qCjk && mode !== "sentence") {
    return {
      score: 15,
      verdict: "❌ Lặp lại câu hỏi — chưa trả lời",
      feedback: `Bạn vừa đọc lặp lại câu hỏi "${cur.zh}" (${cur.vi}) chứ chưa đưa ra câu trả lời. ${cur.patternHint ? `Hãy dùng mẫu: ${cur.patternHint}` : ""}`,
      mistakes: "Lặp lại câu hỏi thay vì trả lời.",
      ...baseSample,
    };
  }

  // 3. Sentence-making mode
  if (mode === "sentence") {
    const used = targetWords.filter((w) => ans.includes(w.hanzi.split("/")[0]));
    if (!used.length) {
      return {
        score: 25,
        verdict: "❌ Thiếu từ gợi ý / chưa đúng yêu cầu",
        feedback: `Bạn đã nói ${spokenStr}, nhưng chưa sử dụng từ gợi ý (${targetWords.map((w) => w.hanzi).join(", ")}).`,
        mistakes: "Chưa chứa từ vựng mục tiêu.",
        ...baseSample,
      };
    }
    if (cjk.length < 4) {
      return {
        score: 20,
        verdict: "❌ Chưa thành câu hoàn chỉnh",
        feedback: `Bạn đã dùng từ "${used.map((w) => w.hanzi).join(", ")}", nhưng ${spokenStr} mới chỉ ${cjk.length} chữ — chưa đủ chủ ngữ/vị ngữ để thành 1 câu.`,
        mistakes: "Câu quá ngắn, thiếu thành phần câu.",
        ...baseSample,
      };
    }
    return {
      score: cjk.length >= 6 ? 82 : 72,
      verdict: "✅ Đạt yêu cầu đặt câu",
      feedback: `Tốt! Bạn đã nói ${spokenStr} và dùng đúng từ gợi ý: ${used.map((w) => w.hanzi).join(", ")}. (Cài Gemini API Key để AI sửa ngữ pháp sâu hơn!)`,
      mistakes: "Đã kiểm tra cơ bản (chưa bật AI chấm ngữ pháp).",
      ...baseSample,
    };
  }

  // 4. CHECK MEANING / RELEVANCE FIRST (even for 1-2 char answers like "很好"!)
  const expect = cur.expect || [];
  const shortOk = cur.shortOk || [];
  const mismatch = findMismatchHint(cjk);

  if (expect.length) {
    const matched = expect.filter((kw) => ans.includes(kw));
    if (!matched.length) {
      const whyWrong = mismatch
        ? `Đây là ${mismatch}, KHÔNG phù hợp để trả lời câu hỏi về ${cur.askType || cur.vi}!`
        : `Nội dung này không khớp với câu hỏi về ${cur.askType || cur.vi}.`;
      return {
        score: 15,
        verdict: "❌ Trả lời sai ý / lạc đề!",
        feedback: `Câu hỏi đang hỏi: "${cur.vi}" (${cur.zh}). Bạn lại trả lời ${spokenStr}. ${whyWrong} ${cur.patternHint ? `Bạn nên trả lời theo mẫu: ${cur.patternHint}` : ""}`,
        mistakes: `Sai trọng tâm câu hỏi (đáng lẽ trả lời ${cur.askType || "đúng nội dung câu hỏi"}, nhưng bạn lại nói ${mismatch || "nội dung khác"}).`,
        ...baseSample,
      };
    }

    // Matched meaning! Now evaluate completeness / length.
    if (cjk.length <= 2) {
      if (shortOk.some((k) => cjk.includes(k))) {
        return {
          score: 50,
          verdict: "⚠️ Đúng ý nhưng câu quá cụt",
          feedback: `Bạn nói ${spokenStr} là ĐÚNG ý câu hỏi "${cur.vi}", nhưng trả lời cụt quá! Trong giao tiếp hãy nói đầy đủ cả câu theo mẫu: ${cur.patternHint || cur.sample}`,
          mistakes: "Thiếu chủ ngữ / phó từ để thành câu tự nhiên.",
          ...baseSample,
        };
      }
      return {
        score: 55,
        verdict: "⚠️ Đúng từ khóa nhưng chưa trọn câu",
        feedback: `Bạn có nhắc đến ý đúng (${matched.join(", ")}) qua ${spokenStr}, nhưng chưa đủ thành câu hoàn chỉnh. Nên nói: ${cur.patternHint || cur.sample}`,
        mistakes: "Câu trả lời hơi ngắn, thiếu chủ ngữ/vị ngữ.",
        ...baseSample,
      };
    }

    const sc = cjk.length >= 5 ? 85 : cjk.length >= 4 ? 76 : 65;
    return {
      score: sc,
      verdict: sc >= 75 ? "✅ Đúng trọng tâm & đủ ý!" : "⚠️ Đúng hướng nhưng hơi ngắn",
      feedback: sc >= 75
        ? `Rất tốt! Bạn trả lời ${spokenStr} đúng trọng tâm câu hỏi "${cur.vi}" (khớp ý: ${matched.slice(0, 3).join(", ")}). (Nhập Gemini API Key để AI sửa ngữ pháp chi tiết hơn!)`
        : `Bạn trả lời ${spokenStr} đúng hướng câu hỏi "${cur.vi}", nhưng nên nói đầy đủ hơn theo mẫu: ${cur.patternHint || cur.sample}`,
      mistakes: sc >= 75 ? "Không thấy lỗi cơ bản." : "Câu trả lời hơi ngắn.",
      ...baseSample,
    };
  }

  // Fallback for open AI-generated prompts when Gemini temporarily fails
  if (mismatch && !cjk.includes("？")) {
    return {
      score: 30,
      verdict: "⚠️ Có vẻ chưa sát câu hỏi",
      feedback: `Bạn nói ${spokenStr} — đây thường là ${mismatch}. Hãy kiểm tra xem có khớp câu hỏi "${cur.vi}" không nhé!`,
      mistakes: "Cần đối chiếu ý nghĩa câu trả lời với câu hỏi (bật Gemini API Key để AI chấm chính xác mọi câu).",
      ...baseSample,
    };
  }
  return {
    score: cjk.length >= 5 ? 65 : 25,
    verdict: cjk.length >= 5 ? "⚠️ Đã ghi nhận câu trả lời (chưa bật AI chấm)" : "❌ Câu trả lời quá ngắn / thiếu ý",
    feedback: cjk.length >= 5
      ? `Bạn đã nói ${spokenStr}. Nhập Gemini API Key (miễn phí) để AI phân tích chính xác đúng/sai ngữ nghĩa cho câu này!`
      : `Bạn nói ${spokenStr} mới có ${cjk.length} chữ, chưa đủ ý cho câu hỏi "${cur.vi}".`,
    mistakes: "Chế độ offline không đánh giá sâu được câu tự do (nên nhập Gemini API Key).",
    ...baseSample,
  };
}

async function gradeAIReflexAnswer(e) {
  e.preventDefault();
  const ans = $("ai-answer-input").value.trim();
  if (!ans) return toast("Hãy nói hoặc gõ câu trả lời tiếng Trung trước nhé!", "error");
  const cur = state.aiCurrentPrompt;
  if (!cur) return;

  const mode = ($("ai-mode") && $("ai-mode").value) || "qa";
  const box = $("ai-feedback-box");
  box.classList.remove("hidden", "warn", "bad");
  box.innerHTML = "⏳ Đang chấm điểm và phân tích câu của bạn...";

  let result = null;
  const canUseAI = !!getUserGeminiKey() || (!window.__STANDALONE_MODE__ && state.stats?.has_gemini_key);
  if (canUseAI) {
    try {
      const targetStr = state.aiTargetWords.map((w) => `${w.hanzi} (${w.meaning})`).join(", ");
      const prompt = `Bạn là giáo viên tiếng Trung KHẮT KHE và trung thực. Học viên đang luyện phản xạ (${mode}).
Câu hỏi/đề bài: ${cur.zh} (${cur.vi})
Từ mục tiêu: ${targetStr}
Câu trả lời của học viên: ${ans}

Quy tắc chấm điểm BẮT BUỘC:
- Nếu học viên chỉ nói 1-2 chữ rời rạc không trả lời được câu hỏi (ví dụ chỉ nói "你", "我", "好"), nói lạc đề, hoặc lặp lại nguyên văn câu hỏi: CHẤM 0–20 ĐIỂM và ghi rõ lỗi chưa đạt!
- Nếu chỉ trả lời từ khóa cụt (ví dụ "忙" hoặc "会"): CHẤM tối đa 40–50 điểm và nhắc nói cả câu đầy đủ.
- Nếu trả lời đúng ý nhưng sai ngữ pháp/từ vựng: CHẤM 50–70 điểm và chỉ rõ chỗ sai.
- Chỉ chấm 80–100 điểm khi câu trả lời đúng trọng tâm, đủ ý, tự nhiên và đúng ngữ pháp.

Trả về JSON:
{
  "score": 85,
  "feedback": "Nhận xét cụ thể bằng tiếng Việt",
  "better_zh": "Câu trả lời tự nhiên/chuẩn hơn bằng tiếng Trung",
  "better_py": "Pinyin có dấu thanh của câu trên",
  "better_vi": "Nghĩa tiếng Việt",
  "mistakes": "Ghi rõ lỗi sai, hoặc 'Không có lỗi'"
}`;
      result = await callGeminiJSON(prompt);
    } catch {
      result = null;
    }
  }

  if (!result) {
    result = gradeOfflineReflex(cur, ans, state.aiTargetWords, mode);
  }

  const sc = Number(result.score || 0);
  let verdict = result.verdict || "✅ Đạt tốt!";
  if (sc < 40) {
    box.classList.add("bad");
    if (!result.verdict) verdict = "❌ Chưa đạt — trả lời sai ý hoặc thiếu nội dung!";
  } else if (sc < 70) {
    box.classList.add("warn");
    if (!result.verdict) verdict = "⚠️ Tạm được — cần trả lời đầy đủ / đúng trọng tâm hơn";
  }

  const spokenInfo = describeSpokenAnswer(ans);
  box.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap">
      <strong>${verdict} (${sc}/100)</strong>
      <button class="btn-secondary btn-sm" id="ai-speak-better-btn">🔊 Nghe câu mẫu chuẩn</button>
    </div>
    <div class="small" style="margin-bottom:6px"><strong>Bạn đã nói:</strong> <span class="hanzi">${escapeHtml(ans)}</span>${spokenInfo.label ? ` <span class="muted">(${escapeHtml(spokenInfo.label)})</span>` : ""}</div>
    <div><strong>Nhận xét:</strong> ${escapeHtml(result.feedback)}</div>
    <div class="mt-8"><strong>Lỗi cần lưu ý:</strong> ${escapeHtml(result.mistakes || "Không có")}</div>
    <div class="mt-8"><strong>Cách trả lời đúng gợi ý:</strong>
      <div class="hanzi" style="font-size:1.35rem;font-weight:700;color:var(--crimson)">${escapeHtml(result.better_zh)}</div>
      <div class="muted small">${escapeHtml(result.better_py)} — ${escapeHtml(result.better_vi)}</div>
    </div>
  `;
  $("ai-speak-better-btn")?.addEventListener("click", () => speakChinese(result.better_zh, 0.85));

  state.aiHistory.unshift({ q: cur.zh, a: ans, score: sc, better: result.better_zh });
  renderAIHistory();
}

function renderAIHistory() {
  const el = $("ai-history-list");
  if (!state.aiHistory.length) {
    el.innerHTML = `<div class="muted small">Hãy bấm "Tạo câu mới" và trả lời bằng giọng nói để bắt đầu luyện phản xạ!</div>`;
    return;
  }
  el.innerHTML = state.aiHistory.slice(0, 12).map((h) => `
    <div class="ai-history-item">
      <div style="display:flex;justify-content:space-between">
        <span class="hanzi"><strong>Hỏi:</strong> ${escapeHtml(h.q)}</span>
        <span class="pill ${h.score >= 80 ? "pill-jade" : h.score >= 55 ? "pill-gold" : "pill-crimson"}">${h.score}/100</span>
      </div>
      <div class="hanzi mt-8"><strong>Bạn nói:</strong> ${escapeHtml(h.a)}</div>
      <div class="muted small">Gợi ý: <span class="hanzi">${escapeHtml(h.better)}</span></div>
    </div>
  `).join("");
}

// ── Pronunciation Trainer & Character-Level Grader ───────────────────────────
function cleanZhChars(str) {
  return String(str || "").replace(/[^\u4e00-\u9fff0-9]/g, "").split("");
}

function autoLookupPinyinMeaning(text) {
  const clean = String(text || "").trim();
  const direct = state.wordDictMap.get(clean);
  if (direct) return { pinyin: direct.pinyin || "", meaning: direct.meaning || "" };

  // Greedy longest-match segmentation using the user's vocabulary dictionary
  const chars = [...clean];
  const pyParts = [];
  const meanings = [];
  let i = 0;
  let matchedAny = false;
  while (i < chars.length) {
    let found = null;
    let foundLen = 0;
    const maxLen = Math.min(6, chars.length - i);
    for (let len = maxLen; len >= 1; len--) {
      const sub = chars.slice(i, i + len).join("");
      if (state.wordDictMap.has(sub)) {
        found = state.wordDictMap.get(sub);
        foundLen = len;
        break;
      }
    }
    if (found) {
      matchedAny = true;
      pyParts.push(found.pinyin ? found.pinyin.split("/")[0].trim() : sub);
      if (found.meaning) meanings.push(`${found.hanzi}: ${found.meaning.split(",")[0].trim()}`);
      i += foundLen;
    } else {
      const ch = chars[i];
      if (!/[\s，。！？、,.!?；;：:“”"'()（）]/.test(ch)) pyParts.push(ch);
      i += 1;
    }
  }
  if (!matchedAny) return { pinyin: "", meaning: "" };
  return {
    pinyin: pyParts.join(" "),
    meaning: meanings.length <= 4 ? meanings.join(" • ") : "",
  };
}

function setPronTarget(text, pinyin = "", meaning = "") {
  const clean = String(text || "").trim().split("/")[0].trim();
  state.pronTarget = clean;
  if ($("pron-input")) $("pron-input").value = clean;
  const auto = autoLookupPinyinMeaning(clean);
  state.pronMeta = {
    pinyin: pinyin || auto.pinyin || "",
    meaning: meaning || auto.meaning || "",
  };
  $("pron-result-box")?.classList.add("hidden");
  $("pron-ai-tip-box")?.classList.add("hidden");
  renderPronDisplay();

  // If still missing pinyin/meaning and AI key is configured, auto-fill in background!
  if ((!state.pronMeta.pinyin || !state.pronMeta.meaning) && clean && (getUserGeminiKey() || (!window.__STANDALONE_MODE__ && state.stats?.has_gemini_key))) {
    callGeminiJSON(`Cho từ/câu tiếng Trung: "${clean}". Hãy trả về JSON: {"pinyin": "pinyin có đầy đủ dấu thanh", "meaning": "nghĩa tiếng Việt ngắn gọn"}`)
      .then((res) => {
        if (state.pronTarget !== clean) return;
        state.pronMeta = {
          pinyin: state.pronMeta.pinyin || res.pinyin || "",
          meaning: state.pronMeta.meaning || res.meaning || "",
        };
        renderPronDisplay();
      })
      .catch(() => {});
  }
}

function renderPronDisplay() {
  if (!$("pron-target-zh")) return;
  $("pron-target-zh").textContent = state.pronTarget || "你好";
  const showPy = $("pron-show-pinyin")?.checked ?? true;
  // Re-check dictionary live if user hadn't populated yet
  if ((!state.pronMeta.pinyin || !state.pronMeta.meaning) && state.wordDictMap.size > 0 && state.pronTarget) {
    const auto = autoLookupPinyinMeaning(state.pronTarget);
    if (!state.pronMeta.pinyin && auto.pinyin) state.pronMeta.pinyin = auto.pinyin;
    if (!state.pronMeta.meaning && auto.meaning) state.pronMeta.meaning = auto.meaning;
  }
  const pyEl = $("pron-target-py");
  const viEl = $("pron-target-vi");
  pyEl.textContent = showPy ? (state.pronMeta.pinyin || "") : "";
  pyEl.classList.toggle("hidden", !showPy || !state.pronMeta.pinyin);
  viEl.textContent = showPy ? (state.pronMeta.meaning || "") : "";
  viEl.classList.toggle("hidden", !showPy || !state.pronMeta.meaning);
}

async function pickRandomPronWord() {
  const lesson = ($("pron-lesson") && $("pron-lesson").value) || "all";
  const pool = await api(`/api/words?${new URLSearchParams({ lesson }).toString()}`);
  if (!pool.length) return toast("Chưa có từ vựng.", "error");
  const w = shuffle(pool)[0];
  setPronTarget(w.hanzi, w.pinyin, w.meaning);
  speakChinese(w.hanzi, 0.9);
}

async function pickRandomPronPhrase() {
  const phrases = await api("/api/phrases");
  if (!phrases.length) return pickRandomPronWord();
  const p = shuffle(phrases)[0];
  setPronTarget(p.hanzi, p.pinyin, p.meaning);
  speakChinese(p.hanzi, 0.9);
}

function isNearMatchChar(a, b) {
  const wa = state.wordDictMap.get(a);
  const wb = state.wordDictMap.get(b);
  if (wa && wb && wa.pinyin_plain && wb.pinyin_plain && wa.pinyin_plain === wb.pinyin_plain) return true;
  // Common Chinese homophones in speech recognition
  const groups = ["的得地", "他她它", "在再", "哪那", "做作", "两俩", "只支", "是事", "已以", "几己"];
  return groups.some((g) => g.includes(a) && g.includes(b));
}

function alignPronChars(targetChars, spokenChars) {
  const m = targetChars.length, n = spokenChars.length;
  const dp = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = 0; i <= m; i++) dp[i][0] = i;
  for (let j = 0; j <= n; j++) dp[0][j] = j;
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const a = targetChars[i - 1], b = spokenChars[j - 1];
      const cost = a === b ? 0 : isNearMatchChar(a, b) ? 0.4 : 1;
      dp[i][j] = Math.min(dp[i - 1][j - 1] + cost, dp[i - 1][j] + 1, dp[i][j - 1] + 1);
    }
  }
  const ops = [];
  let i = m, j = n;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0) {
      const a = targetChars[i - 1], b = spokenChars[j - 1];
      const cost = a === b ? 0 : isNearMatchChar(a, b) ? 0.4 : 1;
      if (Math.abs(dp[i][j] - (dp[i - 1][j - 1] + cost)) < 1e-6) {
        ops.push({ type: a === b ? "ok" : isNearMatchChar(a, b) ? "near" : "bad", expected: a, heard: b });
        i--; j--; continue;
      }
    }
    if (i > 0 && Math.abs(dp[i][j] - (dp[i - 1][j] + 1)) < 1e-6) {
      ops.push({ type: "bad", expected: targetChars[i - 1], heard: "(thiếu)" });
      i--;
    } else {
      ops.push({ type: "extra", expected: "", heard: spokenChars[j - 1] });
      j--;
    }
  }
  return ops.reverse();
}

function gradePronunciation(alternatives) {
  const targetChars = cleanZhChars(state.pronTarget);
  if (!targetChars.length) return toast("Câu mẫu chưa có chữ Hán để chấm.", "error");

  // Pick the recognition alternative closest to the target
  let best = null;
  alternatives.forEach((alt) => {
    const spChars = cleanZhChars(alt);
    const ops = alignPronChars(targetChars, spChars);
    let ok = 0, near = 0, bad = 0, extra = 0;
    ops.forEach((o) => {
      if (o.type === "ok") ok++;
      else if (o.type === "near") near++;
      else if (o.type === "bad") bad++;
      else extra++;
    });
    const rawScore = ((ok + near * 0.65) / targetChars.length) * 100 - extra * 4;
    const score = Math.max(0, Math.min(100, Math.round(rawScore)));
    if (!best || score > best.score) {
      best = { heard: alt, ops, ok, near, bad, extra, score };
    }
  });

  state.pronLastResult = best;
  $("pron-result-box").classList.remove("hidden");
  $("pron-ai-tip-box").classList.add("hidden");

  const ring = $("pron-score-ring");
  ring.classList.remove("mid", "low");
  if (best.score < 60) ring.classList.add("low");
  else if (best.score < 85) ring.classList.add("mid");
  $("pron-score-val").textContent = `${best.score}%`;
  $("pron-score-title").textContent =
    best.score >= 90 ? "🌟 Phát âm xuất sắc!" :
    best.score >= 75 ? "👍 Rất tốt! Chỉ cần chỉnh nhẹ vài chữ." :
    best.score >= 50 ? "💪 Khá ổn, xem các chữ đỏ để đọc lại nhé." :
    "🔁 Hãy nghe mẫu chậm rồi thử đọc lại từng chữ!";
  $("pron-score-counts").textContent = `Đúng: ${best.ok} • Gần đúng: ${best.near} • Sai/thiếu: ${best.bad}${best.extra ? ` • Thừa: ${best.extra}` : ""}`;
  $("pron-heard-text").textContent = best.heard;

  $("pron-tiles").innerHTML = best.ops.map((o) => {
    const cls = `pron-tile ${o.type}`;
    const ch = o.type === "extra" ? `+${o.heard}` : o.expected;
    const sub = o.type === "ok" ? "✓ đúng" : o.type === "near" ? `≈ ${o.heard}` : o.type === "bad" ? `✗ ${o.heard}` : "thừa";
    return `<button type="button" class="${cls}" data-say="${escapeHtml(o.expected || o.heard)}" title="Bấm để nghe phát âm chữ này">
      <span class="pt-char">${escapeHtml(ch)}</span>
      <span class="pt-sub">${escapeHtml(sub)}</span>
    </button>`;
  }).join("");
  document.querySelectorAll(".pron-tile").forEach((b) =>
    b.addEventListener("click", () => speakChinese(b.dataset.say, 0.65))
  );

  const wrongChars = best.ops.filter((o) => o.type === "bad" || o.type === "near");
  const fixBox = $("pron-wrong-fix");
  if (wrongChars.length) {
    fixBox.classList.remove("hidden");
    $("pron-wrong-chips").innerHTML = wrongChars.map((w) => `
      <button type="button" class="wrong-fix-btn" data-say="${escapeHtml(w.expected)}">
        🔊 <span class="hanzi">${escapeHtml(w.expected)}</span>
        <span class="small">(bạn đọc: ${escapeHtml(w.heard)})</span>
      </button>
    `).join("");
    document.querySelectorAll(".wrong-fix-btn").forEach((b) =>
      b.addEventListener("click", () => speakChinese(b.dataset.say, 0.58))
    );
  } else {
    fixBox.classList.add("hidden");
  }

  state.pronHistory.unshift({ target: state.pronTarget, heard: best.heard, score: best.score });
  const avg = Math.round(state.pronHistory.reduce((s, x) => s + x.score, 0) / state.pronHistory.length);
  $("pron-avg-label").textContent = `Trung bình: ${avg}% (${state.pronHistory.length} lượt)`;
  $("pron-history-list").innerHTML = state.pronHistory.slice(0, 10).map((h) => `
    <div class="ai-history-item" style="display:flex;justify-content:space-between;align-items:center;gap:10px">
      <div>
        <div class="hanzi"><strong>Mẫu:</strong> ${escapeHtml(h.target)}</div>
        <div class="muted small">Mic nghe: <span class="hanzi">${escapeHtml(h.heard)}</span></div>
      </div>
      <span class="pill ${h.score >= 85 ? "pill-jade" : h.score >= 60 ? "pill-gold" : "pill-crimson"}">${h.score}%</span>
    </div>
  `).join("");
}

async function askAIPronunciationTip() {
  if (!state.pronLastResult) return;
  const tipBox = $("pron-ai-tip-box");
  tipBox.classList.remove("hidden");
  tipBox.innerHTML = "⏳ Đang nhờ AI phân tích lỗi phát âm...";
  const wrongStr = state.pronLastResult.ops
    .filter((o) => o.type === "bad" || o.type === "near")
    .map((o) => `Chữ "${o.expected}" bị nghe thành "${o.heard}"`)
    .join("; ") || "Đọc đúng gần hết, chỉ cần luyện thêm ngữ điệu tự nhiên.";
  try {
    const prompt = `Bạn là giáo viên phát âm tiếng Trung cho người Việt.
Câu mẫu: ${state.pronTarget}
Mic nghe được: ${state.pronLastResult.heard}
Chi tiết lỗi: ${wrongStr}
Hãy hướng dẫn ngắn gọn, thực tế cách sửa thanh điệu / thanh mẫu / vận mẫu bằng tiếng Việt. Trả về JSON:
{"tips": "Hướng dẫn chi tiết dễ hiểu (tối đa 5 dòng)"}`;
    const res = await callGeminiJSON(prompt);
    tipBox.innerHTML = `<strong>✨ Hướng dẫn sửa phát âm từ AI:</strong><div class="mt-8" style="white-space:pre-line">${escapeHtml(res.tips || "")}</div>`;
  } catch (e) {
    tipBox.innerHTML = e.message === "NO_KEY"
      ? "ℹ️ Hãy vào tab <strong>Phản xạ AI → Cài API Key</strong> để dán Gemini API Key miễn phí trước khi dùng AI hướng dẫn khẩu hình."
      : `Không lấy được gợi ý AI: ${escapeHtml(e.message)}`;
  }
}

(async function boot() {
  initTheme();
  wireEvents();
  const updateNetBadge = () => {
    if (window.__STANDALONE_MODE__) return;
    const lbl = $("app-version-label");
    if (!lbl) return;
    const on = typeof navigator.onLine === "boolean" ? navigator.onLine : true;
    const vText = $("topbar-version-badge")?.textContent || "v1.2.1";
    lbl.innerHTML = `Phiên bản ${escapeHtml(vText)} • <span class="net-status ${on ? "online" : "offline"}"><span class="net-dot"></span>${on ? "Online" : "Offline"}</span>`;
  };
  updateNetBadge();
  window.addEventListener("online", updateNetBadge);
  window.addEventListener("offline", updateNetBadge);
  await refreshDashboard();
})();
