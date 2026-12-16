# Architecture Decision Records

ADR-001 đến ADR-016 lấy từ bảng quyết định kiến trúc trong `docs/AI_Book_Translator_Spec.md` (mục 2), cập nhật theo những gì đã thực sự quyết định và làm trong `docs/DECISIONS.md`. ADR-017 đến ADR-020 là quyết định kiến trúc ra đời sau spec.

Trạng thái "đã điều chỉnh" nghĩa là phần triển khai khác dòng ADR trong spec; nội dung ADR ghi cả lựa chọn gốc của spec và lựa chọn thực tế.

| # | Quyết định | Trạng thái | File |
| --- | --- | --- | --- |
| ADR-001 | Chạy hoàn toàn local bằng Docker Compose trong WSL2 | Chấp nhận | [ADR-001](ADR-001-chay-local-docker-compose-wsl2.md) |
| ADR-002 | Python cho toàn bộ backend | Chấp nhận | [ADR-002](ADR-002-python-cho-toan-bo-backend.md) |
| ADR-003 | Postgres là nguồn sự thật, IR JSON là snapshot bất biến trên S3 | Chấp nhận, đã điều chỉnh 10/12/2026 | [ADR-003](ADR-003-postgres-nguon-su-that-ir-snapshot.md) |
| ADR-004 | Temporal điều phối pipeline | Chấp nhận | [ADR-004](ADR-004-temporal-dieu-phoi-pipeline.md) |
| ADR-005 | Kafka chỉ dùng cho event fan-out, publish qua transactional outbox | Chấp nhận | [ADR-005](ADR-005-kafka-event-fanout-qua-outbox.md) |
| ADR-006 | Redis cho rate limit và luồng thông báo realtime | Chấp nhận, đã điều chỉnh 10/12/2026 | [ADR-006](ADR-006-redis-rate-limit-va-luong-thong-bao.md) |
| ADR-007 | Một provider `openai_compatible`; Ollama mặc định, vLLM tùy chọn, cloud cho sách dày | Chấp nhận, đã điều chỉnh 15/12/2026 | [ADR-007](ADR-007-provider-openai-compatible-ollama-vllm.md) |
| ADR-008 | Render bằng HTML + CSS Paged Media (WeasyPrint) | Chấp nhận, đã điều chỉnh 10/12/2026 | [ADR-008](ADR-008-render-html-css-paged-media-weasyprint.md) |
| ADR-009 | Không dùng RabbitMQ | Chấp nhận | [ADR-009](ADR-009-bo-rabbitmq.md) |
| ADR-010 | Web UI là SPA React (Vite), nhận cập nhật qua SSE | Chấp nhận | [ADR-010](ADR-010-web-ui-react-vite-sse.md) |
| ADR-011 | Prompt, glossary và QA tách theo thể loại | Chấp nhận | [ADR-011](ADR-011-prompt-glossary-qa-theo-the-loai.md) |
| ADR-012 | Nghiên cứu web (SearXNG) sinh book brief làm gợi ý | Chấp nhận | [ADR-012](ADR-012-nghien-cuu-web-searxng-book-brief.md) |
| ADR-013 | Glossary và xưng hô tự duyệt; duyệt ở cuối, sửa toàn cục qua đề xuất | Chấp nhận, đã điều chỉnh 15/12/2026 | [ADR-013](ADR-013-glossary-tu-duyet-duyet-cuoi.md) |
| ADR-014 | Extraction kết hợp Docling (Heron), PyMuPDF và OCR khi text layer hỏng | Chấp nhận | [ADR-014](ADR-014-extraction-docling-pymupdf-ocr.md) |
| ADR-015 | Chạy layout model Heron trên GPU | Chấp nhận, đã điều chỉnh 25/11/2026 | [ADR-015](ADR-015-layout-model-chay-tren-gpu.md) |
| ADR-016 | Chấp nhận giấy phép AGPL của PyMuPDF | Chấp nhận | [ADR-016](ADR-016-giay-phep-agpl-pymupdf.md) |
| ADR-017 | Nhận diện bảng bằng VLM local, đối chiếu với text layer | Chấp nhận | [ADR-017](ADR-017-nhan-dien-bang-bang-vlm-local.md) |
| ADR-018 | Cache bản dịch theo toàn bộ đầu vào prompt và translation memory trong Postgres (pgvector) | Chấp nhận | [ADR-018](ADR-018-cache-ban-dich-va-translation-memory.md) |
| ADR-019 | Quy trình sinh glossary: model đọc mẫu, tín hiệu định dạng, viết tắt, rà soát cả glossary | Chấp nhận | [ADR-019](ADR-019-quy-trinh-sinh-glossary.md) |
| ADR-020 | Dàn trang PDF kiểu sách in; công thức giữ dạng ảnh cắt từ PDF gốc | Chấp nhận | [ADR-020](ADR-020-dan-trang-pdf-kieu-sach-in.md) |
