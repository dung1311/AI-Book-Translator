# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (10/12/2026, tối)

- **Feature 4.2 — backend phân tán chạy bằng Docker Compose** (AI tự quyết theo quyền người dùng cho; các quyết định chờ duyệt): `docker compose up -d --build` → http://127.0.0.1:8765, Temporal UI http://127.0.0.1:8080. Thiết kế: `docs/design/phase-4/02-distributed-backend.md`; quyết định: `docs/DECISIONS.md`, mục "Feature 4.2".
  - Postgres (Alembic, `abt-migrate`), S3 (SeaweedFS), Temporal (workflow `BookJobWorkflow`, `RevisionWorkflow`, `RetranslateBlockWorkflow`, `RenderWorkflow`), Redis (stream SSE, token bucket cloud), worker `cpu`/`gpu`/`io`, Ollama trong container.
  - Domain dùng chung ở `packages/library` (`abt_library`); API (`apps/api`) và worker (`workers/*`) là lớp mỏng.
  - Giao diện giữ nguyên như Feature 4.1. Dữ liệu SQLite cũ (`data/app/`) không được chuyển.
- Feature 4.1 (giao diện web) đã merge vào `main`; các quyết định còn chờ duyệt.
- Feature 2.1, 3.1, sửa extraction, ghép đoạn tối thiểu: đã duyệt, đã merge.
- Trước đó: Feature 1.1, 1.1b, 1.2, 1.4, 1.5 đã merge; 1.3 tạm dừng.
- **Máy mới cần:** Docker có NVIDIA runtime; `cp .env.example .env` và điền secret; model layout trong `models/docling` (`uv run docling-tools models download layout -o models/docling`); Ollama có `qwen3.5:9b` ở `OLLAMA_MODELS_DIR`.

## Câu hỏi mở

- Duyệt các quyết định của Feature 4.1 và 4.2 (DECISIONS), đặc biệt: SeaweedFS thay MinIO; render IR lưu thành snapshot trên S3 thay vì bảng block; một stream Redis cho cả thư viện thay vì stream theo job; không chuyển dữ liệu cũ.
- Chất lượng dịch của `qwen3.5:9b`: xưng hô chưa nhất quán. Cần bảng xưng hô, glossary tự sinh (Feature 2.2), hoặc model lớn hơn/cloud.
- Ý tưởng (chưa quyết): tách pipeline extraction cho sách kỹ thuật và văn học.
- Repo chưa có cấu hình ruff/pyright chung; chưa có test tự động.

## Việc tiếp theo

1. Người dùng dùng thử bản Docker, duyệt hoặc sửa quyết định của Feature 4.1, 4.2.
2. Feature 2.2 — chuẩn bị trước khi dịch: SearXNG + book brief, glossary tự sinh, bảng xưng hô, văn phong; tab Xưng hô, Văn phong; tùy chọn "Duyệt thuật ngữ trước khi dịch".
3. Feature 5.1 — Kafka: outbox, relay, 3 broker KRaft, consumer, DLQ.
4. Feature 6.1 — Observability (OpenTelemetry, Prometheus, Grafana).

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync --all-packages` ở thư mục gốc). Nếu cần conda: env `py312`.
- Docker: `docker compose up -d --build`; xem log `docker compose logs -f worker-cpu worker-gpu worker-io api`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
