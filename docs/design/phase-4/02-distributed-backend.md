# Feature 4.2: Hạ tầng phân tán (Docker Compose, Postgres, S3, Temporal, Redis)

Trạng thái: **Đã làm, chờ duyệt (10/12/2026).** Người dùng đã bật Docker và yêu cầu "tự quyết và làm ra một sản phẩm hoàn chỉnh nhất". Các lựa chọn được ghi trong `docs/DECISIONS.md`, mục "Feature 4.2", kèm phương án bị loại.

Nguồn: spec mục 3, 4, 9, 11; `docs/FEATURES.md` Giai đoạn 4.

## 1. Mục tiêu

Thay backend một tiến trình (SQLite + luồng nền, Feature 4.1) bằng kiến trúc của spec, giữ nguyên API và giao diện:

```bash
docker compose up -d --build        # http://localhost:8765, Temporal UI http://localhost:8080
```

## 2. Thành phần

| Service | Image | Việc làm |
| --- | --- | --- |
| `postgres` | `pgvector/pgvector:0.8.1-pg18` | DB `abt` của ứng dụng; DB `temporal`, `temporal_visibility` của Temporal |
| `temporal-schema` | `temporalio/admin-tools:1.32.2` | Chạy một lần: tạo DB và schema Temporal bằng `temporal-sql-tool` |
| `temporal` | `temporalio/server:1.32.2` | Temporal server (plugin `postgres12`) |
| `temporal-namespace` | `temporalio/admin-tools:1.32.2` | Chạy một lần: tạo namespace `abt` |
| `temporal-ui` | `temporalio/ui:2.58.1` | Xem workflow |
| `redis` | `redis:8.8.4` | Stream tiến độ, rate limit cloud |
| `s3` | `chrislusf/seaweedfs:4.54` | Kho object tương thích S3 (thay MinIO, xem DECISIONS) |
| `migrate` | image ứng dụng | Chạy một lần: `alembic upgrade head`, tạo bucket |
| `api` | image ứng dụng | FastAPI + giao diện web đã build |
| `worker-cpu` | image ứng dụng | Queue `cpu`: trích xuất (layout model chạy CUDA theo quyết định cũ, nên container có GPU), render, QA |
| `worker-gpu` | image ứng dụng | Queue `gpu`: gọi Ollama/vLLM |
| `worker-io` | image ứng dụng | Queue `io`: gọi cloud API (rate limit Redis), việc nhẹ ghi DB |
| `ollama` | `ollama/ollama:0.40.10`, profile `gpu-ollama` | Model local, dùng chung thư mục model của Ollama trên máy |

Mọi image pin theo tag cụ thể. Mỗi container có `mem_limit`.

## 3. Dữ liệu

### 3.1 Postgres (Alembic)

| Bảng | Nội dung |
| --- | --- |
| `documents` | Sách: tên, tác giả, ngôn ngữ, thể loại, profile model, số trang, trạng thái job hiện tại (để thư viện đọc nhanh), số đoạn dịch/lỗi/cần xem lại, `render_ir_key` (snapshot bản dịch hiện tại) |
| `document_versions` | Mỗi lần trích xuất: `source_sha256`, `source_key`, `source_ir_key`, `extractor_version` |
| `jobs` | Mỗi lần chạy workflow: `kind` (`book`, `revision`), `workflow_id`, `status`, `config` (jsonb: profile, không có secret), thời điểm |
| `translations` | Cache dịch toàn hệ thống: `cache_key` (unique), `text`, `model`, `prompt_version`, `tokens_in`, `tokens_out`. Ghi bằng `INSERT … ON CONFLICT DO NOTHING` |
| `batch_failures` | Item dịch hỏng của một job (id item, lỗi), để bước ghép biết đoạn nào `failed` mà không gọi lại model |
| `translation_edits` | Bản sửa tay (append-only), thay `block_revisions.kind = manual` |
| `block_revisions` | Lịch sử dịch lại của model (`retranslate`) |
| `glossary_terms` | Thuật ngữ từng sách |
| `renders` | Mỗi lần render: profile, khổ giấy, object key PDF/HTML, `qa_report` (jsonb) |
| `settings` | Profile model, API key cloud |

### 3.2 Object storage (S3)

Object bất biến; con trỏ hiện tại nằm trong Postgres.

```
books/<doc>/source.pdf
books/<doc>/thumbnail.png
books/<doc>/versions/<version>/source.ir.json
books/<doc>/render/<uuid>.json          # snapshot render IR; documents.render_ir_key trỏ tới bản hiện tại
books/<doc>/renders/<render>/{book.pdf, book.html, review.html}
uploads/<upload>.pdf                     # PDF vừa tải lên, chưa thành sách
```

Mỗi tiến trình có thư mục làm việc tạm; file được tải từ S3 khi cần và giữ lại theo key (key bất biến nên không cần kiểm tra cũ/mới).

## 4. Temporal

Namespace `abt`. Workflow chỉ nhận và truyền ID, số thứ tự batch và object key.

| Workflow | Việc làm |
| --- | --- |
| `BookJobWorkflow(job, profile, options)` | `extract` (cpu) → `plan_translation` (io) → các `translate_batch` (gpu hoặc io theo profile), tối đa `concurrency` batch cùng lúc → `assemble_translation` (io) → `render` (cpu). Signal: `pause`, `resume`, `set_profile`. Hủy bằng cancel workflow |
| `RevisionWorkflow(job, profile, block_ids, note, options)` | Dịch lại các đoạn chứa thuật ngữ vừa đổi (không ghi đè đoạn sửa tay), ghép, render |
| `RenderWorkflow(job, render_id, options)` | Render lại với kiểu dàn trang khác (hộp thoại Xuất PDF); API chờ kết quả |
| `RetranslateBlockWorkflow(job, profile, block_id, note, options)` | "Dịch lại đoạn này": một activity trên hàng đợi của profile, bỏ qua cache; API chờ kết quả |

- Retry theo loại lỗi: lỗi mạng/timeout/429 retry có backoff; lỗi định dạng đầu ra đã được translator tự retry và tách item; lỗi cấu hình (`TranslationError` không tạm thời) không retry.
- Activity gọi model heartbeat; `heartbeat_timeout` ngắn để phát hiện worker chết.
- Đổi model giữa chừng: signal `set_profile`; batch chưa chạy dùng model mới, batch xong giữ nguyên (model nằm trong cache key).
- Tạm dừng: workflow chờ `resume` trước batch kế tiếp; batch đang chạy chạy nốt. Đang trích xuất thì hủy activity (tiến trình con bị terminate) và chạy lại sau `resume`. API đặt trạng thái `paused` ngay khi gửi signal.
- Hủy: cancel workflow; activity đang chạy bị hủy, sách chuyển `cancelled`.
- Khởi động lại container: Temporal giữ trạng thái; activity dở được chạy lại, batch đã có trong `translations` không gọi model.
- Trạng thái trong `books` do activity `set_status` cập nhật; nguồn sự thật của tiến trình chạy là Temporal.

## 5. Redis

- **Thông báo thay đổi**: mỗi lần một sách đổi (trạng thái, tiến độ, bản dịch), service ghi `XADD library-events MAXLEN ~ 1000 * book <id>`. Endpoint SSE `/api/events` gửi danh sách sách hiện tại từ Postgres, rồi `XREAD BLOCK` stream và gửi lại danh sách sau mỗi entry; `id:` của event là ID entry, kết nối lại với `Last-Event-ID` đọc tiếp từ đó.
- **Rate limit cloud**: token bucket RPM và TPM bằng Lua script (`rl:<provider>:rpm`, `rl:<provider>:tpm`), cấu hình trong `app.yaml`. Thiếu token thì activity ngủ đúng số mili giây script trả về.

## 6. Ollama

Ollama trên máy chỉ nghe `127.0.0.1`, container không gọi tới được. Profile `gpu-ollama` chạy Ollama trong container có GPU, gắn thư mục model của Ollama trên máy (`/usr/share/ollama/.ollama/models`, đổi bằng biến `OLLAMA_MODELS_DIR`), đặt `OLLAMA_CONTEXT_LENGTH=8192` và `OLLAMA_NUM_PARALLEL=2`. `COMPOSE_PROFILES=gpu-ollama` nằm trong `.env`.

## 7. Cấu hình

- Extraction nhận bảng bằng VLM: activity `extract` ghi bản sao `inspection.yaml` với `table.vlm.base_url` = `extraction.table_vlm_url` (`${ABT_OLLAMA_URL}`) và truyền `--config`.
- `app.yaml` giữ mọi giá trị không bí mật. Địa chỉ dịch vụ (Postgres, S3, Temporal, Redis, Ollama) và secret đọc từ biến môi trường, khai báo trong `docker-compose.yml` và `.env.example`; thiếu biến thì tiến trình báo lỗi khi khởi động.
- Chạy ngoài Docker vẫn được: `docker compose up -d postgres redis s3 temporal …` rồi `uv run abt-app` và `uv run abt-worker-cpu|gpu|io` với biến môi trường trỏ `localhost`.

## 8. Bỏ khỏi Feature 4.1

`JobRunner`, SQLite, `translation-cache.jsonl` trong thư mục sách, thư mục `data/app`. Không chuyển dữ liệu cũ (hai cuốn dịch thử): thêm lại sách sẽ dịch từ đầu.
