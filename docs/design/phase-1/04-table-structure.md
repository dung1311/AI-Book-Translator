# Feature 1.4 — Cấu trúc bảng bằng VLM

Trạng thái: **Xong (duyệt 26/11/2026).**

Quyết định: `docs/DECISIONS.md`, mục "Feature 1.4". Số liệu: `docs/benchmarks/2026-11-26-table-structure.md`.

## 1. Phạm vi

Với mỗi block `table` mà lệnh `abt-extract extract` tạo ra:

1. cắt vùng bảng thành ảnh;
2. gửi ảnh cho VLM (`qwen3.5:9b` qua Ollama, API tương thích OpenAI);
3. phân tích HTML trả về thành cấu trúc ô;
4. đối chiếu chữ với text layer của PDF;
5. ghi kết quả vào IR.

Không thuộc phạm vi:
- dịch hay render bảng;
- tách bảng nằm trong hình (`picture`);
- lệnh `inspect` và `layout`: không thay đổi gì.

## 2. Schema IR `1.1` (`abt_contracts/ir/book.py`)

Thêm trường tùy chọn, nên tăng minor: `BOOK_SCHEMA_VERSION = "1.1"`.

| Model | Trường |
| --- | --- |
| `TableCell` | `text` (chữ, công thức viết bằng LaTeX trong `$…$`), `header: bool`, `row_span ≥ 1`, `col_span ≥ 1` |
| `TableContent` | `rows: list[list[TableCell]]` (rỗng khi HTML không hợp lệ), `verified: bool`, `precision` (0–1), `recall` (0–1) |
| `Block` | thêm `table: TableContent \| None = None`. Chỉ block `type = table` mới có giá trị; mọi block khác là `None` |
| `ExtractedBlock` | thêm trường `table`, giống `Block` |

Block `table` vẫn có `text = ""`.

## 3. Luồng xử lý (trong `DoclingExtractor.extract_pages`)

Sau khi dựng block như Feature 1.2, với mỗi block có `type = table`:

1. **Cắt ảnh:** PyMuPDF `get_pixmap(dpi=table.image_dpi, clip=bbox nới thêm table.crop_padding_pt)`, PNG. Mỗi box cắt riêng một ảnh.
2. **Gọi VLM:** gửi system message và user message (chữ + ảnh dạng `data:image/png;base64,…`) tới `POST {base_url}/chat/completions`, với `model`, `temperature`, `reasoning_effort` lấy từ YAML.
3. **Phân tích HTML:** xem mục 4.
4. **Bảng trải nhiều box** (chưa gặp trong mẫu): mỗi box xử lý riêng, các hàng được nối theo thứ tự box.
5. **Đối chiếu chữ:** xem mục 5.
6. **Ghi vào block:**
   - `table = TableContent(...)`;
   - nếu không đạt ngưỡng: `verified = false`, `confidence = min(confidence vùng, precision, recall)`, và in cảnh báo ra stderr (trang, số thứ tự block, hai tỷ lệ).

Các bảng được gửi tuần tự, mỗi lần một bảng.

## 4. Phân tích HTML (`abt_extraction/tables/html_table.py`)

Dùng `html.parser` của thư viện chuẩn.

- Đầu ra phải chứa **đúng một** phần tử `<table>`. Phần ngoài `<table>` được bỏ qua. Không có, hoặc có nhiều hơn một `<table>` → lỗi.
- Thẻ cấu trúc được nhận: `table`, `thead`, `tbody`, `tr`, `th`, `td`. Ô là `th`, hoặc ô nằm trong `thead`, thì `header = true`.
- Thẻ trình bày bên trong ô (`b`, `i`, `em`, `strong`, `sup`, `sub`, `br`, `span`) bị bỏ thẻ nhưng giữ chữ; `br` thành dấu cách. Thẻ nào khác → lỗi.
- `rowspan`/`colspan` phải là số nguyên ≥ 1.
- Lưới ô sau khi tính span phải chữ nhật (mọi hàng cùng số cột) → không thì lỗi.
- Mọi lỗi ở mục này: lưu bảng rỗng (`rows: []`, `verified: false`, `precision = recall = 0`), hạ `confidence` về 0, in cảnh báo kèm lý do ra stderr, và pipeline chạy tiếp.

## 5. Đối chiếu chữ (`abt_extraction/tables/verify.py`)

- **Chữ của PDF:** các `word_cells` của trang có ≥ `table.word_overlap_ratio` diện tích nằm trong bbox bảng.
- **Chữ của VLM:** chữ của mọi ô, sau khi đổi LaTeX sang chữ bằng `pylatexenc` (`LatexNodes2Text(math_mode="text")`):
  - ký hiệu và chữ Hy Lạp → ký tự Unicode (`\alpha` → `α`, `\infty` → `∞`, `\cdot` → `·`, `\mathbf{x}` → `𝐱`);
  - cấu trúc → chữ (`\frac{a}{b}` → `a/b`);
  - lệnh `pylatexenc` không biết → giữ tên (`\Pr` → `Pr`), cấu hình bằng `set_unknown_macro_spec`. Mặc định, thư viện xóa im lặng lệnh lạ.
- **Chuẩn hóa:** chuẩn hóa Unicode NFKC, chuyển chữ thường, chỉ giữ ký tự chữ/số (`[\p{L}\p{N}]`). So trên multiset **ký tự**, nên không bị ảnh hưởng bởi chuyện viết dính hay viết tách (PDF `logPr` so với VLM `\log \Pr`). Thay đổi này được duyệt ngày 26/11/2026, thay cho cách so theo từ.
- **Hai tỷ lệ:**
  - `precision` = số ký tự chung / số ký tự VLM;
  - `recall` = số ký tự chung / số ký tự PDF.
- `verified = precision ≥ table.min_precision và recall ≥ table.min_recall`.
- Không có từ nào của PDF trong vùng bảng (ví dụ bảng scan) → `precision = recall = 0`, `verified = false`.

## 6. Cấu hình (mục bắt buộc `table` trong `inspection.yaml`)

```yaml
table:
  image_dpi: 200
  crop_padding_pt: 4.0
  word_overlap_ratio: 0.5
  min_precision: 0.9
  min_recall: 0.9
  vlm:
    base_url: http://localhost:11434/v1
    model: qwen3.5:9b
    temperature: 0.0
    reasoning_effort: none
    timeout_s: 120
    system_prompt: >-
      You transcribe table images into HTML. ...
    user_prompt: |-
      Transcribe this table. Rules: ...
```

- Prompt lấy nguyên bản đã thử ở vòng 2 của benchmark.
- Hai ngưỡng 0.9 là giá trị khởi đầu. Sẽ đo lại trên 3 bảng mẫu khi chạy thử, rồi báo cáo.

## 7. Gọi API (`abt_extraction/tables/vlm_client.py`)

- Phụ thuộc mới: `pylatexenc>=2.11,<3` (đổi LaTeX sang chữ khi đối chiếu, mục 5).
- Dùng `httpx` (khai báo phụ thuộc `httpx>=0.28.1,<0.29`; bản 0.28.1 đã có trong venv vì Docling kéo theo).
- Không có API key. Ollama không cần; cloud API sẽ thêm khi có nhu cầu.
- Không kết nối được, HTTP khác 2xx, quá `timeout_s`, hoặc JSON trả về sai cấu trúc → `TableRecognitionError`. Không gọi lại, không dự phòng.

## 8. Lỗi mới

`TableRecognitionError(ExtractionError)`: lỗi gọi VLM (mục 7). HTML không hợp lệ không raise lỗi này.

## 9. Thay đổi tài liệu

- Spec mục 6.1 bước 2 và mục 6.5: TableFormer → VLM.
- FEATURES: mục "Nhận diện cấu trúc bảng bằng TableFormer" đổi thành VLM.
- README: extract cần Ollama đang chạy và đã có model `qwen3.5:9b`.

## 10. Kiểm tra

- Lint, type-check, build.
- Chạy `extract` trên `data/nlp-book-chapter5.pdf`: so 3 bảng với kết quả benchmark, xem hai tỷ lệ và cờ `verified`.
- Chạy trên `data/1506.02640v5.pdf`, file có 4 bảng chưa từng thử.
- Thử lỗi: tắt Ollama, đặt sai tên model.
- Chạy lại `inspect` và `layout` để kiểm tra hồi quy.
- Không viết test, không chạy test suite. Sau đó viết Production Readiness Report.

## 11. Kết quả chạy thử (26/11/2026)

| File, bảng | Kết quả | precision / recall | `verified` |
| --- | --- | --- | --- |
| NLP trang 5 (11×3) | Đúng | 1.00 / 1.00 | ✅ |
| NLP trang 30 (6×2, công thức) | Đúng, công thức LaTeX đúng | 1.00 / 1.00 (so theo từ: 0.96 / 0.80) | ✅ |
| NLP trang 49 (5×2) | Đúng | 1.00 / 1.00 | ✅ |
| YOLO trang 6, Table 1 (12×4) | Đúng | 1.00 / 1.00 | ✅ |
| YOLO trang 6, Table 2 (6×4) | Đúng; VLM viết chữ đậm bằng `$\mathbf{…}$` | 1.00 / 1.00 | ✅ |
| YOLO trang 7 (22 cột) | **Thiếu khoảng 8 hàng** | 1.00 / 0.77 | ❌ bắt đúng lỗi |
| YOLO trang 8 (có `colspan`) | Đúng | 1.00 / 1.00 | ✅ |

Thời gian: chương NLP 68 trang mất khoảng 35 giây; bài YOLO mất 1 phút 51 giây (bảng 22 cột chậm).

Sau khi đổi sang so theo ký tự và dùng `pylatexenc` (mục 5), chạy lại cả hai file: 6/7 bảng đạt precision = recall = 1.00 và được xác minh, kể cả bảng công thức NLP trang 30 (trước đó 0.96 / 0.80 với cách so theo từ). Bảng YOLO trang 7 vẫn bị đánh dấu đúng (1.00 / 0.77).

Ghi chú triển khai:
- `assemble` phải chuyển trường `table` sang `Block` (lỗi phát hiện khi chạy thử, đã sửa).
- Khi đọc lại IR ở chế độ strict, phải dùng `BookDocument.model_validate_json`, vì mảng JSON không được nhận là tuple trong `model_validate`.
