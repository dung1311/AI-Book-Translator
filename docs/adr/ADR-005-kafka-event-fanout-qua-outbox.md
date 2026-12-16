# ADR-005: Kafka chỉ dùng cho event fan-out, publish qua transactional outbox

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Một số việc không nằm trên đường chính của dịch sách: tính chi phí, cập nhật translation memory, audit, thông báo. Chúng cần nhận cùng một sự kiện, độc lập nhau, replay được, và không được làm dừng việc dịch khi hỏng.

## Các phương án

- **Kafka chỉ mang event, publish qua transactional outbox** (chọn).
- Kafka làm hàng đợi công việc: trùng vai trò với Temporal task queue.
- Publish thẳng từ activity: DB và event có thể lệch nhau.
- Khi triển khai (10/12/2026) loại thêm: Debezium/CDC, trigger Postgres, Avro + schema registry, Redpanda, Confluent image.

## Quyết định

Feature 5.1 (10/12/2026):

- 3 node Kafka 4.4 (`apache/kafka`), mỗi node vừa broker vừa controller (KRaft), RF=3, `min.insync.replicas=2`, tắt auto-create topic; topic tạo bằng job `kafka-init`. Toàn bộ nằm trong profile `kafka`.
- Event ghi vào bảng `outbox` cùng transaction với thay đổi nghiệp vụ. Relay đọc `SELECT … FOR UPDATE SKIP LOCKED`, producer idempotent `acks=all`, flush rồi mới đánh dấu `published_at`.
- Envelope và payload là Pydantic trong `abt_contracts.events`, xuất JSON Schema.
- Bốn consumer group (`audit-log`, `cost-meter`, `tm-indexer`, `notifier`), mỗi group một container; at-least-once, commit offset sau khi xử lý, chống trùng bằng `processed_events`; retry 5 lần rồi sang `<topic>.dlq` kèm header lý do.
- Trace context lưu ở cột `outbox.trace_context`, relay chuyển thành header Kafka (Feature 6.1, 10/12/2026).

## Hệ quả

- Tắt Kafka thì sách vẫn dịch xong; outbox dồn lại và tự xả khi broker quay lại.
- Relay có thể gửi trùng khi chết giữa lúc gửi và lúc đánh dấu; consumer bỏ qua nhờ `processed_events`.
- Profile `kafka` bật sẵn trong `COMPOSE_PROFILES` của `.env.example`, nhưng có thể tắt mà không chặn việc dịch.

## Bằng chứng

- [Drill Kafka](../drills/2026-12-10-kafka.md): mất 1 broker, mất 2 broker, tắt hẳn (cả bản gần 3 ngày), message hỏng sang DLQ, đều đạt; tắt hẳn trong lúc dịch thì tiến độ vẫn đi 12 → 89/357 đoạn, outbox dồn 22 event và về 0 trong 10 giây sau khi bật lại.
- [Thiết kế Kafka](../design/phase-5/01-kafka-events.md).
