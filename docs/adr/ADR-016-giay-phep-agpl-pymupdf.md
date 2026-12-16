# ADR-016: Chấp nhận giấy phép AGPL của PyMuPDF

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

PyMuPDF đọc span có font, cờ in nghiêng/đậm/superscript, link, ảnh và bbox chính xác; extraction, rendering (cắt ảnh hình và công thức, QA) và library đều dùng nó. PyMuPDF phát hành theo AGPL.

## Các phương án

- **Dùng PyMuPDF theo AGPL** (chọn).
- Dùng thư viện PDF khác có giấy phép dễ dãi hơn.

## Quyết định

- Chấp nhận AGPL: dự án cá nhân, chạy local, mã nguồn công khai. Chỉ cần đổi nếu phân phối dạng đóng mã nguồn.
- Phiên bản ghim `pymupdf>=1.28.2,<1.29` trong `packages/extraction` và `packages/rendering` (25/11/2026). Loại `pymupdf>=2.1,<3` vì kéo theo onnxruntime, pymupdf-layout, pymupdf4llm và không có wheel macOS Intel.

## Hệ quả

- Mọi package import PyMuPDF thừa hưởng điều kiện AGPL; phân phối bản build phải kèm mã nguồn.
- PyMuPDF không dùng chung được giữa nhiều thread; song song hóa bằng process hoặc theo lô.
- Gốc repo hiện chưa có file `LICENSE`.

## Bằng chứng

- [DECISIONS.md](../DECISIONS.md), mục "Feature 1.1 — Kiểm tra PDF" (dòng ghim phiên bản).
