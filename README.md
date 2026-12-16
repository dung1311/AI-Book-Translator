# AI Book Translator

Ứng dụng dịch sách PDF sang tiếng Việt bằng AI, chạy trên máy cá nhân. Hệ thống đọc cấu trúc sách từ PDF (chương, đoạn, bảng, hình, footnote, code), tìm hiểu cuốn sách, dựng glossary và bảng xưng hô, dịch theo ngữ cảnh, rồi dàn trang lại thành một PDF tiếng Việt kiểu sách in.

Ví dụ đo thực tế: *Pro Git* 501 trang dịch hết trong khoảng 5 phút 40 giây với model cloud DeepSeek qua OpenRouter, tốn khoảng 0,07 USD (`docs/benchmarks/2026-12-15-progit-500-pages.md`).

## Tính năng

- **Trích xuất PDF có text layer:** layout model Heron (Docling) nhận vùng và thứ tự đọc; PyMuPDF lấy chữ và kiểu chữ (đậm, nghiêng, code, link); bảng đọc bằng VLM local và đối chiếu với text layer; hình và công thức giữ dạng ảnh cắt từ PDF gốc; footnote, mục lục, tiêu đề chương và mục được nhận ra. Trang scan hoặc text layer hỏng được OCR.
- **Chuẩn bị trước khi dịch:** tra web (SearXNG, theo tên sách hoặc ISBN) để viết ghi chú về cuốn sách; tóm tắt sách và từng chương; sinh glossary từ mẫu văn bản, chữ được nhấn mạnh và các chữ viết tắt sách tự định nghĩa, rồi rà soát cả glossary một lượt; với sách văn học còn có hồ sơ nhân vật, bảng xưng hô và văn phong.
- **Dịch theo lô:** mỗi lô kèm tóm tắt, glossary, xưng hô và translation memory; giữ nguyên code inline, LaTeX và chữ viết hoa đặc biệt; kiểm tra reply (thiếu đoạn, mất footnote, mất số với sách kỹ thuật) và tự thử lại; cache theo toàn bộ đầu vào nên chạy lại không tốn thêm token.
- **Chọn model:** Ollama hoặc vLLM local, hoặc cloud API tương thích OpenAI (OpenRouter, OpenAI…); đổi model ngay khi job đang chạy; tự dò mức song song phù hợp.
- **Điều khiển job:** tạm dừng, tiếp tục, huỷ, trích xuất lại, dịch lại; lỗi giữa chừng resume mà không dịch lại phần đã xong.
- **Duyệt bản dịch:** PDF gốc bên trái, bản dịch bên phải, rê chuột đồng bộ hai bên; sửa tại chỗ, dịch lại một đoạn, đổi cách dịch một thuật ngữ trong cả sách (chỉ dịch lại các đoạn bị ảnh hưởng, xem trước dạng diff).
- **Xuất PDF:** dàn trang bằng WeasyPrint với nhiều kiểu và khổ giấy, footnote cuối trang, mục lục, kiểm tra lỗi font và bố cục.
- **Vận hành:** tiến độ realtime qua SSE, thông báo khi xong hoặc lỗi, thống kê token và chi phí, dashboard và cảnh báo trên Grafana.

## Kiến trúc

### Tổng quan hệ thống

```mermaid
flowchart LR
    user([Người dùng]) --> web[Web UI<br/>React + Vite]
    web -->|REST, SSE| api[API<br/>FastAPI]
    lgtm -->|cảnh báo, webhook| api
    api -->|start, signal| temporal[(Temporal)]

    subgraph workers[Worker theo hàng đợi Temporal]
        cpu[worker-cpu<br/>trích xuất, render PDF]
        gpu[worker-gpu<br/>dịch bằng model local]
        io[worker-io<br/>tra web, chuẩn bị,<br/>dịch bằng cloud API]
    end
    temporal --> cpu & gpu & io
    cpu -->|đọc bảng| ollama[Ollama / vLLM]
    gpu --> ollama
    io --> cloud[Cloud API<br/>OpenAI-compatible]
    io --> searxng[SearXNG]

    subgraph storage[Lưu trữ]
        pg[(Postgres + pgvector<br/>sách, job, cache, glossary, outbox)]
        s3[(SeaweedFS S3<br/>PDF, IR snapshot, ảnh, bản xuất)]
        redis[(Redis<br/>sự kiện SSE, thông báo, rate limit)]
    end
    api & cpu & gpu & io --- storage

    pg -->|outbox| relay[outbox-relay]
    relay --> kafka[(Kafka x3, KRaft)]
    kafka --> consumers[audit-log, cost-meter,<br/>tm-indexer, notifier]
    consumers --> pg
    consumers --> redis

    api & workers & relay & consumers -.->|OTLP| lgtm[Grafana LGTM<br/>metric, trace, log]
```

### Pipeline dịch một cuốn sách

```mermaid
flowchart TD
    upload[Upload PDF] --> extract

    subgraph extract[1. Trích xuất - worker-cpu]
        direction TB
        scan[Phát hiện trang scan, text layer hỏng<br/>OCR khi cần] --> layout[Layout Heron trên GPU<br/>theo lô trang]
        layout --> text[Chữ và kiểu chữ từ PyMuPDF<br/>đậm, nghiêng, code, link, footnote]
        text --> tables[Bảng: VLM qwen3.5:9b trả HTML<br/>đối chiếu với text layer]
        tables --> structure[Nối đoạn qua trang, số trang,<br/>chương, mục, mục lục]
    end

    extract --> ir[(IR nguồn trên S3)]
    ir --> prepare

    subgraph prepare[2. Chuẩn bị - worker-io]
        direction TB
        research[Tra web theo tên sách, ISBN] --> brief[Ghi chú sách: tóm tắt, nhân vật, văn phong]
        brief --> summary[Tóm tắt từng chương]
        summary --> glossary[Glossary: model đọc mẫu, chữ nhấn mạnh, viết tắt<br/>lọc, đếm, dịch, rà soát cả glossary]
        glossary --> address[Xưng hô giữa nhân vật<br/>sách văn học]
    end

    prepare --> review{Duyệt ghi chú<br/>trước khi dịch?}
    review -->|có| wait[Chờ người dùng sửa và xác nhận]
    review -->|không| translate
    wait --> translate

    subgraph translate[3. Dịch theo lô - worker-gpu hoặc worker-io]
        direction TB
        batch[Gom đoạn thành lô, kèm tóm tắt,<br/>glossary, xưng hô, translation memory] --> cache{Có trong cache?}
        cache -->|có| reuse[Dùng lại]
        cache -->|không| llm[Gọi model]
        llm --> check[Kiểm tra reply: thiếu đoạn, footnote,<br/>số, code; thử lại khi hỏng]
    end

    translate --> render

    subgraph render[4. Render - worker-cpu]
        direction TB
        html[HTML + CSS Paged Media] --> pdf[WeasyPrint xuất PDF]
        pdf --> qa[Kiểm tra font, bố cục]
    end

    render --> done[PDF tiếng Việt<br/>duyệt, sửa, xuất lại]
```

- Pipeline là một workflow Temporal. Mỗi bước là activity trên hàng đợi phù hợp (`cpu`, `gpu`, `io`), có retry, tạm dừng, tiếp tục và đổi model bằng signal. Phần dịch dùng `continue-as-new` theo chương để lịch sử workflow không phình to.
- Mọi thay đổi dữ liệu ghi kèm event vào bảng `outbox` trong cùng transaction. `outbox-relay` đẩy event lên Kafka, các consumer ghi audit log, tính chi phí token, đưa bản sửa tay vào translation memory (pgvector, embedding `qwen3-embedding:0.6b`) và gửi thông báo.
- Nội dung sách nằm trong các IR snapshot bất biến trên S3; Postgres giữ con trỏ tới snapshot hiện tại cùng cache bản dịch, glossary, lịch sử sửa và outbox.
- Lý do của từng lựa chọn kiến trúc nằm trong `docs/adr/` (ADR-001 đến ADR-020).

## Công nghệ

| Lớp | Công nghệ |
| --- | --- |
| Giao diện | React 19, Vite, TypeScript, pdf.js, SSE |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy + Alembic, uv workspace |
| Điều phối | Temporal (3 hàng đợi `cpu`, `gpu`, `io`) |
| Sự kiện | Apache Kafka 3 node KRaft, transactional outbox, DLQ |
| Lưu trữ | PostgreSQL + pgvector, SeaweedFS (S3), Redis |
| Trích xuất PDF | Docling (layout Heron), PyMuPDF, RapidOCR (PP-OCR), VLM `qwen3.5:9b` cho bảng |
| AI | Ollama hoặc vLLM local; cloud API tương thích OpenAI (mặc định dùng OpenRouter) |
| Nghiên cứu sách | SearXNG tự host, trafilatura |
| Render | HTML + CSS Paged Media, WeasyPrint, font Noto |
| Observability | OpenTelemetry, Grafana LGTM (Prometheus, Tempo, Loki, Grafana) |
| Hạ tầng | Docker Compose, WSL2, NVIDIA Container Toolkit, GitHub Actions |
| Kiểm thử | pytest (unit trong từng package, integration với provider giả) |

## Cài đặt

### Yêu cầu

| Thành phần | Yêu cầu |
| --- | --- |
| Hệ điều hành | Linux, hoặc Windows 11 với WSL2 (đã dùng Ubuntu 24.04) |
| GPU | NVIDIA, tối thiểu 12 GB VRAM (đã chạy trên RTX 3060 12 GB) |
| RAM | Khuyến nghị 24 GB cho WSL (`.wslconfig`: `memory=24GB`, `swap=8GB`) |
| Ổ đĩa | Khoảng 25 GB cho image, model và dữ liệu |
| Phần mềm | Docker Desktop (WSL2 backend) hoặc Docker Engine + NVIDIA Container Toolkit; `uv`; Ollama trên máy chủ (chỉ để tải model); Node 22 + pnpm (chỉ khi phát triển giao diện) |

### Các bước

**1. Lấy mã nguồn và cài dependency Python** (dùng để tải model và chạy CLI):

```bash
git clone <repo> ai-book-translator && cd ai-book-translator
uv sync
```

**2. Tải model trích xuất** vào thư mục `models/` (container dùng lại, không tải lại):

```bash
uv run docling-tools models download layout -o models/docling   # layout Heron, khoảng 330 MB
scripts/download-ocr-models.sh                                    # OCR, khoảng 140 MB, có kiểm tra SHA-256
```

**3. Tải model Ollama** cho đọc bảng, dịch local và translation memory:

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
```

Container `ollama` đọc thẳng thư mục model của máy chủ, khai báo bằng `OLLAMA_MODELS_DIR` trong `.env` (mặc định `/usr/share/ollama/.ollama/models`).

**4. Tạo file cấu hình `.env`:**

```bash
cp .env.example .env
```

Thay mọi giá trị `change-me`:

| Biến | Cách tạo |
| --- | --- |
| `POSTGRES_PASSWORD`, `S3_SECRET_KEY`, `SEARXNG_SECRET`, `GRAFANA_ADMIN_PASSWORD`, `ALERTS_TOKEN` | `openssl rand -hex 24` |
| `KAFKA_CLUSTER_ID` | `python3 -c "import uuid,base64;print(base64.urlsafe_b64encode(uuid.uuid4().bytes).decode().rstrip('='))"` |
| `COMPOSE_PROFILES` | Mặc định `kafka,observability`; bỏ `kafka` thì sách vẫn dịch được, event chờ trong `outbox` |

Không commit `.env`.

**5. Build và chạy** bằng một lệnh, chọn runtime dịch local:

```bash
scripts/up.sh ollama    # dịch local bằng Ollama
scripts/up.sh vllm      # dịch local bằng vLLM (cần tải model trước, xem bên dưới)
```

| File | Nội dung |
| --- | --- |
| `docker-compose.yml` | Phần chung, gồm cả Ollama (luôn chạy vì đọc bảng khi trích xuất và tính embedding cho translation memory) |
| `compose.ollama.yml` | Chọn Ollama làm runtime dịch local |
| `compose.vllm.yml` | Thêm container vLLM và chọn nó làm runtime dịch local |

Script build image một lần rồi chạy `docker compose -f docker-compose.yml -f compose.<runtime>.yml up -d --remove-orphans`. Khi khởi động, API tự chọn runtime đó trong Cài đặt và chuyển các sách dùng AI local sang model của runtime. Chuyển từ vLLM về Ollama thì container vLLM bị xoá và VRAM được trả lại. Sách dịch bằng cloud API không phụ thuộc lựa chọn này.

Không dùng `docker compose up -d --build`: nó build cùng một image cho mọi service cùng lúc và có thể bị treo ở bước xuất image.

Lần đầu, service `migrate` tạo schema Postgres và bucket S3 rồi thoát; `temporal-schema` và `temporal-namespace` chuẩn bị Temporal.

**6. Mở ứng dụng** tại http://127.0.0.1:8765. Vào **Cài đặt** để:

- kiểm tra kết nối AI local (Ollama),
- nhập API key và chọn model cloud (ví dụ OpenRouter); key chỉ lưu trong database của ứng dụng,
- chọn model mặc định và dò mức song song.

Sau đó bấm **Thêm sách**, chọn PDF, ngôn ngữ, thể loại (kỹ thuật hoặc văn học), model và các tuỳ chọn tra web, duyệt trước.

### Địa chỉ

| Địa chỉ | Dịch vụ |
| --- | --- |
| http://127.0.0.1:8765 | Ứng dụng web và API (`/api/health`, `/api/ready`) |
| http://127.0.0.1:8080 | Temporal UI: workflow, activity, retry |
| http://127.0.0.1:8081 | Kafka UI: topic, consumer group, lag, DLQ |
| http://127.0.0.1:3000 | Grafana: dashboard, trace, log, cảnh báo; đăng nhập bằng `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` |
| http://127.0.0.1:8888 | SeaweedFS filer: duyệt file trong kho S3 |

Trang **Hệ thống** trong ứng dụng hiện trạng thái các dịch vụ trên kèm nút mở từng giao diện ở tab mới, và dung lượng kho lưu trữ theo từng sách.

### Service

| Service | Vai trò |
| --- | --- |
| `api` | FastAPI và giao diện web đã build |
| `worker-cpu` | Trích xuất (Docling dùng GPU) và render PDF |
| `worker-gpu` | Dịch bằng model local |
| `worker-io` | Workflow, tra web, chuẩn bị, dịch bằng cloud API |
| `postgres` | Dữ liệu ứng dụng và database của Temporal |
| `s3` | SeaweedFS: PDF gốc, ảnh bìa, IR, bản xuất |
| `redis` | Stream sự kiện cho SSE, thông báo, token bucket RPM/TPM |
| `temporal`, `temporal-ui` | Điều phối pipeline |
| `searxng` | Tìm kiếm web cho bước chuẩn bị |
| `ollama` | Đọc bảng, embedding, dịch local ở chế độ `ollama` |
| `vllm` | Dịch local nhiều lô cùng lúc (chỉ có ở chế độ `vllm`) |
| `kafka-1..3`, `kafka-init`, `kafka-ui` | Cluster Kafka và topic (profile `kafka`) |
| `outbox-relay` | Đọc `outbox`, gửi event lên Kafka |
| `audit-log`, `cost-meter`, `tm-indexer`, `notifier` | Consumer: nhật ký, chi phí token, translation memory, thông báo |
| `lgtm` | OpenTelemetry Collector, Prometheus, Tempo, Loki, Grafana (profile `observability`) |
| `migrate`, `temporal-schema`, `temporal-namespace` | Chạy một lần khi khởi động |

### Dịch local nhanh hơn bằng vLLM (tuỳ chọn)

vLLM xử lý nhiều lô cùng lúc, nhanh hơn Ollama khoảng 4,5 lần trên RTX 3060 (`docs/benchmarks/2026-12-15-vllm-concurrency.md`), nhưng giữ 80% VRAM suốt thời gian chạy. Ollama vẫn chạy cạnh nó để đọc bảng; trên 12 GB VRAM hai bên vẫn vừa (đã thử trích xuất và dịch một bài báo ở chế độ này), nhưng GPU gần đầy.

```bash
scripts/download-vllm-model.sh    # một lần, khoảng 9 GB vào models/huggingface
scripts/up.sh vllm                # lần đầu vLLM khởi động khoảng 2–3 phút
scripts/up.sh ollama              # quay lại Ollama, xoá container vLLM
```

Model, revision, phần VRAM và số request đồng thời của vLLM đặt trong `.env` (`VLLM_*`).

### Xử lý sự cố

- **Sau khi máy hoặc Docker Desktop khởi động lại**, container có bind mount (`postgres`, `s3`, `searxng`, `lgtm`) có thể thoát với mã 127, `ollama` không thấy model, `temporal` và worker khởi động lại liên tục. Tạo lại container:
  ```bash
  docker compose -f docker-compose.yml -f compose.ollama.yml up -d --force-recreate   # hoặc compose.vllm.yml
  ```
- **Worker bị kill vì hết RAM:** tăng `memory` trong `.wslconfig` hoặc `mem_limit` của worker trong `docker-compose.yml`.
- **Bảng bị đánh dấu chưa xác minh:** chữ VLM đọc ra lệch so với text layer; xem lại bảng đó trong màn duyệt.

## Dùng không cần Docker (CLI)

Cần Ollama đang chạy với `qwen3.5:9b` và model trích xuất đã tải như trên.

```bash
# Một lệnh: trích xuất -> dịch -> render
scripts/translate-book.sh book.pdf technical ./output/book     # hoặc literary

# Từng bước
uv run abt-extract inspect book.pdf --out ./output              # phân loại trang, phát hiện scan
uv run abt-extract layout  book.pdf --out ./output              # vẽ vùng layout lên ảnh từng trang
uv run abt-extract extract book.pdf --out ./output/book         # ra source.ir.json
uv run abt-translate ./output/book/source.ir.json --genre technical -o ./output/book
uv run abt-render ./output/book/render.ir.json --pdf book.pdf -o ./output/book
```

Đầu ra gồm `book.pdf`, `book.html`, `review.html` (đối chiếu từng đoạn, đoạn lỗi tô đỏ, đoạn cần xem lại tô vàng), `render.ir.json` và `translation-cache.jsonl`.

## Cấu hình

| File | Nội dung |
| --- | --- |
| `.env` | Mật khẩu, địa chỉ model, profile compose |
| `packages/library/src/abt_library/config/app.yaml` | Ứng dụng: model mặc định, mức song song, prompt chuẩn bị (ghi chú, glossary, xưng hô), tra web |
| `packages/extraction/src/abt_extraction/config/inspection.yaml` | Trích xuất: thiết bị layout (`cuda`/`cpu`), ngưỡng, prompt VLM đọc bảng, font code |
| `packages/translation/src/abt_translation/config/translation.yaml` | Dịch: kích thước lô, prompt theo thể loại, ngưỡng kiểm tra reply |
| `packages/rendering/src/abt_rendering/config/render.yaml` | Render: font, khổ giấy, kiểu dàn trang |

## Phát triển

```bash
uv sync                                                    # gồm pytest (dev dependency)
uv run pytest                                              # unit + integration
uvx ruff@0.14.6 check . && uvx ruff@0.14.6 format --check .
PYRIGHT_PYTHON_FORCE_VERSION=1.1.407 uvx pyright@1.1.407
scripts/evaluate-extraction.sh                             # so kết quả trích xuất với fixture

cd apps/web && pnpm install && pnpm dev                    # Vite chuyển /api sang cổng 8765
```

CI (GitHub Actions) chạy lint, type check, test, build giao diện và kiểm tra cấu hình compose.

## Cấu trúc thư mục

```
ai-book-translator/
├── apps/
│   ├── api/              # FastAPI: REST, SSE, phục vụ giao diện
│   └── web/              # React + Vite
├── workers/              # entrypoint worker cpu, gpu, io
├── packages/
│   ├── contracts/        # Pydantic: IR, event, schema dùng chung
│   ├── storage/          # SQLAlchemy model, Alembic, repository, S3, Redis
│   ├── orchestration/    # workflow Temporal
│   ├── library/          # activity, dịch vụ ứng dụng, cấu hình app.yaml
│   ├── extraction/       # trích xuất PDF + CLI abt-extract
│   ├── preparation/      # tra web, tóm tắt, glossary, xưng hô
│   ├── translation/      # provider, prompt, batching, kiểm tra reply, cache + CLI
│   └── rendering/        # HTML, WeasyPrint, QA + CLI
├── services/
│   ├── outbox-relay/
│   └── consumers/        # audit-log, cost-meter, tm-indexer, notifier
├── infrastructure/       # cấu hình Postgres, Temporal, Kafka, SearXNG, S3, Grafana
├── tests/                # integration, e2e, fixtures, provider giả (unit test nằm trong từng package)
├── scripts/              # tải model, dịch thử, đánh giá trích xuất
└── docs/
    ├── adr/              # quyết định kiến trúc
    ├── benchmarks/       # số đo
    ├── design/           # thiết kế từng tính năng
    ├── drills/           # diễn tập sự cố
    ├── DECISIONS.md      # nhật ký quyết định
    ├── FEATURES.md       # danh sách tính năng
    └── HANDOFF.md        # trạng thái hiện tại
```
