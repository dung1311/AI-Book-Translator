# ADR-002: Python cho toàn bộ backend

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Phần lõi (Docling, PyMuPDF, RapidOCR, WeasyPrint, client model) đều là thư viện Python. Backend còn gồm API, worker Temporal, outbox relay và consumer Kafka. Nút thắt hiệu năng là GPU và model, không phải GIL.

## Các phương án

- **Python cho toàn bộ backend** (chọn).
- Spring Boot cho API/điều phối + Python cho xử lý: hai ngôn ngữ, hai nơi định nghĩa schema.

## Quyết định

- Backend, worker, relay và consumer viết bằng Python 3.12, quản lý bằng **uv workspace** với một `uv.lock` ở gốc (11/11/2026; loại Conda + pip -e, Poetry).
- Layout `src/`, tên import có tiền tố `abt_`. Schema dùng chung (IR, event) định nghĩa một lần bằng Pydantic trong `abt_contracts`; JSON Schema của event sinh ra từ đó (`abt-event-schemas`).
- Domain dùng chung cho API và worker nằm trong `packages/library` (10/12/2026); API và worker chỉ là lớp mỏng.
- Frontend là ngoại lệ duy nhất: TypeScript + pnpm (xem ADR-010).

## Hệ quả

- Một image chung `ai-book-translator-app` cho api, migrate và mọi worker (10/12/2026).
- GIL có lộ ra một lần: thư viện `regex` nhả GIL ở mỗi lần gọi, 16 luồng dịch trong một worker tranh nhau GIL (16 batch tốn 101 giây CPU, 69–90 giây chạy). Đã sửa bằng cache bản sách nguồn và so chuỗi trước khi chạy regex, xuống 7,9 giây, 1,3 giây CPU, không cần tách tiến trình (DECISIONS, 15/12/2026).
- PyMuPDF không dùng chung được giữa nhiều thread; extraction song song bằng process hoặc theo lô trang.

## Bằng chứng

- [DECISIONS.md](../DECISIONS.md), mục "Cấu trúc dự án" và "Hiệu năng dịch song song trong một worker".
