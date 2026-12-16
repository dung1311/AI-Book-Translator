# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (15/12/2026)

Người dùng yêu cầu bỏ quy trình duyệt của `AGENTS.md` và "build production luôn"; AI tự quyết, ghi quyết định vào `docs/DECISIONS.md`.

- **15/12/2026 (tối):**
  - Bước chuẩn bị gửi request song song; mức song song local và cloud sửa ở Cài đặt, có nút "Đo mức song song".
  - Worker dùng chung bản sách đã đọc và kết quả chia batch, lọc glossary trước bằng so chuỗi (16 batch song song từ 69–90 giây xuống 7,9 giây); `worker-io` 1 536 MB.
  - Glossary từ tín hiệu định dạng và khớp số nhiều (`docs/design/phase-2/03-formatting-term-signals.md`).
  - Designing Data-Intensive Applications (613 trang, cloud): lượt mới 6 phút, 0 lỗi (lượt đầu của người dùng mất 46 phút vì lỗi hiệu năng đã sửa).
  - PDF giống sách in: không lặp dấu đầu dòng, footer chẵn/lẻ, nhận diện Chapter dưới Part (sách cũ cần "Trích xuất lại từ PDF…" để có chương mới).
  - Đọc bảng bằng vLLM không đủ VRAM trên RTX 3060 12 GB; việc tăng tốc đọc bảng đang tạm gác theo người dùng.
- **15/12/2026 (chiều):**
  - Glossary tự sinh xếp theo số chương có thuật ngữ; không loại thuật ngữ chỉ ở một chương.
  - OCR theo vùng cho block có vài ký tự hỏng (ví dụ chỉ tiêu đề in đậm dùng font hỏng).
  - CJK: không chèn khoảng trắng giữa chữ Hán/Kana khi nối dòng; chuẩn hóa chữ Hán tương thích; tỷ lệ độ dài theo ngôn ngữ; bản dịch còn chữ Hán/chữ nguồn được dịch lại rồi gắn cờ; quy tắc tên riêng (Hán-Việt, Hepburn…).
  - RTL: thêm tiếng Ả Rập, Hebrew; cột đọc từ phải sang trái; sửa dấu câu đầu dòng. Chưa làm chữ dọc.
  - Bộ PDF mẫu có đáp án và lệnh chấm điểm (`scripts/evaluate-extraction.sh`); sửa 8 lỗi trích xuất tìm ra (đoạn chỉ thụt đầu dòng bị gộp, gạch nối U+2010, số danh sách cuối câu, số trang lọt, "Part I"…), xem `docs/benchmarks/2026-12-15-extraction-fixtures.md`. Người dùng ít dùng bản scan, công thức giữ dạng ảnh.
  - Xưng hô theo chương (`from_chapter`, migration 0005) và bước kiểm tra xưng hô sau khi dịch (activity `check_address`, patch `address-check`, cấu hình `address_check` trong app.yaml; mặc định chỉ chạy với hồ sơ cloud, cần đo lại khi có API key).
  - Sửa toàn cục có duyệt: đổi thuật ngữ có dịch lại tạo đề xuất (`revision_proposals`, migration 0006, activity `propose_revision`); trang duyệt có nút "Đề xuất (N)" với diff theo từ.
- **15/12/2026:**
  - vLLM: service `vllm` trong `compose.vllm.yml`, bật bằng `scripts/up.sh vllm`; benchmark gấp 4.5 lần Ollama, `batch_concurrency` theo runtime, đổi runtime thì sách local đổi model theo. Đang chạy chế độ Ollama; model vLLM đã tải ở `models/huggingface`.
  - Màn duyệt: khung bên phải có tab Thuật ngữ, Xưng hô, Văn phong.
  - Tách batch trước khi gửi khi ước lượng prompt + trả lời vượt context window.
  - Trang có lớp chữ hỏng (lỗi mã hóa font) được làm phẳng thành ảnh rồi OCR.
  - Tiêu đề viết hoa toàn bộ dịch qua dạng chữ thường; sửa tên cặp thẻ bị model đổi; bản dịch mất định dạng giờ được ghi cache (trước đó bị tính là lỗi khi dịch cả cuốn).
  - Chia chương: nhận diện chương/mục từ outline PDF hoặc số đánh mục; PDF có `h1`/`h2`/`h3`, mục lục phân cấp, chương dài sang trang mới; dịch theo chương, thư viện hiện "Chương i/n", `continue-as-new` ở ranh giới chương.
  - "Trích xuất lại từ PDF…": trích xuất lại sách cũ, chuyển bản sửa tay sang block mới cùng nội dung.
  - Nối `list_item` qua trang; cảnh báo sai ngôn ngữ nguồn; nhận bản dịch chỉ mất thẻ định dạng (gắn cờ xem lại).
- **14/12/2026:**
  - OCR cho sách scan (RapidOCR PP-OCRv6, cần `models/rapidocr`).
  - Ollama chạy 1 request một lúc, theo benchmark `docs/benchmarks/2026-12-14-ollama-concurrency.md`.
  - Cờ "còn sót chữ chưa dịch".
  - Hỏi xác nhận trước khi dịch lại đoạn đã sửa tay; khôi phục bản cũ từ Lịch sử.
  - Header trang PDF và QA "tiêu đề sát cuối trang".
- **13/12/2026:**
  - LaTeX trong bảng.
  - Footnote ở cuối trang và mục lục có số trang trong PDF.
  - QA tràn lề.
  - Drill model trả rác, HTTP 429 và Kafka tắt lâu.

- **Thứ tự đọc theo cột** (XY-cut) cho sách nhiều cột (12/12/2026). Sách đã thêm trước một cải tiến trích xuất (thứ tự đọc, nối mục danh sách, OCR, chia chương) dùng "Trích xuất lại từ PDF…" ở menu sách để áp dụng.
- **CI** trên GitHub Actions (12/12/2026).
- Drill đạt: Postgres khởi động lại, Redis mất dữ liệu (`docs/drills/2026-12-12-postgres-redis.md`).
- Drill đạt sau khi sửa: model trả output hỏng, cloud API trả 429 liên tục (`docs/drills/2026-12-12-model-output-and-429.md`).
- **Kênh cảnh báo và dashboard Hệ thống**: cảnh báo Grafana → `POST /api/alerts` → toast trên web; dashboard GPU, Redis, rate limit (11/12/2026).
- **Translation memory trong prompt** (`docs/design/phase-5/02-translation-memory.md`) và **hình nằm cạnh nhau** trong PDF và màn duyệt (11/12/2026).
- **Feature 6.1 — observability** (`docs/design/phase-6/01-observability.md`): OpenTelemetry trace xuyên API → Temporal → worker → model → Kafka → consumer; Grafana http://127.0.0.1:3000 (profile `observability`, container `grafana/otel-lgtm`) với 4 dashboard và 5 cảnh báo; log JSON; `/api/health`, `/api/ready`.
- **Feature 2.2 — chuẩn bị bản dịch** (`docs/design/phase-2/02-book-preparation.md`): bước `prepare` giữa trích xuất và dịch; SearXNG tra cứu web (cache `book_briefs`), tóm tắt + nhân vật, thuật ngữ tự sinh, bảng xưng hô và văn phong cho sách văn học; trang "Ghi chú dịch" 4 tab; tùy chọn "Tra cứu web" và "Duyệt thuật ngữ trước khi dịch". Đã chạy thật với *Dr Jekyll and Mr Hyde*.
- **Feature 5.1 — Kafka** (`docs/design/phase-5/01-kafka-events.md`): outbox cùng transaction, relay, 3 node KRaft, 4 consumer (`audit-log`, `cost-meter`, `tm-indexer`, `notifier`), DLQ, Kafka UI, thẻ "Mức sử dụng model" ở Cài đặt, toast khi sách dịch xong. Drill đạt 4/4: `docs/drills/2026-12-10-kafka.md`.
- **Feature 4.2 — backend phân tán** (`docs/design/phase-4/02-distributed-backend.md`): Postgres, S3 (SeaweedFS), Temporal, Redis, worker `cpu`/`gpu`/`io`, Ollama trong container.
- Feature 4.1, 2.1, 3.1, 1.x: đã merge (1.3 tạm dừng).
- **Máy mới cần:** Docker có NVIDIA runtime; `cp .env.example .env` và điền secret + `KAFKA_CLUSTER_ID`; model layout trong `models/docling`; model OCR trong `models/rapidocr` (`scripts/download-ocr-models.sh`); Ollama có `qwen3.5:9b` và `qwen3-embedding:0.6b` ở `OLLAMA_MODELS_DIR`; `GRAFANA_ADMIN_PASSWORD` trong `.env`.

- Cloud qua OpenRouter (`deepseek/deepseek-v4.1-flash-1214`, reasoning tắt): DeepSeek-V3 Technical Report 53 trang dịch hết khoảng 6 phút (trích xuất 3:18, chuẩn bị 1:06, dịch 1:06, dựng PDF 0:33), 348 đoạn, 1 lỗi (mục lục dài vượt giới hạn token, dịch lại được), 3 cờ review; hai lượt cloud hôm 15/12 tốn tổng 309k token vào, 121k ra, khoảng 0,03 USD. Mục References giữ nguyên tiếng Anh.

- 15/12/2026 (chiều): trích xuất theo lô 20 trang có resume; bỏ mục lục gốc (block `toc`); figure raster dùng ảnh gốc; giới hạn cloud sửa ở Cài đặt; trang Hệ thống (dịch vụ, Grafana nhúng, lưu trữ). Benchmark 300 trang bỏ theo yêu cầu người dùng; lượt cũ trích xuất cả cuốn 315 trang làm WSL 15 GB hết RAM. Grafana (`lgtm`, khoảng 1 GB) đang bật lại để dùng trang Hệ thống. Người dùng đã áp dụng `.wslconfig` 24 GB RAM + 8 GB swap (WSL thấy 23 GiB); giới hạn RAM container đã nâng: worker-cpu 10g, worker-io 3g, worker-gpu 2g, api 2g, lgtm 3g.

## Câu hỏi mở

- Duyệt các quyết định AI tự chọn ở Feature 4.1, 4.2, 2.2, 5.1, 6.1 (DECISIONS).
- Chất lượng chuẩn bị với `qwen3.5:9b`: tên nhân vật cùng họ có thể bị gộp (ví dụ "Bennet"), một số cặp xưng hô quan trọng có thể thiếu; người dùng sửa được ở trang Ghi chú dịch. Model lớn hơn hoặc cloud sẽ tốt hơn.
- CI (`.github/workflows/ci.yml`): ruff, pyright, schema event, dashboard, build web, `docker compose config`; cấu hình ruff/pyright chung ở `pyproject.toml` gốc. Chưa có test tự động (AGENTS.md: chỉ viết test khi người dùng yêu cầu).

## Việc tiếp theo

1. Xong 16/12/2026: viết tắt định nghĩa trong sách thành ứng viên glossary; test tự động (`uv run pytest`, unit trong `packages/*/tests`, integration với provider giả trong `tests/integration`, chạy trong CI); ADR-001 đến ADR-020 trong `docs/adr/`. Tăng tốc đọc bảng đã thử ba cách, không cách nào tốt hơn (model 4B hỏng 2/10 bảng; chạy chồng với layout không nhanh hơn vì dùng chung GPU; rút gọn HTML không giảm token), giữ nguyên, xem DECISIONS. Còn lại: video demo (người dùng tự quay), test end-to-end qua Docker. Chạy hệ thống: `scripts/up.sh ollama` hoặc `scripts/up.sh vllm` (16/12/2026; profile `gpu-ollama`/`gpu-vllm` đã bỏ). Sau khi máy tắt đột ngột, Docker Desktop gắn lỗi các file bind mount: chạy lại với `--force-recreate` là hết. README viết lại (sơ đồ kiến trúc, pipeline, cài đặt); trang Hệ thống không nhúng Grafana nữa. Đã xong 15/12/2026 (tối): rà soát cả glossary, code inline giữ nguyên, khối code giữ xuống dòng, kiểm tra số bị mất cho sách kỹ thuật, ISBN, tuổi nhân vật, đo Pro Git 501 trang (`docs/benchmarks/2026-12-15-progit-500-pages.md`). Hai cuốn DDIA không còn trong thư viện (bị xoá trước khi WSL khởi động lại); thư viện có Qwen-SVG, Pro Git (bản đo gốc), Pro Git (bản mới). Người dùng chấp nhận công thức dạng ảnh (15/12/2026). Bản scan, chữ dọc, Hán-Việt, công thức LaTeX: chỉ làm khi người dùng yêu cầu. Nếu thay đổi trích xuất làm kết quả tệ đi so với bản trước, đề xuất quay về bản cũ (người dùng dặn 15/12/2026).
2. Người dùng dùng thử và duyệt quyết định.

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync --all-packages` ở thư mục gốc). Nếu cần conda: env `py312`.
- Docker: `docker compose up -d --build`; xem log `docker compose logs -f worker-cpu worker-gpu worker-io api outbox-relay`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
