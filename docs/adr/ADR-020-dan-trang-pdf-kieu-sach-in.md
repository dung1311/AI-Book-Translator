# ADR-020: Dàn trang PDF kiểu sách in; công thức giữ dạng ảnh cắt từ PDF gốc

- Trạng thái: Chấp nhận
- Ngày: 12/12/2026 (footnote, mục lục), 15/12/2026 (công thức, footer, chương)

## Bối cảnh

Bản dùng thử (10/12/2026) đặt footnote tại chỗ, không có mục lục, header/footer đơn giản; công thức là ảnh cắt từ PDF gốc vì chưa có feature "Công thức". WeasyPrint (ADR-008) không chạy JS và không hỗ trợ MathML. Kết quả cần đọc như một cuốn sách in.

## Các phương án

- Công thức: **giữ ảnh cắt từ PDF gốc** (chọn, 15/12/2026); VLM chuyển LaTeX rồi dựng bằng `tex.py` (mất phân số lớn, ma trận, tổng); thêm phụ thuộc dựng công thức; KaTeX/MathJax; MathML.
- Footnote: **`float: footnote` cuối trang** (chọn, 12/12/2026); gom cuối chương; giữ ngay sau đoạn.
- Mục lục: **sinh khi có từ `toc_min_headings` (3) heading** (chọn); luôn có mục lục; chỉ dựa vào bookmark PDF.
- Bảng rộng: **cho ngắt chữ ở bất kỳ đâu + QA tràn lề** (chọn); tự thu nhỏ hoặc xoay trang ngang.

## Quyết định

- Công thức hiển thị là ảnh cắt từ PDF gốc (`image_dpi: 200` trong `render.yaml`); công thức không cần dịch. LaTeX trong ô bảng được chuyển sang HTML đơn giản bằng `abt_rendering.tex` (12/12/2026).
- Footnote `float: footnote`, ẩn số gọi tự sinh vì nhãn gốc đã có trong chữ.
- Mục lục dùng `target-counter`; chương `h1`, mục `h2`, heading khác `h3`; chương sang trang mới khi trung bình ≥ 4 trang nguồn mỗi chương; outline có Part chứa Chapter thì nâng mục dưới Part lên một cấp.
- Footer `running_style: book`: trang chẵn "số trang | tên chương", trang lẻ "tên mục | số trang", trang mở chương chỉ có số trang.
- Danh sách: bỏ ký hiệu đầu dòng có trong chữ để CSS tự vẽ, giữ nhãn số/chữ gốc. Hình liên tiếp cùng hàng xếp `inline-block`.

## Hệ quả

- Công thức trung thực với bản gốc nhưng không chọn/tìm được chữ trong công thức.
- Số trang không trùng bản gốc vì bản dịch dài ngắn khác.
- QA sau render thêm `overflow_pages` và "tiêu đề sát cuối trang" (`min_lines_after_heading` 2).
- Phần lớn thay đổi chỉ cần dựng lại PDF, không cần trích xuất lại.

## Bằng chứng

- [Thiết kế render thử](../design/phase-3/01-render-trial.md).
- [DECISIONS.md](../DECISIONS.md), mục "Footnote và mục lục trong PDF", "Trình bày PDF giống sách in", dòng công thức display ngày 15/12/2026.
- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md): khối code giữ xuống dòng, PDF từ 483 lên 545 trang.
