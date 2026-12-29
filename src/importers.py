"""Multi-format vocabulary file parser: PDF, XLSX, CSV/TSV, DOCX, TXT/MD, JSON, and raw pasted text."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from pathlib import Path
from typing import Any

from src import classifier

SUPPORTED_EXTENSIONS = {".pdf", ".xlsx", ".xlsm", ".csv", ".tsv", ".docx", ".txt", ".md", ".json"}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LESSON_HEADING_RE = re.compile(r"^(?:Bài|Lesson|Unit|Chương|第)\s*\d+[^\n]{0,80}", re.IGNORECASE)
EXTENDED_RE = re.compile(r"^Từ\s*mở\s*rộng\s*/?\s*bổ\s*sung\s*[:：]\s*(.+)", re.IGNORECASE)
HEADER_WORDS = {
    "hanzi": {"từ vựng", "tu vung", "hán tự", "han tu", "chữ hán", "chu han", "hanzi", "chinese", "word", "từ mới", "tu moi", "cụm từ", "cum tu"},
    "pinyin": {"pinyin", "phiên âm", "phien am", "phát âm", "phat am", "pronunciation"},
    "pos": {"loại từ", "loai tu", "từ loại", "tu loai", "pos", "part of speech", "type"},
    "meaning": {"nghĩa tiếng việt", "nghia tieng viet", "nghĩa", "nghia", "meaning", "vietnamese", "định nghĩa", "dinh nghia", "dịch", "dich"},
    "lesson": {"bài", "bai", "bài học", "bai hoc", "lesson", "chủ đề", "chu de", "topic", "nhóm chủ đề", "nhom chu de", "unit", "deck"},
    "notes": {"ghi chú", "ghi chu", "note", "notes", "giải thích", "giai thich"},
    "example": {"ví dụ", "vi du", "example", "câu ví dụ", "cau vi du"},
}


def compute_bytes_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:24]


def _has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s{2,}", " ", s).strip()


def _detect_column_map(header_row: list[str]) -> dict[str, int]:
    """Map semantic fields to column indexes from a table header row."""
    mapping: dict[str, int] = {}
    for idx, raw in enumerate(header_row):
        norm = _clean_cell(raw).lower().strip(":* ")
        if not norm:
            continue
        for field, aliases in HEADER_WORDS.items():
            if field in mapping:
                continue
            if norm in aliases or any(alias in norm for alias in aliases if len(alias) >= 5):
                mapping[field] = idx
                break
    return mapping


GRAMMAR_PROSE_RE = re.compile(
    r"^(?:câu\s+hỏi|trật\s+tự|trợ\s+tự|phó\s+từ|câu\s+chữ|câu\s+liên\s+động|câu\s+tồn\s+hiện|"
    r"phân\s+biệt|biến\s+điệu|cách\s+dùng|công\s+thức|ví\s+dụ|vd\s*[:：]|hỏi\s+sự|hỏi\s+vị|"
    r"hỏi\s+thời|hỏi\s+kế|hỏi\s+xác|lưu\s+ý|phần\s+[ivx]+)",
    re.IGNORECASE,
)
VI_ACCENT_RE = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.IGNORECASE)


def _is_prose_not_word(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    if GRAMMAR_PROSE_RE.match(s):
        return True
    # Long Vietnamese explanation mixed with CJK is grammar/pattern prose, never a vocab word
    if len(s) > 22 and len(VI_ACCENT_RE.findall(s)) >= 3:
        return True
    if ":" in s and len(VI_ACCENT_RE.findall(s)) >= 2:
        return True
    return False


def _detect_section(line: str) -> tuple[str | None, str | None]:
    """Return (section_type, optional_lesson_name) if line is a section header."""
    s = line.strip()
    su = s.upper()
    # PHẦN headings
    if re.match(r"^PHẦN\s+I[\.\s:]", su):
        return "vocab", None
    if re.match(r"^PHẦN\s+II[\.\s:]", su):
        return "phrase", None
    if re.match(r"^PHẦN\s+III[\.\s:]", su):
        return "pattern", None
    if re.match(r"^PHẦN\s+IV[\.\s:]", su):
        return "grammar", None
    if re.match(r"^PHẦN\s+V[\.\s:]", su):
        return "grammar", None
    m_vi = re.match(r"^PHẦN\s+VI[\.\s:].*?(Bài\s*\d+\s*[:：].+)$", s, re.IGNORECASE)
    if m_vi:
        return "vocab", m_vi.group(1).strip()
    # Numbered subsections inside a lesson
    if re.match(r"^\d+[\.\)]\s*Từ\s+mới", s, re.IGNORECASE):
        return "vocab", None
    if re.match(r"^\d+[\.\)]\s*Cụm\s+từ", s, re.IGNORECASE):
        return "phrase", None
    if re.match(r"^\d+[\.\)]\s*(?:Các\s+dạng\s+)?câu\s+hỏi", s, re.IGNORECASE):
        return "pattern", None
    if re.match(r"^\d+[\.\)]\s*Ngữ\s+pháp", s, re.IGNORECASE):
        return "grammar", None
    if re.match(r"^\d+[\.\)]\s*(?:Lượng\s+từ|Trợ\s+từ|Phó\s+từ|Giới\s+từ|Phương\s+vị)", s, re.IGNORECASE):
        return "grammar", None
    return None, None


def _parse_grammar_ref_table(rows: list[list[Any]], section_label: str = "Ngữ pháp / Từ phụ") -> list[dict[str, Any]]:
    """Convert PHẦN V-style reference tables (Lượng từ / Trợ từ / Phó từ / Phương vị từ) into grammar_items."""
    cleaned_rows = [[_clean_cell(c) for c in r] for r in rows if r and any(_clean_cell(c) for c in r)]
    if len(cleaned_rows) < 2:
        return []
    header = cleaned_rows[0]
    h0 = header[0].strip() if header else ""
    group_label = h0 if h0 and len(h0) <= 30 else section_label
    items: list[dict[str, Any]] = []
    for row in cleaned_rows[1:]:
        if len(row) < 2 or not any(row):
            continue
        term = row[0]
        if not _has_cjk(term):
            continue
        pinyin = row[1] if len(row) >= 2 else ""
        desc = " — ".join(c for c in row[2:] if c)
        if not desc:
            continue
        title = f"[{group_label}] {term}" + (f" ({pinyin})" if pinyin else "")
        items.append({"item_type": "grammar", "title": title, "pattern": "", "content": desc})
    return items


def _parse_table_rows(rows: list[list[Any]], default_lesson: str = "", default_topic: str = "") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Convert raw table rows (first row may be a header) into vocab or phrase dicts."""
    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    cleaned_rows = [[_clean_cell(c) for c in r] for r in rows if r and any(_clean_cell(c) for c in r)]
    if not cleaned_rows:
        return words, phrases

    col_map = _detect_column_map(cleaned_rows[0])
    header_joined = " ".join(_clean_cell(c).lower() for c in cleaned_rows[0])
    is_phrase_table = "cụm từ" in header_joined and "nhóm" in header_joined
    is_grammar_ref_table = any(k in header_joined for k in ("phạm vi sử dụng", "cách dùng", "ý nghĩa / sắc thái"))
    if is_grammar_ref_table:
        return words, phrases
    start_idx = 1 if len(col_map) >= 2 else 0

    for row in cleaned_rows[start_idx:]:
        if len(row) < 2:
            continue

        # Skip repeated header rows
        if _detect_column_map(row) and len(_detect_column_map(row)) >= 2:
            continue

        if is_phrase_table and len(row) >= 4:
            cat = row[col_map.get("lesson", 0)]
            hz = row[col_map.get("hanzi", 1)]
            py = row[col_map.get("pinyin", 2)]
            mg = row[col_map.get("meaning", 3)]
            if _has_cjk(hz) and mg:
                phrases.append({"category": cat or "Cụm từ bổ sung", "hanzi": hz, "pinyin": py, "meaning": mg})
            continue

        if col_map and "hanzi" in col_map:
            hanzi = row[col_map["hanzi"]] if col_map["hanzi"] < len(row) else ""
            pinyin = row[col_map["pinyin"]] if "pinyin" in col_map and col_map["pinyin"] < len(row) else ""
            pos = row[col_map["pos"]] if "pos" in col_map and col_map["pos"] < len(row) else ""
            meaning = row[col_map["meaning"]] if "meaning" in col_map and col_map["meaning"] < len(row) else ""
            lesson = row[col_map["lesson"]] if "lesson" in col_map and col_map["lesson"] < len(row) else default_lesson
            notes = row[col_map["notes"]] if "notes" in col_map and col_map["notes"] < len(row) else ""
            example = row[col_map["example"]] if "example" in col_map and col_map["example"] < len(row) else ""
        else:
            # Heuristic fallback by column count
            if len(row) >= 4:
                hanzi, pinyin, pos, meaning = row[0], row[1], row[2], row[3]
                notes = row[4] if len(row) >= 5 else ""
                example = row[5] if len(row) >= 6 else ""
                lesson = default_lesson
            elif len(row) == 3:
                hanzi, pinyin, meaning = row[0], row[1], row[2]
                pos, notes, example, lesson = "", "", "", default_lesson
            else:
                hanzi, meaning = row[0], row[1]
                pinyin, pos, notes, example, lesson = "", "", "", "", default_lesson

        if not hanzi or not meaning or not _has_cjk(hanzi):
            # Try swapping if hanzi is in another column (e.g. index column first)
            cjk_idx = next((i for i, c in enumerate(row) if _has_cjk(c)), None)
            if cjk_idx is not None and cjk_idx + 1 < len(row):
                hanzi = row[cjk_idx]
                remaining = [c for i, c in enumerate(row) if i > cjk_idx and c]
                if len(remaining) >= 3:
                    pinyin, pos, meaning = remaining[0], remaining[1], remaining[2]
                elif len(remaining) == 2:
                    pinyin, meaning = remaining[0], remaining[1]
                    pos = ""
                elif len(remaining) == 1:
                    pinyin, pos, meaning = "", "", remaining[0]
            else:
                continue

        if _has_cjk(hanzi) and meaning and not _is_prose_not_word(hanzi):
            words.append(
                {
                    "hanzi": hanzi,
                    "pinyin": pinyin,
                    "pos": pos,
                    "meaning": meaning,
                    "lesson": lesson or default_lesson or "Từ mới nhập vào",
                    "topic": default_topic,
                    "notes": notes,
                    "example": example,
                    "is_extended": False,
                }
            )
    return words, phrases


def _parse_extended_line(text: str, lesson: str, topic: str) -> list[dict[str, Any]]:
    """Parse lines like: '王老师 (Wáng lǎoshī – thầy Vương), 同学们 (tóngxuémen – các bạn học).'"""
    results: list[dict[str, Any]] = []
    # Match chunks with hanzi + (...) explanation
    for m in re.finditer(r"([\u4e00-\u9fff\s/]+?)\s*[（(]([^）)]+)[）)]", text):
        hz_part = m.group(1).strip(" ,;、。.")
        inner = m.group(2).strip()
        if not _has_cjk(hz_part):
            continue
        # Split inner by – / - / : into pinyin and meaning (only if left side has no Vietnamese accents!)
        parts = re.split(r"\s*[–—\-:]\s*", inner, maxsplit=1)
        if len(parts) == 2 and not VI_ACCENT_RE.search(parts[0]):
            py_part, mg_part = parts[0].strip(), parts[1].strip()
        else:
            py_part, mg_part = "", inner

        # If multiple slash-separated terms match slash-separated meanings
        hz_list = [x.strip() for x in hz_part.split("/") if _has_cjk(x)]
        mg_list = [x.strip() for x in mg_part.split("/")]
        py_list = [x.strip() for x in py_part.split("/")] if py_part else []

        if len(hz_list) > 1 and len(hz_list) == len(mg_list):
            for i, hz in enumerate(hz_list):
                results.append(
                    {
                        "hanzi": hz,
                        "pinyin": py_list[i] if i < len(py_list) else "",
                        "pos": "mở rộng",
                        "meaning": mg_list[i],
                        "lesson": lesson,
                        "topic": topic,
                        "notes": "",
                        "example": "",
                        "is_extended": True,
                    }
                )
        else:
            results.append(
                {
                    "hanzi": hz_part,
                    "pinyin": py_part,
                    "pos": "mở rộng",
                    "meaning": mg_part,
                    "lesson": lesson,
                    "topic": topic,
                    "notes": "",
                    "example": "",
                    "is_extended": True,
                }
            )
    return results


def parse_free_text(text: str, default_lesson: str = "Từ mới nhập vào") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse flexible TXT, Markdown tables, or copy-pasted text lines."""
    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    current_lesson = default_lesson
    current_topic = ""
    md_table_rows: list[list[str]] = []

    def flush_md_table():
        nonlocal md_table_rows
        if md_table_rows:
            filtered = [r for r in md_table_rows if not all(re.fullmatch(r":?-+:?", c.strip()) for c in r if c.strip())]
            tw, tp = _parse_table_rows(filtered, current_lesson, current_topic)
            words.extend(tw)
            phrases.extend(tp)
            md_table_rows = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush_md_table()
            continue

        # Markdown table row
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            md_table_rows.append(cells)
            continue
        flush_md_table()

        # Lesson heading
        if LESSON_HEADING_RE.match(line) and not ("\t" in line or "|" in line):
            topic_match = re.search(r"[（(]([^）)]+)[）)]", line)
            current_topic = topic_match.group(1).strip() if topic_match else ""
            current_lesson = re.sub(r"\s*[（(][^）)]+[）)]\s*$", "", line).strip()
            continue

        # Extended line
        ext_match = EXTENDED_RE.match(line)
        if ext_match:
            words.extend(_parse_extended_line(ext_match.group(1), current_lesson, current_topic))
            continue

        # Strip bullet / numbering prefix
        line_clean = re.sub(r"^(?:\d+[\.\)]\s*|[-•*+]\s+)", "", line).strip()
        if not _has_cjk(line_clean):
            continue

        # Format: "你好 (nǐhǎo) - xin chào" or "你好 (nǐhǎo): xin chào"
        paren_match = re.match(r"^([\u4e00-\u9fff\s/·,]+?)\s*[（(]([^）)]+)[）)]\s*[-–—:=|]\s*(.+)$", line_clean)
        if paren_match:
            hz, py, mg = paren_match.group(1).strip(), paren_match.group(2).strip(), paren_match.group(3).strip()
            pos = ""
            pos_match = re.match(r"^\[([^\]]+)\]\s*(.+)$", mg)
            if pos_match:
                pos, mg = pos_match.group(1).strip(), pos_match.group(2).strip()
            words.append(
                {
                    "hanzi": hz,
                    "pinyin": py,
                    "pos": pos,
                    "meaning": mg,
                    "lesson": current_lesson,
                    "topic": current_topic,
                    "notes": "",
                    "example": "",
                    "is_extended": False,
                }
            )
            continue

        # Delimited line: tab, pipe, semicolon, or " - " / " – "
        parts: list[str] = []
        for sep in ("\t", "|", ";"):
            if sep in line_clean:
                parts = [p.strip() for p in line_clean.split(sep)]
                break
        if not parts:
            parts = [p.strip() for p in re.split(r"\s+(?:[-–—]|:)\s+", line_clean) if p.strip()]
        if len(parts) < 2 and "," in line_clean and _has_cjk(line_clean.split(",")[0]):
            parts = [p.strip() for p in line_clean.split(",")]

        if len(parts) >= 4:
            if not _has_cjk(parts[0]):
                continue
            words.append(
                {
                    "hanzi": parts[0],
                    "pinyin": parts[1],
                    "pos": parts[2],
                    "meaning": parts[3],
                    "lesson": current_lesson,
                    "topic": current_topic,
                    "notes": parts[4] if len(parts) >= 5 else "",
                    "example": parts[5] if len(parts) >= 6 else "",
                    "is_extended": False,
                }
            )
        elif len(parts) == 3:
            if not _has_cjk(parts[0]):
                continue
            words.append(
                {
                    "hanzi": parts[0],
                    "pinyin": parts[1],
                    "pos": "",
                    "meaning": parts[2],
                    "lesson": current_lesson,
                    "topic": current_topic,
                    "notes": "",
                    "example": "",
                    "is_extended": False,
                }
            )
        elif len(parts) == 2:
            hz, mg = parts[0], parts[1]
            if _has_cjk(hz) and mg:
                words.append(
                    {
                        "hanzi": hz,
                        "pinyin": "",
                        "pos": "",
                        "meaning": mg,
                        "lesson": current_lesson,
                        "topic": current_topic,
                        "notes": "",
                        "example": "",
                        "is_extended": False,
                    }
                )
        elif "（" in line_clean or "(" in line_clean:
            words.extend(_parse_extended_line(line_clean, current_lesson, current_topic))

    flush_md_table()
    return words, phrases


def _decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "utf-16", "cp1258", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="ignore")


def parse_csv_bytes(data: bytes, delimiter: str | None = None, default_lesson: str = "Từ mới CSV") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text = _decode_bytes(data)
    if delimiter is None:
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters="\t,;|")
            delimiter = dialect.delimiter
        except Exception:
            delimiter = "\t" if "\t" in text[:500] else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = list(reader)
    return _parse_table_rows(rows, default_lesson=default_lesson)


def parse_xlsx_bytes(data: bytes, default_lesson: str = "") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        lesson_name = default_lesson or (sheet_name if len(wb.sheetnames) > 1 or sheet_name.lower() not in ("sheet1", "sheet") else "Từ mới Excel")
        tw, tp = _parse_table_rows(rows, default_lesson=lesson_name)
        words.extend(tw)
        phrases.extend(tp)
    return words, phrases


def parse_docx_bytes(data: bytes, default_lesson: str = "Từ mới Word") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from docx import Document

    doc = Document(io.BytesIO(data))
    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []

    for table in doc.tables:
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        tw, tp = _parse_table_rows(rows, default_lesson=default_lesson)
        words.extend(tw)
        phrases.extend(tp)

    para_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if para_text.strip():
        fw, fp = parse_free_text(para_text, default_lesson=default_lesson)
        words.extend(fw)
        phrases.extend(fp)

    return words, phrases


def parse_pdf_bytes(data: bytes, default_lesson: str = "Từ mới PDF") -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    import pdfplumber

    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    grammar_from_tables: list[dict[str, Any]] = []
    raw_texts: list[str] = []
    current_lesson = default_lesson
    current_topic = ""
    sec_state = "vocab"
    last_ref_label = "Ngữ pháp / Từ phụ"

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            raw_texts.append(page_text)

            # Track headings & extended lines from page text
            for line in page_text.splitlines():
                ls = line.strip()
                sec, les = _detect_section(ls)
                if sec:
                    sec_state = sec
                    if les:
                        current_lesson = les
                    if sec == "grammar":
                        last_ref_label = re.sub(r"^\d+[\.\)]\s*", "", ls).split("(")[0].strip() or "Ngữ pháp / Từ phụ"
                elif LESSON_HEADING_RE.match(ls):
                    sec_state = "vocab"
                    topic_match = re.search(r"[（(]([^）)]+)[）)]", ls)
                    current_topic = topic_match.group(1).strip() if topic_match else ""
                    current_lesson = re.sub(r"\s*[（(][^）)]+[）)]\s*$", "", ls).strip()
                elif EXTENDED_RE.match(ls) and sec_state == "vocab":
                    m = EXTENDED_RE.match(ls)
                    if m:
                        words.extend(_parse_extended_line(m.group(1), current_lesson, current_topic))

            # Extract tables on page and route by table header / current section
            tables = page.extract_tables() or []
            for table in tables:
                if not table:
                    continue
                first_row_joined = " ".join(_clean_cell(c).lower() for c in (table[0] or []))
                if any(k in first_row_joined for k in ("phạm vi sử dụng", "cách dùng", "ý nghĩa / sắc thái")):
                    grammar_from_tables.extend(_parse_grammar_ref_table(table, last_ref_label))
                    continue
                is_phrase_hdr = "cụm từ" in first_row_joined and "nhóm" in first_row_joined
                tw, tp = _parse_table_rows(table, default_lesson=current_lesson, default_topic=current_topic)
                if sec_state == "phrase" or is_phrase_hdr:
                    for w in tw:
                        phrases.append({"category": w["lesson"], "hanzi": w["hanzi"], "pinyin": w["pinyin"], "meaning": w["meaning"]})
                elif sec_state == "grammar" and "nghĩa" in first_row_joined:
                    grammar_from_tables.extend(_parse_grammar_ref_table(table, last_ref_label))
                else:
                    words.extend(tw)
                phrases.extend(tp)

    # Track section state while parsing PDF text lines for patterns & grammar bullets
    full_text = "\n\n".join(raw_texts)
    grammar_items: list[dict[str, Any]] = list(grammar_from_tables)
    sec_mode = "vocab"
    cur_les = default_lesson
    for line in full_text.splitlines():
        ls = re.sub(r"^[•*\-]\s*", "", line.strip()).strip()
        if not ls:
            continue
        sec, les = _detect_section(ls)
        if sec:
            sec_mode = sec
            if les:
                cur_les = les
            continue
        if sec_mode in ("pattern", "grammar") and (":" in ls or "：" in ls):
            parts = re.split(r"\s*[:：]\s*", ls, maxsplit=1)
            if len(parts) == 2 and len(parts[0]) >= 4 and len(parts[1]) >= 4:
                title = f"[{cur_les}] {parts[0]}" if "bài" in cur_les.lower() else parts[0]
                grammar_items.append({"item_type": sec_mode, "title": title, "pattern": "", "content": parts[1]})

    # Fallback to free-text line parsing if no tables were detected
    if not words and not phrases and full_text.strip():
        fw, fp = parse_free_text(full_text, default_lesson=default_lesson)
        words.extend(fw)
        phrases.extend(fp)

    # Filter out any prose rows that accidentally came from tables
    words = [w for w in words if not _is_prose_not_word(w.get("hanzi", ""))]

    return words, phrases, full_text, grammar_items


def parse_json_bytes(data: bytes, default_lesson: str = "Từ mới JSON") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    payload = json.loads(_decode_bytes(data))
    words: list[dict[str, Any]] = []
    phrases: list[dict[str, Any]] = []
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get("vocab") or payload.get("words") or []
        for p in payload.get("phrases", []):
            if p.get("hanzi") and p.get("meaning"):
                phrases.append(p)
    else:
        items = []

    for item in items:
        if not isinstance(item, dict):
            continue
        hz = str(item.get("hanzi") or item.get("word") or item.get("chinese") or "").strip()
        mg = str(item.get("meaning") or item.get("vietnamese") or "").strip()
        if hz and mg:
            words.append(
                {
                    "hanzi": hz,
                    "pinyin": str(item.get("pinyin", "")).strip(),
                    "pos": str(item.get("pos") or item.get("type") or "").strip(),
                    "meaning": mg,
                    "lesson": str(item.get("lesson") or default_lesson).strip(),
                    "topic": str(item.get("topic", "")).strip(),
                    "notes": str(item.get("notes", "")).strip(),
                    "example": str(item.get("example", "")).strip(),
                    "is_extended": bool(item.get("is_extended")),
                }
            )
    return words, phrases


def _load_gemini_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key
    # Check optional sibling .env file only if user already configured it locally
    env_candidates = [
        Path(__file__).resolve().parent.parent / ".env",
        Path(__file__).resolve().parent.parent.parent / "game-subtitle-translator" / ".env",
    ]
    for env_path in env_candidates:
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.strip().startswith("GEMINI_API_KEY="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val and val != "your_gemini_api_key_here":
                        return val
    return ""


def has_gemini_key() -> bool:
    return bool(_load_gemini_key())


def parse_with_gemini(raw_text: str, default_lesson: str = "Từ mới AI") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Use Gemini AI to extract structured Chinese vocab from unstructured/messy text."""
    api_key = _load_gemini_key()
    if not api_key:
        raise RuntimeError("Chưa cấu hình GEMINI_API_KEY trong file .env để dùng chế độ phân tích AI.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = f"""Hãy trích xuất TOÀN BỘ từ vựng, cụm từ và tự động PHÂN LOẠI ĐÚNG LOẠI TỪ tiếng Trung từ nội dung tài liệu sau đây và trả về JSON thuần đúng định dạng:
{{
  "vocab": [
    {{"hanzi": "你好", "pinyin": "nǐhǎo", "pos": "cụm từ", "meaning": "xin chào", "lesson": "{default_lesson}", "notes": "", "is_extended": false}}
  ],
  "phrases": [
    {{"category": "Cụm động từ", "hanzi": "喝咖啡", "pinyin": "hē kāfēi", "meaning": "uống cà phê"}}
  ]
}}
Quy tắc phân loại trường "pos" (chỉ dùng đúng các nhãn tiếng Việt sau):
- Từ đơn: "danh từ", "động từ", "động-tân", "tính từ", "đại từ", "phó từ", "trợ từ", "trợ đt", "lượng từ", "giới từ", "liên từ", "số từ", "phương vị", "thán từ", "hậu tố", "tên riêng"
- Cụm từ: "cụm danh từ", "cụm động từ", "cụm tính từ", "cụm từ"
Lưu ý:
- Giữ nguyên đầy đủ dấu thanh điệu pinyin (nǐ, hǎo, zhōng...).
- Nếu là cụm danh từ/cụm động từ/cụm tính từ/cụm giao tiếp thì đưa cả vào "phrases" với "category" tương ứng ("Cụm danh từ", "Cụm động từ", "Cụm tính từ", "Cụm từ giao tiếp").
- Nếu có tên bài học như "Bài 9: ..." thì điền vào trường "lesson".
- Nếu có "Từ mở rộng / bổ sung" thì đặt "is_extended": true.
- Chỉ trả về JSON hợp lệ, không giải thích thêm.

Nội dung tài liệu:
{raw_text[:30000]}
"""
    models = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]
    last_err: Exception | None = None
    for m in models:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.1, response_mime_type="application/json"),
            )
            txt = (resp.text or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE)
            data = json.loads(txt)
            words = data.get("vocab", []) if isinstance(data, dict) else []
            phrases = data.get("phrases", []) if isinstance(data, dict) else []
            clean_words = [
                {
                    "hanzi": str(w.get("hanzi", "")).strip(),
                    "pinyin": str(w.get("pinyin", "")).strip(),
                    "pos": str(w.get("pos", "")).strip(),
                    "meaning": str(w.get("meaning", "")).strip(),
                    "lesson": str(w.get("lesson") or default_lesson).strip(),
                    "topic": str(w.get("topic", "")).strip(),
                    "notes": str(w.get("notes", "")).strip(),
                    "example": str(w.get("example", "")).strip(),
                    "is_extended": bool(w.get("is_extended")),
                }
                for w in words
                if isinstance(w, dict) and w.get("hanzi") and w.get("meaning")
            ]
            return clean_words, phrases
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"AI không thể phân tích file: {last_err}")


def parse_file_bytes(
    filename: str,
    data: bytes,
    default_lesson: str = "",
    use_ai: bool = False,
) -> dict[str, Any]:
    """Parse any supported vocabulary file and return preview payload."""
    ext = Path(filename).suffix.lower()
    stem = Path(filename).stem.strip()
    lesson_fallback = default_lesson.strip() or f"Từ mới: {stem}"
    file_hash = compute_bytes_hash(data)
    raw_text = ""

    grammar: list[dict[str, Any]] = []
    if ext == ".pdf":
        words, phrases, raw_text, grammar = parse_pdf_bytes(data, default_lesson=lesson_fallback)
        if use_ai or (not words and raw_text.strip() and has_gemini_key()):
            if raw_text.strip() and use_ai:
                words, phrases = parse_with_gemini(raw_text, default_lesson=lesson_fallback)
    elif ext in (".xlsx", ".xlsm"):
        words, phrases = parse_xlsx_bytes(data, default_lesson=default_lesson.strip() or stem)
    elif ext == ".csv":
        words, phrases = parse_csv_bytes(data, delimiter=None, default_lesson=lesson_fallback)
    elif ext == ".tsv":
        words, phrases = parse_csv_bytes(data, delimiter="\t", default_lesson=lesson_fallback)
    elif ext == ".docx":
        words, phrases = parse_docx_bytes(data, default_lesson=lesson_fallback)
    elif ext == ".json":
        words, phrases = parse_json_bytes(data, default_lesson=lesson_fallback)
    elif ext in (".txt", ".md"):
        raw_text = _decode_bytes(data)
        if use_ai:
            words, phrases = parse_with_gemini(raw_text, default_lesson=lesson_fallback)
        else:
            words, phrases = parse_free_text(raw_text, default_lesson=lesson_fallback)
    else:
        raise ValueError(f"Định dạng '{ext}' chưa được hỗ trợ. Hỗ trợ: PDF, Excel (.xlsx), CSV, TSV, Word (.docx), TXT, MD, JSON.")

    # Final safety guard: never let grammar prose leak into vocab list
    words = [w for w in words if not _is_prose_not_word(w.get("hanzi", ""))]
    # Auto-classify POS / phrase types and route detected phrases into phrases list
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

    return {
        "filename": filename,
        "file_hash": file_hash,
        "words": words,
        "phrases": phrases,
        "grammar": grammar,
        "pos_summary": pos_summary,
        "used_ai": bool(use_ai),
        "raw_preview": raw_text[:600] if raw_text else "",
    }
