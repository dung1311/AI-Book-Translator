# Feature 5.1: Đường event qua Kafka (outbox, relay, consumer, DLQ)

Trạng thái: **Đã làm (10/12/2026).** Quyết định và phương án bị loại: `docs/DECISIONS.md`, mục "Feature 5.1". Kết quả drill: `docs/drills/2026-12-10-kafka.md`.

## 1. Luồng

```
API / activity ──(cùng transaction)──> Postgres: dữ liệu + bảng outbox
outbox-relay ──SELECT … FOR UPDATE SKIP LOCKED──> Kafka (3 node, KRaft) ──> consumer group
                                                                        ├─ audit-log   → audit_log
                                                                        ├─ cost-meter  → usage_daily
                                                                        ├─ tm-indexer  → translation_memory (pgvector)
                                                                        └─ notifier    → Redis "notifications" → SSE → toast; webhook
```

Đường event hỏng không làm dừng đường công việc (Temporal): outbox chỉ dồn lại.

## 2. Event

| Event | Topic | Key | Ghi ở đâu |
| --- | --- | --- | --- |
| `DocumentUploaded` | `book.document.events` | book id | API tạo sách |
| `ExtractionCompleted` | `book.document.events` | book id | activity `extract` |
| `RenderCompleted` | `book.document.events` | book id | activity `render` |
| `JobCompleted`, `JobFailed` | `book.document.events` | book id | activity `set_status` |
| `BatchTranslated` | `book.translation.events` | book id | activity `translate_batch` |
| `TranslationEdited` | `book.translation.events` | book id | `BookStore.write_render` (sửa tay, dịch lại đoạn, sửa thuật ngữ) |
| `GlossaryApproved` | `book.translation.events` | book id | API "Duyệt và bắt đầu dịch" |
| `InferenceCompleted` | `inference.usage` | job id | activity dịch batch, chuẩn bị, dịch lại đoạn |

Envelope (`abt_contracts.events.Envelope`): `event_id`, `event_type`, `schema_version`, `occurred_at`, `aggregate_id`, `correlation_id` (workflow id, hoặc `api`), `payload`. JSON Schema: `packages/contracts/schemas/events/` (tạo lại bằng `abt-event-schemas <thư mục>`).

## 3. Consumer

Mọi consumer: at-least-once, commit offset sau khi xử lý; ghi `processed_events` và tác dụng trong cùng transaction; lỗi thì thử lại tối đa 5 lần (chờ 1, 2, 4, 8 giây), sau đó chuyển sang `<topic>.dlq` với header `dlq_reason`, `dlq_consumer`, `dlq_attempts`. Envelope hỏng sang DLQ ngay.

## 4. Vận hành

- Bật: `COMPOSE_PROFILES=gpu-ollama,kafka` (mặc định trong `.env.example`); cần `KAFKA_CLUSTER_ID` trong `.env`.
- Kafka UI: http://localhost:8081.
- Trang Cài đặt: thẻ "Mức sử dụng model" (30 ngày) và số event outbox chưa gửi.
- Webhook: đặt `NOTIFY_WEBHOOK_URL` để nhận JSON khi sách dịch xong hoặc lỗi.
