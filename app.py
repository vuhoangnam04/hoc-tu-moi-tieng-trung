"""
app.py
──────
Học Từ Mới Tiếng Trung (Chinese Vocab Studio)
- Pre-loaded with HSK 1 (Bài 1 – Bài 8) from the user's PDF.
- Drop any new vocab file (PDF, Excel, Word, CSV, TXT, MD, JSON) into the app UI
  OR into `import_folder/` to automatically detect & add new words.
- Spaced repetition flashcards (SM-2), quiz, listening/typing practice,
  phrases & grammar reference, and Chinese audio pronunciation.
"""

from __future__ import annotations

import csv
import io
import os
import threading
import webbrowser
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

from src import classifier, db, importers, tts

APP_DIR = Path(__file__).resolve().parent
IMPORT_FOLDER = APP_DIR / "import_folder"
STATIC_DIR = APP_DIR / "static"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB upload limit


def ensure_setup() -> None:
    IMPORT_FOLDER.mkdir(parents=True, exist_ok=True)
    db.init_db()
    guide = IMPORT_FOLDER / "HUONG_DAN.txt"
    if not guide.exists():
        guide.write_text(
            "THƯ MỤC NHẬP TỪ MỚI TỰ ĐỘNG\n"
            "=============================\n"
            "Hãy thả bất kỳ file từ mới nào vào thư mục này:\n"
            "- PDF (.pdf)\n"
            "- Excel (.xlsx)\n"
            "- Word (.docx)\n"
            "- CSV / TSV (.csv, .tsv)\n"
            "- Text / Markdown (.txt, .md)\n"
            "- JSON (.json)\n\n"
            "Sau đó mở app và bấm nút 'Quét thư mục import_folder' ở mục 'Nhập file từ mới'\n"
            "(app cũng tự động bỏ qua các từ trùng lặp và các file đã nhập trước đó).\n",
            encoding="utf-8",
        )


def _annotate_duplicates(words: list[dict], dedup_mode: str = "hanzi_and_meaning") -> dict:
    existing_hanzi, existing_pairs = db.get_existing_keys()
    new_count = 0
    dup_count = 0
    seen_hanzi: set[str] = set()
    seen_pairs: set[tuple[str, str]] = set()
    annotated = []
    for w in words:
        hz = str(w.get("hanzi", "")).strip()
        mg_plain = db.strip_accents(str(w.get("meaning", "")))
        is_dup = False
        if dedup_mode == "hanzi":
            is_dup = hz in existing_hanzi or hz in seen_hanzi
        elif dedup_mode == "hanzi_and_meaning":
            is_dup = (hz, mg_plain) in existing_pairs or (hz, mg_plain) in seen_pairs
        seen_hanzi.add(hz)
        seen_pairs.add((hz, mg_plain))
        item = dict(w)
        item["is_duplicate"] = is_dup
        if is_dup:
            dup_count += 1
        else:
            new_count += 1
        annotated.append(item)
    return {"words": annotated, "new_count": new_count, "dup_count": dup_count}


# ── Static Frontend ──────────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(str(STATIC_DIR), "index.html")


# ── Stats & Lessons ──────────────────────────────────────────────────────────
@app.get("/api/version")
def api_version():
    import json
    vf = APP_DIR / "version.json"
    if vf.exists():
        return jsonify(json.loads(vf.read_text(encoding="utf-8")))
    return jsonify({"version": "1.1.0", "notes": [], "update_url": ""})


@app.get("/api/stats")
def api_stats():
    stats = db.get_stats()
    stats["has_gemini_key"] = importers.has_gemini_key()
    stats["import_folder"] = str(IMPORT_FOLDER)
    stats["pending_files"] = _list_import_folder_files()
    return jsonify(stats)


@app.get("/api/lessons")
def api_lessons():
    return jsonify(db.list_lessons())


@app.delete("/api/lessons/<path:lesson_name>")
def api_delete_lesson(lesson_name: str):
    deleted = db.delete_lesson(lesson_name)
    return jsonify({"deleted": deleted})


# ── Words CRUD & Study ───────────────────────────────────────────────────────
@app.get("/api/words")
def api_words():
    words = db.query_words(
        search=request.args.get("q", ""),
        lesson=request.args.get("lesson", ""),
        status=request.args.get("status", ""),
        pos=request.args.get("pos", ""),
        only_favorites=request.args.get("favorites") == "1",
        extended_filter=request.args.get("extended", "all"),
        due_only=request.args.get("due") == "1",
        limit=int(request.args.get("limit", 1000)),
        offset=int(request.args.get("offset", 0)),
    )
    return jsonify(words)


@app.post("/api/words")
def api_add_word():
    data = request.get_json(force=True) or {}
    if not str(data.get("hanzi", "")).strip() or not str(data.get("meaning", "")).strip():
        return jsonify({"error": "Vui lòng nhập đầy đủ Hán tự và Nghĩa tiếng Việt."}), 400
    word = db.add_word(data)
    return jsonify(word), 201


@app.put("/api/words/<int:word_id>")
def api_update_word(word_id: int):
    data = request.get_json(force=True) or {}
    word = db.update_word(word_id, data)
    if not word:
        return jsonify({"error": "Không tìm thấy từ vựng."}), 404
    return jsonify(word)


@app.delete("/api/words/<int:word_id>")
def api_delete_word(word_id: int):
    ok = db.delete_word(word_id)
    if not ok:
        return jsonify({"error": "Không tìm thấy từ vựng."}), 404
    return jsonify({"ok": True})


@app.post("/api/words/<int:word_id>/review")
def api_review_word(word_id: int):
    data = request.get_json(force=True) or {}
    rating = int(data.get("rating", 3))
    rating = max(1, min(4, rating))
    word = db.review_word(word_id, rating)
    if not word:
        return jsonify({"error": "Không tìm thấy từ vựng."}), 404
    return jsonify(word)


@app.post("/api/progress/reset")
def api_reset_progress():
    data = request.get_json(force=True) or {}
    count = db.reset_progress(data.get("lesson", "all"))
    return jsonify({"reset": count})


# ── Phrases & Grammar ────────────────────────────────────────────────────────
@app.get("/api/phrases")
def api_phrases():
    return jsonify(db.list_phrases(request.args.get("q", ""), request.args.get("category", "")))


@app.get("/api/grammar")
def api_grammar():
    return jsonify(db.list_grammar(request.args.get("type", "all")))


# ── Import (Preview, Commit, Paste, Watch Folder) ────────────────────────────
@app.post("/api/import/preview")
def api_import_preview():
    default_lesson = request.form.get("default_lesson", "").strip()
    dedup_mode = request.form.get("dedup_mode", "hanzi_and_meaning")
    use_ai = request.form.get("use_ai") == "1"

    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Vui lòng chọn một file từ mới."}), 400

    try:
        raw = file.read()
        parsed = importers.parse_file_bytes(file.filename, raw, default_lesson=default_lesson, use_ai=use_ai)
        annotated = _annotate_duplicates(parsed["words"], dedup_mode=dedup_mode)
        parsed["words"] = annotated["words"]
        parsed["new_count"] = annotated["new_count"]
        parsed["dup_count"] = annotated["dup_count"]
        parsed["already_imported"] = db.is_file_already_imported(parsed["file_hash"])
        return jsonify(parsed)
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.post("/api/import/preview-text")
def api_import_preview_text():
    data = request.get_json(force=True) or {}
    text = str(data.get("text", "")).strip()
    default_lesson = str(data.get("default_lesson", "Từ mới tự dán")).strip() or "Từ mới tự dán"
    dedup_mode = str(data.get("dedup_mode", "hanzi_and_meaning"))
    use_ai = bool(data.get("use_ai"))

    if not text:
        return jsonify({"error": "Vui lòng dán danh sách từ mới."}), 400

    try:
        if use_ai:
            words, phrases = importers.parse_with_gemini(text, default_lesson=default_lesson)
        else:
            words, phrases = importers.parse_free_text(text, default_lesson=default_lesson)
        words, pos_summary = classifier.enrich_words(words)
        existing_ph_hz = {str(p.get("hanzi", "")).strip() for p in phrases}
        for w in words:
            if classifier.is_phrase_pos(w.get("pos", "")) and w["hanzi"] not in existing_ph_hz:
                phrases.append(
                    {
                        "category": classifier.phrase_category_for(w["pos"]),
                        "hanzi": w["hanzi"],
                        "pinyin": w.get("pinyin", ""),
                        "meaning": w.get("meaning", ""),
                    }
                )
                existing_ph_hz.add(w["hanzi"])
        annotated = _annotate_duplicates(words, dedup_mode=dedup_mode)
        return jsonify(
            {
                "filename": "Văn bản dán trực tiếp",
                "file_hash": importers.compute_bytes_hash(text.encode("utf-8")),
                "words": annotated["words"],
                "phrases": phrases,
                "pos_summary": pos_summary,
                "new_count": annotated["new_count"],
                "dup_count": annotated["dup_count"],
                "used_ai": use_ai,
                "already_imported": False,
            }
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.post("/api/import/commit")
def api_import_commit():
    data = request.get_json(force=True) or {}
    words = data.get("words", [])
    phrases = data.get("phrases", [])
    grammar = data.get("grammar", [])
    filename = str(data.get("filename", "import")).strip()
    file_hash = str(data.get("file_hash", "")).strip()
    dedup_mode = str(data.get("dedup_mode", "hanzi_and_meaning"))
    default_lesson = str(data.get("default_lesson", "")).strip()

    if not words and not phrases and not grammar:
        return jsonify({"error": "Không có từ mới nào để nhập."}), 400

    result = db.bulk_import(
        words=words,
        phrases=phrases,
        grammar=grammar,
        filename=filename,
        file_hash=file_hash,
        dedup_mode=dedup_mode,
        default_lesson=default_lesson,
    )
    return jsonify(result)


def _list_import_folder_files() -> list[dict]:
    IMPORT_FOLDER.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(IMPORT_FOLDER.iterdir()):
        if not p.is_file() or p.name.upper() == "HUONG_DAN.TXT":
            continue
        if p.suffix.lower() not in importers.SUPPORTED_EXTENSIONS:
            continue
        data = p.read_bytes()
        h = importers.compute_bytes_hash(data)
        items.append(
            {
                "name": p.name,
                "size": len(data),
                "already_imported": db.is_file_already_imported(h),
            }
        )
    return items


@app.get("/api/import/folder")
def api_import_folder_list():
    return jsonify({"folder": str(IMPORT_FOLDER), "files": _list_import_folder_files()})


@app.post("/api/import/folder/scan")
def api_import_folder_scan():
    data = request.get_json(silent=True) or {}
    dedup_mode = str(data.get("dedup_mode", "hanzi_and_meaning"))
    force = bool(data.get("force", False))
    results = []
    total_added = 0
    total_skipped = 0

    for p in sorted(IMPORT_FOLDER.iterdir()):
        if not p.is_file() or p.name.upper() == "HUONG_DAN.TXT":
            continue
        if p.suffix.lower() not in importers.SUPPORTED_EXTENSIONS:
            continue
        raw = p.read_bytes()
        h = importers.compute_bytes_hash(raw)
        if not force and db.is_file_already_imported(h):
            results.append({"filename": p.name, "status": "skipped_file", "added": 0})
            continue
        try:
            parsed = importers.parse_file_bytes(p.name, raw, use_ai=False)
            res = db.bulk_import(
                words=parsed["words"],
                phrases=parsed["phrases"],
                grammar=parsed.get("grammar", []),
                filename=p.name,
                file_hash=h,
                dedup_mode=dedup_mode,
            )
            total_added += res["added_words"]
            total_skipped += res["skipped_words"]
            results.append({"filename": p.name, "status": "imported", **res})
        except Exception as e:
            results.append({"filename": p.name, "status": "error", "error": str(e)})

    return jsonify(
        {
            "total_added": total_added,
            "total_skipped": total_skipped,
            "files": results,
        }
    )


@app.post("/api/words/reclassify")
def api_reclassify_words():
    return jsonify(db.reclassify_all_words())


@app.post("/api/ai/reflex")
def api_ai_reflex():
    """Proxy Gemini AI call for local Flask mode (sentence generation, grading, pronunciation tips)."""
    import json
    import re
    data = request.get_json(force=True) or {}
    api_key = str(data.get("api_key", "")).strip() or importers._load_gemini_key()
    if not api_key:
        return jsonify({"error": "Chưa cấu hình GEMINI_API_KEY."}), 400
    prompt = str(data.get("prompt", "")).strip()
    if not prompt:
        return jsonify({"error": "Thiếu nội dung prompt."}), 400

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    models = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]
    last_err = None
    for m in models:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.5, response_mime_type="application/json"),
            )
            txt = (resp.text or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE)
            return jsonify(json.loads(txt))
        except Exception as e:
            last_err = e
            continue
    return jsonify({"error": f"Không gọi được Gemini AI: {last_err}"}), 502


# ── Export Backup ────────────────────────────────────────────────────────────
@app.get("/api/export/csv")
def api_export_csv():
    words = db.export_all_words()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Hán tự", "Pinyin", "Loại từ", "Nghĩa tiếng Việt", "Bài học", "Chủ đề", "Ghi chú", "Mở rộng", "Trạng thái"])
    for w in words:
        writer.writerow([w["hanzi"], w["pinyin"], w["pos"], w["meaning"], w["lesson"], w["topic"], w["notes"], "1" if w["is_extended"] else "0", w["status"]])
    csv_bytes = ("\ufeff" + out.getvalue()).encode("utf-8")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=tu_vung_tieng_trung.csv"},
    )


@app.get("/api/export/json")
def api_export_json():
    words = db.export_all_words()
    phrases = db.list_phrases()
    payload = {"vocab": words, "phrases": phrases}
    import json

    return Response(
        json.dumps(payload, ensure_ascii=False, indent=2),
        mimetype="application/json; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=tu_vung_tieng_trung.json"},
    )


# ── Chinese TTS Audio ────────────────────────────────────────────────────────
@app.get("/api/tts")
def api_tts():
    text = request.args.get("text", "").strip()
    if not text:
        return jsonify({"error": "Missing text"}), 400
    try:
        mp3_path = tts.synthesize_chinese(text)
        return send_file(str(mp3_path), mimetype="audio/mpeg")
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _get_lan_ip() -> str:
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    ensure_setup()
    port = int(os.getenv("PORT", "5050"))
    lan_mode = os.getenv("LAN_MODE") == "1"
    host = "0.0.0.0" if lan_mode else "127.0.0.1"
    url = f"http://127.0.0.1:{port}"
    print("=" * 58)
    print("  🀄 Chinese Vocab Studio — Học Từ Mới Tiếng Trung")
    print(f"  💻 Trên máy tính này      : {url}")
    if lan_mode:
        print(f"  📱 Trên điện thoại cùng Wi-Fi: http://{_get_lan_ip()}:{port}")
    print(f"  📂 Thư mục thả file tự động: {IMPORT_FOLDER}")
    print("  (Nhấn Ctrl+C để dừng ứng dụng)")
    print("=" * 58)
    if os.getenv("NO_BROWSER") != "1":
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=port, debug=False)
