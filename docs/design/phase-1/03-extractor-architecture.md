# Feature 1.2 — Kiến trúc extractor (`abt-extract extract`)

Trạng thái: **Xong (duyệt 26/11/2026).**

Quyết định: `docs/DECISIONS.md`, mục "Feature 1.2". Nguồn: `docs/FEATURES.md` → "Kiến trúc extractor"; spec mục 5 và 6.

## 1. Phạm vi

Một lát cắt chạy được từ đầu đến cuối:

- schema IR phiên bản đầu;
- interface `Extractor` hai bước, kèm bảng tra backend;
- backend `docling`;
- lệnh `abt-extract extract` ghi `source.ir.json`.

Không thuộc phạm vi: sửa thứ tự đọc, lấy chữ bằng PyMuPDF, placeholder in nghiêng/đậm, ảnh, cấu trúc chương, OCR, TableFormer, Postgres/MinIO, chia lô song song. Mỗi việc này thuộc một feature sau. Backend `pymupdf-heuristic` bị bỏ hẳn; xóa package rỗng `backends/pymupdf_heuristic/`.

## 2. Schema IR (`abt_contracts/ir/book.py`, `schema_version = "1.0"`)

Chỉ có các trường tính được trong feature này.

| Model | Trường |
| --- | --- |
| `BlockType` (StrEnum) | `chapter`, `section`, `heading`, `paragraph`, `list`, `list_item`, `table`, `figure`, `caption`, `footnote`, `equation`, `code`, `page_header`, `page_footer` |
| `Box` | `page` (từ 1), `bbox` `[x0, y0, x1, y1]` tính bằng point, gốc trên-trái, theo trang đã xoay |
| `BlockLayout` | `boxes: list[Box]` (ít nhất 1), `confidence` (0–1) |
| `Block` | `id` (`b_000001`; số chữ số lấy theo tổng số block, tối thiểu 6), `seq` (từ 1), `type`, `text`, `layout` |
| `ExtractorInfo` | `backend`, `version` (phiên bản của `abt-extraction`) |
| `BookDocument` | `schema_version`, `source` (`file_name`, `sha256`, `size_bytes`), `page_count`, `extractor`, `blocks` |

- `SourceInfo` chuyển từ `ir/inspection.py` sang `ir/common.py` để inspect và IR dùng chung. Cấu trúc JSON giữ nguyên.
- `figure` và `table` có `text = ""` (chưa có TableFormer và chưa xử lý ảnh).

## 3. Kết quả trung gian (`abt_contracts/ir/extraction.py`)

- `ExtractedBlock`: `type`, `text`, `layout`. Chưa có `id` và `seq`.
- `BatchExtraction`: `first_page`, `last_page`, `blocks` theo thứ tự đọc.

Ở câu 3 tên dự kiến là `PageExtraction`. Đổi thành `BatchExtraction` vì Docling có thể nối một đoạn qua hai trang trong cùng lô, nên block không gắn được vào một trang duy nhất. Interface vẫn giữ đúng như đã chốt.

## 4. Interface và backend (`abt_extraction/backends/`)

```python
class Extractor(Protocol):
    name: str
    def extract_pages(self, pdf_path: Path, first_page: int, last_page: int) -> BatchExtraction: ...
```

- `assemble(source: SourceInfo, page_count: int, batches: list[BatchExtraction], backend: str) -> BookDocument` là hàm chung, nằm trong `abt_extraction/assemble.py`. Nó:
  - kiểm tra các lô liền nhau, không chồng nhau và phủ đủ trang 1…`page_count`, nếu không thì raise `AssemblyError`;
  - nối block theo thứ tự lô;
  - gán `seq` và `id`.
- Bảng tra `BACKENDS: dict[str, type[Extractor]]` trong `backends/__init__.py` chỉ có `"docling"`.

## 5. Backend `docling` (`backends/docling/extractor.py`)

1. Chạy Docling với cấu hình y như inspect, thêm `page_range=(first_page, last_page)`.
   - Hàm `analyse_layout` được tách thành `run_docling(...) -> ConversionResult`, dùng chung cho inspect, preview và extract.
   - Số trang trả về phải khớp với lô yêu cầu, nếu không thì raise `LayoutAnalysisError`.
2. Duyệt `document.iterate_items(included_content_layers={BODY, FURNITURE})` theo thứ tự đọc.
   - Bỏ phần tử có tổ tiên là `TableItem` hoặc `PictureItem`, **trừ** caption và footnote mà bảng/hình cha khai báo trong `captions`/`footnotes`. Docling đặt caption làm con của hình/bảng; nếu không có ngoại lệ này thì mọi caption bị mất (phát hiện khi chạy thử).
   - Bỏ `GroupItem`, vì chúng không có `prov`.
3. Với mỗi phần tử:
   - `type = extract.label_map[label]`;
   - `text = item.text`, hoặc `""` nếu phần tử không có chữ;
   - mỗi `prov` thành một `Box` (bbox đổi về gốc trên-trái);
   - `confidence` là giá trị nhỏ nhất trong các vùng thô ghép được theo `(page, bbox)`.
4. Một `prov` không ghép được với vùng thô nào → `LayoutAnalysisError`. Không có giá trị mặc định thay thế.

Đã kiểm chứng trên `data/1506.02640v5.pdf`:
- 184/184 vùng thô ghép được với phần tử;
- 106 phần tử dư đều có tổ tiên `TableItem`;
- 12 phần tử có 2 `prov`;
- header/footer: chỉ trang 1 có, ở cả vùng thô lẫn tài liệu.

## 6. Cấu hình (mục bắt buộc `extract` trong `inspection.yaml`)

```yaml
extract:
  backend: docling
  label_map:
    title: heading
    section_header: heading
    text: paragraph
    paragraph: paragraph
    reference: paragraph
    handwritten_text: paragraph
    document_index: paragraph
    list_item: list_item
    caption: caption
    footnote: footnote
    formula: equation
    code: code
    table: table
    picture: figure
    chart: figure
    page_header: page_header
    page_footer: page_footer
    form: paragraph
    key_value_region: paragraph
    checkbox_selected: paragraph
    checkbox_unselected: paragraph
    grading_scale: paragraph
    empty_value: paragraph
    marker: paragraph
    track: paragraph
    field_region: paragraph
    field_heading: paragraph
    field_item: paragraph
    field_key: paragraph
    field_value: paragraph
    field_hint: paragraph
```

- `label_map` phải có đủ 31 nhãn `DocItemLabel`, không thừa, giá trị phải là một `BlockType`. Sai thì raise `InspectionConfigError`.
- `backend` phải có trong `BACKENDS`.

## 7. CLI

```bash
abt-extract extract book.pdf --out ./output [--config my.yaml]
```

- Mở PDF bằng PyMuPDF để kiểm tra file và lấy số trang, dùng chung `open_pdf`.
- Gọi `extract_pages(pdf, 1, page_count)`, rồi `assemble`.
- Ghi `./output/source.ir.json` (ghi đè nếu đã có), in đường dẫn ra màn hình.
- Lỗi → stderr, mã thoát 1.

## 8. Lỗi mới

`AssemblyError(ExtractionError)`: các lô không liền nhau, chồng nhau hoặc thiếu trang.

## 9. Thay đổi tài liệu

- Spec mục 6.4: interface hai bước.
- FEATURES: đánh dấu xong sau khi duyệt.

## 10. Kiểm tra

Lint, type-check, build. Chạy thử `extract` trên `data/1506.02640v5.pdf` và PDF fixture, đối chiếu `source.ir.json` với ảnh layout. Chạy lại `inspect` và `layout` để chắc không hồi quy. Không viết test, không chạy test suite. Sau đó viết Production Readiness Report.

## 11. Ghi chú triển khai và kết quả chạy thử (26/11/2026)

- Phần điều phối của CLI (mở PDF, gọi backend, `assemble`) nằm trong hàm thư viện `extract_book` (`abt_extraction/extract.py`), để worker sau này dùng lại.
- `create_extractor(settings)` trong `backends/__init__.py` kiểm tra `extract.backend` lúc tạo backend. Lệnh `inspect` không kiểm tra key này.
- `_source_info` đổi thành hàm public `source_info`. `analyse_layout` đổi thành `run_docling` + `ordered_pages`.
- `data/1506.02640v5.pdf`:
  - 172 block với tổng 184 box, đúng bằng 184 vùng thô;
  - 9 caption, 4 bảng, 6 hình, 18 heading, 44 list item;
  - 12 block nhiều box (đoạn nối qua cột hoặc trang);
  - mất 9.4 giây.
- Fixture tự sinh: 36 vùng thô thành 36 box. Docling nối các vùng chữ liên tiếp không có dấu kết câu thành một block trải trang 1, 2, 4, 5, vắt qua trang scan và trang chữ dọc. Đây là rủi ro cần xem lại ở feature "Ghép đoạn".
