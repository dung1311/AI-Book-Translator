# Feature 6.1: Observability và hoàn thiện production

Trạng thái: **Đã làm (10/12/2026).** AI tự quyết theo yêu cầu "build production luôn". Quyết định và phương án bị loại: `docs/DECISIONS.md`, mục "Feature 6.1".

## 1. Mục tiêu (spec §13)

- Một trace đi từ request API qua workflow, activity, lời gọi model tới event Kafka và consumer.
- Metric vào Prometheus, log vào Loki, trace vào Tempo, xem trên Grafana; cả cụm nằm trong profile `observability`.
- Dashboard và cảnh báo theo spec §13.1, §13.2. Log JSON (§13.3).

## 2. Kiến trúc

```
api, worker-*, outbox-relay, consumer-*  ──OTLP/HTTP :4318──▶  lgtm (Collector → Prometheus, Tempo, Loki → Grafana :3000)
```

- Service `lgtm` (`grafana/otel-lgtm:0.41.1`): một container gồm OpenTelemetry Collector, Prometheus, Tempo, Loki, Grafana. Dữ liệu ở volume `lgtm-data`, Prometheus giữ 30 ngày.
- Mỗi process gọi `abt_library.telemetry.setup_telemetry(settings.telemetry, service_name)`: log JSON ra stderr luôn bật; khi `telemetry.otlp_endpoint` (biến `ABT_OTLP_ENDPOINT`, từ `OTLP_ENDPOINT` trong `.env`) khác rỗng thì gửi trace, metric, log qua OTLP/HTTP. Endpoint rỗng: chỉ còn log JSON.
- Temporal: `connect_temporal` thêm `TracingInterceptor` (trace đi qua workflow và activity) và runtime xuất metric SDK (`temporal_*`).
- HTTP: FastAPI instrumentation (bỏ qua `/api/health`, `/api/ready`, SSE và asset); httpx instrumentation cho lời gọi model, SearXNG, embedding.
- Kafka: `add_events` lưu W3C trace context vào cột `outbox.trace_context` (migration `0004`); relay gửi nó thành header Kafka; consumer mở span `process <topic>` (kind CONSUMER) làm con của span đã ghi event.

## 3. Metric

| Metric (Prometheus) | Nguồn | Ý nghĩa |
| --- | --- | --- |
| `abt_books{status,step}` | api | Số sách theo trạng thái và bước |
| `abt_inference_duration_seconds`, `abt_inference_requests_total{model,outcome}`, `abt_inference_tokens_total{model,direction}` | provider | Latency, kết quả (ok, truncated, error), token |
| `abt_translation_replies_total{outcome}` | translator | Câu trả lời hợp lệ / `InvalidOutput` |
| `abt_translation_cache_total{result}` | translator | Cache trúng / trượt |
| `abt_outbox_backlog{measure=pending|age}`, `abt_outbox_published_total`, `abt_outbox_failures_total` | outbox-relay | Tồn đọng outbox và tuổi dòng cũ nhất |
| `abt_kafka_lag{group,topic}`, `abt_kafka_dlq_messages{topic}` | outbox-relay (AdminClient) | Lag theo consumer group, số message trong DLQ |
| `abt_consumer_messages_total{consumer,outcome}`, `abt_consumer_duration_seconds` | consumer | handled, duplicate, retried, dead_lettered |
| `temporal_*` | Temporal SDK | Latency activity, lỗi, slot worker, workflow xong/lỗi |
| `http_server_*` | FastAPI | Request API theo mã, latency theo route |

## 4. Dashboard (`infrastructure/observability/dashboards`, sinh bằng `generate_dashboards.py`, provision tự động, chỉ đọc)

- **Tổng quan** (trang chủ Grafana): sách đang xử lý, sách lỗi, outbox, DLQ, token/giây, API, log lỗi gần đây.
- **Pipeline (Temporal)**: sách theo bước, latency activity p95, activity lỗi, thời gian chờ worker, slot worker, workflow xong/lỗi.
- **Inference**: token/giây, latency p50/p95, request theo kết quả, tỷ lệ `InvalidOutput`, cache hit rate, token 24 giờ.
- **Kafka và outbox**: tồn đọng và tuổi outbox, lag, DLQ, consumer theo kết quả, tốc độ relay.
- **Hệ thống (GPU, Redis)**: tải và bộ nhớ GPU (NVML, đọc từ `worker-cpu`), bộ nhớ, client, thao tác và hit rate của Redis, thời gian chờ rate limit cloud p95.

Gauge được gom bằng `max` theo nhãn nghiệp vụ trước khi cộng: mỗi lần process khởi động lại sinh chuỗi mới (`service_instance_id` khác) và chuỗi cũ còn hiện thêm tối đa 5 phút.

## 5. Cảnh báo (`infrastructure/observability/provisioning/alerting/abt.yaml`)

| Cảnh báo | Điều kiện |
| --- | --- |
| Outbox tồn đọng | dòng cũ nhất chưa gửi > 300 giây |
| DLQ có message mới | `delta(max by (topic) (abt_kafka_dlq_messages)[10m:1m]) > 0` |
| Consumer lag tăng | `deriv(sum by (group) (max by (group, topic) (abt_kafka_lag))[10m:1m]) > 0` kéo dài 10 phút |
| `InvalidOutput` cao | > 10% câu trả lời trong 15 phút, kéo dài 5 phút |
| API im lặng | không có `abt_books` trong 5 phút |

Contact point "AI Book Translator" (webhook, provision cùng file) gửi tới `POST /api/alerts` của API với token `ALERTS_TOKEN` (`.env`). API ghi mỗi cảnh báo (bật và hết) vào stream `notifications`, nên cảnh báo hiện thành toast trên web như thông báo sách. Muốn gửi thêm email hay Slack: thêm contact point trong Grafana.

## 6. Log (spec §13.3)

- JSON một dòng: `time`, `level`, `logger`, `message`, `trace_id`, `span_id`; trong activity thêm `workflow_id`, `activity_type`. Bản qua OTLP vào Loki giữ cùng thuộc tính và liên kết sang trace.
- Không ghi API key hay nội dung sách (chỉ ID, số lượng). Access log của probe health bị lọc.

## 7. Hoàn thiện production

- `GET /api/health` (liveness) và `GET /api/ready` (Postgres, Redis, Temporal; 503 kèm lỗi từng phần). Docker healthcheck của `api` dùng `/api/health`.
- Grafana bắt đăng nhập (`GRAFANA_ADMIN_PASSWORD` trong `.env`), tắt anonymous; cổng chỉ mở trên 127.0.0.1.

## 8. Đã kiểm

- Trace thật: `POST …/retranslate` → `StartWorkflow` → `RunWorkflow` (worker-io) → `RunActivity` (worker-gpu) → `POST` tới model → `process book.translation.events` (tm-indexer, audit-log) và `process inference.usage` (cost-meter), cùng một trace id.
- Cảnh báo DLQ chuyển sang Alerting sau khi gửi một message hỏng vào `book.document.events`, chỉ cho topic đó; khoảng 2 phút sau toast "Cảnh báo: DLQ có message mới…" có trong stream `notifications` (11/12/2026).
- Worker bị tạo lại hai lần giữa lúc chuẩn bị và dịch "Attention copy" (rebuild image): workflow chạy tiếp và hoàn thành.
