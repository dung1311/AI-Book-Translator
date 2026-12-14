# AI Book Translator

Ứng dụng dịch sách PDF từ một ngôn ngữ bất kỳ sang tiếng Việt bằng AI, chạy hoàn toàn trên máy cá nhân. Hệ thống trích xuất cấu trúc sách từ PDF, dịch theo ngữ cảnh với glossary và translation memory, rồi dựng lại thành một PDF tiếng Việt mới, dễ đọc.

## Tính năng chính

- Upload PDF có text layer, chọn ngôn ngữ nguồn và thể loại sách (kỹ thuật hoặc văn học).
- Trích xuất chương, mục, đoạn văn, bảng, footnote bằng layout model; giữ lại ảnh và hình vẽ (sơ đồ, biểu đồ); xử lý sách nhiều cột và nhiều hệ chữ.
- Tự tra cứu web để hiểu bối cảnh cuốn sách (tóm tắt, nhân vật, quan hệ, tên đã có bản Việt).
- Dịch theo đoạn, có tóm tắt sách và chương, glossary, bảng xưng hô nhân vật và translation memory, tất cả sinh và duyệt tự động.
- Chọn model local (Ollama, vLLM) hoặc cloud API; đổi provider ngay khi job đang chạy.
- Tạm dừng, tiếp tục, hủy job; resume sau lỗi mà không dịch lại đoạn đã xong.
- Duyệt cuối: PDF gốc bên trái, bản dịch bên phải. Rê chuột vào một đoạn thì đoạn tương ứng bên kia sáng lên; chuột phải để sửa tại chỗ, dịch lại, hoặc đổi cách dịch một thuật ngữ trong toàn sách (chỉ dịch lại các đoạn bị ảnh hưởng).
- Render PDF tiếng Việt theo kiểu reflow, nhiều profile dàn trang, kiểm tra lỗi font và bố cục.
- Theo dõi tiến độ realtime, chi phí token và tình trạng hệ thống qua dashboard.

## Giao diện

Thiết kế nằm ở page **v2** trong file Figma [AI-Book-Translator](https://www.figma.com/design/Z4o7zYX7xfDN2W4rbNkci2/AI-Book-Translator).

| Màn hình | Dùng để |
| --- | --- |
| Thư viện | Danh sách sách, tiến độ, tạm dừng và tải PDF ngay trên từng dòng |
| Hộp thoại Thêm sách | Chọn PDF, ngôn ngữ nguồn, thể loại, model, tùy chọn tra cứu web và duyệt trước |
| Duyệt bản dịch | Đối chiếu PDF gốc với bản dịch, rê chuột đồng bộ, menu chuột phải, sửa tại chỗ, đổi thuật ngữ toàn sách |
| Hộp thoại Xuất PDF | Xem kết quả kiểm tra, chọn kiểu dàn trang và khổ giấy, xuất PDF |
| Cài đặt | Kết nối AI local, Cloud API, model mặc định |

## Kiến trúc tổng quan

```mermaid
flowchart LR
    user([Người dùng]) --> web[Web UI<br/>React + Vite]
    web -->|REST, SSE| api[API<br/>FastAPI]
    grafana[Grafana<br/>cảnh báo] -->|webhook| api
    api -->|start, signal| temporal[(Temporal)]

    subgraph workers[Worker theo hàng đợi Temporal]
        cpu[worker-cpu<br/>extract: Docling + Heron, VLM bảng<br/>render: WeasyPrint, QA]
        gpu[worker-gpu<br/>dịch bằng model local]
        io[worker-io<br/>chuẩn bị: tra web, ghi chú dịch<br/>dịch bằng cloud API, trạng thái job]
    end
    temporal --> cpu & gpu & io
    gpu --> ollama[Ollama / vLLM]
    cpu --> ollama
    io --> cloud[Cloud API<br/>OpenAI-compatible]
    io --> searxng[SearXNG]

    subgraph storage[Lưu trữ dùng chung]
        pg[(Postgres + pgvector<br/>sách, bản dịch, outbox)]
        s3[(S3: SeaweedFS<br/>PDF, IR, ảnh, bản xuất)]
        redis[(Redis<br/>tiến độ, thông báo, rate limit)]
    end
    api & cpu & gpu & io --- storage

    pg -->|outbox| relay[Outbox relay]
    relay --> kafka[(Kafka x3)]
    kafka --> consumers[Consumers<br/>audit-log, cost-meter,<br/>tm-indexer, notifier]
    consumers --> pg
    consumers -->|thông báo| redis
    consumers -->|embedding| ollama

    api & workers & relay & consumers -.->|OTLP| lgtm[Grafana LGTM<br/>metric, trace, log]
```

- **Luồng một cuốn sách:** API tạo workflow trong Temporal, gồm các bước extract → chuẩn bị (tóm tắt, thuật ngữ, xưng hô) → dịch theo lô → render. Mỗi activity chạy trên hàng đợi hợp với nó: CPU/GPU cho extract và render, GPU cho dịch bằng model local, IO cho cloud API và tra web.
- **Sự kiện:** mọi thay đổi được ghi vào bảng `outbox` trong cùng transaction. Relay đẩy chúng lên Kafka, rồi các consumer ghi audit log, tính chi phí token, đưa bản sửa tay vào translation memory (pgvector) và gửi thông báo.
- **Web cập nhật realtime** qua SSE từ Redis stream. Cảnh báo từ Grafana đi qua `POST /api/alerts` vào cùng luồng thông báo.

## Công nghệ sử dụng

### Ứng dụng

| Công nghệ | Dùng để |
| --- | --- |
| React + Vite | Giao diện web: thư viện, thêm sách, duyệt và sửa bản dịch, xuất PDF, cài đặt |
| pdf.js | Hiển thị PDF gốc trong màn duyệt và vẽ khung từng đoạn theo tọa độ trích xuất |
| Python 3.12 | Ngôn ngữ cho toàn bộ backend và worker |
| FastAPI | REST API và luồng SSE đẩy tiến độ xuống UI |
| Pydantic | Định nghĩa schema dữ liệu, IR và event dùng chung |
| SQLAlchemy + Alembic | Truy cập Postgres và migration schema |

### Điều phối và truyền tin

| Công nghệ | Dùng để |
| --- | --- |
| Temporal | Điều phối pipeline dịch sách: workflow, retry, pause/resume, task queue cpu/gpu/io |
| Apache Kafka (3 broker, KRaft) | Phát domain event cho các consumer: tính chi phí, cập nhật translation memory, audit, thông báo |
| Transactional outbox | Ghi event cùng transaction với dữ liệu, relay đẩy lên Kafka |
| Redis | Rate limit gọi cloud API, stream tiến độ realtime, cache glossary và tóm tắt chương |

### Lưu trữ

| Công nghệ | Dùng để |
| --- | --- |
| PostgreSQL | Lưu tài liệu, block, bản dịch, job, glossary, outbox |
| pgvector | Tìm đoạn tương tự cho translation memory |
| SeaweedFS (S3) | Lưu PDF gốc, ảnh trích xuất, IR snapshot, PDF đầu ra |

### Xử lý PDF

| Công nghệ | Dùng để |
| --- | --- |
| Docling (layout model Heron) | Nhận diện vùng (chữ, tiêu đề, bảng, hình, công thức, caption…) và thứ tự đọc |
| TableFormer (trong Docling) | Nhận diện cấu trúc bảng |
| PyMuPDF | Lấy chữ và kiểu chữ trong từng vùng, lấy ảnh gốc, render vùng hình vẽ thành PNG |
| PaddleOCR | OCR cho vùng có text layer hỏng hoặc thiếu |
| PP-DocLayout | Layout model thay thế khi cần (sách tiếng Trung, tiếng Nhật) |
| Pillow, OpenCV | Xử lý ảnh, vẽ ảnh debug |
| WeasyPrint hoặc Typst | Dàn trang và xuất PDF tiếng Việt |
| Noto Serif, Noto Sans, Noto Sans Mono | Font hiển thị tiếng Việt |

### AI

| Công nghệ | Dùng để |
| --- | --- |
| vLLM | Chạy model local khi dịch cả cuốn (batch, nhiều request đồng thời) |
| Ollama | Chạy model local khi phát triển và thử prompt |
| Model 7–8B quantize 4-bit (AWQ, GGUF) | Dịch bằng GPU RTX 3060 12GB |
| Cloud API tương thích OpenAI | Dịch bằng model cloud |
| BGE-M3 | Tạo embedding đa ngôn ngữ cho translation memory |

### Nghiên cứu sách và xử lý văn bản

| Công nghệ | Dùng để |
| --- | --- |
| SearXNG | Tìm kiếm web tự host để nghiên cứu thông tin về cuốn sách |
| trafilatura | Lấy nội dung chính từ trang web |
| pyahocorasick | Tìm và đếm thuật ngữ, tên nhân vật trên toàn văn |
| Simplemma | Lemmatize cho ngôn ngữ biến đổi hình thái |
| Từ điển Hán-Việt | Chuyển tên tiếng Trung sang âm Hán-Việt |

### Observability

| Công nghệ | Dùng để |
| --- | --- |
| OpenTelemetry | Trace xuyên suốt API, workflow, worker, Kafka |
| Prometheus | Thu thập metrics |
| Loki | Lưu log |
| Tempo | Lưu trace |
| Grafana | Dashboard pipeline, inference, Kafka, chi phí, hệ thống |

### Hạ tầng và kiểm thử

| Công nghệ | Dùng để |
| --- | --- |
| Docker Compose | Chạy toàn bộ hệ thống, chia profile `kafka`, `observability`, `gpu-ollama`, `gpu-vllm`, `full` |
| WSL2 + NVIDIA Container Toolkit | Môi trường chạy trên Windows, dùng GPU trong container |
| pytest | Unit test và integration test |
| Testcontainers | Dựng Postgres, Redis, Kafka thật trong test |
| Temporal test environment | Test workflow với time-skipping |
| GitHub Actions | CI chạy test và end-to-end với provider giả |

## Chạy dự án

### Kiểm tra PDF (CLI)

```bash
uv sync

# Tải model layout Heron một lần (khoảng 330 MB), dùng offline về sau
uv run docling-tools models download layout -o models/docling

# Tải model OCR cho sách scan (khoảng 140 MB, có kiểm tra SHA-256)
scripts/download-ocr-models.sh

uv run abt-extract inspect book.pdf --out ./output [--config ngưỡng.yaml]

# Vẽ vùng layout model lên từng trang: ./output/layout/page-001.png, ...
uv run abt-extract layout book.pdf --out ./output [--config ngưỡng.yaml]

# Trích block theo thứ tự đọc: ./output/source.ir.json
# Bảng được nhận diện bằng VLM: cần Ollama đang chạy và đã có model (ollama pull qwen3.5:9b)
uv run abt-extract extract book.pdf --out ./output [--config ngưỡng.yaml]
```

Ngưỡng, cấu hình model và tham số vẽ ảnh (mục `preview`) nằm trong `packages/extraction/src/abt_extraction/config/inspection.yaml` (`layout.device` mặc định là `cuda`; đổi sang `cpu` nếu máy không có GPU NVIDIA).

### Ứng dụng web (Docker Compose)

Cần Docker có NVIDIA runtime (Docker Desktop + WSL2 hoặc NVIDIA Container Toolkit), model layout đã tải vào `models/docling` và model OCR vào `models/rapidocr` như trên, và các model Ollama `qwen3.5:9b` (dịch) và `qwen3-embedding:0.6b` (translation memory) đã có trên máy (container `ollama` dùng lại thư mục model của máy, đặt ở `OLLAMA_MODELS_DIR`).

```bash
cp .env.example .env      # điền mật khẩu Postgres, secret S3, SearXNG, GRAFANA_ADMIN_PASSWORD, ALERTS_TOKEN (ví dụ: openssl rand -hex 24) và KAFKA_CLUSTER_ID
docker compose up -d --build
docker compose exec ollama ollama pull qwen3-embedding:0.6b   # lần đầu
```

`COMPOSE_PROFILES` trong `.env` chọn phần chạy kèm: `gpu-ollama` (model local), `kafka` (đường event) và `observability` (Grafana, Prometheus, Tempo, Loki). Bỏ `kafka` thì sách vẫn dịch được; event chờ trong bảng `outbox` tới khi bật lại.

### Dịch nhanh hơn bằng vLLM

vLLM gửi 8 batch cùng lúc và dịch nhanh hơn Ollama khoảng 4.5 lần trên RTX 3060 12 GB (`docs/benchmarks/2026-12-15-vllm-concurrency.md`). Nó giữ 80% VRAM trong suốt thời gian chạy; Ollama vẫn chạy kèm để tính embedding cho translation memory.

```bash
scripts/download-vllm-model.sh                 # khoảng 9 GB vào models/huggingface
docker compose --profile gpu-vllm up -d vllm   # lần đầu khởi động khoảng 1–2 phút
```

Sau đó vào **Cài đặt → AI local**, chọn runtime vLLM, bấm Kiểm tra kết nối, chọn model `cyankiwi/Qwen3.5-9B-AWQ-4bit` rồi Lưu. Mọi sách dùng AI local chuyển sang model này. Muốn quay lại thì chọn Ollama, Lưu, rồi `docker compose stop vllm` để trả VRAM. Model, revision, phần VRAM và số request đồng thời đặt trong `.env` (`VLLM_*`).

| Địa chỉ | Dịch vụ |
| --- | --- |
| http://127.0.0.1:8765 | Ứng dụng web và API |
| http://127.0.0.1:8080 | Temporal UI: xem workflow, activity, retry |
| http://127.0.0.1:8081 | Kafka UI: topic, consumer group, lag, DLQ |
| http://127.0.0.1:3000 | Grafana (profile `observability`): dashboard, trace, log, cảnh báo (cảnh báo cũng hiện thành thông báo trên web); đăng nhập bằng `GRAFANA_ADMIN_USER`/`GRAFANA_ADMIN_PASSWORD` trong `.env` |

Các service:

| Service | Vai trò |
| --- | --- |
| `postgres` | Sách, job, cache bản dịch, glossary, lịch sử sửa, kết quả QA; database của Temporal |
| `s3` (SeaweedFS) | PDF gốc, ảnh bìa, IR nguồn, snapshot bản dịch, PDF/HTML đầu ra |
| `redis` | Stream `library-events` cho SSE, token bucket RPM/TPM cho cloud API |
| `temporal`, `temporal-ui` | Điều phối pipeline: extract → chuẩn bị (tóm tắt, thuật ngữ, xưng hô, văn phong) → dịch theo batch → render; tạm dừng, tiếp tục, hủy, đổi model |
| `searxng` | Tìm kiếm web cho bước chuẩn bị (tra cứu thông tin sách) |
| `migrate` | Chạy Alembic migration và tạo bucket rồi thoát |
| `api` | FastAPI + giao diện đã build |
| `worker-cpu` | Trích xuất (Docling, dùng GPU) và render PDF |
| `worker-gpu` | Dịch bằng model local |
| `worker-io` | Workflow, dịch bằng cloud API, ghép bản dịch |
| `ollama` | Model local (profile `gpu-ollama`, bật sẵn trong `.env`) |
| `vllm` | Model local chạy song song (profile `gpu-vllm`, bật khi cần) |
| `kafka-1..3`, `kafka-init`, `kafka-ui` | Cluster Kafka 3 node KRaft và topic event (profile `kafka`) |
| `outbox-relay` | Đọc bảng `outbox`, gửi event lên Kafka |
| `lgtm` | OpenTelemetry Collector, Prometheus, Tempo, Loki, Grafana trong một container (profile `observability`) |
| `audit-log`, `cost-meter`, `tm-indexer`, `notifier` | Consumer: nhật ký thay đổi, thống kê token và chi phí, translation memory (pgvector), thông báo sách dịch xong hoặc lỗi |

- Cấu hình ứng dụng: `packages/library/src/abt_library/config/app.yaml` (địa chỉ hạ tầng lấy từ biến môi trường `ABT_*` do `docker-compose.yml` đặt).
- Phát triển giao diện: `pnpm dev` trong `apps/web` (Vite chuyển `/api` sang cổng 8765).
- Thiết kế: `docs/design/phase-4/01-web-app.md`, `docs/design/phase-4/02-distributed-backend.md`, `docs/design/phase-2/02-book-preparation.md`, `docs/design/phase-5/01-kafka-events.md`, `docs/design/phase-6/01-observability.md`.
- Kiểm tra sức khỏe: `GET /api/health` (process sống), `GET /api/ready` (Postgres, Redis, Temporal).
- Sau khi Docker Desktop (WSL) khởi động lại, các container có bind mount có thể thoát với mã 127 hoặc thấy thư mục trống (`ollama` báo `unhealthy`). Tạo lại chúng: `docker compose up -d --force-recreate postgres s3 searxng lgtm ollama && docker compose up -d`.

### Dịch thử cả cuốn (bản dùng thử, CLI)

Cần Ollama đang chạy với `qwen3.5:9b`, và model layout đã tải như trên.

```bash
# Một lệnh: extract -> dịch -> render
scripts/translate-book.sh book.pdf literary ./output/book     # hoặc technical

# Hoặc từng bước
uv run abt-extract extract book.pdf --out ./output/book
uv run abt-translate ./output/book/source.ir.json --genre literary -o ./output/book
uv run abt-render ./output/book/render.ir.json --pdf book.pdf -o ./output/book
```

Kết quả trong thư mục đầu ra:

| File | Nội dung |
| --- | --- |
| `book.pdf`, `book.html` | Bản dịch tiếng Việt |
| `review.html` | Đối chiếu từng đoạn gốc và bản dịch; đoạn lỗi tô đỏ, đoạn cần xem lại tô vàng |
| `render.ir.json` | IR nguồn kèm bản dịch từng block |
| `translation-cache.jsonl` | Cache: chạy lại lệnh dịch chỉ gọi model cho đoạn chưa dịch |

Cấu hình dịch (model, batch, prompt theo thể loại): `packages/translation/src/abt_translation/config/translation.yaml`. Cấu hình render (font, khổ giấy, cỡ chữ): `packages/rendering/src/abt_rendering/config/render.yaml`.


## Cấu trúc thư mục

```
ai-book-translator/
├── apps/
│   ├── web/              # React + Vite
│   └── api/              # FastAPI
├── workers/
│   ├── cpu/              # extract, render, QA
│   ├── gpu/              # gọi vLLM / Ollama
│   └── io/               # gọi cloud API
├── packages/
│   ├── contracts/        # Pydantic schema: IR, event, API
│   ├── storage/          # SQLAlchemy model, Alembic, repository, client MinIO/Redis
│   ├── orchestration/    # workflow Temporal, interface activity, task queue
│   ├── extraction/       # thư viện trích xuất PDF + CLI
│   ├── translation/      # provider, prompt, batching, validator, cache key
│   ├── preparation/      # nghiên cứu web, glossary, xưng hô, tóm tắt
│   └── rendering/        # dựng PDF, QA
├── services/
│   ├── outbox-relay/
│   └── consumers/        # cost-meter, tm-indexer, audit-log, notifier (1 package)
├── infrastructure/       # cấu hình Kafka, Postgres, Grafana...
├── tests/                # integration, e2e, fixtures (unit test nằm trong từng package)
├── scripts/
├── docs/
│   ├── adr/
│   ├── drills/
│   └── benchmarks/
├── pyproject.toml        # uv workspace
└── docker-compose.yml
```

Package Python dùng layout `src/` với tên import có tiền tố `abt_` (ví dụ `abt_extraction`), quản lý chung bằng uv workspace.
