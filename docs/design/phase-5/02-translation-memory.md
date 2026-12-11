# Translation memory trong prompt dịch

Trạng thái: **Đã làm (11/12/2026).** AI tự quyết theo yêu cầu "làm tiếp phần còn lại". Quyết định: `docs/DECISIONS.md`, mục "Translation memory".

## 1. Mục tiêu

Bản dịch người dùng sửa tay được dùng lại: khi dịch một đoạn giống với đoạn đã được sửa (cùng sách hoặc sách khác có cùng ngôn ngữ nguồn), prompt gửi kèm bản đã duyệt để model theo cách dùng từ đó.

## 2. Luồng

```
sửa tay → TranslationEdited (kind manual) → Kafka → tm-indexer → translation_memory (pgvector, qwen3-embedding:0.6b)
dịch batch → các đoạn chưa có cache → embed → tìm láng giềng gần (cosine) → khối "Translations the user approved…" trong {notes}
```

- `abt_library/services/memory.py`: `EmbeddingClient` (dùng chung cho tm-indexer và lúc dịch) và `MemoryRetriever`.
- Chỉ dùng mục có cùng `source_lang` và cùng model embedding; bỏ mục của chính sách đang dịch nếu nguồn trùng hệt đoạn đang dịch (dịch lại một đoạn đã sửa thì không chép lại bản sửa).
- Mỗi đoạn lấy `top_k` mục có khoảng cách ≤ `max_distance`; cả batch gửi tối đa `max_references`, mỗi mục cắt ở `max_reference_chars`. Cấu hình: `app.yaml`, `kafka.memory`.
- Không có mục nào phù hợp ngôn ngữ thì không gọi embedding.
- Bản tham khảo không nằm trong khóa cache: cache cũ vẫn dùng được khi memory thay đổi.
- Lỗi embedding (model thiếu, Ollama lỗi) là `ProviderError`: activity thử lại rồi báo lỗi, không bỏ qua im lặng.

## 3. Theo dõi

Metric `abt_translation_memory_references_total` (số bản tham khảo đã gửi).

## 4. Đã kiểm

Sửa tay khối `b_000007` của "Attention copy", dịch lại cùng khối ở "attention": prompt có 1 bản tham khảo, bản dịch mới theo đúng cách diễn đạt đã sửa.
