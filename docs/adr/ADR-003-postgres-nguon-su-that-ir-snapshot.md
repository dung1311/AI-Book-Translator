# ADR-003: Postgres là nguồn sự thật, IR JSON là snapshot bất biến trên S3

- Trạng thái: Chấp nhận, đã điều chỉnh 10/12/2026
- Ngày: 11/11/2026

## Bối cảnh

Nội dung sách (block, bản dịch, bản sửa tay) cần một chỗ giữ duy nhất để resume, sửa tay, dịch lại có chọn lọc mà không lệch nhau. Spec mục 4 dự kiến chuẩn hóa mọi thứ vào bảng Postgres (`documents`, `document_versions`, `blocks`, `translations`, `translation_edits`), object storage (MinIO) chỉ giữ file nhị phân.

## Các phương án

- **Postgres là nguồn sự thật; IR JSON là snapshot bất biến** (spec chọn).
- IR JSON trong object storage là nguồn chính (spec loại).
- Khi triển khai (10/12/2026) thêm: chuẩn hóa block/bản dịch thành bảng (bị loại, phải đổi cả renderer); ghi đè một khóa S3 (bị loại).

## Quyết định

Thực tế đã làm (Feature 4.2, 10/12/2026):

- IR nguồn và render IR lưu thành **snapshot bất biến trên S3**; mỗi lần ghi là một khóa mới. Postgres giữ con trỏ (`books.source_ir_key`, `books.render_ir_key`), đổi dưới `SELECT … FOR UPDATE`.
- Postgres giữ mọi thứ có cấu trúc và thay đổi: `books`, `jobs`, `translations` (cache bản dịch theo `cache_key`), `block_revisions` (lịch sử sửa tay), glossary, xưng hô, `outbox`, `processed_events`, translation memory (pgvector).
- Giữ tên bảng `books`, không tách `documents`/`document_versions` như spec. Migration bằng Alembic (`abt-migrate`).
- Object storage là **SeaweedFS** (`weed server -s3`, path-style), không phải MinIO: image cộng đồng của MinIO ngừng phát hành (loại cả Garage và volume chung). Code chỉ phụ thuộc S3 API, đúng như spec mục 4.2 dự phòng.

So với spec: block không thành dòng trong bảng `blocks`; nội dung block nằm trong snapshot IR, Postgres giữ con trỏ tới snapshot hiện tại cùng cache, lịch sử sửa và dữ liệu nghiệp vụ.

## Hệ quả

- Renderer và extractor vẫn đọc/ghi một file IR, không phải truy vấn bảng.
- Trích xuất lại sách đổi block id; revision và translation memory được chuyển sang id mới trong cùng transaction với việc đổi `source_ir_key` (15/12/2026).
- Truy vấn theo từng block (ví dụ tìm đoạn chứa thuật ngữ) phải đọc snapshot, không dùng SQL.

## Bằng chứng

- [Thiết kế backend phân tán](../design/phase-4/02-distributed-backend.md), mục bố cục khóa S3.
- [Drill Postgres/Redis](../drills/2026-12-12-postgres-redis.md): Postgres khởi động lại giữa lúc dịch, job tiếp tục.
