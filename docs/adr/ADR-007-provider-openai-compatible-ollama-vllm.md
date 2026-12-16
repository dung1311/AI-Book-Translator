# ADR-007: Một provider `openai_compatible`; Ollama mặc định, vLLM tùy chọn, cloud cho sách dày

- Trạng thái: Chấp nhận, đã điều chỉnh 15/12/2026
- Ngày: 11/11/2026

## Bối cảnh

Dịch sách là batch, nhiều request độc lập. Cần chạy được model local (Ollama, vLLM) và cloud (API key của người dùng) mà không viết nhiều client. Spec chọn Ollama khi phát triển prompt, vLLM khi dịch cả cuốn, vì vLLM hợp với nhiều request đồng thời.

## Các phương án

- **Một provider `openai_compatible`; Ollama khi phát triển, vLLM khi dịch cả cuốn** (spec chọn).
- Chỉ Ollama (spec loại).
- Khi triển khai: API riêng `/api/chat` của Ollama (loại); đổi mặc định sang vLLM (loại, 15/12/2026).

## Quyết định

- Một client `OpenAICompatibleProvider` gọi `/v1/chat/completions` cho mọi runtime dịch (Ollama, vLLM, cloud). VLM đọc bảng (`/v1/chat/completions`, 26/11/2026) và embedding (`/v1/embeddings`) cũng dùng API tương thích OpenAI.
- **Ollama là runtime local mặc định**, `OLLAMA_NUM_PARALLEL=1` (14/12/2026; trước là 2).
- **vLLM là runtime tùy chọn** (15/12/2026; từ 16/12/2026 bật bằng `scripts/up.sh vllm` với `compose.vllm.yml`): `vllm/vllm-openai:v0.35.0`, `cyankiwi/Qwen3.5-9B-AWQ-4bit` pin revision, `--gpu-memory-utilization=0.8`, `--max-num-seqs=8`, tham số sinh chữ giống Ollama. Không đổi mặc định vì vLLM giữ 80% VRAM suốt thời gian chạy.
- Mức song song lưu theo hồ sơ runtime trong Cài đặt (`ollama: 1`, `vllm: 8`, cloud 16 batch theo `app.yaml`); nút "Đo mức song song" đo và gợi ý (15/12/2026).
- Cloud thực tế dùng qua OpenRouter, `reasoning_effort: none`; 429 được chờ theo `Retry-After` (12/12/2026).

So với spec: vLLM không thay Ollama khi dịch cả cuốn; sách dày được dịch bằng cloud (ví dụ Pro Git 501 trang, DDIA 613 trang).

## Hệ quả

- Đổi runtime chỉ là đổi `base_url` và model trong hồ sơ; lưu model local mới thì mọi sách profile local chuyển sang model đó (15/12/2026).
- Ollama vẫn chạy cạnh vLLM để phục vụ embedding và VLM đọc bảng (vLLM đọc ảnh không khởi động được trên 12 GB, xem ADR-017).

## Bằng chứng

- [Ollama concurrency](../benchmarks/2026-12-14-ollama-concurrency.md): P=1 và P=2 cùng 44,4 token/giây; P≥4 giảm 12–18%.
- [vLLM concurrency](../benchmarks/2026-12-15-vllm-concurrency.md): 200,2 token/giây ở P=8, gấp 4,5 lần Ollama; P=16 chỉ 215,3.
- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md): cloud, 16 request cùng lúc, tổng 5:34.
