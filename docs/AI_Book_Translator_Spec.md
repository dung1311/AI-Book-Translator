# AI Book Translator — Spec

Cập nhật: 11/11/2026

## 1. Tổng quan và phạm vi

AI Book Translator nhận một cuốn sách PDF có text layer, dịch sang tiếng Việt bằng model local hoặc cloud API, rồi dựng lại thành PDF reflow dễ đọc. Toàn bộ hệ thống chạy local trên một máy (WSL2, 32GB RAM, RTX 3060 12GB) bằng Docker Compose.

Dự án có hai mục tiêu ngang nhau: ra được một sản phẩm dịch sách dùng được, và học thực chất Temporal, Kafka, Redis, vLLM. Vì vậy mỗi công nghệ phải giữ một nhiệm vụ mà nếu thiếu, hệ thống thiếu thật; thứ chỉ để "có cho đủ" bị loại.

**Trong phạm vi**

- Một người dùng, chạy local.
- Ngôn ngữ nguồn bất kỳ do người dùng chọn; ngôn ngữ đích luôn là tiếng Việt.
- Hai thể loại sách, chọn khi tạo job: kỹ thuật và văn học.
- PDF có text layer; OCR chỉ là fallback cho từng vùng có text layer hỏng.
- Dịch theo segment, có context chương, glossary và translation memory.
- Provider local (Ollama, vLLM) và cloud (API key của chính mình trong `.env`).
- Render PDF reflow, số trang có thể khác bản gốc.
- Observability, failure drill và benchmark có số liệu.

**Ngoài phạm vi**

- Triển khai công khai, nhiều người dùng, đăng ký và quota.
- Lưu API key của người khác.
- Giữ nguyên layout trang gốc (fixed layout).
- OCR nâng cao, cộng tác nhiều người, plugin.

### 1.1 Luồng sử dụng

Người dùng chỉ thao tác ở đầu và cuối: cấu hình job, rồi duyệt bản dịch đã hoàn chỉnh. Mọi bước ở giữa tự chạy và tự duyệt.

| Bước | Ai làm | Ghi chú |
| --- | --- | --- |
| 1. Upload, cấu hình | Người dùng | Ngôn ngữ nguồn, thể loại, provider, profile render, tùy chọn tra cứu web (bật mặc định) |
| 2. Trích xuất | Hệ thống | Cảnh báo lệch ngôn ngữ, trang scan, trang có độ tin cậy thấp |
| 3. Định danh sách | Hệ thống | ISBN, tên sách, tác giả |
| 4. Nghiên cứu web | Hệ thống | Sinh book brief kèm nguồn (mục 7.7); bỏ qua nếu không có kết quả |
| 5. Glossary và xưng hô | Hệ thống | Tự sinh, tự duyệt (mục 7.8) |
| 6. Dịch và render | Hệ thống | Pause, resume, cancel, đổi provider bất kỳ lúc nào |
| 7. Duyệt cuối | Người dùng | Side-by-side, sửa từng đoạn hoặc sửa toàn cục, rồi render lại (mục 7.9) |

Người muốn kiểm soát từ đầu có thể bật tùy chọn "duyệt glossary trước khi dịch"; khi đó workflow dừng sau bước 5 chờ duyệt.

## 2. Quyết định kiến trúc

Mỗi dòng dưới đây sẽ thành một ADR riêng trong `docs/adr/`, ghi bối cảnh, các phương án đã cân nhắc và lý do chọn.

| # | Quyết định | Phương án bị loại | Lý do |
| --- | --- | --- | --- |
| ADR-001 | Chạy hoàn toàn local, Docker Compose trong WSL2 | VPS 2GB; lai VPS + máy nhà | VPS không chứa nổi stack; máy nhà không bật thường xuyên |
| ADR-002 | Python cho toàn bộ backend | Spring Boot + Python | Một ngôn ngữ, một nơi định nghĩa schema; nút thắt là GPU, không phải GIL |
| ADR-003 | Postgres là nguồn sự thật; IR JSON là snapshot bất biến | IR JSON trong object storage là nguồn chính | Tránh hai nơi cùng giữ nội dung sách |
| ADR-004 | Temporal điều phối pipeline | Điều phối bằng Kafka (saga, choreography) | Retry, pause/resume, theo dõi trạng thái sẵn có |
| ADR-005 | Kafka chỉ dùng cho event fan-out, publish qua transactional outbox | Kafka làm hàng đợi công việc; publish thẳng từ activity | Consumer độc lập, replay được; outbox đảm bảo DB và event không lệch nhau |
| ADR-006 | Redis cho rate limit, tiến độ realtime và cache | Redis làm nguồn trạng thái job | Trạng thái thật nằm ở Temporal và Postgres |
| ADR-007 | Một provider `openai_compatible`; Ollama khi phát triển, vLLM khi dịch cả cuốn | Chỉ Ollama | Dịch sách là batch, nhiều request đồng thời; vLLM hợp hơn với workload này |
| ADR-008 | Render bằng HTML + CSS Paged Media hoặc Typst | ReportLab tự dàn trang | Footnote, widow/orphan, font tiếng Việt có sẵn |
| ADR-009 | Bỏ RabbitMQ | Thêm RabbitMQ cho task routing | Temporal task queue đã làm việc này |
| ADR-010 | Web UI là SPA React (Vite), nhận tiến độ qua SSE | Next.js | Backend đã là FastAPI; không cần server-side rendering |
| ADR-011 | Prompt, glossary và QA tách theo thể loại (kỹ thuật, văn học) | Một prompt chung cho mọi sách | Hai thể loại cần ưu tiên khác nhau: thuật ngữ chính xác và giọng văn |
| ADR-012 | Nghiên cứu web (SearXNG) sinh book brief làm gợi ý; văn bản sách là bằng chứng chính | Chỉ dựa vào web; không dùng web | Web giàu context với sách nổi tiếng nhưng phủ thấp và không đáng tin tuyệt đối |
| ADR-013 | Glossary và xưng hô tự duyệt; người dùng duyệt ở cuối, có sửa toàn cục và dịch lại có chọn lọc | Duyệt glossary bắt buộc trước khi dịch | Giảm thao tác; `cache_key` có version nên biết chính xác đoạn cần dịch lại |
| ADR-014 | Extraction kết hợp: Docling (layout model Heron) cho vùng và thứ tự đọc, PyMuPDF cho chữ và ảnh, OCR theo vùng | Chỉ heuristic PyMuPDF; OCR cả trang làm nguồn chữ | Layout model tốt hơn heuristic với nhiều cột, hình, bảng; text layer đúng từng ký tự, quan trọng với code và tên biến |
| ADR-015 | Chạy layout model trên CPU; PP-DocLayout làm phương án thay thế | Chạy trên GPU song song với vLLM | Không tranh VRAM; extraction chạy một lần trước khi dịch |
| ADR-016 | Chấp nhận giấy phép AGPL của PyMuPDF | Thư viện PDF khác | Dự án cá nhân, mã nguồn công khai; chỉ cần đổi nếu phân phối đóng mã nguồn |

## 3. Kiến trúc triển khai

Toàn bộ hệ thống là một file Docker Compose chạy trong WSL2. Có hai đường tách biệt: đường công việc đi qua Temporal tới worker, đường event đi từ Postgres qua outbox relay tới Kafka. Đường event hỏng không làm dừng đường công việc.

```mermaid
flowchart TD
    UI[Web UI] --> API[API - FastAPI]
    API --> T[Temporal server]
    T -->|queue cpu| WC[Worker cpu: extract, render, QA]
    T -->|queue gpu| WG[Worker gpu]
    T -->|queue io| WI[Worker io]
    WG --> LLM[vLLM / Ollama]
    WI --> CL[Cloud API]
    subgraph ST[Lưu trữ dùng chung - API và mọi worker]
        PG[(Postgres: dữ liệu, outbox, pgvector)]
        MI[(MinIO: PDF, ảnh, IR snapshot)]
        RD[(Redis: rate limit, tiến độ, cache)]
    end
    WC --> ST
    PG --> OR[Outbox relay] --> K[Kafka 3 broker, KRaft] --> CO[Consumers: cost, TM, audit, notify]
```

Worker chủ động poll Temporal theo task queue, nên thêm worker chỉ là chạy thêm container. Observability (Prometheus, Grafana, Loki, Tempo) scrape mọi thành phần và không vẽ trong sơ đồ.

### 3.1 Compose profile

| Profile | Thành phần | Dùng khi |
| --- | --- | --- |
| (mặc định) | Postgres, Temporal server và UI, Redis, MinIO, SearXNG, API, Web UI, worker cpu và io | Luôn chạy |
| `kafka` | 3 broker, outbox relay, consumers, Kafka UI | Học Kafka, chạy drill |
| `observability` | Prometheus, Grafana, Loki, Tempo, OTel collector | Đo và benchmark |
| `gpu-ollama` | Ollama, worker gpu | Phát triển prompt |
| `gpu-vllm` | vLLM, worker gpu | Dịch cả cuốn |
| `full` | Mặc định + `kafka` + `observability` | Demo đầy đủ |

### 3.2 Ngân sách RAM trong WSL2 (ước tính, phải đo)

| Nhóm | RAM |
| --- | --- |
| Postgres, Temporal, Redis, MinIO | khoảng 2GB |
| Kafka 3 broker | khoảng 2–2,5GB |
| API, Web UI, worker | khoảng 2GB |
| Tiến trình vLLM (ngoài VRAM) | khoảng 3–4GB |
| Observability | khoảng 1,5GB |
| Tổng | khoảng 11–12GB trên 24GB cấp cho WSL2 |

### 3.3 Cấu hình WSL2

- `.wslconfig`: `memory=24GB`, `swap=8GB`, số `processors` theo CPU.
- Driver NVIDIA chỉ cài phía Windows; kiểm tra bằng `nvidia-smi` trong WSL.
- Mã nguồn và mọi volume nằm trong `~/` của WSL, không đặt trong `/mnt/c`.
- Mỗi container có `mem_limit` để một thành phần không kéo sập cả máy.

## 4. Mô hình dữ liệu

Postgres giữ mọi thứ có cấu trúc: tài liệu, block, bản dịch, job, glossary, outbox. Object storage (MinIO) chỉ giữ file nhị phân: PDF gốc, ảnh trích ra, IR snapshot và PDF đầu ra. Không có dữ liệu nào tồn tại ở hai nơi cùng lúc.

### 4.1 Bảng chính

| Bảng | Khóa và cột quan trọng | Ghi chú |
| --- | --- | --- |
| `documents` | `id`, `title`, `source_lang`, `target_lang`, `genre` | Một cuốn sách |
| `document_versions` | `id`, `document_id`, `source_sha256`, `object_key`, `extractor_version` | Mỗi lần extract lại tạo version mới |
| `blocks` | `id`, `version_id`, `seq`, `type`, `parent_id`, `source_text`, `inline_marks` (jsonb), `layout` (jsonb) | Không bao giờ sửa sau khi tạo |
| `prompt_templates` | `id`, `name`, `version`, `body`, `sha256` | Prompt có version |
| `glossaries`, `glossary_entries` | `glossary_id`, `version`, `source_term`, `target_term`, `dnt` | Mỗi lần duyệt glossary tăng version |
| `translations` | `id`, `block_id`, `cache_key`, `text`, `provider`, `model`, `prompt_version`, `glossary_version`, `status`, `tokens_in`, `tokens_out` | Unique trên `cache_key` |
| `translation_edits` | `translation_id`, `text`, `edited_at` | Bản sửa tay, không ghi đè bản máy dịch |
| `jobs` | `id`, `document_version_id`, `kind`, `workflow_id`, `status`, `config` (jsonb) | Liên kết tới Temporal |
| `renders` | `id`, `job_id`, `profile`, `object_key`, `qa_report` (jsonb) | Mỗi lần render là một bản ghi |
| `outbox` | `id`, `aggregate_id`, `event_type`, `payload` (jsonb), `created_at`, `published_at` | Xem mục 10 |
| `processed_events` | `consumer`, `event_id` | Idempotency cho consumer Kafka |

### 4.2 Nguyên tắc

- `blocks` và `translations` là append-only. Sửa bản dịch tạo dòng `translation_edits`; đổi model tạo dòng `translations` mới.
- `cache_key` của bản dịch là khóa idempotency cho toàn hệ thống (xem mục 7.4).
- Migration bằng Alembic; schema chung được định nghĩa một lần bằng Pydantic trong package `contracts`.
- pgvector nằm trong cùng Postgres, phục vụ translation memory. Không thêm vector database riêng.
- MinIO bản community gần đây thay đổi cách phân phối. Code chỉ phụ thuộc interface S3, nên có thể thay bằng một server tương thích S3 khác nếu cần.

### 4.3 Bảng cho nghiên cứu, xưng hô và sửa toàn cục

| Bảng | Khóa và cột quan trọng | Ghi chú |
| --- | --- | --- |
| `book_briefs` | `id`, `identity_key` (ISBN hoặc tên + tác giả), `brief` (jsonb), `sources` (jsonb), `created_at` | Cache theo định danh sách, dùng lại cho lần dịch sau |
| `characters` | `id`, `document_version_id`, `canonical_name`, `aliases`, `profile` (jsonb), `vi_name` | Sinh từ glossary loại "người" |
| `address_terms` | `id`, `character_a`, `character_b`, `from_chapter`, `a_calls_b`, `a_self`, `b_calls_a`, `b_self`, `evidence_block_ids`, `confidence`, `version` | Mỗi cặp có thể có nhiều khoảng chương |
| `style_settings` | `document_id`, `narrator_ref` (jsonb), `register`, `version` | Người kể gọi nhân vật là gì; văn phong hiện đại, cổ trang, kiếm hiệp |
| `revisions` | `id`, `document_id`, `kind`, `change` (jsonb), `affected_block_ids`, `workflow_id`, `status` | Mỗi lần sửa toàn cục |

## 5. BookDocument IR

IR là hợp đồng giữa ba khâu: extraction ghi ra, translation đọc vào, renderer dựng PDF từ nó. IR được sinh từ Postgres thành một file JSON bất biến, có `schema_version` và hash, lưu trong object storage.

Có hai loại snapshot, để không trộn nguồn với bản dịch:

- `source.ir.json`: cấu trúc và văn bản gốc, sinh sau extraction.
- `render.ir.json`: cấu trúc gốc cộng bản dịch đã chọn cho từng block, sinh ngay trước khi render. Renderer chỉ đọc file này.

### 5.1 Block

```json
{
  "id": "b_000123",
  "seq": 123,
  "type": "paragraph",
  "parent_id": "sec_03_02",
  "text": "The model was trained on <m1>public data</m1> only.<fn1/>",
  "marks": {
    "m1": {"kind": "italic"},
    "fn1": {"kind": "footnote_ref", "target": "fn_042"}
  },
  "layout": {
    "boxes": [
      {"page": 42, "bbox": [72, 640, 520, 720]},
      {"page": 43, "bbox": [72, 72, 520, 118]}
    ],
    "column": 1,
    "confidence": 0.93
  }
}
```

Các `type` hỗ trợ: `chapter`, `section`, `heading`, `paragraph`, `list`, `list_item`, `table`, `figure`, `caption`, `footnote`, `equation`, `code`, `page_header`, `page_footer`. Hai loại `page_header` và `page_footer` được giữ trong IR để kiểm tra; các khâu dịch và render bỏ qua chúng.

`layout.boxes` là một danh sách: đoạn văn bị ngắt sang trang sau có nhiều khung, mỗi khung nằm trên một trang, theo đúng thứ tự đọc. Màn Duyệt bản dịch dùng các khung này để tô sáng đoạn trên PDF gốc (mục 7.9).

### 5.2 Inline marks bằng placeholder

Italic, bold, link và marker footnote được thay bằng thẻ placeholder ngắn (`<m1>…</m1>`, `<fn1/>`) ngay trong `text`. Công thức inline được thay bằng thẻ tự đóng `<x1/>`; `marks` lưu chữ gốc từ PDF và bbox của công thức, để khâu dịch không chạm vào và feature "Công thức" sau này điền LaTeX. Số in ở đầu block `footnote` được tách ra trường `footnote_label`. Khi dịch, trật tự từ thay đổi nhưng thẻ phải còn đủ.

Sau khi dịch, validator kiểm tra:

- Tập thẻ trong bản dịch bằng đúng tập thẻ trong nguồn.
- Thẻ mở và đóng cân bằng, không lồng sai.
- Không có thẻ lạ do model tự sinh.

Sai một trong ba điều kiện là lỗi có thể retry, không phải lỗi im lặng.

### 5.3 Quy tắc version

- Thêm field tùy chọn: tăng minor (`1.1`).
- Đổi nghĩa hoặc xóa field: tăng major (`2.0`), kèm hàm migrate.
- Renderer từ chối IR có major lạ thay vì đoán.

## 6. PDF extraction

Extraction là module đầu tiên và quan trọng nhất: hạ tầng tốt đến đâu cũng không bù được cho cấu trúc trích sai. Module là một package Python độc lập, có CLI riêng, chạy được mà không cần Temporal hay Kafka. Nó kết hợp ba nguồn: layout model (Docling, mô hình Heron) xác định vùng, loại block và thứ tự đọc; PyMuPDF lấy chữ, kiểu chữ và ảnh trong từng vùng; OCR chỉ dùng cho vùng có text layer hỏng.

### 6.1 Các bước

1. **Inspect**: số trang, kích thước, font nhúng, mật độ ký tự mỗi trang, trang nghi là scan, hệ chữ, chữ dọc. Ghi ra `inspection.json`.
2. **Layout**: Docling với mô hình Heron (chạy trên CPU) trả về các vùng thuộc 17 loại (chữ, tiêu đề, tiêu đề mục, danh sách, bảng, hình, công thức, caption, footnote, header, footer…) kèm thứ tự đọc. Header và footer thành block `page_header`/`page_footer`, được giữ trong IR nhưng không được dịch hay render. Cấu trúc bảng được nhận diện bằng VLM local (`qwen3.5:9b` qua API tương thích OpenAI): vùng bảng được cắt thành ảnh, VLM trả HTML, chữ được đối chiếu với text layer (`table.verified`). TableFormer bị loại sau khi so sánh (`docs/benchmarks/2026-11-26-table-structure.md`).
3. **Chữ trong vùng**: PyMuPDF `page.get_text("rawdict")` lấy các span nằm trong bbox của từng vùng, giữ font để tạo placeholder in nghiêng, in đậm, link. Span nằm trong vùng hình không bao giờ vào thân bài.
4. **Ghép đoạn**: nối các vùng chữ bị ngắt qua trang hoặc qua cột thành một block có nhiều `layout.boxes`; nối từ bị gạch nối cuối dòng; áp quy tắc theo hệ chữ (mục 6.5).
5. **Hình**: lấy ảnh gốc hoặc render vùng hình vector (mục 6.6).
6. **Nhận diện cấu trúc**: chương theo mục lục (outline) của PDF nếu có, nếu không thì theo tiêu đề lớn nhất; gắn caption vào hình hoặc bảng, gắn footnote vào đoạn tham chiếu.
7. **OCR theo vùng**: với mỗi vùng, so chữ từ text layer với chữ OCR. Text layer trống hoặc ra ký tự rác thì dùng OCR cho riêng vùng đó và hạ `confidence`.
8. **Ghi kết quả**: block vào Postgres, ảnh vào MinIO, sinh `source.ir.json`, ảnh debug từng trang.

### 6.2 Song song hóa

Bước 2, 3, 5 và 7 chạy theo lô trang (ví dụ 20 trang một activity) trên nhiều process của queue `cpu`. PyMuPDF không hỗ trợ dùng chung giữa nhiều thread, nên song song hóa bằng process. Bước 4 và 6 cần nhìn toàn cuốn nên chạy một lần sau khi gộp. Layout model chạy trên CPU để không tranh VRAM với vLLM; vì extraction luôn xong trước khi dịch, khi cần nhanh hơn có thể chạy nó trên GPU trước khi bật profile `gpu-vllm`.

### 6.3 Ảnh debug

Mỗi trang có một ảnh PNG vẽ bounding box, số thứ tự đọc, loại block và nhóm đoạn. Đây là công cụ chính để phát hiện lỗi; không có nó thì không thể đánh giá extraction.

### 6.4 Đo chất lượng

Bộ fixture 30 đến 50 PDF, mỗi file có ground truth tay cho vài trang. Đo text completeness, độ đúng reading order, độ đúng ghép đoạn và heading, và độ phát hiện vùng hình (precision, recall). Chạy trong CI mỗi khi đổi extractor, so với lần chạy trước.

Extraction có interface `Extractor` hai bước: `extract_pages(pdf, first_page, last_page)` xử lý một lô trang và trả `BatchExtraction`; hàm chung `assemble` gộp các lô thành `BookDocument` và chạy các bước toàn cuốn. Mọi backend cùng xuất một định dạng IR. Backend được chọn bằng key `extract.backend` trong cấu hình. Hiện chỉ có backend `docling`. Backend baseline chỉ dùng heuristic đã bị bỏ (25/11/2026): trên `data/1506.02640v5.pdf`, heuristic gutter sót 4/9 trang 2 cột, còn Docling + Heron nhận đúng cả 9 trang. Nếu Heron yếu với sách tiếng Trung hoặc tiếng Nhật, thử PP-DocLayout làm layout model thay thế.

### 6.5 Nhiều hệ chữ

Mục tiêu dài hạn là ngôn ngữ nguồn bất kỳ, nên bước ghép đoạn và reading order phải biết hệ chữ của sách. **Hiện tại (26/11/2026) chỉ hỗ trợ sách tiếng Anh, thứ tự đọc trái→phải;** các quy tắc dưới đây làm sau khi có nhu cầu:

- Chữ Latin, Cyrillic: nối dòng bằng dấu cách, xử lý gạch nối cuối dòng.
- Trung, Nhật: nối dòng không thêm dấu cách, không có gạch nối; ranh giới câu theo dấu câu toàn khổ.
- Ả Rập, Do Thái (viết từ phải sang trái): sắp thứ tự theo hướng đọc, giữ đúng thứ tự khi trộn số hoặc chữ Latin.
- Chữ dọc (sách Nhật, Trung truyền thống): ngoài phạm vi MVP, inspector phát hiện và cảnh báo.

Sau extraction, một bước phát hiện ngôn ngữ so với lựa chọn của người dùng và cảnh báo nếu lệch. Bộ fixture có ít nhất một sách cho mỗi nhóm hệ chữ trên.

### 6.6 Hình ảnh và hình vẽ

Sách kỹ thuật có nhiều hình, và mỗi loại cần cách lấy riêng. Hình được giữ nguyên, không dịch chữ bên trong.

| Loại | Ví dụ | Cách lấy |
| --- | --- | --- |
| Ảnh raster nhúng | Ảnh chụp, screenshot | PyMuPDF `extract_image(xref)` lấy nguyên byte gốc, không nén lại; tọa độ từ `get_image_info()` |
| Hình vẽ vector | Sơ đồ kiến trúc, biểu đồ, flowchart | Layout model xác định vùng hình; PyMuPDF `get_pixmap(clip=vùng)` render vùng đó thành PNG ở 300 DPI |
| Công thức phức tạp | Phương trình nhiều tầng | Cắt vùng thành ảnh như hình vector; chuyển sang LaTeX là hạng mục mở rộng |

- Block `figure` có `asset_key` (đường dẫn trong MinIO), `asset_kind` (`raster` hoặc `vector_render`) và `dpi`; caption là block riêng, liên kết qua `parent_id`.
- Nhãn chữ trong hình (tên khối, nhãn trục) giữ nguyên ngôn ngữ gốc và bị loại khỏi phần ghép đoạn.
- Ảnh trùng lặp (logo, biểu tượng lặp ở nhiều trang) được loại bằng hash nội dung.
- Khi render: hình đi cùng caption, không bị cắt ngang trang, co theo bề rộng cột chữ.
- Ảnh debug vẽ riêng khung vùng hình để kiểm tra bằng mắt.

## 7. Translation engine

Đơn vị dịch là một batch gồm vài đoạn liền nhau trong cùng section, gửi kèm context theo tầng. Mỗi đoạn có ID, kết quả phải trả về đủ ID, và mỗi bản dịch được lưu theo một `cache_key` để resume và tránh dịch lại.

### 7.1 Chuẩn bị trước khi dịch

1. **Tóm tắt sách và từng chương**: một lượt dịch riêng sinh tóm tắt ngắn, giọng văn, danh sách nhân vật hoặc khái niệm chính.
2. **Trích thuật ngữ**: model đề xuất glossary ứng viên; tự động duyệt (mục 7.8).
3. **Translation memory**: với mỗi đoạn, tìm các đoạn tương tự đã dịch trong pgvector, đưa vài cặp gần nhất vào prompt làm ví dụ.

### 7.2 Cấu trúc prompt

- System: vai trò, ngôn ngữ đích, quy tắc giữ placeholder, định dạng đầu ra.
- Context: tóm tắt sách, tóm tắt chương, tiêu đề section, đoạn trước và sau (chỉ để tham khảo, không dịch).
- Glossary: chỉ những mục xuất hiện trong batch, không gửi cả bộ.
- Ví dụ từ translation memory.
- Nội dung cần dịch: mỗi item là một dòng `@@ <id>` rồi đến chữ nguồn.

Tổng prompt phải nằm trong ngân sách token cấu hình cho model (ví dụ 6.000 token với `max-model-len` 8.192), để chừa chỗ cho đầu ra.

### 7.3 Đầu ra có cấu trúc

Model trả đúng định dạng khối có đánh dấu như đầu vào: mỗi item là một dòng `@@ <id>` rồi đến bản dịch, cùng thứ tự. Dấu đánh dấu (`item_marker`) cấu hình trong YAML.

```
@@ b_000123
Mô hình chỉ được huấn luyện trên <m1>dữ liệu công khai</m1>.<fn1/>
```

Không dùng JSON: model local hay viết dấu `"` thẳng trong lời thoại mà không escape, làm JSON hỏng; ràng buộc JSON schema của Ollama bị bỏ qua với `qwen3.5:9b` khi tắt thinking (`docs/DECISIONS.md`, mục "Bản dùng thử end-to-end"). Đầu ra được kiểm tra chặt: đủ id, không trùng, không thừa, không có chữ trước id đầu tiên, không có bản dịch rỗng.

### 7.4 Cache key và idempotency

`cache_key = sha256(source_text, source_lang, target_lang, model, prompt_version, glossary_version, address_version, context_hash)`

- Trước khi gọi model, activity kiểm tra `cache_key` đã có trong `translations` chưa. Có thì bỏ qua.
- Sau khi gọi, ghi bằng `INSERT … ON CONFLICT (cache_key) DO NOTHING`. Activity retry bao nhiêu lần cũng không tạo bản dịch trùng.
- Đổi prompt hoặc glossary làm đổi key, nên biết chính xác đoạn nào cần dịch lại.

### 7.5 Validation

| Kiểm tra | Khi sai |
| --- | --- |
| Đủ ID, không thừa, không trùng | Retry batch; lần ba thì tách nhỏ batch |
| Placeholder khớp nguồn | Retry riêng đoạn đó |
| Độ dài bản dịch ngoài khoảng 0,5–3 lần nguồn | Đánh dấu cần xem lại |
| Thuật ngữ glossary có mặt | Đánh dấu cần xem lại |
| Còn sót câu tiếng nguồn (phát hiện ngôn ngữ) | Retry |

Không dùng LLM để chấm điểm từng đoạn trong MVP. Có thể thêm sau như một bước QA chạy mẫu ngẫu nhiên.

### 7.6 Ngôn ngữ nguồn và thể loại

Người dùng chọn ngôn ngữ nguồn và thể loại khi tạo job; cả hai được lưu trong `documents` và là một phần của `prompt_version`. Mỗi thể loại có bộ prompt, quy tắc glossary và ngưỡng QA riêng.

| Khía cạnh | Kỹ thuật | Văn học |
| --- | --- | --- |
| Ưu tiên của prompt | Đúng nghĩa, thuật ngữ nhất quán, câu rõ ràng | Giọng văn, nhịp câu, lời thoại tự nhiên |
| Glossary | Thuật ngữ chuyên ngành, kiểm tra bắt buộc | Tên riêng, địa danh, biệt danh |
| Không dịch | Code, công thức, tên API, đơn vị, trích dẫn tài liệu | Tên riêng theo lựa chọn của người dùng |
| Context thêm vào prompt | Định nghĩa thuật ngữ đã gặp trong chương | Danh sách nhân vật và bảng xưng hô giữa từng cặp nhân vật |
| Kiểm tra QA thêm | Thuật ngữ glossary có mặt, code không bị đổi | Xưng hô nhất quán giữa các chương |
| Render profile mặc định | `balanced` | `comfortable` |

Bảng xưng hô là điểm riêng của tiếng Việt: cùng một "you" hay "I" phải thành anh/em, ông/cháu, tôi/cậu… tùy quan hệ, và phải giữ nguyên qua cả cuốn. Bảng được sinh ở bước chuẩn bị (mục 7.1), tự duyệt cùng glossary và sửa được ở bước duyệt cuối (mục 7.9).

Chất lượng của model local khác nhau nhiều giữa các ngôn ngữ nguồn. Benchmark (mục 14.3) đo riêng cho từng cặp ngôn ngữ và thể loại; khi một cặp dưới ngưỡng, UI gợi ý dùng cloud.

### 7.7 Nghiên cứu sách trên web

Activity `ResearchBook` (queue `io`) tìm thông tin về cuốn sách trên web và sinh một book brief. Brief là gợi ý: khi mâu thuẫn với văn bản sách, văn bản sách thắng. Lỗi mạng hoặc không có kết quả thì bỏ qua, pipeline vẫn chạy.

1. **Định danh**: tìm ISBN trong metadata và vài trang đầu, lấy tên sách và tác giả; LLM xác nhận. Không chắc chắn thì dừng bước này, tránh tìm nhầm sách.
2. **Tìm kiếm**: SearXNG tự host. Ưu tiên Wikipedia, fandom wiki, trang nhà xuất bản và trang về bản dịch tiếng Việt đã xuất bản; giới hạn số trang đọc.
3. **Đọc trang**: trafilatura lấy phần nội dung chính.
4. **Tổng hợp**: LLM chỉ trả JSON theo schema: tóm tắt, bối cảnh và văn phong, nhân vật (alias, mô tả, tên tiếng Việt đã quen dùng), quan hệ giữa nhân vật, thuật ngữ đã có bản Việt, URL nguồn cho từng mục.
5. **Lưu**: `book_briefs`, cache theo định danh sách.

Văn bản web là dữ liệu, không bao giờ là chỉ thị: chỉ các field trong schema được giữ lại. Bộ test có trang chứa prompt injection để kiểm tra điều này.

### 7.8 Glossary và bảng xưng hô

Cả hai được sinh tự động trong `PreparationWorkflow` và tự duyệt. Chúng là cơ chế nhất quán chạy ngầm, nhiều mục cũng không làm phiền người dùng.

**Glossary**

1. **Map**: chia sách thành đoạn khoảng 3K token; LLM trả danh sách tên riêng, thuật ngữ, cụm từ đặc biệt. Không phụ thuộc ngôn ngữ nguồn.
2. **Tín hiệu từ extraction**: font monospace và block code là "không dịch"; in đậm hoặc nghiêng ở lần đầu là thuật ngữ được định nghĩa; chữ viết tắt.
3. **Reduce**: chuẩn hóa, gộp alias (quy tắc chuỗi con, phần còn lại nhờ LLM), đếm lại trên toàn văn bằng Aho-Corasick, lemmatize với ngôn ngữ biến hình.
4. **Lọc**: xuất hiện từ 3 lần hoặc ở từ 2 chương; tối đa khoảng 300 mục.
5. **Đề xuất bản dịch**: theo lô 20–30 mục, mỗi mục kèm 2–3 câu ngữ cảnh thật. Thứ tự ưu tiên: glossary đã duyệt của sách trước cùng thể loại, tên tiếng Việt trong book brief, đề xuất của LLM. Tên tiếng Trung tra từ điển Hán-Việt bằng code.

**Bảng xưng hô** (sách văn học)

1. **Nhân vật**: các mục loại "người" xuất hiện từ khoảng 10 lần; LLM viết hồ sơ (giới tính, tuổi tương đối, vai trò), có tham chiếu book brief.
2. **Cặp tương tác**: code đếm đoạn hội thoại có cả hai nhân vật; giữ 20–40 cặp nhiều nhất.
3. **Suy luận theo cặp**: 5–10 đoạn hội thoại mẫu rải đều cả sách, cộng quan hệ trong book brief và dấu hiệu kính ngữ của ngôn ngữ nguồn (tu/vous, ты/вы, 您, -san, -sama…). Kết quả theo khoảng chương, kèm `evidence_block_ids`.
4. **Thiết lập cấp cả cuốn**: người kể gọi nhân vật là gì, văn phong (hiện đại, cổ trang, kiếm hiệp).

**Khi dịch**: Aho-Corasick tìm thuật ngữ và nhân vật có mặt trong batch; prompt chỉ nhận các mục glossary đó và các cặp xưng hô đang hiệu lực ở chương hiện tại. Glossary được kiểm tra bằng code; xưng hô được LLM kiểm tra sau mỗi chương, chỗ vi phạm được đánh dấu "cần xem lại".

### 7.9 Duyệt cuối và sửa toàn cục

Sau khi dịch và render xong, người dùng duyệt trên màn Duyệt bản dịch: PDF gốc bên trái (hiển thị bằng pdf.js, đè một lớp khung trong suốt theo `layout.boxes`), bản dịch dạng liền mạch bên phải. Rê chuột vào một đoạn ở bên nào thì đoạn tương ứng bên kia sáng lên và tự cuộn tới nếu đang khuất; hai bên liên kết qua `block_id`. Chuột phải mở menu: sửa đoạn tại chỗ, dịch lại đoạn, đổi cách dịch thuật ngữ trong toàn sách, lịch sử chỉnh sửa. Lọc được theo chương, theo đoạn "cần xem lại" và theo độ tin cậy thấp. Thiết kế chi tiết nằm ở page v2 của file Figma AI-Book-Translator.

- **Sửa một đoạn**: ghi vào `translation_edits`, không đổi bản máy dịch.
- **Sửa toàn cục**: chọn một thuật ngữ, tên nhân vật hoặc cách xưng hô giữa một cặp nhân vật rồi đổi. Hệ thống tạo version mới cho glossary hoặc bảng xưng hô, tìm các đoạn bị ảnh hưởng bằng Aho-Corasick, ghi một dòng `revisions`, rồi chạy `ApplyRevisionWorkflow` dịch lại đúng các đoạn đó. Người dùng xem diff trước khi chấp nhận, sau đó render lại.
- **Không ghi đè sửa tay**: đoạn đã có `translation_edits` không bị thay; nếu bản dịch mới khác, đoạn được đánh dấu xung đột để người dùng chọn.

Nhờ `cache_key` chứa `glossary_version` và `address_version`, mọi đoạn không bị ảnh hưởng được giữ nguyên, không tốn lời gọi model.

## 8. Inference

Mọi provider đi qua một interface; local và phần lớn cloud dùng chung một implementation `openai_compatible`, chỉ khác `base_url`, `model` và giới hạn. Ollama dùng khi phát triển prompt, vLLM dùng khi dịch cả cuốn.

### 8.1 Interface

```python
class TranslationProvider(Protocol):
    name: str
    capabilities: ProviderCaps  # context_window, json_schema, max_concurrency

    async def complete(self, req: CompletionRequest) -> CompletionResult: ...
```

`CompletionResult` luôn có `text`, `tokens_in`, `tokens_out`, `latency_ms`, `finish_reason`. Lỗi được chuẩn hóa thành `RateLimited`, `Timeout`, `ContextTooLong`, `InvalidOutput`, `ProviderDown`; Temporal retry dựa trên loại lỗi.

`finish_reason = length` là lỗi, không phải kết quả: đầu ra bị cắt thì không được lưu.

### 8.2 Cấu hình runtime

| Runtime | Compose profile | Model mẫu | Tham số chính |
| --- | --- | --- | --- |
| Ollama | `gpu-ollama` | Bản GGUF Q4_K_M của model 7–8B | `num_ctx` đặt rõ ràng; `OLLAMA_NUM_PARALLEL` |
| vLLM | `gpu-vllm` | Bản AWQ 4-bit của cùng model | `--max-model-len 8192`, `--gpu-memory-utilization 0.8`, `--max-num-seqs 8` |
| Cloud | không cần | Theo nhà cung cấp | Key trong `.env`, giới hạn RPM/TPM khai báo trong config |

Hai profile GPU không bao giờ bật cùng lúc. Image vLLM pin theo tag cụ thể, không dùng `latest`.

### 8.3 Giới hạn đồng thời

- Worker trên queue `gpu` đặt số activity đồng thời bằng `max-num-seqs` của vLLM (hoặc `OLLAMA_NUM_PARALLEL`). Không cần inference gateway riêng: Temporal worker chính là cổng giới hạn.
- Với cloud, giới hạn do Redis token bucket quyết định (mục 11).
- Ollama có context mặc định nhỏ và đã đổi qua các phiên bản. `num_ctx` luôn được đặt tường minh, và kích thước prompt được kiểm tra trước khi gửi.

### 8.4 Chọn model

Chọn bằng benchmark trên chính sách của mình (mục 14), không theo bảng xếp hạng chung. Embedding cho translation memory chạy trên CPU để không chiếm VRAM.

## 9. Temporal

Một workflow cha cho mỗi job, mỗi chương là một child workflow, và mọi việc nặng là activity trên hai task queue: `cpu` và `gpu` (cloud dùng queue `io`). Workflow chỉ truyền ID và object key, không bao giờ truyền nội dung sách.

### 9.1 Workflow

| Workflow | Việc làm | Ghi chú |
| --- | --- | --- |
| `BookJobWorkflow` | Extract, chuẩn bị, dịch từng chương, render | Một mỗi job; nhận signal pause, resume, cancel, đổi provider |
| `ExtractionWorkflow` | Inspect, extract theo lô trang, gộp, nhận diện cấu trúc | Lô 20 trang mỗi activity |
| `PreparationWorkflow` | Nghiên cứu web, tóm tắt, glossary, bảng xưng hô | Tùy chọn: chờ signal `glossary_approved` |
| `ChapterTranslationWorkflow` | Dịch các batch của một chương | Child; tối đa 2–3 chương chạy cùng lúc |
| `RenderWorkflow` | Sinh `render.ir.json`, render, QA | Có thể chạy lại với profile khác |
| `ApplyRevisionWorkflow` | Dịch lại các đoạn bị ảnh hưởng sau sửa toàn cục | Không ghi đè đoạn đã sửa tay (mục 7.9) |

### 9.2 Task queue

| Queue | Activity | Worker | Đồng thời |
| --- | --- | --- | --- |
| `cpu` | Extract, render, QA, embedding | Process đồng bộ, scale bằng số container | 1 mỗi container |
| `gpu` | Gọi Ollama/vLLM | Async | Bằng `max-num-seqs` |
| `io` | Gọi cloud API, ghi DB, MinIO | Async | Do Redis rate limit quyết định |

### 9.3 Quy tắc bắt buộc

- **Activity idempotent**: dựa trên `cache_key` và `INSERT … ON CONFLICT`. Retry không tạo dữ liệu trùng.
- **Heartbeat**: activity gọi model heartbeat định kỳ; timeout heartbeat ngắn giúp phát hiện worker chết nhanh.
- **Retry policy theo loại lỗi**: `RateLimited` và `Timeout` retry với backoff; `InvalidOutput` retry tối đa 3 lần rồi tách batch; `ContextTooLong` không retry mà tách batch ngay.
- **History nhỏ**: workflow chương lặp qua hàng trăm batch, nên dùng continue-as-new sau mỗi khoảng 200 batch. Payload chỉ chứa ID.
- **Không có secret trong payload**: Temporal lưu input của activity vào history. API key đọc từ biến môi trường của worker, không truyền qua workflow.
- **Đổi provider giữa chừng**: signal cập nhật cấu hình; các batch chưa chạy dùng provider mới, các batch xong giữ nguyên.
- **Versioning**: đổi code workflow khi còn job đang chạy phải dùng patching API của Temporal.

## 10. Kafka

Kafka chỉ mang event, tức những việc đã xảy ra, cho các consumer không nằm trên đường chính. Tắt Kafka thì sách vẫn dịch xong; chỉ thống kê chi phí, translation memory và audit đến muộn.

### 10.1 Cluster

- 3 broker chế độ KRaft, `replication.factor=3`, `min.insync.replicas=2`.
- Producer: `acks=all`, `enable.idempotence=true`.
- Heap mỗi broker khoảng 512MB; khi chỉ cần dịch có thể chạy 1 broker.
- Kafka UI (ví dụ Redpanda Console hoặc AKHQ) để xem topic, offset, lag.

### 10.2 Transactional outbox

Không code nào publish thẳng lên Kafka. Activity ghi dữ liệu nghiệp vụ và dòng `outbox` trong cùng một transaction Postgres. Một tiến trình relay đọc các dòng chưa publish (`SELECT … FOR UPDATE SKIP LOCKED`), gửi lên Kafka, rồi đánh dấu `published_at`.

Relay có thể gửi trùng nếu chết giữa "gửi" và "đánh dấu"; consumer phải chịu được điều đó. Giai đoạn sau có thể thay relay bằng Debezium đọc WAL (CDC) như một bài học riêng.

### 10.3 Topic

| Topic | Key | Partition | Event | Retention |
| --- | --- | --- | --- | --- |
| `book.document.events` | `document_id` | 3 | `DocumentUploaded`, `ExtractionCompleted`, `RenderCompleted`, `JobCompleted`, `JobFailed` | 30 ngày |
| `book.translation.events` | `document_id` | 3 | `BatchTranslated`, `TranslationEdited`, `GlossaryApproved` | 30 ngày |
| `inference.usage` | `job_id` | 6 | `InferenceCompleted` (provider, model, token, latency, chi phí ước tính) | 90 ngày |
| `*.dlq` | giữ nguyên | 1 | Event xử lý lỗi quá số lần retry | 30 ngày |

Gom theo aggregate để giữ thứ tự: mọi event của một cuốn sách nằm cùng partition. Tên event ở thì quá khứ; không có topic nào chứa command.

### 10.4 Envelope và schema

```json
{
  "event_id": "uuid",
  "event_type": "BatchTranslated",
  "schema_version": 1,
  "occurred_at": "2026-11-11T10:00:00Z",
  "aggregate_id": "doc_001",
  "correlation_id": "workflow-id",
  "payload": {"chapter_id": "ch_03", "block_ids": ["b_000123"], "cache_keys": ["…"]}
}
```

Schema định nghĩa bằng Pydantic trong `contracts/events`, xuất JSON Schema, có test kiểm tra tương thích ngược. Schema registry là hạng mục mở rộng.

### 10.5 Consumer

| Consumer group | Đọc topic | Làm gì |
| --- | --- | --- |
| `cost-meter` | `inference.usage` | Cộng dồn token và chi phí theo job, provider, ngày; xuất metric |
| `tm-indexer` | `book.translation.events` | Tính embedding cho đoạn đã duyệt hoặc đã sửa, ghi pgvector |
| `audit-log` | tất cả | Ghi nhật ký bất biến cho mọi thay đổi |
| `notifier` | `book.document.events` | Báo job xong hoặc lỗi (desktop notification, webhook) |

Mọi consumer: at-least-once, commit offset sau khi xử lý xong, chống trùng bằng bảng `processed_events`. Lỗi tạm thời retry trong consumer; quá 5 lần thì đẩy sang `.dlq` kèm lý do.

## 11. Redis

Redis giữ ba thứ: hạn mức gọi cloud API, luồng tiến độ realtime, và cache đọc nhiều. Mất toàn bộ dữ liệu Redis không làm mất kết quả dịch nào; job chỉ chạy chậm lại cho tới khi cache nóng lên.

### 11.1 Rate limit cloud API

Mỗi provider có hai bucket, RPM và TPM, khai báo trong config. Trước mỗi lần gọi, activity chạy một Lua script trừ token một cách atomic:

- Đủ token: trừ và gọi ngay.
- Thiếu token: script trả về số mili giây phải chờ; activity ngủ đúng chừng đó rồi thử lại.

Sau khi gọi xong, số token thực tế được điều chỉnh lại (ước tính trước, quyết toán sau). Lua bảo đảm nhiều worker đồng thời không vượt hạn mức.

| Key | Kiểu | TTL |
| --- | --- | --- |
| `rl:{provider}:rpm` | Hash (tokens, updated_at) | 2 phút |
| `rl:{provider}:tpm` | Hash (tokens, updated_at) | 2 phút |

### 11.2 Tiến độ realtime

Activity ghi sự kiện tiến độ vào Redis Stream `progress:{job_id}` (giới hạn `MAXLEN ~ 1000`). API đọc stream và đẩy xuống UI qua SSE. Khi UI kết nối lại, nó gửi ID cuối cùng đã nhận để đọc tiếp, không mất cập nhật.

Số liệu tổng (đã dịch bao nhiêu đoạn) luôn tính lại được từ Postgres. Stream chỉ phục vụ hiển thị.

### 11.3 Cache

| Key | Nội dung | TTL | Xóa khi |
| --- | --- | --- | --- |
| `glossary:{id}:{version}` | Glossary đã duyệt | Không hết hạn | Không cần: key có version |
| `ctx:{chapter_id}` | Tóm tắt chương | 7 ngày | Tóm tắt được sinh lại |
| `doc:{id}:summary` | Thông tin hiển thị trang tài liệu | 10 phút | Event `ExtractionCompleted` |

Không dùng Redis làm distributed lock: Temporal đã bảo đảm mỗi workflow ID chỉ chạy một instance.

## 12. PDF rendering

Renderer biến `render.ir.json` thành một tài liệu dàn trang bằng engine có sẵn, thay vì tự đo chữ và chia trang. Hai ứng viên được prototype trên cùng bộ fixture rồi chọn một, ghi thành ADR.

| Tiêu chí | HTML + CSS Paged Media (WeasyPrint) | Typst |
| --- | --- | --- |
| Footnote cuối trang | Có (`float: footnote`) | Có, sẵn |
| Widow/orphan, giữ heading với đoạn sau | Có qua CSS | Có |
| Font tiếng Việt, shaping | Qua HarfBuzz | Qua thư viện shaping riêng |
| Mục lục, header/footer, số trang | CSS `@page`, `target-counter` | Sẵn |
| Học thêm | CSS quen thuộc | Ngôn ngữ mới |
| Tốc độ với sách 300 trang | Cần đo | Cần đo |

### 12.1 Quy tắc dàn trang

- Font mặc định Noto Serif cho thân, Noto Sans cho heading, Noto Sans Mono cho code; kiểm tra license nhúng.
- Tiếng Việt không cần gạch nối từ; ngắt dòng giữa các âm tiết.
- Ba profile: `compact`, `balanced`, `comfortable`, khác nhau ở cỡ chữ, giãn dòng và lề.
- Ảnh giữ cùng caption; bảng quá rộng thì thu nhỏ hoặc xoay trang ngang.

### 12.2 QA sau render

Tự động kiểm tra: glyph thiếu (so tập ký tự trong IR với font), trang trống, tràn lề, số đoạn trong PDF bằng số đoạn trong IR, heading đứng cuối trang. Kết quả ghi vào `renders.qa_report` và hiển thị trong UI.

## 13. Observability

Một trace đi xuyên từ request upload qua workflow, activity, lời gọi model tới event Kafka, nhờ `correlation_id` và OpenTelemetry. Metrics vào Prometheus, log vào Loki, trace vào Tempo, tất cả xem trên Grafana; cả cụm nằm trong profile `observability`.

### 13.1 Dashboard

| Dashboard | Metric chính |
| --- | --- |
| Pipeline | Job theo trạng thái, thời gian mỗi giai đoạn, số activity retry |
| Inference | Token/giây tổng, latency p50/p95 mỗi request, VRAM, request đang chạy, lỗi theo loại |
| Kafka | Consumer lag theo group, số message trong DLQ, outbox chưa publish và tuổi dòng cũ nhất |
| Redis | Thời gian chờ do rate limit, hit rate cache |
| Chi phí | Token và chi phí ước tính theo provider, theo job (từ consumer `cost-meter`) |
| Hệ thống | CPU, RAM trong WSL2, GPU utilization |

### 13.2 Cảnh báo

- Outbox có dòng chưa publish quá 5 phút.
- DLQ có message mới.
- Consumer lag tăng liên tục 10 phút.
- Tỷ lệ `InvalidOutput` trên 10% trong một job.

### 13.3 Log

Log dạng JSON, luôn có `correlation_id`, `job_id`, `workflow_id`. Không ghi API key, không ghi toàn văn đoạn sách; chỉ ghi ID và độ dài.

## 14. Kiểm thử, failure drill và benchmark

Ba loại bằng chứng này là phần giá trị nhất khi đưa dự án vào CV: chúng cho thấy bạn hiểu hệ thống hỏng thế nào và đo được nó chạy ra sao.

### 14.1 Kiểm thử

- **Unit**: extraction trên fixture, validator placeholder, cache key, Lua rate limit.
- **Workflow**: Temporal test environment với time-skipping; activity giả lập lỗi để kiểm tra retry.
- **Integration**: Testcontainers cho Postgres, Redis, Kafka; kiểm tra outbox relay và consumer chống trùng.
- **End-to-end**: một chương mẫu 10 trang chạy qua toàn bộ pipeline với provider giả (trả bản dịch cố định) trong CI.

### 14.2 Failure drill

Mỗi drill có kịch bản, kết quả mong đợi và một bản ghi (log, ảnh dashboard) lưu trong `docs/drills/`.

| Drill | Cách làm | Kết quả mong đợi |
| --- | --- | --- |
| Worker GPU chết giữa chừng | `docker kill` worker khi đang dịch chương 5 | Heartbeat timeout, batch chạy lại, không có bản dịch trùng |
| Mất một broker Kafka | Tắt 1 trong 3 broker | Producer và consumer tiếp tục; partition chuyển leader |
| Mất hai broker | Tắt 2 trong 3 broker | Producer chặn ghi do `min.insync.replicas`; outbox dồn lại; bật lại thì tự xả hết |
| Kafka tắt hẳn 30 phút | Dừng cả cluster | Dịch vẫn chạy xong; event đến muộn, không mất |
| Redis mất dữ liệu | `FLUSHALL` | Rate limit tự khởi tạo lại; UI kết nối lại vẫn có tiến độ từ Postgres |
| Cloud API trả 429 liên tục | Provider giả trả 429 | Backoff, không vượt hạn mức, job không lỗi |
| Model trả JSON hỏng | Provider giả trả rác 20% | Retry, tách batch, tỷ lệ lỗi hiện trên dashboard |
| Postgres khởi động lại | Restart container | Activity retry; workflow không mất trạng thái |

### 14.3 Benchmark

- **Runtime**: cùng model, bản GGUF Q4 trên Ollama và AWQ 4-bit trên vLLM; cùng một chương; đồng thời 1, 4, 8, 16. Đo token/giây tổng, latency p95, VRAM, thời gian dịch xong chương.
- **Chất lượng**: 50 đoạn mẫu cho mỗi cặp ngôn ngữ nguồn và thể loại cần hỗ trợ, chấm tay theo thang 1–5 về độ đúng nghĩa và độ tự nhiên, so giữa các model và cloud.
- **Chi phí**: chi phí cloud ước tính cho một cuốn 300 trang theo từng provider.
- **Pipeline**: tổng thời gian end-to-end một cuốn, peak RAM trong WSL2.

Kết quả lưu thành ADR và biểu đồ trên Grafana.

## 15. Lộ trình

Giá trị cốt lõi (extract đúng, dịch đúng, render đẹp) được làm trước bằng script và CLI; hạ tầng phân tán vào sau, khi đã có thứ để điều phối. Không sang giai đoạn mới khi điều kiện qua của giai đoạn trước chưa đạt. Thời gian là ước tính, làm bán thời gian.

| Giai đoạn | Thời gian | Nội dung | Điều kiện qua |
| --- | --- | --- | --- |
| 1. Extraction | Tuần 1–2 | CLI PDF → `source.ir.json`, ảnh debug; bộ fixture, đo reading order và ghép đoạn | Fixture đạt ngưỡng đã đặt trước |
| 2. Dịch lõi | Tuần 3–4 | Provider `openai_compatible`, validator, cache key; dịch một chương bằng script | Một chương đủ đoạn, placeholder khớp |
| 3. Render | Tuần 5–6 | Prototype WeasyPrint và Typst, chọn một; QA glyph, trang trống, footnote | PDF chương mẫu không lỗi QA |
| 4. Temporal + Redis | Tuần 7–8 | Workflow, 3 task queue, rate limit, SSE; UI tối thiểu | Cả cuốn chạy xong, resume sau kill worker |
| 5. Kafka | Tuần 9–10 | Outbox relay, 3 broker, 4 consumer, DLQ; dashboard lag và outbox | 4 drill Kafka đạt kết quả mong đợi |
| 6. Hoàn thiện | Tuần 11–12 | Benchmark Ollama và vLLM, observability; drill còn lại, ADR, video demo | Definition of Done (mục 16) |

Từ giai đoạn 4, mỗi khi thêm một công nghệ thì viết ADR tương ứng và chạy drill của nó ngay, không dồn về cuối.

## 16. Definition of Done

Dự án xong khi một cuốn sách 300 trang đi từ PDF gốc tới PDF tiếng Việt mà không cần can thiệp tay trước bước duyệt cuối, và mọi mục dưới đây có bằng chứng lưu trong repo.

- [ ] `docker compose --profile full up` dựng toàn bộ hệ thống từ máy sạch, theo README.
- [ ] Dịch xong một cuốn 300 trang bằng vLLM và một cuốn bằng cloud API.
- [ ] Không đoạn nào bị thiếu: số đoạn dịch bằng số đoạn nguồn, placeholder khớp 100%.
- [ ] PDF đầu ra không có glyph thiếu, không trang trống, footnote đúng chỗ.
- [ ] Pause, resume, cancel, đổi provider giữa chừng và sửa toàn cục (chỉ dịch lại đoạn bị ảnh hưởng) hoạt động từ UI.
- [ ] Cả 8 failure drill ở mục 14.2 có bản ghi kết quả.
- [ ] Benchmark Ollama và vLLM có số liệu và biểu đồ.
- [ ] Dashboard Grafana cho pipeline, inference, Kafka và chi phí.
- [ ] Ít nhất 9 ADR trong `docs/adr/`.
- [ ] CI chạy unit, integration và end-to-end với provider giả.
- [ ] Video demo ngắn và README có sơ đồ kiến trúc.

## 17. Rủi ro và câu hỏi mở

Rủi ro lớn nhất không nằm ở hạ tầng mà ở extraction và chất lượng dịch của model 7–8B; hai thứ này cần được đo sớm nhất.

| Rủi ro | Ảnh hưởng | Giảm thiểu |
| --- | --- | --- |
| Reading order sai ở sách nhiều cột | Bản dịch đảo thứ tự | Layout model, ảnh debug, `confidence`, fixture nhiều cột |
| Layout model nhận diện kém với sách tiếng Trung, tiếng Nhật | Sai vùng, sai thứ tự đọc | Fixture có sách CJK; thử PP-DocLayout làm backend thay thế |
| Nhãn chữ trong hình lọt vào thân bài | Câu vô nghĩa trong bản dịch | Loại span nằm trong vùng hình; test riêng trên fixture nhiều sơ đồ |
| Model 7–8B dịch kém với văn chương | Sản phẩm không dùng được | Benchmark sớm ở giai đoạn 2; cloud làm phương án dự phòng |
| Model local yếu ở một số ngôn ngữ nguồn | Chất lượng không đều giữa các cuốn | Benchmark theo cặp ngôn ngữ; gợi ý cloud khi dưới ngưỡng |
| Ghép đoạn sai với hệ chữ không dùng dấu cách hoặc viết phải sang trái | Câu bị nối hoặc cắt sai | Quy tắc theo hệ chữ (mục 6.5), fixture riêng |
| Xưng hô không nhất quán trong sách văn học | Bản dịch đọc gượng | Bảng xưng hô theo khoảng chương, QA sau mỗi chương, sửa toàn cục |
| Tìm nhầm sách trên web | Book brief sai lệch toàn bộ | Định danh bằng ISBN; không chắc chắn thì bỏ qua nghiên cứu web |
| Nội dung web sai hoặc chứa prompt injection | Glossary, xưng hô sai; model bị điều khiển | Chỉ giữ field theo schema; văn bản sách thắng khi mâu thuẫn; test với trang độc hại |
| Sửa toàn cục ghi đè sửa tay | Mất công người dùng | Không ghi đè `translation_edits`; đánh dấu xung đột |
| Model làm mất placeholder | Mất định dạng, footnote | Validator, retry riêng đoạn |
| RAM WSL2 không đủ khi bật cả stack và vLLM | OOM, container bị kill | Compose profile, `mem_limit`, đo peak RAM |
| Ôm quá nhiều công nghệ cùng lúc | Dự án dừng giữa chừng | Lộ trình giữ sản phẩm chạy được sau mỗi giai đoạn |
| Phiên bản thư viện thay đổi (vLLM, Docling, MinIO, Temporal SDK) | Build hỏng | Pin version, lockfile, image tag cụ thể |

Các câu hỏi mở trước đây đã chốt: ngôn ngữ nguồn bất kỳ (mục 6.5, 7.6), thể loại do người dùng chọn (ADR-011, mục 7.6), UI bằng React (ADR-010).
