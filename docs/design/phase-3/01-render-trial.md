# Feature 3.1 — Render thử (HTML + PDF)

Trạng thái: **Đã làm, chờ người dùng duyệt (10/12/2026).** Làm qua đêm cùng Feature 2.1, chưa qua phỏng vấn thiết kế. Quyết định nằm trong `docs/DECISIONS.md`, mục "Bản dùng thử end-to-end".

Nguồn: `docs/FEATURES.md` → Giai đoạn 3; spec mục 12.

## 1. Phạm vi

Lệnh `abt-render <render.ir.json> --pdf <PDF gốc> -o <thư mục>` ghi ba file:

| File | Nội dung |
| --- | --- |
| `book.html` | Bản dịch dạng trang web liền mạch, ảnh nhúng sẵn (`data:` URL) |
| `book.pdf` | Cùng nội dung, dàn trang A4 bằng WeasyPrint 70, có số trang |
| `review.html` | Bảng đối chiếu: id/loại/trang/trạng thái, bản gốc, bản dịch; dòng lỗi tô đỏ, dòng cần xem lại tô vàng |

PDF gốc phải có đúng SHA-256 ghi trong IR.

## 2. Dựng block

| Loại | HTML |
| --- | --- |
| `heading` / `section` | `<h2>`; `chapter` → `<h1>` |
| `paragraph` | `<p>` |
| `list_item` | `<li>`, các item liền nhau gộp thành một `<ul>` |
| `caption` | `<p class="caption">` |
| `footnote` | `<p class="footnote">` với `footnote_label` dạng số mũ, đặt tại chỗ (chưa đưa xuống cuối trang) |
| `code` | `<pre>`, không dịch |
| `table` | `<table>` từ cấu trúc ô, chữ ô đã dịch; giữ `rowspan`/`colspan`, ô header là `<th>` |
| `figure`, `equation` | Ảnh cắt từ PDF gốc theo `layout.boxes`, `image_dpi` trong YAML |
| `page_header`, `page_footer`, `list` | Bỏ qua |

Placeholder trong chữ:
- `italic` → `<em>`, `bold` → `<strong>`;
- link có `href` → `<a href>`, link nội bộ → `<span class="xref">`;
- `<fnN/>` → `<sup>` nhãn;
- `<xN/>` → ảnh công thức cắt từ PDF, cao bằng chiều cao gốc × `inline_math_scale`.

Thẻ dạng `<...>` không có trong `marks` (ví dụ `<s>` là chữ thật) được escape thành chữ.

Block dịch lỗi (`failed`): hiện nội dung gốc trong khung viền đỏ có nhãn "Chưa dịch được". **Đây là một fallback hiển thị, cần người dùng xác nhận** (xem DECISIONS).

## 3. Cấu hình (`abt_rendering/config/render.yaml`)

`image_dpi`, `inline_math_scale`, khoảng đệm ảnh, `page.size`, `page.margin`, font (`DejaVu Serif` thân bài; `Ubuntu Sans`/`DejaVu Sans` heading; `DejaVu Sans Mono` code; cả ba đã có trên máy và có đủ dấu tiếng Việt), cỡ chữ, giãn dòng, nhãn tiếng Việt.

## 4. Chưa làm

Footnote cuối trang, mục lục, header/footer chữ, ba profile, xử lý bảng quá rộng, QA sau render, so sánh với Typst, ADR.
