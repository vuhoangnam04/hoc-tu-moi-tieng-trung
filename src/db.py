"""SQLite database layer with SM-2 spaced repetition, search, and import tracking."""

from __future__ import annotations

import json
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "vocab.db"
SEED_PATH = DATA_DIR / "seed_hsk1.json"


def strip_accents(text: str) -> str:
    """Remove tone marks and diacritics for flexible pinyin/Vietnamese search."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D").replace("ü", "u").replace("ǘ", "u").replace("ǚ", "u").replace("ǜ", "u").replace("ǖ", "u")
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn").lower().strip()


@contextmanager
def get_conn(db_path: Path = DB_PATH):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH, seed_path: Path = SEED_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hanzi TEXT NOT NULL,
                pinyin TEXT DEFAULT '',
                pinyin_plain TEXT DEFAULT '',
                pos TEXT DEFAULT '',
                meaning TEXT NOT NULL,
                meaning_plain TEXT DEFAULT '',
                lesson TEXT DEFAULT 'Từ mới',
                topic TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                example TEXT DEFAULT '',
                is_extended INTEGER DEFAULT 0,
                is_favorite INTEGER DEFAULT 0,
                source_file TEXT DEFAULT 'HSK 1 PDF',
                -- SM-2 spaced repetition state
                reps INTEGER DEFAULT 0,
                interval_days INTEGER DEFAULT 0,
                ease_factor REAL DEFAULT 2.5,
                lapses INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0,
                wrong_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'new', -- new | learning | mastered
                due_date TEXT,
                last_reviewed TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE INDEX IF NOT EXISTS idx_words_hanzi ON words(hanzi);
            CREATE INDEX IF NOT EXISTS idx_words_lesson ON words(lesson);
            CREATE INDEX IF NOT EXISTS idx_words_status ON words(status);
            CREATE INDEX IF NOT EXISTS idx_words_due ON words(due_date);

            CREATE TABLE IF NOT EXISTS phrases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT DEFAULT 'Cụm từ thông dụng',
                hanzi TEXT NOT NULL,
                pinyin TEXT DEFAULT '',
                meaning TEXT NOT NULL,
                source_file TEXT DEFAULT 'HSK 1 PDF',
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS grammar_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_type TEXT NOT NULL, -- pattern | grammar
                title TEXT NOT NULL,
                pattern TEXT DEFAULT '',
                content TEXT NOT NULL,
                source_file TEXT DEFAULT 'HSK 1 PDF',
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS study_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                study_date TEXT NOT NULL,
                reviews_count INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0,
                UNIQUE(study_date)
            );

            CREATE TABLE IF NOT EXISTS import_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_hash TEXT,
                added_words INTEGER DEFAULT 0,
                skipped_words INTEGER DEFAULT 0,
                added_phrases INTEGER DEFAULT 0,
                lesson_label TEXT DEFAULT '',
                imported_at TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )

        # Seed initial HSK 1 data once
        seeded = conn.execute(
            "SELECT value FROM settings WHERE key = 'initial_seed_done'"
        ).fetchone()
        word_count = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
        if not seeded and word_count == 0 and seed_path.exists():
            seed_data = json.loads(seed_path.read_text(encoding="utf-8"))
            source = seed_data.get("title", "HSK 1 PDF")
            today = date.today().isoformat()
            vocab_rows = []
            for item in seed_data.get("vocab", []):
                hanzi = item["hanzi"].strip()
                pinyin = item.get("pinyin", "").strip()
                meaning = item["meaning"].strip()
                vocab_rows.append(
                    (
                        hanzi,
                        pinyin,
                        strip_accents(pinyin),
                        item.get("pos", "").strip(),
                        meaning,
                        strip_accents(meaning),
                        item.get("lesson", "Bài 1").strip(),
                        item.get("topic", "").strip(),
                        item.get("notes", "").strip(),
                        item.get("example", "").strip(),
                        1 if item.get("is_extended") else 0,
                        source,
                        today,
                    )
                )
            conn.executemany(
                """
                INSERT INTO words (
                    hanzi, pinyin, pinyin_plain, pos, meaning, meaning_plain,
                    lesson, topic, notes, example, is_extended, source_file, due_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vocab_rows,
            )

            phrase_rows = [
                (
                    p.get("category", "Cụm từ thông dụng"),
                    p["hanzi"].strip(),
                    p.get("pinyin", "").strip(),
                    p["meaning"].strip(),
                    source,
                )
                for p in seed_data.get("phrases", [])
            ]
            if phrase_rows:
                conn.executemany(
                    "INSERT INTO phrases (category, hanzi, pinyin, meaning, source_file) VALUES (?, ?, ?, ?, ?)",
                    phrase_rows,
                )

            grammar_rows = []
            for qp in seed_data.get("question_patterns", []):
                grammar_rows.append(
                    ("pattern", qp["title"], qp.get("pattern", ""), qp.get("examples", ""), source)
                )
            for gn in seed_data.get("grammar_notes", []):
                grammar_rows.append(("grammar", gn["title"], "", gn.get("content", ""), source))
            if grammar_rows:
                conn.executemany(
                    "INSERT INTO grammar_items (item_type, title, pattern, content, source_file) VALUES (?, ?, ?, ?, ?)",
                    grammar_rows,
                )

            conn.execute(
                "INSERT INTO import_history (filename, added_words, skipped_words, added_phrases, lesson_label) VALUES (?, ?, 0, ?, ?)",
                (f"{source} (dữ liệu gốc)", len(vocab_rows), len(phrase_rows), "Bài 1 – Bài 8"),
            )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_seed_done', '1')"
            )


def _row_to_word(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["is_extended"] = bool(d.get("is_extended"))
    d["is_favorite"] = bool(d.get("is_favorite"))
    return d


def list_lessons(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                lesson,
                MAX(topic) AS topic,
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'mastered' THEN 1 ELSE 0 END) AS mastered,
                SUM(CASE WHEN status = 'learning' THEN 1 ELSE 0 END) AS learning,
                SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) AS new_count,
                SUM(CASE WHEN status != 'mastered' AND (due_date IS NULL OR due_date <= ?) THEN 1 ELSE 0 END) AS due_count,
                SUM(CASE WHEN is_extended = 1 THEN 1 ELSE 0 END) AS extended_count,
                MIN(id) AS first_id
            FROM words
            GROUP BY lesson
            ORDER BY first_id ASC
            """,
            (today,),
        ).fetchall()
    return [dict(r) for r in rows]


def query_words(
    search: str = "",
    lesson: str = "",
    status: str = "",
    pos: str = "",
    only_favorites: bool = False,
    extended_filter: str = "all",  # all | main | extended
    due_only: bool = False,
    limit: int = 500,
    offset: int = 0,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    clauses: list[str] = []
    params: list[Any] = []

    if search.strip():
        q = f"%{search.strip()}%"
        qp = f"%{strip_accents(search)}%"
        clauses.append(
            "(hanzi LIKE ? OR pinyin LIKE ? OR pinyin_plain LIKE ? OR meaning LIKE ? OR meaning_plain LIKE ? OR notes LIKE ?)"
        )
        params.extend([q, q, qp, q, qp, q])

    if lesson and lesson != "all":
        clauses.append("lesson = ?")
        params.append(lesson)

    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)

    if pos and pos != "all":
        clauses.append("pos = ?")
        params.append(pos)

    if only_favorites:
        clauses.append("is_favorite = 1")

    if extended_filter == "main":
        clauses.append("is_extended = 0")
    elif extended_filter == "extended":
        clauses.append("is_extended = 1")

    if due_only:
        clauses.append("(due_date IS NULL OR due_date <= ?)")
        params.append(today)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM words
        {where_sql}
        ORDER BY
            CASE WHEN due_date IS NULL OR due_date <= ? THEN 0 ELSE 1 END,
            id ASC
        LIMIT ? OFFSET ?
    """
    params.extend([today, limit, offset])
    with get_conn(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_word(r) for r in rows]


def get_stats(db_path: Path = DB_PATH) -> dict[str, Any]:
    today = date.today().isoformat()
    with get_conn(db_path) as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'mastered' THEN 1 ELSE 0 END) AS mastered,
                SUM(CASE WHEN status = 'learning' THEN 1 ELSE 0 END) AS learning,
                SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) AS new_count,
                SUM(CASE WHEN due_date IS NULL OR due_date <= ? THEN 1 ELSE 0 END) AS due_today,
                SUM(CASE WHEN is_favorite = 1 THEN 1 ELSE 0 END) AS favorites,
                SUM(CASE WHEN is_extended = 1 THEN 1 ELSE 0 END) AS extended_total
            FROM words
            """,
            (today,),
        ).fetchone()
        phrase_count = conn.execute("SELECT COUNT(*) FROM phrases").fetchone()[0]
        grammar_count = conn.execute("SELECT COUNT(*) FROM grammar_items").fetchone()[0]
        lesson_count = conn.execute("SELECT COUNT(DISTINCT lesson) FROM words").fetchone()[0]
        pos_rows = conn.execute(
            "SELECT pos, COUNT(*) AS cnt FROM words WHERE pos != '' GROUP BY pos ORDER BY cnt DESC"
        ).fetchall()

        today_log = conn.execute(
            "SELECT reviews_count, correct_count FROM study_logs WHERE study_date = ?",
            (today,),
        ).fetchone()

        # Streak calculation
        log_dates = {
            r[0]
            for r in conn.execute(
                "SELECT study_date FROM study_logs WHERE reviews_count > 0 ORDER BY study_date DESC"
            ).fetchall()
        }
        streak = 0
        cursor = date.today()
        if cursor.isoformat() not in log_dates:
            cursor = cursor - timedelta(days=1)
        while cursor.isoformat() in log_dates:
            streak += 1
            cursor = cursor - timedelta(days=1)

        recent_logs = [
            dict(r)
            for r in conn.execute(
                "SELECT study_date, reviews_count, correct_count FROM study_logs ORDER BY study_date DESC LIMIT 7"
            ).fetchall()
        ]
        recent_imports = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM import_history ORDER BY id DESC LIMIT 10"
            ).fetchall()
        ]

    return {
        "total": totals["total"] or 0,
        "mastered": totals["mastered"] or 0,
        "learning": totals["learning"] or 0,
        "new_count": totals["new_count"] or 0,
        "due_today": totals["due_today"] or 0,
        "favorites": totals["favorites"] or 0,
        "extended_total": totals["extended_total"] or 0,
        "phrase_count": phrase_count,
        "grammar_count": grammar_count,
        "lesson_count": lesson_count,
        "today_reviews": today_log["reviews_count"] if today_log else 0,
        "today_correct": today_log["correct_count"] if today_log else 0,
        "streak": streak,
        "pos_list": [dict(r) for r in pos_rows],
        "recent_logs": list(reversed(recent_logs)),
        "recent_imports": recent_imports,
    }


def add_word(data: dict[str, Any], db_path: Path = DB_PATH) -> dict[str, Any]:
    hanzi = data["hanzi"].strip()
    pinyin = data.get("pinyin", "").strip()
    meaning = data["meaning"].strip()
    today = date.today().isoformat()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO words (
                hanzi, pinyin, pinyin_plain, pos, meaning, meaning_plain,
                lesson, topic, notes, example, is_extended, source_file, due_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                hanzi,
                pinyin,
                strip_accents(pinyin),
                data.get("pos", "").strip(),
                meaning,
                strip_accents(meaning),
                data.get("lesson", "Từ mới tự thêm").strip() or "Từ mới tự thêm",
                data.get("topic", "").strip(),
                data.get("notes", "").strip(),
                data.get("example", "").strip(),
                1 if data.get("is_extended") else 0,
                data.get("source_file", "Thêm thủ công").strip(),
                today,
            ),
        )
        row = conn.execute("SELECT * FROM words WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_word(row)


def update_word(word_id: int, data: dict[str, Any], db_path: Path = DB_PATH) -> dict[str, Any] | None:
    allowed = {"hanzi", "pinyin", "pos", "meaning", "lesson", "topic", "notes", "example", "is_extended", "is_favorite"}
    fields = []
    params: list[Any] = []
    for key, val in data.items():
        if key not in allowed:
            continue
        if key in ("is_extended", "is_favorite"):
            fields.append(f"{key} = ?")
            params.append(1 if val else 0)
        else:
            sval = str(val).strip()
            fields.append(f"{key} = ?")
            params.append(sval)
            if key == "pinyin":
                fields.append("pinyin_plain = ?")
                params.append(strip_accents(sval))
            elif key == "meaning":
                fields.append("meaning_plain = ?")
                params.append(strip_accents(sval))

    if not fields:
        return None
    params.append(word_id)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE words SET {', '.join(fields)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
    return _row_to_word(row) if row else None


def delete_word(word_id: int, db_path: Path = DB_PATH) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
    return cur.rowcount > 0


def delete_lesson(lesson_name: str, db_path: Path = DB_PATH) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM words WHERE lesson = ?", (lesson_name,))
    return cur.rowcount


def review_word(word_id: int, rating: int, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    """
    SM-2 spaced repetition review.
    rating: 1 = Quên (Again), 2 = Khó (Hard), 3 = Tốt (Good), 4 = Dễ (Easy)
    """
    today = date.today()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        if not row:
            return None

        reps = row["reps"] or 0
        interval = row["interval_days"] or 0
        ease = row["ease_factor"] or 2.5
        lapses = row["lapses"] or 0
        correct = row["correct_count"] or 0
        wrong = row["wrong_count"] or 0

        is_correct = 1 if rating >= 2 else 0

        if rating == 1:  # Quên
            reps = 0
            interval = 0
            lapses += 1
            wrong += 1
            ease = max(1.3, ease - 0.2)
            status = "learning"
            next_due = today.isoformat()
        elif rating == 2:  # Khó
            reps = max(1, reps + 1)
            interval = 1 if interval <= 1 else max(2, int(round(interval * 1.2)))
            correct += 1
            ease = max(1.3, ease - 0.15)
            status = "learning"
            next_due = (today + timedelta(days=interval)).isoformat()
        elif rating == 3:  # Tốt
            reps += 1
            if reps == 1:
                interval = 1
            elif reps == 2:
                interval = 4
            else:
                interval = max(5, int(round(interval * ease)))
            correct += 1
            status = "mastered" if interval >= 7 else "learning"
            next_due = (today + timedelta(days=interval)).isoformat()
        else:  # Dễ (4)
            reps += 1
            if reps == 1:
                interval = 4
            elif reps == 2:
                interval = 10
            else:
                interval = max(10, int(round(interval * ease * 1.3)))
            ease = min(3.2, ease + 0.15)
            correct += 1
            status = "mastered"
            next_due = (today + timedelta(days=interval)).isoformat()

        conn.execute(
            """
            UPDATE words SET
                reps = ?, interval_days = ?, ease_factor = ?, lapses = ?,
                correct_count = ?, wrong_count = ?, status = ?,
                due_date = ?, last_reviewed = ?
            WHERE id = ?
            """,
            (reps, interval, round(ease, 2), lapses, correct, wrong, status, next_due, now_str, word_id),
        )

        # Log daily review
        conn.execute(
            """
            INSERT INTO study_logs (study_date, reviews_count, correct_count)
            VALUES (?, 1, ?)
            ON CONFLICT(study_date) DO UPDATE SET
                reviews_count = reviews_count + 1,
                correct_count = correct_count + excluded.correct_count
            """,
            (today.isoformat(), is_correct),
        )
        updated = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
    return _row_to_word(updated)


def reset_progress(lesson: str = "", db_path: Path = DB_PATH) -> int:
    today = date.today().isoformat()
    with get_conn(db_path) as conn:
        if lesson and lesson != "all":
            cur = conn.execute(
                """
                UPDATE words SET
                    reps = 0, interval_days = 0, ease_factor = 2.5, lapses = 0,
                    correct_count = 0, wrong_count = 0, status = 'new',
                    due_date = ?, last_reviewed = NULL
                WHERE lesson = ?
                """,
                (today, lesson),
            )
        else:
            cur = conn.execute(
                """
                UPDATE words SET
                    reps = 0, interval_days = 0, ease_factor = 2.5, lapses = 0,
                    correct_count = 0, wrong_count = 0, status = 'new',
                    due_date = ?, last_reviewed = NULL
                """,
                (today,),
            )
    return cur.rowcount


def get_existing_keys(db_path: Path = DB_PATH) -> tuple[set[str], set[tuple[str, str]]]:
    """Return (set of hanzi, set of (hanzi, meaning_plain)) for duplicate detection."""
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT hanzi, meaning_plain FROM words").fetchall()
    hanzi_set = {r["hanzi"].strip() for r in rows}
    pair_set = {(r["hanzi"].strip(), (r["meaning_plain"] or "").strip()) for r in rows}
    return hanzi_set, pair_set


def bulk_import(
    words: list[dict[str, Any]],
    phrases: list[dict[str, Any]] | None = None,
    grammar: list[dict[str, Any]] | None = None,
    filename: str = "import",
    file_hash: str = "",
    dedup_mode: str = "hanzi_and_meaning",  # hanzi_and_meaning | hanzi | none
    default_lesson: str = "",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    phrases = phrases or []
    grammar = grammar or []
    today = date.today().isoformat()
    added_words = 0
    skipped_words = 0
    added_phrases = 0
    added_grammar = 0
    lessons_touched: list[str] = []

    with get_conn(db_path) as conn:
        existing_rows = conn.execute("SELECT hanzi, meaning_plain FROM words").fetchall()
        existing_hanzi = {r["hanzi"].strip() for r in existing_rows}
        existing_pairs = {(r["hanzi"].strip(), (r["meaning_plain"] or "").strip()) for r in existing_rows}

        existing_phrase_set = {
            r["hanzi"].strip() for r in conn.execute("SELECT hanzi FROM phrases").fetchall()
        }
        existing_grammar_set = {
            (r["item_type"].strip(), r["title"].strip())
            for r in conn.execute("SELECT item_type, title FROM grammar_items").fetchall()
        }

        for w in words:
            hanzi = str(w.get("hanzi", "")).strip()
            meaning = str(w.get("meaning", "")).strip()
            if not hanzi or not meaning:
                skipped_words += 1
                continue
            meaning_plain = strip_accents(meaning)
            if dedup_mode == "hanzi" and hanzi in existing_hanzi:
                skipped_words += 1
                continue
            if dedup_mode == "hanzi_and_meaning" and (hanzi, meaning_plain) in existing_pairs:
                skipped_words += 1
                continue

            pinyin = str(w.get("pinyin", "")).strip()
            lesson = (default_lesson or str(w.get("lesson", "")).strip() or f"Từ mới ({filename})").strip()
            if lesson not in lessons_touched:
                lessons_touched.append(lesson)

            conn.execute(
                """
                INSERT INTO words (
                    hanzi, pinyin, pinyin_plain, pos, meaning, meaning_plain,
                    lesson, topic, notes, example, is_extended, source_file, due_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hanzi,
                    pinyin,
                    strip_accents(pinyin),
                    str(w.get("pos", "")).strip(),
                    meaning,
                    meaning_plain,
                    lesson,
                    str(w.get("topic", "")).strip(),
                    str(w.get("notes", "")).strip(),
                    str(w.get("example", "")).strip(),
                    1 if w.get("is_extended") else 0,
                    filename,
                    today,
                ),
            )
            existing_hanzi.add(hanzi)
            existing_pairs.add((hanzi, meaning_plain))
            added_words += 1

        for p in phrases:
            hanzi = str(p.get("hanzi", "")).strip()
            meaning = str(p.get("meaning", "")).strip()
            if not hanzi or not meaning or hanzi in existing_phrase_set:
                continue
            conn.execute(
                "INSERT INTO phrases (category, hanzi, pinyin, meaning, source_file) VALUES (?, ?, ?, ?, ?)",
                (p.get("category", "Cụm từ bổ sung"), hanzi, p.get("pinyin", "").strip(), meaning, filename),
            )
            existing_phrase_set.add(hanzi)
            added_phrases += 1

        for g in grammar:
            g_type = str(g.get("item_type", "grammar")).strip() or "grammar"
            title = str(g.get("title", "")).strip()
            content = str(g.get("content", "")).strip()
            if not title or not content or (g_type, title) in existing_grammar_set:
                continue
            conn.execute(
                "INSERT INTO grammar_items (item_type, title, pattern, content, source_file) VALUES (?, ?, ?, ?, ?)",
                (g_type, title, str(g.get("pattern", "")).strip(), content, filename),
            )
            existing_grammar_set.add((g_type, title))
            added_grammar += 1

        lesson_label = ", ".join(lessons_touched[:3]) + ("..." if len(lessons_touched) > 3 else "")
        conn.execute(
            """
            INSERT INTO import_history (filename, file_hash, added_words, skipped_words, added_phrases, lesson_label)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (filename, file_hash, added_words, skipped_words, added_phrases, lesson_label),
        )

    return {
        "added_words": added_words,
        "skipped_words": skipped_words,
        "added_phrases": added_phrases,
        "added_grammar": added_grammar,
        "lessons": lessons_touched,
    }


def is_file_already_imported(file_hash: str, db_path: Path = DB_PATH) -> bool:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM import_history WHERE file_hash = ? AND file_hash != ''",
            (file_hash,),
        ).fetchone()
    return row is not None


def list_phrases(search: str = "", category: str = "", db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    clauses = []
    params: list[Any] = []
    if search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(hanzi LIKE ? OR pinyin LIKE ? OR meaning LIKE ? OR category LIKE ?)")
        params.extend([q, q, q, q])
    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM phrases {where_sql} ORDER BY id ASC", params).fetchall()
    return [dict(r) for r in rows]


def list_grammar(item_type: str = "all", db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        if item_type in ("pattern", "grammar"):
            rows = conn.execute(
                "SELECT * FROM grammar_items WHERE item_type = ? ORDER BY id ASC", (item_type,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM grammar_items ORDER BY item_type DESC, id ASC").fetchall()
    return [dict(r) for r in rows]


def export_all_words(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM words ORDER BY id ASC").fetchall()
    return [_row_to_word(r) for r in rows]


def reclassify_all_words(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Re-run smart POS & phrase classifier across all stored words and route phrases."""
    from src import classifier

    updated = 0
    added_phrases = 0
    summary: dict[str, int] = {}
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT id, hanzi, pinyin, pos, meaning FROM words").fetchall()
        existing_ph = {r["hanzi"].strip() for r in conn.execute("SELECT hanzi FROM phrases").fetchall()}
        for r in rows:
            new_pos = classifier.classify_entry(r["hanzi"], r["meaning"], r["pos"], r["pinyin"])
            summary[new_pos] = summary.get(new_pos, 0) + 1
            if new_pos != (r["pos"] or "").strip():
                conn.execute("UPDATE words SET pos = ? WHERE id = ?", (new_pos, r["id"]))
                updated += 1
            if classifier.is_phrase_pos(new_pos) and r["hanzi"].strip() not in existing_ph:
                conn.execute(
                    "INSERT INTO phrases (category, hanzi, pinyin, meaning, source_file) VALUES (?, ?, ?, ?, ?)",
                    (classifier.phrase_category_for(new_pos), r["hanzi"].strip(), r["pinyin"] or "", r["meaning"], "Tự phân loại"),
                )
                existing_ph.add(r["hanzi"].strip())
                added_phrases += 1
    return {"updated": updated, "added_phrases": added_phrases, "pos_summary": summary}
