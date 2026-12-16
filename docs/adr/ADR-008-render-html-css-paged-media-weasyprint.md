# ADR-008: Render bằng HTML + CSS Paged Media (WeasyPrint)

- Trạng thái: Chấp nhận, đã điều chỉnh 10/12/2026
- Ngày: 11/11/2026

## Bối cảnh

Bản dịch được dựng lại thành PDF reflow (số trang có thể khác bản gốc). Cần footnote cuối trang, widow/orphan, mục lục, header/footer, font tiếng Việt có dấu, mà không tự đo chữ và chia trang. Spec mục 12 dự kiến prototype cả WeasyPrint và Typst trên cùng bộ fixture rồi chọn một.

## Các phương án

- **HTML + CSS Paged Media hoặc Typst** (spec chọn, để ngỏ giữa hai engine).
- ReportLab tự dàn trang (spec loại).
- Khi triển khai: chỉ xuất HTML (loại).

## Quyết định

Ngày 10/12/2026 (bản dùng thử end-to-end, đã duyệt) chọn **WeasyPrint** và dùng từ đó tới nay. **Typst chưa được prototype**; không có so sánh đo đạc giữa hai engine.

- Renderer đọc `render.ir.json`, xuất `book.html`, `book.pdf` và trang đối chiếu `review.html`.
- Giữ các lựa chọn phụ thuộc vào WeasyPrint: không dùng KaTeX/MathJax (WeasyPrint không chạy JS), không dùng MathML (không hỗ trợ), hàng hình dùng `inline-block` thay flexbox (hỗ trợ chưa ổn định).
- Font: ban đầu DejaVu/Ubuntu Sans có sẵn trên máy; 10/12/2026 bỏ Ubuntu Sans (bản 0.869 thiếu chữ Việt dựng sẵn, QA báo 42 ký tự thiếu), image cài `fonts-noto-core`.
- Chi tiết dàn trang kiểu sách in: ADR-020.

## Hệ quả

- Dàn trang viết bằng CSS quen thuộc (`@page`, `float: footnote`, `target-counter`, `string-set`).
- Công thức hiển thị phải là ảnh hoặc HTML đơn giản, không có engine toán.
- QA sau render (glyph thiếu, trang trống, số đoạn HTML so với IR, tràn lề) chạy trên kết quả WeasyPrint.

## Bằng chứng

- [Thiết kế render thử](../design/phase-3/01-render-trial.md).
- [Dịch thử 5 cuốn](../benchmarks/2026-12-10-trial-translation.md): render 3–9 giây/cuốn.
- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md): dựng PDF khoảng 1:00–1:05.
