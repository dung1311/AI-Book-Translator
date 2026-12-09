# Feature 1.5 — Chữ và định dạng trong vùng

Trạng thái: **Xong (duyệt 27/11/2026).**

Quyết định: `docs/DECISIONS.md`, mục "Feature 1.5". Nguồn: `docs/FEATURES.md` → "Chữ trong vùng" (nhóm chữ và định dạng); spec mục 5.2, 6.1 bước 3.

## 1. Phạm vi

Thay chữ của block bằng chữ lấy từ PyMuPDF, có placeholder cho 5 loại định dạng:

| Loại | Placeholder | Mark |
| --- | --- | --- |
| In nghiêng | `<mN>…</mN>` | `{"kind": "italic"}` |
| In đậm | `<mN>…</mN>` | `{"kind": "bold"}` |
| Link | `<mN>…</mN>` | `{"kind": "link", "href": "https://…"}` hoặc `{"kind": "link", "page": 65, "point": [x, y]}` |
| Dấu chú thích | `<fnN/>` | `{"kind": "footnote_ref", "label": "4"}` |
| Công thức inline | `<xN/>` | `{"kind": "math", "source": "<chữ gốc PDF>", "boxes": [{page, bbox}]}` |

Không thuộc phạm vi:
- ghép đoạn qua vùng, cột hoặc trang;
- nối dấu chú thích với footnote, đổi đích link nội bộ thành `id` block, chương/mục, caption;
- chuyển công thức sang LaTeX (feature "Công thức");
- OCR.

## 2. Schema IR `1.2` (`abt_contracts/ir/book.py`)

Thêm trường tùy chọn, nên tăng minor.

| Model | Trường |
| --- | --- |
| `MarkKind` (StrEnum) | `italic`, `bold`, `link`, `footnote_ref`, `math` |
| `StyleMark` | `kind: Literal["italic", "bold"]` |
| `LinkMark` | `kind: Literal["link"]`, `href: str \| None`, `page: int \| None`, `point: tuple[float, float] \| None`. Phải có `href`, hoặc có cả `page` lẫn `point` |
| `FootnoteRefMark` | `kind: Literal["footnote_ref"]`, `label: str` |
| `MathMark` | `kind: Literal["math"]`, `source: str`, `boxes: list[Box]` (ít nhất 1) |
| `Mark` | Union có phân biệt theo `kind` của 4 model trên |
| `Block`, `ExtractedBlock` | thêm `marks: dict[str, Mark] = {}`, `footnote_label: str \| None = None` |

- Khóa của `marks` là tên thẻ: `m1`, `fn1`, `x1`.
- Đánh số riêng cho từng block, theo thứ tự xuất hiện. Ba tiền tố dùng chung một bộ đếm, nên không có `m1` và `x1` cùng lúc.

## 3. Block nào được lấy chữ

- **Lấy chữ từ PyMuPDF:** `heading`, `paragraph`, `list_item`, `caption`, `footnote`, `code`, `page_header`, `page_footer`.
- **Giữ nguyên:**
  - `table`: chữ nằm trong `table` do VLM tạo;
  - `figure`: `text = ""`;
  - `equation`: `text = ""`, chờ feature "Công thức".
- Block lấy chữ mà không có span nào (ví dụ trang scan) → `text = ""`. Không dùng chữ của Docling thay thế.

## 4. Gán span vào block

- Đọc `page.get_text("dict")` của PyMuPDF. Đổi bbox của span sang hệ hiển thị bằng `rect * page.rotation_matrix`.
- Span thuộc box của block khi **tâm** span nằm trong box.
- Span có tâm nằm trong box của một block `table`, `figure` hoặc `equation` thì bị **loại**, không gán cho block chữ nào (spec: chữ trong hình không vào thân bài).
- Một span chỉ được gán cho một block. Nếu tâm span nằm trong nhiều box, chọn box có diện tích nhỏ nhất.
- Block nhiều box (Docling đã nối): lấy span của từng box theo thứ tự box, nối lại bằng dấu cách.
- Trong một box: giữ thứ tự dòng và thứ tự span như PyMuPDF trả về.

## 5. Phân loại span

Tên font bỏ tiền tố subset (`ABCDEF+`) trước khi so mẫu.

1. **Toán:** font khớp một mẫu trong `text.math_fonts`.
2. **Mơ hồ:** font khớp `text.ambiguous_fonts`. Là toán nếu nằm liền một span toán trên cùng dòng. "Liền" nghĩa là khoảng cách ngang ≤ `text.math_join_gap_pt`. Lan truyền qua nhiều span mơ hồ liên tiếp.
3. **Dấu chú thích:** span không phải toán, có `flags & 1` (superscript), và chữ (bỏ khoảng trắng) khớp `text.footnote_marker_pattern`.
4. **Chữ thường:**
   - in nghiêng nếu `flags & 2`;
   - in đậm nếu `flags & 16`;
   - thuộc link nếu tâm span nằm trong ô link (`page.get_links()`, đổi sang hệ hiển thị).
     - `kind` URI → `href`;
     - `kind` GOTO hoặc NAMED → `page` (từ 1) và `point`.
     - Link không thuộc hai loại này thì bỏ qua.

## 6. Dựng chữ có placeholder

- **Cụm toán:** các span toán liên tiếp trên cùng dòng gộp thành một cụm, thành `<xN/>`.
  - `source` là chữ ghép từ các span, bỏ khoảng trắng ở hai đầu.
  - `boxes` là hợp bbox các span.
  - Khoảng trắng ở đầu/cuối cụm được giữ lại bên ngoài thẻ.
- **Kiểu chữ:** các span chữ thường liên tiếp có cùng kiểu (nghiêng, đậm, cùng link) gộp thành một thẻ.
  - Lồng theo thứ tự cố định: link ngoài cùng, rồi đậm, rồi nghiêng. Ví dụ `<m1><m2>…</m2></m1>`.
  - Khoảng trắng đầu/cuối được đẩy ra ngoài thẻ.
  - Một kiểu phủ **toàn bộ** chữ của block (không tính placeholder tự đóng và khoảng trắng) thì không tạo thẻ.
- **Nối dòng trong một box:**
  - dòng trước kết thúc bằng chữ cái + `-` và dòng sau bắt đầu bằng chữ thường thì nối liền;
  - giữ `-` nếu từ trước gạch đã chứa `-`, ngược lại bỏ `-`;
  - các dòng khác nối bằng dấu cách.
- **Khoảng trắng:** gộp nhiều khoảng trắng thành một, bỏ khoảng trắng đầu/cuối của `text`.
- **Block `footnote`:** nếu placeholder đầu tiên của chữ là `<fnN/>`, thì:
  - xóa nó khỏi `text` và khỏi `marks`;
  - ghi `label` vào `footnote_label`.

## 7. Cấu hình (mục bắt buộc `text` trong `inspection.yaml`)

```yaml
text:
  math_fonts: ["^CMMI", "^CMSY", "^CMEX", "^MSAM", "^MSBM", "^EUFM", "^EUSM", "^RSFS", "^STIXMath", "Math"]
  ambiguous_fonts: ["^CMR\\d", "^CMBX\\d", "^CMTI\\d", "^CMSS\\d"]
  math_join_gap_pt: 1.5
  footnote_marker_pattern: "^[0-9*†‡§¶]+$"
```

Mẫu là biểu thức chính quy. Mẫu sai cú pháp → `InspectionConfigError`.

## 8. Vị trí code

| Thành phần | Vị trí |
| --- | --- |
| Đọc span, link, phân loại | `abt_extraction/text/spans.py` |
| Dựng chữ có placeholder, nối dòng | `abt_extraction/text/compose.py` |
| Gắn vào block | `abt_extraction/text/__init__.py`: `TextComposer`, gọi trong `DoclingExtractor.extract_pages` trước bước nhận diện bảng |

## 9. Thay đổi tài liệu

- Spec mục 5.2: thêm placeholder `<xN/>` cho công thức inline, `footnote_label`, schema mark.
- FEATURES: đánh dấu các mục đã làm.

## 10. Kiểm tra

- Lint, type-check, build.
- Chạy `extract` trên cả 3 file mẫu:
  - trang 30 chương NLP: chữ đậm, công thức inline, dấu ⁴, link trích dẫn;
  - truyện ngắn (Word): chữ nghiêng;
  - YOLO.
- So chữ mới với chữ Docling cũ: số từ, các chỗ gạch nối.
- Chạy lại `inspect` và `layout`.
- Không viết test, không chạy test suite. Sau đó viết Production Readiness Report.

## 11. Kết quả chạy thử và điều chỉnh khi triển khai (27/11/2026)

Điều chỉnh so với các mục trên (đã ghi vào DECISIONS):
- Mục 4: đọc span bằng cờ `TEXTFLAGS_DICT & ~TEXT_PRESERVE_LIGATURES` để tách chữ ghép `ﬁ`/`ﬂ`.
- Mục 5: link so theo **đích** (`LinkTarget`), nên các ô link liền nhau cùng đích gộp thành một thẻ.
- Mục 6: trong block `footnote`, span đầu khớp `footnote_marker_pattern` được coi là số của footnote dù không có cờ superscript.

Kết quả:

| File | Block | Mark | Khớp với chữ Docling cũ |
| --- | --- | --- | --- |
| NLP (68 trang) | 798 | 444 link, 826 công thức, 209 đậm, 162 nghiêng, 15 dấu chú thích; 13/14 footnote có `footnote_label` | 99.9% từ; 2 block khác đều do chữ mới đúng hơn (`sequence-to-sequence`) |
| YOLO (10 trang) | 172 | 117 link, 68 công thức, 15 đậm, 37 nghiêng | 99.8% từ, không block nào khác quá 3 từ |
| Truyện ngắn (Word, 17 trang) | 165 | 9 nghiêng | — |

Hạn chế đã biết:
- Footnote đánh dấu bằng chữ cái (`a`) không được nhận, vì mẫu mặc định chỉ gồm số và `*†‡§¶`.
- Số thứ tự placeholder có thể nhảy cóc sau khi tách số đầu footnote (ví dụ bắt đầu từ `x2`).
- Link bị dấu câu chen giữa vẫn là nhiều thẻ, đúng như các ô link trong PDF (`[<m1>Wu et al.</m1>, <m2>2016</m2>]`).
- Block Docling đã nối sai qua trang (ví dụ `b_000350`: "we have" + "variable:") vẫn sai; thuộc feature "Ghép đoạn".

## 12. Sửa lỗi khi chạy thử end-to-end (10/12/2026, chờ người dùng duyệt)

- **Mất dòng đầu của đoạn trên PDF xuất từ Word (`May-Short-Stories.pdf`):**
  - Nguyên nhân: box của Docling chỉ cao khoảng 6 pt, còn span của PyMuPDF cao 16 pt. Tâm span dòng đầu nằm ngay trên mép box, nên span bị bỏ. Heading và 70+ đoạn hội thoại có `text = ""`; truyện mất 910 từ.
  - Sửa: span thuộc box có khoảng ngang chứa tâm span và **độ chồng dọc** lớn nhất. Độ chồng dọc được tính theo chiều cao nhỏ hơn và phải ≥ `text.min_vertical_overlap` (0.3); hòa thì chọn box nhỏ nhất. Vẫn loại span có tâm nằm trong bảng/hình/công thức.
  - Kiểm lại: YOLO và NLP giữ nguyên 100% từ so với trước; truyện không còn block chữ rỗng.
- **Gạch nối mềm (U+00AD, sách Planet eBook):** dòng kết thúc bằng gạch nối mềm luôn được nối liền với dòng sau và bỏ gạch, kể cả qua ranh giới box. Gạch nối mềm ở giữa chữ bị xóa. Gạch nối mềm ở cuối block được giữ lại để bước ghép đoạn nối tiếp, rồi xóa.
