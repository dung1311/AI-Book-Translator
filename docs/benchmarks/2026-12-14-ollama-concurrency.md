# Ollama: dịch song song bao nhiêu request là tốt nhất (14/12/2026)

Câu hỏi: tăng `OLLAMA_NUM_PARALLEL` và số batch gửi cùng lúc có làm dịch nhanh hơn không?

## Cách đo

- Máy: RTX 3060 12 GB, `ollama/ollama:0.40.10`, model `qwen3.5:9b`, context 8192.
- Mỗi mức P: chạy một container Ollama riêng với `OLLAMA_NUM_PARALLEL=P`, rồi gửi max(8, 2P) request với đúng P request cùng lúc.
- Prompt là 10 batch dịch thật lấy từ sách Attention (system prompt, glossary, định dạng `@@ <id>`), lặp lại cho đủ số request.
- Mỗi request đều ra kết quả, không lỗi.
- Ghi lại: token ra/giây của cả máy, request/phút, latency p50/p95, VRAM tối đa, GPU utilisation trung bình.

## Kết quả

| P | Request | Token ra/giây | Request/phút | Latency p50 | Latency p95 | VRAM tối đa | GPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 8 | **44.4** | **3.91** | **15.6 s** | **16.4 s** | 7.9 GB | 85% |
| 2 | 8 | 44.4 | 3.89 | 31.7 s | 31.8 s | 8.4 GB | 84% |
| 4 | 8 | 38.9 | 3.42 | 65.0 s | 73.5 s | 8.9 GB | 87% |
| 8 | 16 | 38.3 | 3.36 | 143.0 s | 152.7 s | 8.8 GB | 85% |
| 16 | 32 | 36.5 | 3.17 | 290.6 s | 304.8 s | 9.0 GB | 84% |

## Nhận xét

- Chạy song song không tăng throughput: P=2 bằng P=1, còn từ P=4 trở lên giảm 12–18%.
- Latency tăng gần đúng tỉ lệ với P: các request chia nhau một lượng tính toán cố định. GPU đã bận khoảng 85% ngay từ P=1.
- Mỗi slot thêm tốn khoảng 0.25 GB VRAM cho KV cache.
- Latency cao hơn còn làm tăng nguy cơ timeout của từng batch, mà không đổi lại được gì.

## Quyết định

- `OLLAMA_NUM_PARALLEL=1` (trước đây là 2).
- `jobs.batch_concurrency.local: 1` (trước đây là 2). Cloud giữ 4, vì phía server cloud tự chia tải.
- vLLM chưa đo: máy chưa chạy profile vLLM. Với vLLM (continuous batching), kết quả có thể khác hẳn.
