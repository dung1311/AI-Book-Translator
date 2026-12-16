# ADR-018: Cache bản dịch theo toàn bộ đầu vào prompt và translation memory trong Postgres (pgvector)

- Trạng thái: Chấp nhận
- Ngày: 10/12/2026 (cache Postgres), 11/12/2026 (memory trong prompt)

## Bối cảnh

Workflow phải resume, retry, đổi model, sửa glossary mà không gọi model lại cho đoạn không đổi. Spec mục 7.4 định nghĩa `cache_key = sha256(source_text, source_lang, target_lang, model, prompt_version, glossary_version, address_version, context_hash)`. Bản sửa tay của người dùng cần được dùng lại cho đoạn tương tự, kể cả ở sách khác.

## Các phương án

- Cache: **bảng Postgres `translations`** (chọn, 10/12/2026); file JSONL cạnh IR (bản dùng thử, đã bỏ); file trên S3; Redis; SQLite; không cache.
- Memory: **chỉ nhúng đoạn sửa tay, tra theo batch chưa cache, chéo sách cùng ngôn ngữ nguồn** (chọn); nhúng mọi đoạn đã dịch; model embedding cloud; chỉ trong một sách; tự chép bản đã duyệt khi trùng hệt.
- Khóa cache có chứa bản tham khảo của memory (loại: memory đổi là mất cache cả sách).

## Quyết định

- Khóa cache là SHA-256 của đúng những gì gửi model cho đoạn đó: chữ nguồn, system prompt (gồm ngôn ngữ, prompt thể loại, `prompt_version`, hiện là `app-2`), user template, model, context, các dòng glossary và khối ghi chú (tóm tắt, văn phong, xưng hô) liên quan đến đoạn (`abt_translation/cache`).
- Ghi bằng `INSERT … ON CONFLICT DO NOTHING`; chỉ ghi bản dịch đã qua kiểm tra. Cache dùng chung mọi sách và worker.
- Translation memory: sửa tay sinh `TranslationEdited` → Kafka → `tm-indexer` nhúng bằng `qwen3-embedding:0.6b` (1024 chiều) qua Ollama, lưu pgvector với chỉ mục HNSW cosine.
- Khi dịch batch chưa có cache: nhúng đoạn, lấy `top_k` 2 mục mỗi đoạn trong `max_distance` 0,35, tối đa `max_references` 4 bản cho cả batch, đưa vào khối ghi chú (`app.yaml` → `kafka.memory`). Bản tham khảo không vào khóa cache.
- Lỗi embedding làm activity lỗi và thử lại, không bỏ qua memory (11/12/2026).

So với spec: không có `glossary_version`/`address_version` chung; đổi một thuật ngữ chỉ làm mất cache của đoạn có thuật ngữ đó. Spec mục 8 đặt embedding trên CPU; thực tế embedding chạy trong container Ollama có GPU.

## Hệ quả

- Chạy lại chỉ gọi model cho đoạn chưa có cache (bản thử: 146/147 item từ cache).
- Đổi prompt phải tăng `prompt_version` hoặc đổi chữ prompt; cache cũ không dùng lại.
- Memory chỉ có dữ liệu khi người dùng sửa tay; tắt Kafka thì memory cập nhật muộn.

## Bằng chứng

- [Thiết kế translation memory](../design/phase-5/02-translation-memory.md).
- [Dịch thử 5 cuốn](../benchmarks/2026-12-10-trial-translation.md), mục cache khi chạy lại.
- [vLLM concurrency](../benchmarks/2026-12-15-vllm-concurrency.md): VRAM đo có tính Ollama đang giữ model embedding.
