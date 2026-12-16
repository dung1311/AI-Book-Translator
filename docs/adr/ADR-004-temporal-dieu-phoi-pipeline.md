# ADR-004: Temporal điều phối pipeline

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Một cuốn sách đi qua trích xuất, chuẩn bị, dịch hàng trăm batch, kiểm tra và render, có thể kéo dài nhiều phút tới nhiều giờ. Người dùng cần tạm dừng, tiếp tục, hủy, đổi model giữa chừng; worker có thể chết.

## Các phương án

- **Temporal** (chọn): retry, pause/resume, theo dõi trạng thái có sẵn.
- Điều phối bằng Kafka (saga, choreography): phải tự viết trạng thái và retry.

## Quyết định

- Temporal 1.32 trong Compose, namespace `abt`. `abt_orchestration` chỉ chứa workflow, enum, dataclass input; activity gọi theo tên (`Activity` StrEnum) để sandbox workflow không import docling/torch (10/12/2026).
- Ba task queue: `io` (workflow, trạng thái, lập kế hoạch, ghép bản dịch, dịch qua cloud), `gpu` (dịch qua model local), `cpu` (trích xuất, render). worker-cpu được cấp GPU vì Docling dùng CUDA (xem ADR-015).
- Input workflow chỉ mang ID và tùy chọn; dữ liệu lớn nằm trong Postgres/S3.
- Tạm dừng và đổi model là signal (`pause`, `resume`, `set_profile`); hủy là cancel workflow.
- Workflow dịch lần lượt theo chương và `continue-as-new` ở ranh giới chương khi Temporal gợi ý; không dùng child workflow mỗi chương (15/12/2026).
- Activity idempotent nhờ `cache_key` và `INSERT … ON CONFLICT DO NOTHING` (xem ADR-018).

## Hệ quả

- Khởi động lại container hoặc Postgres không làm mất job; batch đã có trong `translations` không gọi model lại.
- Nâng cấp workflow đang chạy phải dùng `workflow.patched(...)` (ví dụ `book-preparation`, 10/12/2026).
- 429 kéo dài không để Temporal retry (job từng thất bại sau khoảng 90 giây); provider tự chờ theo `Retry-After`, tối đa 900 giây mỗi request (12/12/2026).

## Bằng chứng

- [Drill Postgres/Redis](../drills/2026-12-12-postgres-redis.md): Postgres khởi động lại khi đã dịch 6/208 đoạn, Temporal tự nối lại sau khoảng 4 giây, job tiếp tục.
- [Drill output hỏng và 429](../drills/2026-12-12-model-output-and-429.md).
- [Thiết kế backend phân tán](../design/phase-4/02-distributed-backend.md), mục 4.
