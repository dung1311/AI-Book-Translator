# Feature 1.1 — Kiểm tra PDF (`inspection.json`)

Trạng thái: **Phiên bản 2 — xong (duyệt 25/11/2026).**

- Phiên bản 1 (duyệt 16/11, triển khai 25/11) dùng heuristic trên PyMuPDF cho cả 3 cờ. Khi chạy trên `data/1506.02640v5.pdf`, cờ nhiều cột sót 4/9 trang 2 cột.
- Phiên bản 2 chuyển 3 cờ sang dùng Docling: layout model Heron và lớp chữ do `docling-parse` đọc. Quyết định chi tiết: `docs/DECISIONS.md`, mục "Feature 1.1 — Đổi sang layout model".

Nguồn yêu cầu: `docs/FEATURES.md` → Giai đoạn 1 → "Kiểm tra PDF"; `docs/AI_Book_Translator_Spec.md` mục 6.1 bước 1 và mục 6.5.

## 1. Phạm vi

Báo cáo vẫn gồm 4 nhóm thông tin:

1. **Tài liệu và trang**: số trang, metadata, outline, SHA-256, cờ `repaired`; mỗi trang có kích thước, rotation, số ký tự, mật độ ký tự, số ảnh, tỷ lệ ảnh phủ trang.
2. **Font**: tên, loại, encoding, có nhúng hay không, danh sách trang dùng font.
3. **Cờ trang**: scan, nhiều cột, chữ dọc; kèm chỉ số đã dùng để kết luận.
4. **Hệ chữ**: số ký tự theo hệ chữ cho từng trang và toàn sách, hệ chữ chính.

Không thuộc phạm vi: thứ tự đọc, xuất danh sách vùng (thuộc feature "Bố cục"); dùng lại kết quả layout cho bước trích xuất.

## 2. Nguồn dữ liệu

| Thông tin | Nguồn |
| --- | --- |
| Mở file, kiểm tra PDF/mật khẩu/0 trang, metadata, outline, `repaired`, font | PyMuPDF (giữ nguyên phiên bản 1) |
| Ký tự hiện/ẩn, mật độ, hệ chữ, hướng chữ | `docling-parse`: `textline_cells` của từng trang (`text`, `rendering_mode`, `rect`) |
| Số ảnh, tỷ lệ ảnh phủ trang | `docling-parse`: `bitmap_resources` của từng trang |
| Vùng để tính số cột | Heron: `page.predictions.layout.clusters` (nhãn và bbox) |

Tọa độ và hướng chữ lấy theo **trang đã xoay**, tức như người đọc nhìn thấy (Docling và Heron cùng dùng hệ này). Phiên bản 1 dùng hệ chưa xoay.

## 3. Cách chạy Docling

- `DocumentConverter` với `PdfPipelineOptions`:
  - `do_ocr=False`, `do_table_structure=False`, `generate_parsed_pages=True`;
  - `artifacts_path` = key `layout.artifacts_path`;
  - `accelerator_options=AcceleratorOptions(device=layout.device)`;
  - `layout_options=LayoutObjectDetectionOptions.from_preset(layout.preset)`, `score_threshold` = key `layout.score_threshold`.
- Gọi `convert(pdf, raises_on_error=True)`. Trạng thái khác `SUCCESS` → `LayoutAnalysisError`.
- Số trang Docling trả về khác số trang PyMuPDF đọc được → `LayoutAnalysisError`.
- `page_no` của Docling đếm từ 1.

## 4. Thuật toán

| Hạng mục | Cách làm |
| --- | --- |
| Chữ hiện/ẩn | Đếm ký tự không phải khoảng trắng trong `textline_cells`. Cell có `rendering_mode` là `INVISIBLE` (3) hoặc `ONLY_CLIPPING` (7) là chữ ẩn, còn lại là chữ hiện |
| Mật độ | Số ký tự hiện / diện tích trang (inch²) |
| Ảnh | `image_count` = số `bitmap_resources`; `image_coverage` = diện tích hợp các bbox (cắt theo khung trang) / diện tích trang |
| Trang scan | Ảnh phủ ≥ `scan.min_image_coverage` và: tỷ lệ chữ ẩn ≥ `scan.min_invisible_char_ratio` → `invisible_ocr_layer`; không thì ký tự hiện < `scan.max_visible_chars` → `no_text_layer` |
| Nhiều cột | Chỉ xét vùng Heron có nhãn trong `columns.body_labels`. Chia trang thành các dải ngang theo mép trên/dưới của các vùng; bỏ dải thấp hơn `columns.min_shared_height_pt`. Trong mỗi dải, gộp khoảng X của các vùng phủ cả dải; số nhóm rời nhau là số cột của dải. `estimated_columns` = giá trị lớn nhất trên mọi dải (0 nếu trang không có vùng thân bài); `gutters` = khoảng trống giữa các nhóm ở dải cao nhất đạt giá trị đó |
| Chữ dọc | Góc của cạnh đáy khung chữ (`r_x0,r_y0 → r_x1,r_y1`). Cell là chữ dọc khi góc lệch ±90° không quá `vertical_text.direction_tolerance_deg`. Trang được đánh dấu khi tỷ lệ ký tự hiện là chữ dọc ≥ `vertical_text.min_vertical_char_ratio` |
| Hệ chữ | Thư viện `regex`, `\p{Script=…}`, đếm trên chữ hiện và chữ ẩn của `textline_cells` |
| Font | PyMuPDF `get_page_fonts`, như phiên bản 1 |

## 5. Cấu hình ngưỡng (`config/inspection.yaml`)

Mọi key là bắt buộc, code không có giá trị mặc định. Thiếu key, key lạ hoặc sai kiểu → `InspectionConfigError`.

```yaml
layout:
  preset: layout_heron_default     # preset của LayoutObjectDetectionOptions
  device: cuda                     # cpu | cuda
  artifacts_path: models/docling   # đường dẫn tương đối tính từ thư mục đang chạy lệnh
  score_threshold: 0.3
scan:
  min_image_coverage: 0.8
  max_visible_chars: 20
  min_invisible_char_ratio: 0.8
columns:
  body_labels: [text, list_item, section_header, formula, footnote, caption]
  min_shared_height_pt: 24.0
vertical_text:
  direction_tolerance_deg: 10.0
  min_vertical_char_ratio: 0.5
scripts: [Latin, Cyrillic, Greek, Han, Hiragana, Katakana, Hangul, Arabic, Hebrew, Thai, Devanagari]
```

- Bỏ `columns.min_gutter_width_pt` và `columns.min_column_height_ratio` của phiên bản 1.
- Tên preset, tên nhãn (`DocItemLabel`) và tên hệ chữ không hợp lệ → `InspectionConfigError`.

## 6. Schema `InspectionReport`

Giữ nguyên phiên bản 1, chỉ đổi:

- `settings` theo cấu trúc YAML mới (thêm `LayoutSettings`, đổi `ColumnThresholds`).

`schema_version` giữ `"1.0"`: schema chưa phát hành nên không tăng phiên bản.

## 7. Xử lý lỗi

| Trường hợp | Kết quả |
| --- | --- |
| Không mở được / không phải PDF / cần mật khẩu / 0 trang | `InvalidPdfError` / `EncryptedPdfError` / `EmptyPdfError` (như phiên bản 1) |
| `artifacts_path` không tồn tại, hoặc Docling báo `FileNotFoundError` vì thiếu file model | `LayoutModelError`, kèm lệnh tải model |
| `device: cuda` mà máy không có CUDA (Docling raise `AcceleratorDeviceNotAvailableError`) | `LayoutModelError`, không tự chuyển sang CPU |
| Docling chuyển đổi thất bại, số trang lệch, trang thiếu dữ liệu parse hoặc thiếu kết quả layout, cell không có thông tin PDF | `LayoutAnalysisError` |

Docling chạy offline: đặt `HF_HUB_OFFLINE=1` trong process trước khi tạo converter.

## 8. Phụ thuộc và môi trường

| Package | Thay đổi |
| --- | --- |
| `abt-extraction` | Thêm `docling>=2.152.0,<2.153` (kéo theo torch có CUDA, khoảng 6 GB) |

- Tải model: `uv run docling-tools models download layout -o models/docling`. Ghi hướng dẫn này vào README.
- Thêm `models/` vào `.gitignore`.
- Đã kiểm chứng (25/11/2026) trên Docling 2.152.0: chạy offline với `artifacts_path`, CUDA, `rendering_mode=3` cho chữ ẩn, hướng ±90° cho chữ dọc, `bitmap_resources` phủ 100% trên trang scan thật.

## 9. Chi tiết đã chốt khi duyệt (25/11/2026)

| Điểm | Đã chốt |
| --- | --- |
| Số ảnh | Lấy từ `docling-parse` (`bitmap_resources`), cùng nguồn với độ phủ ảnh |
| Ngưỡng Docling | `score_threshold: 0.3`, `min_shared_height_pt: 24`, đặt trong YAML |
| Nhãn thân bài để đếm cột | `text`, `list_item`, `section_header`, `formula`, `footnote`, `caption` |
| Chữ ẩn | `rendering_mode` 3 (`INVISIBLE`) và 7 (`ONLY_CLIPPING`) |
| `artifacts_path` | Đường dẫn tương đối tính từ thư mục đang chạy lệnh |
| Hệ tọa độ và hướng chữ | Theo trang đã xoay |
| `schema_version` | Giữ `"1.0"` |
| `--out` chưa tồn tại | Tự tạo (như phiên bản 1) |

## 10. Thay đổi code so với phiên bản 1

- `inspect/page.py`: tính chỉ số từ cell và bitmap của Docling, vùng của Heron.
- Thêm `inspect/layout.py`: dựng converter, kiểm tra model và thiết bị, chạy Docling.
- `inspect/geometry.py`: bỏ `find_gutters`; thêm hàm đếm cột theo dải.
- `inspect/inspector.py`: PyMuPDF đọc thông tin tài liệu, Docling cho dữ liệu từng trang.
- `errors.py`: thêm `LayoutModelError`, `LayoutAnalysisError`.
- CLI giữ nguyên.

## 11. Kiểm tra sau khi code xong

Theo `AGENTS.md` mục 6: không viết test, không chạy test suite. Chỉ kiểm tra lint, type-check, build, import, và chạy thử CLI trên `data/1506.02640v5.pdf`, PDF fixture tự sinh và PDF scan tự sinh. Sau đó viết Production Readiness Report.

## 12. Kết quả chạy thử và hạn chế đã biết (25/11/2026)

- `data/1506.02640v5.pdf`: trang 1–9 là 2 cột (gutter `[286, 309]`), trang 10 là 1 cột; không có trang scan hay chữ dọc; mất 7.4 giây (CUDA, đã tính thời gian tải model).
- PDF scan tự sinh: cả 4 trang nhận đúng loại scan (2 trang `no_text_layer`, 2 trang `invisible_ocr_layer`).
- Hạn chế:
  - Trang scan **chỉ có ảnh** cho ra số cột bằng 1 hoặc 0. Bước hậu xử lý của Docling bỏ các vùng chữ không chứa cell nào, và trang không có lớp chữ thì không có cell. Trang scan có lớp OCR ẩn vẫn đếm đúng cột.
  - Đếm theo hướng hiển thị: chữ nằm ngang trong hệ chưa xoay của một trang có `rotation=90` sẽ được tính là chữ dọc (fixture trang 7).
