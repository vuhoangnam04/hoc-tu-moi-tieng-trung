# 🀄 Học Từ Mới Tiếng Trung (Chinese Vocab Studio)

Ứng dụng học từ vựng tiếng Trung cá nhân với dữ liệu **HSK 1 (Bài 1 – Bài 8, Giáo trình Học Tư Đạt)** được nạp sẵn từ file PDF của bạn, đồng thời cho phép **thả bất kỳ file từ mới nào** vào để tự động cập nhật thêm từ mới mà không lo trùng lặp.

## 🚀 Cách mở ứng dụng

- **Cách nhanh nhất**: Nhấp đúp vào file `run.bat`
- **Hoặc bằng PowerShell**:
  ```powershell
  cd e:\codephammem\chinese-vocab-app
  py app.py
  ```
Trình duyệt sẽ tự động mở tại `http://127.0.0.1:5050`.

## 📥 3 cách thêm file từ mới cực nhanh

1. **Kéo thả trực tiếp trong app**: Mở mục **Nhập file từ mới** → kéo thả file vào ô upload → xem trước từ mới vs từ trùng → bấm **Cập nhật từ mới vào app**.
2. **Thả vào thư mục tự động**: Chép file từ mới vào `e:\codephammem\chinese-vocab-app\import_folder\` → bấm **Quét file mới** trên thanh trên cùng.
3. **Dán văn bản trực tiếp**: Copy danh sách từ mới từ Zalo/Word/web → dán vào ô **Hoặc dán danh sách từ mới**.

### Các định dạng file được hỗ trợ
- **PDF** (`.pdf`) — tự đọc bảng từ vựng, tiêu đề `Bài X: ...`, và dòng `Từ mở rộng / bổ sung:`
- **Excel** (`.xlsx`, `.xlsm`)
- **Word** (`.docx`)
- **CSV / TSV** (`.csv`, `.tsv`)
- **Text / Markdown** (`.txt`, `.md`) — hỗ trợ dấu `|`, tab, `hanzi (pinyin) - nghĩa`, `hanzi - nghĩa`, bảng Markdown
- **JSON** (`.json`)
- Tuỳ chọn **Gemini AI** để bóc tách các file lộn xộn / không theo bảng chuẩn (nếu có `GEMINI_API_KEY`).

## 🎯 Các chế độ học

- **Tổng quan**: Theo dõi tổng số từ, cần ôn hôm nay, đã thuộc vững, chuỗi ngày học (streak) và tiến độ từng bài.
- **Flashcard SM-2**: Lật thẻ ghi nhớ (`Space`), nghe phát âm (`A`), chấm điểm 4 mức (`1` Quên, `2` Khó, `3` Tốt, `4` Dễ), tự xếp lịch ôn tập lặp lại ngắt quãng.
- **Trắc nghiệm**: Hán tự → Nghĩa Việt, Nghĩa Việt → Hán tự, Nghe → Nghĩa, Hán tự → Pinyin.
- **Nghe & Gõ**: Gõ Pinyin (không cần dấu thanh!) hoặc nghe rồi gõ chữ Hán.
- **Kho từ vựng**: Tìm kiếm tức thì (hỗ trợ tìm Pinyin và tiếng Việt không dấu), lọc theo bài/loại/trạng thái/sao, thêm/sửa/xóa từng từ, xuất CSV backup.
- **Cụm từ & Ngữ pháp**: Đầy đủ PHẦN II (cụm từ thông dụng), PHẦN III (9 dạng câu hỏi cốt lõi) và PHẦN IV (tóm tắt ngữ pháp) từ tài liệu PDF.
