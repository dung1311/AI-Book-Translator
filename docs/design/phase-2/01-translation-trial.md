# Feature 2.1 — Dịch thử (bản dùng thử, chạy không cần Temporal)

Trạng thái: **Đã làm, chờ người dùng duyệt (10/12/2026).** Làm qua đêm theo yêu cầu "sáng mai có bản dùng thử", nên chưa qua phỏng vấn thiết kế. Mọi lựa chọn được ghi trong `docs/DECISIONS.md`, mục "Bản dùng thử end-to-end", kèm phương án bị loại, để người dùng duyệt lại.

Nguồn: `docs/FEATURES.md` → Giai đoạn 2 (Provider, Dịch, Validation, Script); spec mục 5.2, 7.2–7.6, 8.1.

## 1. Phạm vi

Lệnh `abt-translate <source.ir.json> --genre technical|literary -o <thư mục>`:
- đọc `source.ir.json` (IR `1.x`);
- dịch block `heading`, `paragraph`, `list_item`, `caption`, `footnote` và chữ trong ô bảng (`translate_types` trong YAML);
- ghi `render.ir.json` (schema mới `RenderDocument` `1.0`) và `translation-cache.jsonl` (cache để chạy tiếp).

Không thuộc phạm vi bản thử: glossary, bảng xưng hô, tóm tắt sách, nghiên cứu web, translation memory, Postgres, Temporal, phát hiện ngôn ngữ còn sót.

## 2. Provider

- `OpenAICompatibleProvider` (`providers/openai_compatible.py`), gọi `POST {base_url}/chat/completions` bằng `httpx`.
- Kết quả `CompletionResult(text, tokens_in, tokens_out, latency_ms, finish_reason)` theo spec 8.1.
- `finish_reason = length` → `OutputTruncatedError`. Lỗi mạng, HTTP, timeout, JSON sai → `ProviderError` (dừng lệnh; chạy lại sẽ dùng cache).
- Model mặc định `qwen3.5:9b`, thinking tắt (`reasoning_effort: none`).

## 3. Batch và prompt

- Item: mỗi block chữ không rỗng là một item (`id` = id block). Mỗi ô bảng có ít nhất một từ ≥ 2 chữ cái là một item (`id` = `<block>.r<R>c<C>`); ô chỉ có số/ký hiệu giữ nguyên.
- Gom item liền nhau tới `max_source_chars` ký tự hoặc `max_items` item.
- Context: chữ nguồn của `context_blocks` item trước batch, chỉ để tham khảo.
- System prompt theo thể loại (kỹ thuật/văn học) và user prompt nằm trong `config/translation.yaml`.
- Item được gửi và nhận ở dạng khối có đánh dấu: dòng `@@ <id>` rồi đến chữ (`item_marker` trong YAML). Chấp nhận một khối code fence bao ngoài; xuống dòng trong bản dịch được gộp thành dấu cách. (Lần chạy đầu dùng JSON `{"translations": [...]}` nhưng hỏng khi model viết `"` thẳng trong lời thoại.)

## 4. Kiểm tra và retry

| Kiểm tra | Khi sai |
| --- | --- |
| Đúng định dạng (không có chữ trước dòng id đầu, không có bản dịch rỗng), đủ id, không thừa, không trùng | Gửi lại cả batch, tối đa `max_attempts` lần; vẫn sai thì dịch từng item riêng |
| Bị cắt (`finish_reason = length`) hoặc prompt + đầu ra chạm `context_window` | Như trên |
| Placeholder: multiset thẻ giống hệt nguồn, thẻ `<mN>` cân bằng và lồng đúng | Dịch lại riêng item đó, tối đa `max_attempts` lần |
| Item vẫn sai sau mọi lần thử | Block có `status: failed`, `text: null`, `error` ghi lỗi cuối |
| Tỷ lệ độ dài ngoài `[0.5, 3.0]` (nguồn ≥ 40 ký tự), hoặc bản dịch giống hệt nguồn | Ghi vào `review` (cần xem lại), không retry |

## 5. Cache

- `cache_key = sha256(text, system prompt đầy đủ, user template, model, context)`. System prompt chứa ngôn ngữ, thể loại và quy tắc.
- Chỉ bản dịch đã qua kiểm tra mới được ghi, mỗi dòng JSON `{"key", "text"}`, ghi ngay sau mỗi item. Dòng hỏng → lỗi, không bỏ qua.

## 6. Render IR `1.0` (`abt_contracts/ir/translation.py`)

`RenderDocument(schema_version, source_schema_version, source, page_count, extractor, translation: TranslationInfo, blocks: list[RenderBlock])`. `RenderBlock` là `Block` cộng `translation: BlockTranslation(status translated|failed|skipped, text, cells, review, error)`.

## 7. Kết quả chạy thử

Xem `docs/benchmarks/2026-12-10-trial-translation.md`.
