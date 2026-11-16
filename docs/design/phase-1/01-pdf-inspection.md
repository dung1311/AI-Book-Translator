# Feature 1.1 — Kiểm tra PDF (`inspection.json`)

Trạng thái: **Thiết kế đã duyệt (16/11/2026), chưa triển khai.** Còn một câu hỏi mở (mục 9) phải chốt trước khi viết code.

Nguồn yêu cầu: `docs/FEATURES.md` → Giai đoạn 1 → "Kiểm tra PDF"; `docs/AI_Book_Translator_Spec.md` mục 6.1 bước 1 (Inspect) và mục 6.5.

## 1. Phạm vi

Báo cáo gồm đủ 4 nhóm thông tin:

1. **Tài liệu và trang**: số trang, metadata, outline, SHA-256 file; mỗi trang có kích thước, rotation, số ký tự, mật độ ký tự, số ảnh, tỷ lệ diện tích ảnh phủ trang.
2. **Font nhúng**: tên, loại, encoding, có nhúng hay không, danh sách trang dùng font.
3. **Cờ trang**: nghi trang scan, nghi nhiều cột, có chữ dọc; kèm chỉ số đã dùng để kết luận.
4. **Hệ chữ**: số ký tự theo hệ chữ Unicode cho từng trang và toàn sách, hệ chữ chính.

## 2. Vị trí code

| Thành phần | Vị trí |
| --- | --- |
| Schema `InspectionReport`, `InspectionSettings` (Pydantic) | `packages/contracts/src/abt_contracts/ir/inspection.py` |
| Logic inspect | `packages/extraction/src/abt_extraction/inspect/` |
| Lỗi | `packages/extraction/src/abt_extraction/errors.py` |
| File ngưỡng mặc định | `packages/extraction/src/abt_extraction/config/inspection.yaml` (đọc bằng `importlib.resources`) |
| CLI | `packages/extraction/src/abt_extraction/cli.py`, entry point `abt-extract` |

## 3. Schema `InspectionReport`

- `schema_version`, `inspector_version`, `inspected_at`
- `source`: `file_name`, `sha256`, `size_bytes`
- `document`: `page_count`, `metadata`, `has_outline`, `outline_entry_count`, `repaired`
- `fonts[]`: `xref`, `base_font`, `font_type`, `encoding`, `ext`, `embedded`, `pages`
- `scripts`: `char_counts` (theo hệ chữ), `dominant`
- `pages[]` (đánh số từ 1):
  - `width`, `height`, `rotation`
  - `visible_char_count`, `invisible_char_count`, `char_density` (ký tự / inch²)
  - `image_count`, `image_coverage`
  - `script_counts`
  - `columns`: `estimated_columns`, `gutters` (danh sách khoảng `[x0, x1]`)
  - `vertical_char_ratio`
  - `flags`: `scan` (`null` | `no_text_layer` | `invisible_ocr_layer`), `multi_column`, `vertical_text`
- `summary`: danh sách số trang scan, nhiều cột, chữ dọc
- `settings`: bộ ngưỡng đã dùng (bản sao `InspectionSettings`)

## 4. Thuật toán

| Hạng mục | Cách làm |
| --- | --- |
| Chữ | `Page.get_texttrace()`. Bỏ khoảng trắng khi đếm. Span có `type > 1` hoặc `opacity == 0` là chữ ẩn |
| Ảnh | `Page.get_image_info()`; tỷ lệ phủ = diện tích hợp các bbox (cắt theo khung trang) / diện tích trang |
| Trang scan | Ảnh phủ ≥ ngưỡng **và** một trong hai: ký tự hiện < ngưỡng → `no_text_layer`; tỷ lệ chữ ẩn ≥ ngưỡng → `invisible_ocr_layer` |
| Nhiều cột | Chiếu span ngang, đang hiện, lên trục X; gutter là khoảng trống liên tục rộng ≥ `min_gutter_width_pt`, và chữ ở hai bên gutter trải theo chiều dọc ≥ `min_column_height_ratio` chiều cao vùng chữ. Số cột = số gutter + 1 |
| Chữ dọc | Span có `wmode == 1` hoặc hướng `dir` gần thẳng đứng. Trang bị đánh dấu khi tỷ lệ ký tự dọc ≥ ngưỡng (tránh báo nhầm vì nhãn trục xoay trong biểu đồ) |
| Hệ chữ | Thư viện `regex` với `\p{Script=…}`; danh sách hệ chữ cần đếm khai báo trong YAML |
| Font | `Document.get_page_fonts(pno)`; gộp theo `xref`, `embedded = ext != "n/a"` |

## 5. Cấu hình ngưỡng

- File YAML đi kèm package; CLI dùng file này khi không truyền `--config`.
- `InspectionSettings` **không có giá trị mặc định trong code**. Thiếu key, sai kiểu hoặc key lạ → raise `InspectionConfigError`.
- Ngưỡng gồm: ảnh phủ tối thiểu cho trang scan, số ký tự hiện tối đa, tỷ lệ chữ ẩn tối thiểu, độ rộng gutter tối thiểu, tỷ lệ chiều cao cột tối thiểu, dung sai hướng chữ dọc, tỷ lệ chữ dọc tối thiểu, danh sách hệ chữ.

## 6. Xử lý lỗi

| Trường hợp | Kết quả |
| --- | --- |
| Không mở được hoặc không phải PDF | `InvalidPdfError` |
| PDF cần mật khẩu | `EncryptedPdfError` |
| PDF 0 trang | `EmptyPdfError` |
| PDF được PyMuPDF tự sửa khi mở | Vẫn inspect, ghi `document.repaired = true` |

## 7. CLI

```bash
abt-extract inspect book.pdf --out ./output [--config my-thresholds.yaml]
```

Ghi `./output/inspection.json` (ghi đè nếu đã có). Lỗi: in thông báo ra stderr, thoát mã 1. Subcommand `extract` sẽ thêm vào cùng entry point ở feature sau. Dùng `argparse` của stdlib.

## 8. Phụ thuộc

| Package | Phụ thuộc | Trạng thái |
| --- | --- | --- |
| `abt-contracts` | `pydantic>=2.14,<3` | Đã thêm vào `pyproject.toml` và `uv.lock` |
| `abt-extraction` | `pymupdf` (xem mục 9), `pyyaml>=6.0.3,<7`, `regex>=2026.11.15` | Chưa thêm |

Đã kiểm tra tài liệu PyMuPDF (16/11/2026): `get_texttrace()` trả về `type` (3 = chữ ẩn), `opacity`, `dir`, `wmode`, `chars` cho từng span; `get_page_fonts()` trả tuple `(xref, ext, type, basefont, name, encoding)`. Bản 2.0 chỉ đổi phạm vi Python hỗ trợ (3.11–3.15) và cảnh báo của API `fitz` cũ.

## 9. Câu hỏi mở — phiên bản PyMuPDF

| Phương án | Ưu | Nhược |
| --- | --- | --- |
| `pymupdf>=2.1,<3` | Bản mới nhất (02/11/2026) | Kéo theo `onnxruntime`, `pymupdf-layout`, `pymupdf4llm`, `networkx`; không có wheel cho macOS Intel, nên không cài được trên MacBook Intel |
| `pymupdf>=1.28.2,<1.29` | Không phụ thuộc, có wheel cho mọi nền tảng | Không phải dòng mới nhất |

Môi trường chạy chính trong spec là WSL2 Linux x86_64, nơi cả hai bản đều cài được. Chốt bản nào trước khi triển khai, rồi ghi vào `docs/DECISIONS.md`.

## 10. Kiểm tra sau khi code xong

Theo `AGENTS.md` mục 6: không viết test, không chạy test suite. Chỉ kiểm tra build, lint, import, và chạy thử CLI trên một PDF tự sinh để xem `inspection.json`. Sau đó viết Production Readiness Report.
