# ADR-014: Extraction kết hợp Docling (Heron), PyMuPDF và OCR khi text layer hỏng

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026 (heuristic bị loại hẳn 25/11/2026)

## Bối cảnh

Cấu trúc trích sai thì hạ tầng tốt đến đâu cũng không bù được. Sách có nhiều cột, hình, bảng, công thức, footnote. Text layer của PDF đúng từng ký tự, quan trọng với code và tên biến, nhưng không cho biết vùng và thứ tự đọc.

## Các phương án

- **Docling (layout model Heron) cho vùng và thứ tự đọc, PyMuPDF cho chữ, định dạng và ảnh, OCR theo vùng** (chọn).
- Chỉ heuristic PyMuPDF: heuristic gutter sót 4/9 trang 2 cột trên `data/1506.02640v5.pdf`, Docling + Heron nhận đúng (25/11/2026).
- OCR cả trang làm nguồn chữ: OCR không cho in nghiêng, đậm, link, font (cần để nhận công thức inline).

## Quyết định

- Interface `Extractor` hai bước `extract_pages` + `assemble`; chỉ có backend `docling`, backend `pymupdf-heuristic` bị xóa (25/11/2026).
- Heron cho vùng; `docling-parse` cho cờ trang (scan, chữ ẩn, chữ dọc); PyMuPDF cho span, định dạng (nghiêng, đậm, link, dấu chú thích, công thức inline theo font), ảnh.
- Thứ tự đọc: hậu xử lý recursive XY-cut trên block Docling (12/12/2026); đọc phải sang trái khi trang chủ yếu là hệ chữ RTL (15/12/2026).
- Bảng: VLM local đối chiếu với text layer (ADR-017).
- OCR (RapidOCR PP-OCRv6 medium, GPU) chỉ khi text layer thiếu hoặc hỏng: trang scan được ghi lớp chữ ẩn vào bản sao PDF (14/12/2026); trang có từ 10% ký tự hỏng được làm phẳng rồi OCR; block có ký tự hỏng được OCR trên vùng của block (15/12/2026).
- Trích xuất theo lô 20 trang trong cùng activity (15/12/2026).

## Hệ quả

- Phụ thuộc torch (khoảng 6 GB venv) vì Docling chưa bỏ được import torch; chuyển Heron sang ONNX tạm hoãn (25/11/2026).
- Thêm hậu xử lý riêng (ghép đoạn, nối gạch nối, tách đoạn theo thụt lề, nhận chương theo outline) đo trên bộ PDF mẫu có đáp án.
- Người dùng chủ yếu dịch sách tiếng Anh có lớp chữ; không tối ưu thêm OCR/scan (15/12/2026).

## Bằng chứng

- [Heron torch so với ONNX](../benchmarks/2026-11-25-heron-onnx.md).
- [OCR RapidOCR](../benchmarks/2026-11-27-ocr-rapidocr.md): PP-OCRv6 medium P/R 1,000/1,000 trên văn xuôi NLP trang 5.
- [Bộ PDF mẫu có đáp án](../benchmarks/2026-12-15-extraction-fixtures.md): words recall 99,8–100% trên các mẫu có lớp chữ sau khi sửa.
- Thiết kế: [01](../design/phase-1/01-pdf-inspection.md), [03](../design/phase-1/03-extractor-architecture.md), [05](../design/phase-1/05-text-in-regions.md), [07](../design/phase-1/07-reading-order.md).
