# ADR-006: Redis cho rate limit và luồng thông báo realtime

- Trạng thái: Chấp nhận, đã điều chỉnh 10/12/2026
- Ngày: 11/11/2026

## Bối cảnh

Nhiều worker cùng gọi cloud API cần chung một hạn mức. Web UI cần biết ngay khi sách đổi trạng thái hay tiến độ. Spec (mục 11) giao cho Redis ba việc: rate limit cloud, stream tiến độ theo từng job `progress:{job_id}`, và cache đọc nhiều (glossary, tóm tắt chương, trang tài liệu).

## Các phương án

- **Redis chỉ giữ dữ liệu tạm** (spec chọn): rate limit, tiến độ realtime, cache.
- Redis làm nguồn trạng thái job (spec loại): trạng thái thật nằm ở Temporal và Postgres.
- Khi triển khai (10/12/2026): polling DB như Feature 4.1 (loại); stream tiến độ riêng cho từng job (loại).

## Quyết định

Thực tế đã làm (Feature 4.2, 10/12/2026; Feature 5.1):

- **Rate limit cloud**: token bucket RPM/TPM bằng Lua script (`rl:<provider>:rpm`, `rl:<provider>:tpm`). Từ 15/12/2026 giới hạn nằm trong hồ sơ cloud đã lưu, token bucket đọc lại mỗi lần mở provider.
- **Một stream `library-events`** cho cả thư viện, thay cho stream tiến độ theo từng job: mỗi thay đổi của một sách ghi một entry; SSE `/api/events` gửi lại danh sách sách từ Postgres sau mỗi entry, hỗ trợ `Last-Event-ID`.
- **Stream `notifications`** do consumer `notifier` ghi, SSE `/api/notifications` đẩy thành toast.
- **Không dùng Redis làm cache.** Cache bản dịch nằm trong bảng Postgres `translations` (loại cache file trên S3 và Redis); glossary đọc từ Postgres. Ngày 15/12/2026 ghi rõ không làm Redis Stream tiến độ và cache glossary.

## Hệ quả

- Mất toàn bộ Redis chỉ mất lịch sử thông báo và reset bucket rate limit; job và SSE vẫn chạy.
- Ít key hơn spec, không có vấn đề vô hiệu hóa cache.
- Redis không phải distributed lock; Temporal bảo đảm mỗi workflow ID chạy một instance.

## Bằng chứng

- [Drill Postgres/Redis](../drills/2026-12-12-postgres-redis.md): `FLUSHALL` giữa lúc dịch, job tiếp tục (35/208 sau 11 giây), SSE đang mở vẫn nhận sự kiện, kết thúc 0 lỗi.
- [Thiết kế backend phân tán](../design/phase-4/02-distributed-backend.md), mục 5.
