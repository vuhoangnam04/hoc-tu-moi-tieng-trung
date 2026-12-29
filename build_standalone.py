"""
build_standalone.py
───────────────────
Đóng gói toàn bộ app Học Từ Mới Tiếng Trung thành:
1) dist/HocTuMoiTiengTrung.html  — MỘT FILE DUY NHẤT gửi qua Zalo/Messenger/Drive
2) dist/web_pwa/                 — Thư mục PWA có sẵn hệ thống TỰ ĐỘNG THÔNG BÁO & CẬP NHẬT
   (version.json + vocab_pack.json + sw.js tự nâng CACHE_VERSION)

Ví dụ phát hành bản cập nhật mới:
  py build_standalone.py --bump minor --note "Thêm chức năng luyện viết chữ Hán"
  py build_standalone.py --update-url "https://ten-cua-ban.netlify.app"
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
from datetime import date
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
STATIC_DIR = APP_DIR / "static"
DIST_DIR = APP_DIR / "dist"
PWA_DIR = DIST_DIR / "web_pwa"
ICON_DIR = STATIC_DIR / "icons"
VERSION_FILE = APP_DIR / "version.json"

sys.path.insert(0, str(APP_DIR))
from src import db


def bump_semver(ver: str, kind: str) -> str:
    parts = [int(p) for p in ver.split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    major, minor, patch = parts
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def load_or_update_version(args, vocab_count: int) -> dict:
    if VERSION_FILE.exists():
        meta = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
    else:
        meta = {"version": "1.1.0", "released_at": date.today().isoformat(), "notes": [], "update_url": ""}

    changed = False
    if args.version:
        meta["version"] = args.version.strip().lstrip("v")
        changed = True
    elif args.bump:
        meta["version"] = bump_semver(meta.get("version", "1.0.0"), args.bump)
        changed = True

    if args.note:
        notes = [n.strip() for n in args.note.split(";") if n.strip()]
        if notes:
            meta["notes"] = notes
            changed = True

    if args.update_url is not None:
        meta["update_url"] = args.update_url.strip().rstrip("/")
        changed = True

    meta["vocab_count"] = vocab_count
    meta["download_file"] = "HocTuMoiTiengTrung.html"
    if changed:
        meta["released_at"] = date.today().isoformat()
        VERSION_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        VERSION_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def load_live_seed() -> dict:
    """Export current SQLite vocab (if initialized) or fallback to seed_hsk1.json."""
    if db.DB_PATH.exists():
        words = db.export_all_words()
        phrases = db.list_phrases()
        grammar = db.list_grammar()
        if words:
            clean_words = [
                {
                    "hanzi": w["hanzi"],
                    "pinyin": w["pinyin"],
                    "pos": w["pos"],
                    "meaning": w["meaning"],
                    "lesson": w["lesson"],
                    "topic": w["topic"],
                    "notes": w["notes"],
                    "example": w["example"],
                    "is_extended": bool(w["is_extended"]),
                }
                for w in words
            ]
            clean_phrases = [
                {"category": p["category"], "hanzi": p["hanzi"], "pinyin": p["pinyin"], "meaning": p["meaning"]}
                for p in phrases
            ]
            q_patterns = [
                {"title": g["title"], "pattern": g["pattern"], "examples": g["content"]}
                for g in grammar
                if g["item_type"] == "pattern"
            ]
            g_notes = [
                {"title": g["title"], "content": g["content"]}
                for g in grammar
                if g["item_type"] == "grammar"
            ]
            return {
                "title": "Học Từ Mới Tiếng Trung",
                "vocab": clean_words,
                "phrases": clean_phrases,
                "question_patterns": q_patterns,
                "grammar_notes": g_notes,
            }
    return json.loads((DATA_DIR / "seed_hsk1.json").read_text(encoding="utf-8"))


AUTO_UPDATER_JS = r"""
/* ── One-Click In-App Auto-Updater (PWA Service Worker + version.json + Vocab Pack Sync) ── */
(function () {
  const APP_META = window.__APP_META__ || { version: "1.1.0", update_url: "", notes: [] };
  let waitingWorker = null;
  let pendingRemoteMeta = null;
  let reloading = false;

  function cmpVer(a, b) {
    const pa = String(a || "0").replace(/^v/i, "").split(".").map((n) => parseInt(n, 10) || 0);
    const pb = String(b || "0").replace(/^v/i, "").split(".").map((n) => parseInt(n, 10) || 0);
    for (let i = 0; i < 3; i++) {
      if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
    }
    return 0;
  }

  function showUpdateBanner(meta, modeLabel) {
    const banner = document.getElementById("update-banner");
    const titleEl = document.getElementById("update-title-text");
    const notesEl = document.getElementById("update-notes-list");
    const applyBtn = document.getElementById("btn-apply-update");
    if (!banner || !titleEl || !notesEl || !applyBtn) return;

    const ver = meta && meta.version ? `v${meta.version}` : "mới";
    titleEl.textContent = `🎉 Đã có phiên bản ${ver}${meta && meta.vocab_count ? ` (${meta.vocab_count} từ vựng)` : ""}!`;
    const notes = (meta && Array.isArray(meta.notes) && meta.notes.length)
      ? meta.notes
      : ["Cập nhật tính năng mới & đồng bộ từ vựng (giữ nguyên toàn bộ tiến độ học của bạn)."];
    notesEl.innerHTML = notes.map((n) => `<li>${String(n).replace(/</g, "&lt;")}</li>`).join("");
    applyBtn.textContent = modeLabel || "🚀 Cập nhật ngay";
    banner.classList.remove("hidden");
  }

  function setVersionBadges(forceOnline = null) {
    const vText = `v${APP_META.version}`;
    const isOnline = forceOnline !== null ? !!forceOnline : (typeof navigator.onLine === "boolean" ? navigator.onLine : true);
    const lbl = document.getElementById("app-version-label");
    if (lbl) {
      lbl.innerHTML = `Phiên bản ${vText} • <span class="net-status ${isOnline ? "online" : "offline"}"><span class="net-dot"></span>${isOnline ? "Online" : "Offline"}</span>`;
    }
    const topBadge = document.getElementById("topbar-version-badge");
    if (topBadge) topBadge.textContent = vText;
  }

  function getVersionUrl() {
    if (location.protocol.startsWith("http")) return "./version.json";
    if (APP_META.update_url) return `${APP_META.update_url}/version.json`;
    return "";
  }

  function getVocabPackUrl() {
    if (location.protocol.startsWith("http")) return "./vocab_pack.json";
    if (APP_META.update_url) return `${APP_META.update_url}/vocab_pack.json`;
    return "";
  }

  async function syncVocabPackIfAvailable() {
    const url = getVocabPackUrl();
    if (!url || !window.__MERGE_VOCAB_PACK__) return 0;
    try {
      const res = await fetch(`${url}?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) return 0;
      const pack = await res.json();
      return window.__MERGE_VOCAB_PACK__(pack);
    } catch {
      return 0;
    }
  }

  async function checkForUpdates(manual = false) {
    // 1. Trigger Service Worker update check if running as hosted PWA
    if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
      try {
        const reg = await navigator.serviceWorker.getRegistration();
        if (reg) {
          await reg.update();
          if (reg.waiting) {
            waitingWorker = reg.waiting;
          }
        }
      } catch {}
    }

    // 2. Check remote version.json (no-store)
    const verUrl = getVersionUrl();
    if (!verUrl) {
      if (manual) {
        if (typeof toast === "function") {
          toast(`Bạn đang mở file lẻ (v${APP_META.version}). Hãy dùng link PWA để tự động cập nhật!`, "info");
        }
      }
      return false;
    }

    try {
      const res = await fetch(`${verUrl}?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      setVersionBadges(true);
      const remote = await res.json();
      const hasNewer = cmpVer(remote.version, APP_META.version) > 0;
      if (hasNewer || waitingWorker) {
        pendingRemoteMeta = remote;
        const isFileMode = !location.protocol.startsWith("http");
        showUpdateBanner(remote, isFileMode ? "⬇ Mở bản mới nhất" : "🚀 Cập nhật ngay");
        if (manual && typeof toast === "function") {
          toast(`Tìm thấy bản mới v${remote.version}! Bấm "Cập nhật ngay".`, "success");
        }
        return true;
      }
      if (manual && typeof toast === "function") {
        toast(`✅ Bạn đang dùng phiên bản mới nhất (v${APP_META.version}).`, "success");
      }
      return false;
    } catch {
      setVersionBadges(navigator.onLine);
      if (waitingWorker) {
        showUpdateBanner({ version: "mới", notes: ["Đã tải xong bản cập nhật. Bấm nút để áp dụng ngay."] });
        return true;
      }
      if (manual && typeof toast === "function") {
        toast("Không thể kiểm tra cập nhật lúc này (kiểm tra kết nối mạng).", "info");
      }
      return false;
    }
  }

  async function applyUpdate() {
    const applyBtn = document.getElementById("btn-apply-update");
    if (applyBtn) {
      applyBtn.disabled = true;
      applyBtn.textContent = "⏳ Đang cập nhật...";
    }

    // If user is on a loose file:// HTML, open the hosted PWA link or download updated HTML
    if (!location.protocol.startsWith("http")) {
      const target = (pendingRemoteMeta && pendingRemoteMeta.update_url) || APP_META.update_url;
      if (target) {
        window.open(target, "_blank");
      }
      if (applyBtn) { applyBtn.disabled = false; applyBtn.textContent = "⬇ Mở bản mới nhất"; }
      return;
    }

    // Merge latest vocab pack before reload (keeps 100% of user progress intact!)
    await syncVocabPackIfAvailable();

    // Activate waiting Service Worker if present
    if (waitingWorker) {
      waitingWorker.postMessage({ type: "SKIP_WAITING" });
      return;
    }

    // Otherwise clear old app caches and hard-reload latest files
    if ("caches" in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    }
    if ("serviceWorker" in navigator) {
      const reg = await navigator.serviceWorker.getRegistration();
      if (reg) await reg.update();
    }
    const nextUrl = new URL(location.href);
    nextUrl.searchParams.set("updated", Date.now().toString());
    location.replace(nextUrl.toString());
  }

  window.__CHECK_APP_UPDATE__ = checkForUpdates;
  window.__APPLY_APP_UPDATE__ = applyUpdate;

  // Register Service Worker & listen for newly installed versions
  if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
    navigator.serviceWorker.register("./sw.js").then((reg) => {
      if (reg.waiting) {
        waitingWorker = reg.waiting;
        checkForUpdates(false);
      }
      reg.addEventListener("updatefound", () => {
        const newWorker = reg.installing;
        if (!newWorker) return;
        newWorker.addEventListener("statechange", () => {
          if (newWorker.state === "installed" && navigator.serviceWorker.controller) {
            waitingWorker = newWorker;
            checkForUpdates(false);
          }
        });
      });
    }).catch(() => {});

    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!reloading) {
        reloading = true;
        location.reload();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setVersionBadges();
    window.addEventListener("online", () => {
      setVersionBadges(true);
      checkForUpdates(false);
    });
    window.addEventListener("offline", () => setVersionBadges(false));
    // Auto check shortly after boot, when returning to app, and every 30 minutes
    setTimeout(() => checkForUpdates(false), 1800);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") {
        setVersionBadges();
        checkForUpdates(false);
      }
    });
    setInterval(() => checkForUpdates(false), 30 * 60 * 1000);
  });
})();
"""


# Read existing adapter helper and extend with __MERGE_VOCAB_PACK__
STANDALONE_ADAPTER_JS = r"""
/* ── Standalone Offline Client-Side Engine (localStorage + File Importers + Export HTML Pack) ── */
(function () {
  const STORAGE_KEY = "cvs_standalone_db_v1";
  const CJK_RE = /[\u4e00-\u9fff]/;
  const LESSON_RE = /^(?:Bài|Lesson|Unit|Chương|第)\s*\d+[^\n]{0,80}/i;
  const EXT_RE = /^Từ\s*mở\s*rộng\s*\/?\s*bổ\s*sung\s*[:：]\s*(.+)/i;

  function todayStr() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  function addDays(dateStr, days) {
    const d = new Date(dateStr + "T00:00:00");
    d.setDate(d.getDate() + days);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  function stripPlain(str) {
    return String(str ?? "")
      .replace(/ü|ǖ|ǘ|ǚ|ǜ/gi, "u")
      .replace(/đ/g, "d").replace(/Đ/g, "D")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function readEmbeddedSeed() {
    try {
      const el = document.getElementById("seed-data");
      return JSON.parse(el.textContent || "{}");
    } catch {
      return { vocab: [], phrases: [], question_patterns: [], grammar_notes: [] };
    }
  }

  function makeWordRecord(item, id, source) {
    const today = todayStr();
    return {
      id,
      hanzi: String(item.hanzi || "").trim(),
      pinyin: String(item.pinyin || "").trim(),
      pinyin_plain: stripPlain(item.pinyin || ""),
      pos: String(item.pos || "").trim(),
      meaning: String(item.meaning || "").trim(),
      meaning_plain: stripPlain(item.meaning || ""),
      lesson: String(item.lesson || "Từ mới").trim(),
      topic: String(item.topic || "").trim(),
      notes: String(item.notes || "").trim(),
      example: String(item.example || "").trim(),
      is_extended: !!item.is_extended,
      is_favorite: !!item.is_favorite,
      source_file: source || item.source_file || "HSK 1",
      reps: Number(item.reps || 0),
      interval_days: Number(item.interval_days || 0),
      ease_factor: Number(item.ease_factor || 2.5),
      lapses: Number(item.lapses || 0),
      correct_count: Number(item.correct_count || 0),
      wrong_count: Number(item.wrong_count || 0),
      status: item.status || "new",
      due_date: item.due_date || today,
      last_reviewed: item.last_reviewed || null,
    };
  }

  function mergePackIntoStore(store, seed, label) {
    const existingPairs = new Set(store.words.map((w) => `${w.hanzi}|${w.meaning_plain}`));
    let merged = 0;
    (seed.vocab || []).forEach((w) => {
      const key = `${String(w.hanzi || "").trim()}|${stripPlain(w.meaning || "")}`;
      if (w.hanzi && w.meaning && !existingPairs.has(key)) {
        store.words.push(makeWordRecord(w, store.nextId++, seed.title || label || "Bản cập nhật"));
        existingPairs.add(key);
        merged += 1;
      }
    });
    const existingPhrases = new Set(store.phrases.map((p) => p.hanzi));
    (seed.phrases || []).forEach((p) => {
      if (p.hanzi && p.meaning && !existingPhrases.has(p.hanzi)) {
        store.phrases.push({ id: store.phrases.length + 1, ...p });
        existingPhrases.add(p.hanzi);
      }
    });
    const existingGrammar = new Set(store.grammar.map((g) => g.title));
    (seed.question_patterns || []).forEach((q) => {
      if (q.title && !existingGrammar.has(q.title)) {
        store.grammar.push({ id: store.grammar.length + 1, item_type: "pattern", title: q.title, pattern: q.pattern || "", content: q.examples || q.content || "" });
        existingGrammar.add(q.title);
      }
    });
    (seed.grammar_notes || []).forEach((g) => {
      if (g.title && !existingGrammar.has(g.title)) {
        store.grammar.push({ id: store.grammar.length + 1, item_type: "grammar", title: g.title, pattern: "", content: g.content || "" });
        existingGrammar.add(g.title);
      }
    });
    if (merged > 0) {
      store.imports.unshift({
        filename: label || "Cập nhật từ bản mới",
        added_words: merged,
        skipped_words: 0,
        added_phrases: 0,
        lesson_label: "Tự động gộp",
        imported_at: todayStr(),
      });
      saveStore(store);
    }
    return merged;
  }

  function loadStore() {
    const seed = readEmbeddedSeed();
    let store = null;
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) store = JSON.parse(raw);
    } catch {}

    if (!store || !Array.isArray(store.words)) {
      let nextId = 1;
      const words = (seed.vocab || []).map((w) => makeWordRecord(w, nextId++, seed.title || "HSK 1 PDF"));
      const phrases = (seed.phrases || []).map((p, i) => ({
        id: i + 1,
        category: p.category || "Cụm từ",
        hanzi: p.hanzi,
        pinyin: p.pinyin || "",
        meaning: p.meaning,
      }));
      const grammar = [
        ...(seed.question_patterns || []).map((q, i) => ({
          id: i + 1,
          item_type: "pattern",
          title: q.title,
          pattern: q.pattern || "",
          content: q.examples || q.content || "",
        })),
        ...(seed.grammar_notes || []).map((g, i) => ({
          id: (seed.question_patterns || []).length + i + 1,
          item_type: "grammar",
          title: g.title,
          pattern: "",
          content: g.content || "",
        })),
      ];
      store = {
        nextId,
        words,
        phrases,
        grammar,
        studyLogs: seed.studyLogs || {},
        imports: [
          {
            filename: `${seed.title || "HSK 1 PDF"} (dữ liệu nhúng sẵn)`,
            added_words: words.length,
            skipped_words: 0,
            added_phrases: phrases.length,
            lesson_label: "Dữ liệu gốc",
            imported_at: todayStr(),
          },
        ],
      };
      saveStore(store);
      return store;
    }

    // Auto-merge new words from embedded seed without losing progress
    mergePackIntoStore(store, seed, "Cập nhật từ phiên bản app mới");
    return store;
  }

  function saveStore(store) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch (e) {
      console.warn("Storage full or blocked:", e);
    }
  }

  const DB = loadStore();
  window.__MERGE_VOCAB_PACK__ = (pack) => mergePackIntoStore(DB, pack, "Đồng bộ từ bản cập nhật online");

  // ── Client-side lazy loader for Excel/PDF/Word libraries (when online) ──
  const loadedScripts = {};
  function loadScript(src) {
    if (loadedScripts[src]) return loadedScripts[src];
    loadedScripts[src] = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error("Cần kết nối mạng để đọc định dạng file này (hoặc dùng CSV / TXT / JSON offline)."));
      document.head.appendChild(s);
    });
    return loadedScripts[src];
  }

  function parseCsvRows(text) {
    const firstLine = text.split(/\r?\n/)[0] || "";
    const sep = firstLine.includes("\t") ? "\t" : firstLine.includes(";") ? ";" : ",";
    const rows = [];
    let row = [], cell = "", inQuotes = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i], next = text[i + 1];
      if (inQuotes) {
        if (ch === '"' && next === '"') { cell += '"'; i++; }
        else if (ch === '"') inQuotes = false;
        else cell += ch;
      } else {
        if (ch === '"') inQuotes = true;
        else if (ch === sep) { row.push(cell.trim()); cell = ""; }
        else if (ch === "\n") { row.push(cell.trim()); if (row.some(Boolean)) rows.push(row); row = []; cell = ""; }
        else if (ch !== "\r") cell += ch;
      }
    }
    if (cell.trim() || row.length) { row.push(cell.trim()); if (row.some(Boolean)) rows.push(row); }
    return rows;
  }

  const HEADER_ALIASES = {
    hanzi: ["từ vựng", "tu vung", "hán tự", "han tu", "chữ hán", "hanzi", "chinese", "word", "từ mới"],
    pinyin: ["pinyin", "phiên âm", "phien am", "phát âm", "pronunciation"],
    pos: ["loại từ", "loai tu", "từ loại", "pos", "type"],
    meaning: ["nghĩa tiếng việt", "nghia tieng viet", "nghĩa", "nghia", "meaning", "vietnamese"],
    lesson: ["bài", "bai", "bài học", "lesson", "chủ đề", "topic", "unit"],
    notes: ["ghi chú", "ghi chu", "note", "notes"],
  };

  function detectCols(header) {
    const map = {};
    header.forEach((h, i) => {
      const n = String(h || "").toLowerCase().trim();
      for (const [k, aliases] of Object.entries(HEADER_ALIASES)) {
        if (map[k] === undefined && aliases.some((a) => n === a || (a.length >= 5 && n.includes(a)))) {
          map[k] = i;
          break;
        }
      }
    });
    return map;
  }

  function rowsToWords(rows, defaultLesson) {
    const out = [];
    if (!rows.length) return out;
    const colMap = detectCols(rows[0]);
    const start = Object.keys(colMap).length >= 2 ? 1 : 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i].map((c) => String(c ?? "").trim());
      if (r.length < 2) continue;
      if (Object.keys(detectCols(r)).length >= 2) continue;
      let hanzi = "", pinyin = "", pos = "", meaning = "", lesson = defaultLesson, notes = "";
      if (colMap.hanzi !== undefined) {
        hanzi = r[colMap.hanzi] || "";
        pinyin = colMap.pinyin !== undefined ? r[colMap.pinyin] || "" : "";
        pos = colMap.pos !== undefined ? r[colMap.pos] || "" : "";
        meaning = colMap.meaning !== undefined ? r[colMap.meaning] || "" : "";
        lesson = colMap.lesson !== undefined ? (r[colMap.lesson] || defaultLesson) : defaultLesson;
        notes = colMap.notes !== undefined ? r[colMap.notes] || "" : "";
      } else if (r.length >= 4) {
        [hanzi, pinyin, pos, meaning, notes] = [r[0], r[1], r[2], r[3], r[4] || ""];
      } else if (r.length === 3) {
        [hanzi, pinyin, meaning] = [r[0], r[1], r[2]];
      } else {
        [hanzi, meaning] = [r[0], r[1]];
      }
      if (!CJK_RE.test(hanzi)) {
        const ci = r.findIndex((c) => CJK_RE.test(c));
        if (ci >= 0 && r[ci + 1]) {
          hanzi = r[ci];
          const rest = r.slice(ci + 1).filter(Boolean);
          if (rest.length >= 3) [pinyin, pos, meaning] = rest;
          else if (rest.length === 2) [pinyin, meaning] = rest;
          else meaning = rest[0];
        } else continue;
      }
      if (CJK_RE.test(hanzi) && meaning) {
        out.push({ hanzi, pinyin, pos, meaning, lesson: lesson || defaultLesson, notes, is_extended: false });
      }
    }
    return out;
  }

  function parseExtended(text, lesson) {
    const res = [];
    const re = /([\u4e00-\u9fff\s/]+?)\s*[（(]([^）)]+)[）)]/g;
    let m;
    while ((m = re.exec(text)) !== null) {
      const hzRaw = m[1].replace(/^[\s,;、。.]+|[\s,;、。.]+$/g, "");
      if (!CJK_RE.test(hzRaw)) continue;
      const inner = m[2].trim();
      const parts = inner.split(/\s*[–—\-:]\s*/);
      const hasPy = parts.length >= 2 && !VI_ACCENT_RE.test(parts[0]);
      const pyRaw = hasPy ? parts[0].trim() : "";
      const mgRaw = hasPy ? parts.slice(1).join(" - ").trim() : inner;
      const hzList = hzRaw.split("/").map((x) => x.trim()).filter((x) => CJK_RE.test(x));
      const mgList = mgRaw.split("/").map((x) => x.trim());
      const pyList = pyRaw ? pyRaw.split("/").map((x) => x.trim()) : [];
      if (hzList.length > 1 && hzList.length === mgList.length) {
        hzList.forEach((hz, i) => res.push({ hanzi: hz, pinyin: pyList[i] || "", pos: "mở rộng", meaning: mgList[i], lesson, is_extended: true }));
      } else {
        res.push({ hanzi: hzRaw, pinyin: pyRaw, pos: "mở rộng", meaning: mgRaw, lesson, is_extended: true });
      }
    }
    return res;
  }

  const GRAMMAR_PROSE_RE = /^(?:câu\s+hỏi|trật\s+tự|trợ\s+tự|phó\s+từ|câu\s+chữ|câu\s+liên\s+động|câu\s+tồn\s+hiện|phân\s+biệt|biến\s+điệu|cách\s+dùng|công\s+thức|ví\s+dụ|vd\s*[:：]|hỏi\s+sự|hỏi\s+vị|hỏi\s+thời|hỏi\s+kế|hỏi\s+xác|lưu\s+ý|phần\s+[ivx]+)/i;
  const VI_ACCENT_RE = /[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]/gi;

  function isProseNotWordJS(text) {
    const s = String(text || "").trim();
    if (!s) return true;
    if (GRAMMAR_PROSE_RE.test(s)) return true;
    const accents = (s.match(VI_ACCENT_RE) || []).length;
    if (s.length > 22 && accents >= 3) return true;
    if (s.includes(":") && accents >= 2) return true;
    return false;
  }

  function detectSectionJS(line) {
    const s = String(line || "").trim();
    const su = s.toUpperCase();
    if (/^PHẦN\s+I[\.\s:]/.test(su)) return { sec: "vocab", lesson: null };
    if (/^PHẦN\s+II[\.\s:]/.test(su)) return { sec: "phrase", lesson: null };
    if (/^PHẦN\s+III[\.\s:]/.test(su)) return { sec: "pattern", lesson: null };
    if (/^PHẦN\s+IV[\.\s:]/.test(su)) return { sec: "grammar", lesson: null };
    if (/^PHẦN\s+V[\.\s:]/.test(su)) return { sec: "grammar", lesson: null };
    const mVi = s.match(/^PHẦN\s+VI[\.\s:].*?(Bài\s*\d+\s*[:：].+)$/i);
    if (mVi) return { sec: "vocab", lesson: mVi[1].trim() };
    if (/^\d+[\.\)]\s*Từ\s+mới/i.test(s)) return { sec: "vocab", lesson: null };
    if (/^\d+[\.\)]\s*Cụm\s+từ/i.test(s)) return { sec: "phrase", lesson: null };
    if (/^\d+[\.\)]\s*(?:Các\s+dạng\s+)?câu\s+hỏi/i.test(s)) return { sec: "pattern", lesson: null };
    if (/^\d+[\.\)]\s*Ngữ\s+pháp/i.test(s)) return { sec: "grammar", lesson: null };
    if (/^\d+[\.\)]\s*(?:Lượng\s+từ|Trợ\s+từ|Phó\s+từ|Giới\s+từ|Phương\s+vị)/i.test(s)) return { sec: "grammar", lesson: null };
    return null;
  }

  function parseFreeTextStructured(text, defaultLesson) {
    const words = [];
    const phrases = [];
    const grammar = [];
    let curLesson = defaultLesson || "Từ mới nhập vào";
    let secMode = "vocab";
    let mdRows = [];
    const flushMd = () => {
      if (mdRows.length) {
        const clean = mdRows.filter((r) => !r.every((c) => /^:?-+:?$/.test(c.trim())));
        if (secMode === "vocab") {
          words.push(...rowsToWords(clean, curLesson).filter((w) => !isProseNotWordJS(w.hanzi)));
        } else if (secMode === "phrase") {
          clean.forEach((r) => {
            if (r.length >= 4 && CJK_RE.test(r[1])) phrases.push({ category: r[0] || curLesson, hanzi: r[1], pinyin: r[2] || "", meaning: r[3] || "" });
            else if (r.length >= 3 && CJK_RE.test(r[0])) phrases.push({ category: curLesson, hanzi: r[0], pinyin: r[1] || "", meaning: r[2] || "" });
          });
        }
        mdRows = [];
      }
    };
    text.split(/\r?\n/).forEach((raw) => {
      const line = raw.trim();
      if (!line) { flushMd(); return; }
      const secHit = detectSectionJS(line);
      if (secHit) {
        flushMd();
        secMode = secHit.sec;
        if (secHit.lesson) curLesson = secHit.lesson;
        return;
      }
      if (line.startsWith("|") && line.endsWith("|")) {
        mdRows.push(line.slice(1, -1).split("|").map((c) => c.trim()));
        return;
      }
      flushMd();
      if (LESSON_RE.test(line) && !line.includes("\t") && !line.includes("|")) {
        curLesson = line.replace(/\s*[（(][^）)]+[）)]\s*$/, "").trim();
        secMode = "vocab";
        return;
      }
      const cleanBullet = line.replace(/^(?:\d+[\.\)]\s*|[-•*+]\s+)/, "").trim();
      // Route pattern / grammar sections OR Vietnamese grammar prose directly into grammar!
      if (secMode === "pattern" || secMode === "grammar" || isProseNotWordJS(cleanBullet.split(/[|:\t]/)[0])) {
        if ((secMode === "pattern" || secMode === "grammar" || GRAMMAR_PROSE_RE.test(cleanBullet)) && cleanBullet.includes(":")) {
          const idx = cleanBullet.indexOf(":");
          const title = cleanBullet.slice(0, idx).trim();
          const content = cleanBullet.slice(idx + 1).trim();
          if (title.length >= 4 && content.length >= 4) {
            grammar.push({ item_type: secMode === "pattern" || /^câu hỏi/i.test(title) ? "pattern" : "grammar", title, pattern: "", content });
          }
        } else if (secMode === "grammar" && line.includes("|")) {
          const cols = line.split("|").map((c) => c.trim()).filter(Boolean);
          const hdrJoin = cols.join(" ").toLowerCase();
          if (cols.length >= 3 && CJK_RE.test(cols[0]) && !/phạm vi sử dụng|cách dùng|ý nghĩa \/ sắc thái|ví dụ/.test(hdrJoin)) {
            const title = `[Từ phụ / Ngữ pháp] ${cols[0]}${cols[1] ? ` (${cols[1]})` : ""}`;
            const content = cols.slice(2).join(" — ");
            grammar.push({ item_type: "grammar", title, pattern: "", content });
          }
        }
        return;
      }
      if (secMode === "phrase") {
        const parts = line.includes("|") ? line.split("|").map((p) => p.trim()) : line.includes("\t") ? line.split("\t").map((p) => p.trim()) : [];
        if (parts.length >= 4 && CJK_RE.test(parts[1])) phrases.push({ category: parts[0] || curLesson, hanzi: parts[1], pinyin: parts[2] || "", meaning: parts[3] || "" });
        else if (parts.length >= 3 && CJK_RE.test(parts[0])) phrases.push({ category: curLesson, hanzi: parts[0], pinyin: parts[1] || "", meaning: parts[2] || "" });
        return;
      }
      const em = line.match(EXT_RE);
      if (em) { words.push(...parseExtended(em[1], curLesson)); return; }
      if (!CJK_RE.test(cleanBullet)) return;
      const pm = cleanBullet.match(/^([\u4e00-\u9fff\s/·,]+?)\s*[（(]([^）)]+)[）)]\s*[-–—:=|]\s*(.+)$/);
      if (pm && !isProseNotWordJS(pm[1])) {
        words.push({ hanzi: pm[1].trim(), pinyin: pm[2].trim(), pos: "", meaning: pm[3].trim(), lesson: curLesson, is_extended: false });
        return;
      }
      let parts = [];
      for (const sep of ["\t", "|", ";"]) {
        if (cleanBullet.includes(sep)) { parts = cleanBullet.split(sep).map((p) => p.trim()); break; }
      }
      if (!parts.length) parts = cleanBullet.split(/\s+(?:[-–—]|:)\s+/).map((p) => p.trim()).filter(Boolean);
      if (parts.length < 2 && cleanBullet.includes(",") && CJK_RE.test(cleanBullet.split(",")[0])) parts = cleanBullet.split(",").map((p) => p.trim());
      if (parts.length >= 4 && CJK_RE.test(parts[0]) && !isProseNotWordJS(parts[0])) {
        words.push({ hanzi: parts[0], pinyin: parts[1], pos: parts[2], meaning: parts[3], lesson: curLesson, notes: parts[4] || "", is_extended: false });
      } else if (parts.length === 3 && CJK_RE.test(parts[0]) && !isProseNotWordJS(parts[0])) {
        words.push({ hanzi: parts[0], pinyin: parts[1], pos: "", meaning: parts[2], lesson: curLesson, is_extended: false });
      } else if (parts.length === 2 && CJK_RE.test(parts[0]) && parts[1] && !isProseNotWordJS(parts[0])) {
        words.push({ hanzi: parts[0], pinyin: "", pos: "", meaning: parts[1], lesson: curLesson, is_extended: false });
      } else if (cleanBullet.includes("(") || cleanBullet.includes("（")) {
        words.push(...parseExtended(cleanBullet, curLesson).filter((w) => !isProseNotWordJS(w.hanzi)));
      }
    });
    flushMd();
    return { words, phrases, grammar };
  }

  function parseFreeText(text, defaultLesson) {
    return parseFreeTextStructured(text, defaultLesson).words;
  }

  // ── Smart Client-Side Chinese POS & Phrase Auto-Classifier ──
  const POS_ALIAS = {
    "danh từ": "danh từ", "dt": "danh từ", "n": "danh từ", "n.": "danh từ", "noun": "danh từ",
    "động từ": "động từ", "đt": "động từ", "v": "động từ", "v.": "động từ", "verb": "động từ",
    "dt / đt": "động từ", "đt / dt": "động từ", "n/v": "động từ", "v/n": "động từ",
    "động-tân": "động-tân", "đt-tân": "động-tân", "ly hợp": "động-tân",
    "tính từ": "tính từ", "tt": "tính từ", "adj": "tính từ", "adj.": "tính từ",
    "đại từ": "đại từ", "pron": "đại từ", "pron.": "đại từ",
    "phó từ": "phó từ", "adv": "phó từ", "adv.": "phó từ",
    "trợ từ": "trợ từ", "part": "trợ từ", "part.": "trợ từ",
    "trợ đt": "trợ đt", "trợ động từ": "trợ đt", "modal": "trợ đt",
    "lượng từ": "lượng từ", "lt": "lượng từ", "mw": "lượng từ", "clf": "lượng từ",
    "giới từ": "giới từ", "giới/đt": "giới từ", "prep": "giới từ",
    "liên từ": "liên từ", "conj": "liên từ",
    "số từ": "số từ", "num": "số từ",
    "phương vị": "phương vị", "phương vị từ": "phương vị",
    "thán từ": "thán từ", "int": "thán từ",
    "hậu tố": "hậu tố", "tên riêng": "tên riêng",
    "cụm danh từ": "cụm danh từ", "cụm động từ": "cụm động từ", "cụm tính từ": "cụm tính từ", "cụm từ": "cụm từ",
  };
  const CLF_SET = new Set(["个","只","口","位","本","件","条","杯","碗","张","台","辆","次","遍","岁","块","元","分","分钟","刻","点","斤","公斤","种","些","双","对","套","瓶","盘","盒","包","间","家","把","支","棵","朵","封","篇","首","部","门","层","排","群","批","句","段","页","课","节","场","趟","回","顿","名"]);
  const PART_SET = new Set(["的","地","得","了","着","过","吗","呢","吧","啊","呀","嘛","啦","哇","咯","呗"]);
  const PRON_SET = new Set(["我","你","您","他","她","它","我们","你们","他们","她们","它们","咱们","大家","自己","这","那","这个","那个","这些","那些","这儿","那儿","这边","那边","谁","什么","哪","哪个","哪儿","哪里","多少","几","怎么","怎么样","为什么"]);
  const ADV_SET = new Set(["不","没","没有","很","太","真","非常","特别","挺","最","更","比较","有点","也","都","还","再","又","就","才","已经","正在","刚","刚刚","马上","常","常常","经常","总是","一直","一定","可能","大概","也许","只","一起","别","不要","不用"]);
  const PREP_SET = new Set(["在","从","到","给","跟","对","向","往","离","把","被","比","为","为了","关于","除了"]);
  const CONJ_SET = new Set(["和","或者","还是","但是","可是","不过","因为","所以","虽然","如果","而且","然后","因此"]);
  const NUM_SET = new Set(["零","一","二","两","三","四","五","六","七","八","九","十","百","千","万","亿","半"]);
  const LOC_SET = new Set(["上","下","前","后","左","右","里","外","中","内","东","南","西","北","上面","下面","前面","后面","里面","外面","旁边","对面","中间","附近"]);
  const MODAL_SET = new Set(["会","能","能够","可以","想","要","想要","应该","必须","愿意","敢","需要","打算","准备"]);
  const VO_SET = new Set(["做饭","吃饭","喝茶","喝水","上班","下班","上课","下课","看书","看电影","看电视","睡觉","起床","开会","见面","回家","买东西","聊天","散步","跑步","游泳","唱歌","跳舞","画画","洗澡","工作","吃辣","问问题"]);
  const VERB_SET = new Set(["是","有","去","来","回","走","跑","坐","站","吃","喝","买","卖","看","听","说","读","写","学","学习","教","问","回答","叫","做","玩","开","关","拿","带","放","找","等","给","送","借","换","穿","洗","睡","爱","喜欢","懂","知道","认识","觉得","希望","休息","迟到","看见","听见","准备"]);
  const ADJ_SET = new Set(["好","坏","大","小","多","少","长","短","高","矮","胖","瘦","快","慢","早","晚","新","旧","冷","热","贵","便宜","难","容易","远","近","忙","累","饿","渴","开心","高兴","漂亮","好看","好吃","好喝","可爱","聪明","重要","干净","安静","甜","辣","错","对","真","客气"]);
  const GREETING_SET = new Set(["你好","您好","大家好","你们好","早上好","晚上好","下午好","不客气","不用谢","对不起","没关系","再见","明天见","谢谢"]);
  const NOUN_SF = ["老师","学生","医生","病人","朋友","警察","职员","店","馆","院","校","局","车","机","书","茶","饭","菜","面","水","酒","奶","包","子","语","文","国","人","日","天","月","年","号","午","间","房","脑","话","影","花","狗","猫","鸟","衣","服"];

  function classifyPhraseJS(hz, mgL) {
    if (GREETING_SET.has(hz)) return "cụm từ";
    if (/^(很|太|真|非常|挺|特别)/.test(hz) && hz.length <= 5) return "cụm tính từ";
    if (/^([零一二两三四五六七八九十百千万几多少这那]|很多|一些)[个只口位本件条杯碗张台辆次遍岁块元种双对套瓶间家]/.test(hz)) return "cụm danh từ";
    if (hz.includes("的") && !hz.endsWith("的") && hz.length >= 3) return "cụm danh từ";
    if (/(上|下|前|后|里|外|旁边|对面)$/.test(hz) && !/^[在去来]/.test(hz)) return "cụm danh từ";
    if (/^[请去来想要会能坐打做吃喝买卖看听说读写学问帮给带找穿洗玩开关上下]/.test(hz)) return "cụm động từ";
    if (/^(đi |ăn |uống |mua |bán |xem |nghe |nói |đọc |viết |học |làm |nấu |mời |hỏi |chơi |ngủ |gặp )/.test(mgL)) return "cụm động từ";
    return "cụm từ";
  }

  function classifyEntryJS(hanzi, meaning, pos, pinyin) {
    const primary = String(hanzi || "").replace(/[（(][^）)]*[）)]/g, "").split("/")[0].trim();
    const mgL = String(meaning || "").trim().toLowerCase();
    const pyS = String(pinyin || "").trim();
    const pNorm = POS_ALIAS[String(pos || "").trim().toLowerCase()] || "";
    if (pNorm) return pNorm === "cụm từ" && !GREETING_SET.has(primary) ? classifyPhraseJS(primary, mgL) : pNorm;
    if (pyS && /^[A-Z]/.test(pyS) && primary.length <= 4 && !/^(我|你|他|她|它|这|那)/.test(primary) && !/(thầy |cô |anh |chị )/.test(mgL)) return "tên riêng";
    if (GREETING_SET.has(primary)) return "cụm từ";
    if (PRON_SET.has(primary)) return "đại từ";
    if (PART_SET.has(primary)) return "trợ từ";
    if (MODAL_SET.has(primary)) return "trợ đt";
    if (CLF_SET.has(primary)) return "lượng từ";
    if (ADV_SET.has(primary)) return "phó từ";
    if (CONJ_SET.has(primary)) return "liên từ";
    if (PREP_SET.has(primary)) return "giới từ";
    if (NUM_SET.has(primary)) return "số từ";
    if (LOC_SET.has(primary)) return "phương vị";
    if (VO_SET.has(primary)) return "động-tân";
    if (ADJ_SET.has(primary)) return "tính từ";
    if (VERB_SET.has(primary)) return "động từ";
    if (mgL.includes("lượng từ")) return "lượng từ";
    if (mgL.includes("trợ từ")) return "trợ từ";
    if (mgL.includes("phó từ")) return "phó từ";
    const cjkOnly = primary.replace(/[^\u4e00-\u9fff]/g, "");
    if (/^([零一二两三四五六七八九十百千万几多少这那]|很多|一些|许多)[个只口位本件条杯碗张台辆次遍岁块元种双对套瓶间家]/.test(cjkOnly) && cjkOnly.length >= 3) return "cụm danh từ";
    if (cjkOnly.includes("的") && !cjkOnly.endsWith("的") && cjkOnly.length >= 3) return "cụm danh từ";
    if (primary.includes(" ") || cjkOnly.length >= 4) return classifyPhraseJS(primary, mgL);
    if (cjkOnly.length === 3) return NOUN_SF.some((sf) => cjkOnly.endsWith(sf)) ? "danh từ" : classifyPhraseJS(primary, mgL);
    if (NOUN_SF.some((sf) => cjkOnly.endsWith(sf))) return "danh từ";
    if (/^(ăn|uống|đi|đến|về|mua|bán|xem|nhìn|nghe|nói|đọc|viết|học|dạy|làm|nấu|ngủ|mời|hỏi|chơi|nghỉ|thích|yêu|biết|muốn)/.test(mgL)) return "động từ";
    return "danh từ";
  }

  function isPhrasePosJS(pos) { return ["cụm danh từ","cụm động từ","cụm tính từ","cụm từ"].includes(pos); }
  function phraseCatJS(pos) { return ({ "cụm danh từ": "Cụm danh từ", "cụm động từ": "Cụm động từ", "cụm tính từ": "Cụm tính từ", "cụm từ": "Cụm từ giao tiếp" })[pos] || "Cụm từ bổ sung"; }

  function enrichWithPOS(words) {
    const pos_summary = {};
    const phrases = [];
    const seenPh = new Set();
    const enriched = words.map((w) => {
      const pos = classifyEntryJS(w.hanzi, w.meaning, w.pos, w.pinyin);
      pos_summary[pos] = (pos_summary[pos] || 0) + 1;
      if (isPhrasePosJS(pos) && !seenPh.has(w.hanzi)) {
        phrases.push({ category: phraseCatJS(pos), hanzi: w.hanzi, pinyin: w.pinyin || "", meaning: w.meaning || "" });
        seenPh.add(w.hanzi);
      }
      return { ...w, pos };
    });
    return { words: enriched, phrases, pos_summary };
  }

  // Upgrade any legacy abbreviated/blank POS labels AND clean out any grammar/question prose that accidentally leaked into DB.words!
  (function upgradeAndSanitizeDB() {
    let changed = false;
    const existingPh = new Set(DB.phrases.map((p) => p.hanzi));
    const existingGr = new Set(DB.grammar.map((g) => g.title));
    const keptWords = [];
    DB.words.forEach((w) => {
      if (isProseNotWordJS(w.hanzi)) {
        // Move leaked question/grammar row into DB.grammar cleanly
        const title = String(w.hanzi || "").slice(0, 140);
        const content = [w.pinyin, w.meaning].filter(Boolean).join(" | ");
        const item_type = /^câu hỏi/i.test(title) ? "pattern" : "grammar";
        if (title && content && !existingGr.has(title)) {
          DB.grammar.push({ id: DB.grammar.length + 1, item_type, title, pattern: "", content });
          existingGr.add(title);
        }
        changed = true;
        return;
      }
      // Clean merged "A / B" duplicate rows from old extended parser when individual words already exist
      if (w.hanzi.includes(" / ") && w.is_extended && w.lesson === "Bài 9") {
        changed = true;
        return;
      }
      if (!w.pos || w.pos === "mở rộng" || w.pos === "dt / đt" || w.pos === "giới/đt") {
        const np = classifyEntryJS(w.hanzi, w.meaning, w.pos, w.pinyin);
        if (np !== w.pos) { w.pos = np; changed = true; }
        if (isPhrasePosJS(np) && !existingPh.has(w.hanzi)) {
          DB.phrases.push({ id: DB.phrases.length + 1, category: phraseCatJS(np), hanzi: w.hanzi, pinyin: w.pinyin || "", meaning: w.meaning });
          existingPh.add(w.hanzi);
          changed = true;
        }
      }
      keptWords.push(w);
    });
    if (keptWords.length !== DB.words.length) {
      DB.words = keptWords;
      changed = true;
    }
    if (changed) saveStore(DB);
  })();

  function annotateDuplicates(words, dedupMode) {
    const enr = enrichWithPOS(words);
    const existingHz = new Set(DB.words.map((w) => w.hanzi));
    const existingPairs = new Set(DB.words.map((w) => `${w.hanzi}|${w.meaning_plain}`));
    const seenHz = new Set(), seenPairs = new Set();
    let newCount = 0, dupCount = 0;
    const out = enr.words.map((w) => {
      const hz = String(w.hanzi || "").trim();
      const pair = `${hz}|${stripPlain(w.meaning || "")}`;
      let isDup = false;
      if (dedupMode === "hanzi") isDup = existingHz.has(hz) || seenHz.has(hz);
      else if (dedupMode === "hanzi_and_meaning") isDup = existingPairs.has(pair) || seenPairs.has(pair);
      seenHz.add(hz); seenPairs.add(pair);
      if (isDup) dupCount++; else newCount++;
      return { ...w, is_duplicate: isDup };
    });
    return { words: out, phrases: enr.phrases, pos_summary: enr.pos_summary, new_count: newCount, dup_count: dupCount };
  }

  async function parseUploadedFile(file, defaultLesson, dedupMode) {
    const ext = "." + (file.name.split(".").pop() || "").toLowerCase();
    const stem = file.name.replace(/\.[^.]+$/, "");
    const fallbackLesson = defaultLesson || `Từ mới: ${stem}`;
    let words = [], extraPhrases = [], grammar = [];

    if (ext === ".json") {
      const data = JSON.parse(await file.text());
      const arr = Array.isArray(data) ? data : (data.vocab || data.words || []);
      words = arr.filter((x) => x && x.hanzi && x.meaning && !isProseNotWordJS(x.hanzi)).map((x) => ({ ...x, lesson: x.lesson || fallbackLesson }));
      extraPhrases = Array.isArray(data.phrases) ? data.phrases : [];
      grammar = [...(data.question_patterns || []).map((q) => ({ item_type: "pattern", title: q.title, pattern: q.pattern || "", content: q.examples || q.content || "" })), ...(data.grammar_notes || []).map((g) => ({ item_type: "grammar", title: g.title, pattern: "", content: g.content || "" }))];
    } else if (ext === ".csv" || ext === ".tsv") {
      words = rowsToWords(parseCsvRows(await file.text()), fallbackLesson).filter((w) => !isProseNotWordJS(w.hanzi));
    } else if (ext === ".txt" || ext === ".md") {
      const st = parseFreeTextStructured(await file.text(), fallbackLesson);
      words = st.words; extraPhrases = st.phrases; grammar = st.grammar;
    } else if (ext === ".xlsx" || ext === ".xls" || ext === ".xlsm") {
      await loadScript("https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js");
      const wb = window.XLSX.read(await file.arrayBuffer(), { type: "array" });
      wb.SheetNames.forEach((sn) => {
        const rows = window.XLSX.utils.sheet_to_json(wb.Sheets[sn], { header: 1, defval: "" });
        const ln = defaultLesson || (wb.SheetNames.length > 1 || !/^sheet\d*$/i.test(sn) ? sn : fallbackLesson);
        words.push(...rowsToWords(rows, ln).filter((w) => !isProseNotWordJS(w.hanzi)));
      });
    } else if (ext === ".docx") {
      await loadScript("https://cdn.jsdelivr.net/npm/mammoth@1.8.0/mammoth.browser.min.js");
      const result = await window.mammoth.extractRawText({ arrayBuffer: await file.arrayBuffer() });
      const st = parseFreeTextStructured(result.value || "", fallbackLesson);
      words = st.words; extraPhrases = st.phrases; grammar = st.grammar;
    } else if (ext === ".pdf") {
      await loadScript("https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.min.js");
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.worker.min.js";
      const pdf = await window.pdfjsLib.getDocument({ data: await file.arrayBuffer() }).promise;
      let fullText = "";
      for (let p = 1; p <= pdf.numPages; p++) {
        const page = await pdf.getPage(p);
        const content = await page.getTextContent();
        const linesMap = new Map();
        content.items.forEach((it) => {
          const y = Math.round(it.transform[5] / 4) * 4;
          if (!linesMap.has(y)) linesMap.set(y, []);
          linesMap.get(y).push({ x: it.transform[4], str: it.str });
        });
        [...linesMap.keys()].sort((a, b) => b - a).forEach((y) => {
          const row = linesMap.get(y).sort((a, b) => a.x - b.x).map((i) => i.str.trim()).filter(Boolean).join(" | ");
          fullText += row + "\n";
        });
        fullText += "\n";
      }
      const st = parseFreeTextStructured(fullText, fallbackLesson);
      words = st.words; extraPhrases = st.phrases; grammar = st.grammar;
    } else {
      throw new Error(`Chưa hỗ trợ định dạng '${ext}'. Hãy dùng PDF, Excel (.xlsx), Word (.docx), CSV, TXT, MD hoặc JSON.`);
    }
    const ann = annotateDuplicates(words, dedupMode);
    const mergedPhrases = [...extraPhrases, ...ann.phrases.filter((p) => !extraPhrases.some((e) => e.hanzi === p.hanzi))];
    return { filename: file.name, file_hash: `${file.name}-${file.size}`, ...ann, phrases: mergedPhrases, grammar };
  }

  window.exportStandaloneHTML = function (includeProgress = false) {
    const seedPayload = {
      title: "Học Từ Mới Tiếng Trung (Cập nhật)",
      vocab: DB.words.map((w) => {
        const base = { hanzi: w.hanzi, pinyin: w.pinyin, pos: w.pos, meaning: w.meaning, lesson: w.lesson, topic: w.topic, notes: w.notes, example: w.example, is_extended: !!w.is_extended };
        if (includeProgress) {
          Object.assign(base, { is_favorite: !!w.is_favorite, reps: w.reps, interval_days: w.interval_days, ease_factor: w.ease_factor, lapses: w.lapses, correct_count: w.correct_count, wrong_count: w.wrong_count, status: w.status, due_date: w.due_date, last_reviewed: w.last_reviewed });
        }
        return base;
      }),
      phrases: DB.phrases.map(({ category, hanzi, pinyin, meaning }) => ({ category, hanzi, pinyin, meaning })),
      question_patterns: DB.grammar.filter((g) => g.item_type === "pattern").map((g) => ({ title: g.title, pattern: g.pattern, examples: g.content })),
      grammar_notes: DB.grammar.filter((g) => g.item_type === "grammar").map((g) => ({ title: g.title, content: g.content })),
    };
    if (includeProgress) seedPayload.studyLogs = DB.studyLogs;

    const safeJson = JSON.stringify(seedPayload).replace(/<\//g, "<\\/");
    const replaced = document.documentElement.outerHTML.replace(
      /(<script[^>]*id="seed-data"[^>]*>)[\s\S]*?(<\/script>)/i,
      (_, open, close) => `${open}${safeJson}${close}`
    );
    const blob = new Blob(["<!DOCTYPE html>\n" + replaced], { type: "text/html;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = includeProgress ? `HocTuMoiTiengTrung_Backup_${todayStr()}.html` : `HocTuMoiTiengTrung_GuiBanBe_${DB.words.length}tu.html`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    return DB.words.length;
  };

  window.exportCSVFile = function () {
    const rows = [["Hán tự", "Pinyin", "Loại từ", "Nghĩa tiếng Việt", "Bài học", "Chủ đề", "Ghi chú", "Mở rộng", "Trạng thái"]];
    DB.words.forEach((w) => rows.push([w.hanzi, w.pinyin, w.pos, w.meaning, w.lesson, w.topic, w.notes, w.is_extended ? "1" : "0", w.status]));
    const csv = "\ufeff" + rows.map((r) => r.map((c) => `"${String(c ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "tu_vung_tieng_trung.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  };

  window.__STANDALONE_MODE__ = true;
  window.__STANDALONE_API__ = async function (url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const u = new URL(url, "http://local.app");
    const path = u.pathname;
    const sp = u.searchParams;
    const today = todayStr();

    if (path === "/api/stats") {
      const logKeys = Object.keys(DB.studyLogs || {}).filter((k) => (DB.studyLogs[k].reviews_count || 0) > 0).sort();
      let streak = 0, cursor = today;
      if (!logKeys.includes(cursor)) cursor = addDays(cursor, -1);
      while (logKeys.includes(cursor)) { streak++; cursor = addDays(cursor, -1); }
      return {
        total: DB.words.length,
        mastered: DB.words.filter((w) => w.status === "mastered").length,
        learning: DB.words.filter((w) => w.status === "learning").length,
        new_count: DB.words.filter((w) => w.status === "new").length,
        due_today: DB.words.filter((w) => !w.due_date || w.due_date <= today).length,
        favorites: DB.words.filter((w) => w.is_favorite).length,
        extended_total: DB.words.filter((w) => w.is_extended).length,
        phrase_count: DB.phrases.length,
        grammar_count: DB.grammar.length,
        lesson_count: new Set(DB.words.map((w) => w.lesson)).size,
        today_reviews: (DB.studyLogs[today] || {}).reviews_count || 0,
        today_correct: (DB.studyLogs[today] || {}).correct_count || 0,
        streak,
        recent_logs: logKeys.slice(-7).map((k) => ({ study_date: k, ...DB.studyLogs[k] })),
        recent_imports: DB.imports.slice(0, 10),
        has_gemini_key: false,
        import_folder: "Bản dùng độc lập (kéo thả file trực tiếp ở cột trái)",
        pending_files: [],
      };
    }

    if (path === "/api/lessons") {
      const map = new Map();
      DB.words.forEach((w) => {
        if (!map.has(w.lesson)) map.set(w.lesson, { lesson: w.lesson, topic: w.topic, total: 0, mastered: 0, learning: 0, new_count: 0, due_count: 0, extended_count: 0 });
        const l = map.get(w.lesson);
        l.total++;
        if (w.status === "mastered") l.mastered++;
        else if (w.status === "learning") l.learning++;
        else l.new_count++;
        if (w.status !== "mastered" && (!w.due_date || w.due_date <= today)) l.due_count++;
        if (w.is_extended) l.extended_count++;
        if (!l.topic && w.topic) l.topic = w.topic;
      });
      return [...map.values()];
    }

    if (path === "/api/words" && method === "GET") {
      const q = (sp.get("q") || "").trim().toLowerCase();
      const qp = stripPlain(q);
      const lesson = sp.get("lesson") || "all";
      const pos = sp.get("pos") || "all";
      const status = sp.get("status") || "all";
      const ext = sp.get("extended") || "all";
      const favOnly = sp.get("favorites") === "1";
      const dueOnly = sp.get("due") === "1";
      return DB.words.filter((w) => {
        if (lesson !== "all" && w.lesson !== lesson) return false;
        if (pos !== "all" && w.pos !== pos) return false;
        if (status !== "all" && w.status !== status) return false;
        if (ext === "main" && w.is_extended) return false;
        if (ext === "extended" && !w.is_extended) return false;
        if (favOnly && !w.is_favorite) return false;
        if (dueOnly && w.due_date && w.due_date > today) return false;
        if (q) {
          const hit = w.hanzi.toLowerCase().includes(q) || w.pinyin.toLowerCase().includes(q) || w.pinyin_plain.includes(qp) || w.meaning.toLowerCase().includes(q) || w.meaning_plain.includes(qp) || (w.notes || "").toLowerCase().includes(q);
          if (!hit) return false;
        }
        return true;
      });
    }

    if (path === "/api/words/reclassify" && method === "POST") {
      let updated = 0, added_phrases = 0;
      const existingPh = new Set(DB.phrases.map((p) => p.hanzi));
      DB.words.forEach((w) => {
        const np = classifyEntryJS(w.hanzi, w.meaning, w.pos, w.pinyin);
        if (np !== w.pos) { w.pos = np; updated++; }
        if (isPhrasePosJS(np) && !existingPh.has(w.hanzi)) {
          DB.phrases.push({ id: DB.phrases.length + 1, category: phraseCatJS(np), hanzi: w.hanzi, pinyin: w.pinyin || "", meaning: w.meaning });
          existingPh.add(w.hanzi);
          added_phrases++;
        }
      });
      saveStore(DB);
      return { updated, added_phrases };
    }

    if (path === "/api/words" && method === "POST") {
      const body = JSON.parse(options.body || "{}");
      if (!body.hanzi || !body.meaning) throw new Error("Vui lòng nhập đầy đủ Hán tự và Nghĩa tiếng Việt.");
      const w = makeWordRecord(body, DB.nextId++, "Thêm thủ công");
      DB.words.push(w); saveStore(DB); return w;
    }

    const wordMatch = path.match(/^\/api\/words\/(\d+)$/);
    if (wordMatch) {
      const idx = DB.words.findIndex((w) => w.id === Number(wordMatch[1]));
      if (idx === -1) throw new Error("Không tìm thấy từ vựng.");
      if (method === "PUT") {
        const body = JSON.parse(options.body || "{}");
        const w = DB.words[idx];
        ["hanzi", "pinyin", "pos", "meaning", "lesson", "topic", "notes", "example"].forEach((k) => { if (body[k] !== undefined) w[k] = String(body[k]).trim(); });
        if (body.pinyin !== undefined) w.pinyin_plain = stripPlain(w.pinyin);
        if (body.meaning !== undefined) w.meaning_plain = stripPlain(w.meaning);
        if (body.is_extended !== undefined) w.is_extended = !!body.is_extended;
        if (body.is_favorite !== undefined) w.is_favorite = !!body.is_favorite;
        saveStore(DB); return w;
      }
      if (method === "DELETE") { DB.words.splice(idx, 1); saveStore(DB); return { ok: true }; }
    }

    const revMatch = path.match(/^\/api\/words\/(\d+)\/review$/);
    if (revMatch && method === "POST") {
      const w = DB.words.find((x) => x.id === Number(revMatch[1]));
      if (!w) throw new Error("Không tìm thấy từ vựng.");
      const { rating = 3 } = JSON.parse(options.body || "{}");
      if (rating === 1) { w.reps = 0; w.interval_days = 0; w.lapses++; w.wrong_count++; w.ease_factor = Math.max(1.3, w.ease_factor - 0.2); w.status = "learning"; w.due_date = today; }
      else if (rating === 2) { w.reps = Math.max(1, w.reps + 1); w.interval_days = w.interval_days <= 1 ? 1 : Math.max(2, Math.round(w.interval_days * 1.2)); w.correct_count++; w.ease_factor = Math.max(1.3, w.ease_factor - 0.15); w.status = "learning"; w.due_date = addDays(today, w.interval_days); }
      else if (rating === 3) { w.reps++; w.interval_days = w.reps === 1 ? 1 : w.reps === 2 ? 4 : Math.max(5, Math.round(w.interval_days * w.ease_factor)); w.correct_count++; w.status = w.interval_days >= 7 ? "mastered" : "learning"; w.due_date = addDays(today, w.interval_days); }
      else { w.reps++; w.interval_days = w.reps === 1 ? 4 : w.reps === 2 ? 10 : Math.max(10, Math.round(w.interval_days * w.ease_factor * 1.3)); w.ease_factor = Math.min(3.2, w.ease_factor + 0.15); w.correct_count++; w.status = "mastered"; w.due_date = addDays(today, w.interval_days); }
      w.last_reviewed = new Date().toISOString();
      if (!DB.studyLogs[today]) DB.studyLogs[today] = { reviews_count: 0, correct_count: 0 };
      DB.studyLogs[today].reviews_count++;
      if (rating >= 2) DB.studyLogs[today].correct_count++;
      saveStore(DB); return w;
    }

    if (path === "/api/progress/reset" && method === "POST") {
      const { lesson = "all" } = JSON.parse(options.body || "{}");
      let cnt = 0;
      DB.words.forEach((w) => { if (lesson === "all" || w.lesson === lesson) { w.reps = 0; w.interval_days = 0; w.ease_factor = 2.5; w.lapses = 0; w.correct_count = 0; w.wrong_count = 0; w.status = "new"; w.due_date = today; w.last_reviewed = null; cnt++; } });
      saveStore(DB); return { reset: cnt };
    }

    if (path === "/api/phrases") {
      const q = (sp.get("q") || "").trim().toLowerCase();
      return DB.phrases.filter((p) => !q || `${p.hanzi} ${p.pinyin} ${p.meaning} ${p.category}`.toLowerCase().includes(q));
    }

    if (path === "/api/grammar") return DB.grammar;
    if (path === "/api/import/folder") return { folder: "Bản độc lập trên điện thoại / máy tính — hãy kéo thả file hoặc bấm Xuất HTML bên dưới để gửi cho bạn bè!", files: [] };
    if (path === "/api/import/folder/scan") return { total_added: 0, total_skipped: 0, files: [] };
    if (path === "/api/import/preview" && method === "POST") {
      const fd = options.body;
      return await parseUploadedFile(fd.get("file"), (fd.get("default_lesson") || "").trim(), fd.get("dedup_mode") || "hanzi_and_meaning");
    }
    if (path === "/api/import/preview-text" && method === "POST") {
      const body = JSON.parse(options.body || "{}");
      const st = parseFreeTextStructured(body.text || "", body.default_lesson || "Từ mới tự dán");
      const ann = annotateDuplicates(st.words, body.dedup_mode || "hanzi_and_meaning");
      const mergedPh = [...st.phrases, ...ann.phrases.filter((p) => !st.phrases.some((e) => e.hanzi === p.hanzi))];
      return { filename: "Văn bản dán trực tiếp", file_hash: "", ...ann, phrases: mergedPh, grammar: st.grammar };
    }
    if (path === "/api/import/commit" && method === "POST") {
      const body = JSON.parse(options.body || "{}");
      const dedupMode = body.dedup_mode || "hanzi_and_meaning";
      const existingHz = new Set(DB.words.map((w) => w.hanzi));
      const existingPairs = new Set(DB.words.map((w) => `${w.hanzi}|${w.meaning_plain}`));
      const existingPh = new Set(DB.phrases.map((p) => p.hanzi));
      const existingGr = new Set(DB.grammar.map((g) => g.title));
      let added = 0, skipped = 0, addedPh = 0, addedGr = 0;
      const lessonsTouched = new Set();
      (body.words || []).forEach((w) => {
        const hz = String(w.hanzi || "").trim(), mg = String(w.meaning || "").trim();
        if (!hz || !mg || isProseNotWordJS(hz)) { skipped++; return; }
        const pair = `${hz}|${stripPlain(mg)}`;
        if (dedupMode === "hanzi" && existingHz.has(hz)) { skipped++; return; }
        if (dedupMode === "hanzi_and_meaning" && existingPairs.has(pair)) { skipped++; return; }
        const pos = classifyEntryJS(hz, mg, w.pos, w.pinyin);
        const rec = makeWordRecord({ ...w, pos, lesson: body.default_lesson || w.lesson || `Từ mới (${body.filename})` }, DB.nextId++, body.filename);
        DB.words.push(rec); existingHz.add(hz); existingPairs.add(pair); lessonsTouched.add(rec.lesson); added++;
        if (isPhrasePosJS(pos) && !existingPh.has(hz)) {
          DB.phrases.push({ id: DB.phrases.length + 1, category: phraseCatJS(pos), hanzi: hz, pinyin: rec.pinyin, meaning: rec.meaning });
          existingPh.add(hz); addedPh++;
        }
      });
      (body.phrases || []).forEach((p) => {
        if (p.hanzi && p.meaning && !existingPh.has(p.hanzi)) {
          DB.phrases.push({ id: DB.phrases.length + 1, category: p.category || "Cụm từ bổ sung", hanzi: p.hanzi, pinyin: p.pinyin || "", meaning: p.meaning });
          existingPh.add(p.hanzi); addedPh++;
        }
      });
      (body.grammar || []).forEach((g) => {
        if (g.title && g.content && !existingGr.has(g.title)) {
          DB.grammar.push({ id: DB.grammar.length + 1, item_type: g.item_type === "pattern" ? "pattern" : "grammar", title: g.title, pattern: g.pattern || "", content: g.content });
          existingGr.add(g.title); addedGr++;
        }
      });
      DB.imports.unshift({ filename: body.filename || "import", added_words: added, skipped_words: skipped, added_phrases: addedPh, lesson_label: [...lessonsTouched].slice(0, 3).join(", "), imported_at: today });
      saveStore(DB);
      return { added_words: added, skipped_words: skipped, added_phrases: addedPh, added_grammar: addedGr };
    }

    throw new Error("Không hỗ trợ endpoint: " + path);
  };
})();
"""

EXTRA_MOBILE_AND_SHARE_CSS = r"""
.share-panel { border: 1.5px solid var(--gold); background: linear-gradient(135deg, var(--gold-soft), var(--surface)); }
@media (max-width: 768px) {
  .sidebar { position: fixed; bottom: 0; left: 0; right: 0; top: auto; height: auto; z-index: 90; padding: 6px 6px calc(6px + env(safe-area-inset-bottom)); border-right: none; border-bottom: none; border-top: 1px solid var(--border); box-shadow: 0 -6px 20px rgba(0, 0, 0, 0.08); gap: 0; }
  .brand, .sidebar-footer { display: none; }
  .nav { flex-direction: row; justify-content: flex-start; gap: 4px; flex-wrap: nowrap; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
  .nav::-webkit-scrollbar { display: none; }
  .nav-item { flex-direction: column; gap: 2px; padding: 6px 8px; font-size: 0.65rem; min-width: 62px; flex: 0 0 auto; text-align: center; }
  .nav-item > span:not(.nav-icon):not(.nav-badge) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .nav-icon { font-size: 1.15rem; width: auto; }
  .nav-badge { display: none; }
  .main { padding: 14px 14px calc(86px + env(safe-area-inset-bottom)); }
  .topbar h1 { font-size: 1.3rem; }
  .fc-main-text { font-size: 3.4rem; }
  .flashcard { min-height: 310px; }
}
"""


def build(args=None) -> None:
    if args is None:
        parser = argparse.ArgumentParser(description="Build standalone single-file HTML & auto-updating PWA.")
        parser.add_argument("--version", type=str, default=None, help="Set explicit version, e.g. 1.2.0")
        parser.add_argument("--bump", choices=["major", "minor", "patch"], default=None, help="Auto bump version")
        parser.add_argument("--note", type=str, default="", help="Changelog notes separated by ';'")
        parser.add_argument("--update-url", type=str, default=None, help="Hosted PWA base URL (e.g. https://xxx.netlify.app)")
        args = parser.parse_args()

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    PWA_DIR.mkdir(parents=True, exist_ok=True)

    if not (ICON_DIR / "icon-192.png").exists():
        import generate_icons
        generate_icons.main()

    seed_data = load_live_seed()
    meta = load_or_update_version(args, vocab_count=len(seed_data["vocab"]))
    ver = meta["version"]
    meta_json = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")
    seed_json = json.dumps(seed_data, ensure_ascii=False).replace("</", "<\\/")

    icon_192_b64 = base64.b64encode((ICON_DIR / "icon-192.png").read_bytes()).decode("ascii")
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8") + "\n" + EXTRA_MOBILE_AND_SHARE_CSS
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    js = js.replace(
        """async function api(url, options = {}) {
  const res = await fetch(url, options);
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    throw new Error((data && data.error) || `Lỗi server (${res.status})`);
  }
  return data;
}""",
        """async function api(url, options = {}) {
  return window.__STANDALONE_API__(url, options);
}""",
    )

    js = js.replace(
        """function speakChinese(text, rate = 0.9) {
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
}""",
        """function speakChinese(text, rate = 0.9) {
  const clean = String(text || "").replace(/[（(][^）)]*[）)]/g, "").split("/")[0].trim();
  if (!clean) return;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(clean);
    utter.lang = "zh-CN";
    utter.rate = rate;
    const voices = window.speechSynthesis.getVoices() || [];
    const zhVoice = voices.find((v) => /zh[-_]CN/i.test(v.lang)) || voices.find((v) => /zh/i.test(v.lang));
    if (zhVoice) utter.voice = zhVoice;
    window.speechSynthesis.speak(utter);
  } else {
    toast("Trình duyệt này chưa hỗ trợ đọc giọng nói tiếng Trung.", "info");
  }
}""",
    )

    js = js.replace(
        "await refreshDashboard();\n})();",
        """await refreshDashboard();
  const btnShare = document.getElementById("btn-export-html-share");
  if (btnShare) btnShare.addEventListener("click", () => {
    const n = window.exportStandaloneHTML(false);
    toast(`📦 Đã tạo file HTML (${n} từ) để gửi bạn bè!`, "success");
  });
  const btnBackup = document.getElementById("btn-export-html-backup");
  if (btnBackup) btnBackup.addEventListener("click", () => {
    const n = window.exportStandaloneHTML(true);
    toast(`💾 Đã sao lưu file HTML (${n} từ kèm tiến độ)!`, "success");
  });
  const csvLink = document.querySelector('a[href="/api/export/csv"]');
  if (csvLink) csvLink.addEventListener("click", (e) => { e.preventDefault(); window.exportCSVFile(); });
  if (window.__STANDALONE_MODE__) {
    const qb = document.getElementById("quick-scan-btn");
    if (qb) { qb.textContent = "📤 Gửi bạn bè"; qb.onclick = () => { const n = window.exportStandaloneHTML(false); toast(`📦 Đã xuất file HTML (${n} từ)!`, "success"); }; }
  }
})();""",
    )

    share_block = """
        <div class="panel share-panel">
          <div class="panel-header">
            <h2>📤 Xuất 1 file HTML để gửi cho bạn bè cùng học</h2>
            <span class="pill pill-gold">Dùng ngay trên Điện thoại &amp; Máy tính</span>
          </div>
          <p class="muted small">
            Sau khi thêm từ mới xong, bấm nút bên dưới để đóng gói toàn bộ từ vựng thành <strong>1 file HTML duy nhất</strong>.
            Khi bạn bè mở bản mới, app <strong>tự gộp từ mới mà không mất tiến độ cũ!</strong>
          </p>
          <div class="btn-row">
            <button class="btn-primary" id="btn-export-html-share">📦 Xuất file gửi bạn bè (không kèm tiến độ của tôi)</button>
            <button class="btn-secondary" id="btn-export-html-backup">💾 Xuất bản sao lưu (kèm cả tiến độ học)</button>
          </div>
        </div>
        <!-- Import Preview -->"""
    html = html.replace("        <!-- Import Preview -->", share_block)

    # Remove relative tags so standalone single-file HTML is 100% self-contained
    for tag in (
        '  <link rel="manifest" href="manifest.json" />\n',
        '  <link rel="icon" type="image/png" href="icons/icon-192.png" />\n',
        '  <link rel="apple-touch-icon" href="icons/icon-192.png" />\n',
    ):
        html = html.replace(tag, "")
    html = html.replace(
        """  <script>
    if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
  </script>\n""",
        "",
    )

    html = html.replace("v1.1.0", f"v{ver}")
    favicon_tag = f'<link rel="icon" type="image/png" href="data:image/png;base64,{icon_192_b64}" />\n  <link rel="apple-touch-icon" href="data:image/png;base64,{icon_192_b64}" />'
    html = html.replace('<link rel="stylesheet" href="styles.css" />', f"{favicon_tag}\n  <style>\n{css}\n  </style>")
    html = html.replace(
        '<script src="app.js"></script>',
        (
            f'<script>window.__APP_META__ = {meta_json};</script>\n'
            f'  <script id="seed-data" type="application/json">{seed_json}</script>\n'
            f'  <script>\n{STANDALONE_ADAPTER_JS}\n  </script>\n'
            f'  <script>\n{js}\n  </script>\n'
            f'  <script>\n{AUTO_UPDATER_JS}\n  </script>'
        ),
    )

    # 1. Standalone single-file HTML
    out_single = DIST_DIR / "HocTuMoiTiengTrung.html"
    out_single.write_text(html, encoding="utf-8")

    # 2. Auto-updating PWA bundle
    pwa_html = html.replace("</head>", '  <link rel="manifest" href="manifest.json" />\n</head>')
    (PWA_DIR / "index.html").write_text(pwa_html, encoding="utf-8")

    sw_src = (STATIC_DIR / "sw.js").read_text(encoding="utf-8").replace("__CACHE_VERSION__", f"v{ver}")
    (PWA_DIR / "sw.js").write_text(sw_src, encoding="utf-8")
    shutil.copy2(STATIC_DIR / "manifest.json", PWA_DIR / "manifest.json")
    (PWA_DIR / "version.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (PWA_DIR / "vocab_pack.json").write_text(json.dumps(seed_data, ensure_ascii=False), encoding="utf-8")
    (PWA_DIR / "icons").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ICON_DIR / "icon-192.png", PWA_DIR / "icons" / "icon-192.png")
    shutil.copy2(ICON_DIR / "icon-512.png", PWA_DIR / "icons" / "icon-512.png")
    (PWA_DIR / ".nojekyll").write_text("", encoding="utf-8")

    print(f"[OK] Phiên bản      : v{ver} ({meta['released_at']})")
    print(f"[OK] Single-file    : {out_single} ({out_single.stat().st_size / 1024:.1f} KB, {len(seed_data['vocab'])} từ)")
    print(f"[OK] Auto-Update PWA: {PWA_DIR} (version.json + vocab_pack.json + sw.js)")
    if meta.get("update_url"):
        print(f"[OK] Update URL     : {meta['update_url']}")


if __name__ == "__main__":
    build()
