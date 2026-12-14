# vLLM so với Ollama khi dịch song song (15/12/2026)

Câu hỏi: trên cùng GPU, vLLM (continuous batching) có dịch nhanh hơn Ollama không, và nên gửi bao nhiêu batch cùng lúc?

## Cách đo

- Máy: RTX 3060 12 GB (WSL2, driver 616.92).
- vLLM `vllm/vllm-openai:v0.35.0`, model `cyankiwi/Qwen3.5-9B-AWQ-4bit` (revision `e4d2d39`, 4-bit, khoảng 9 GB trên đĩa, 7.5 GiB VRAM sau khi nạp).
  - Cờ: `--max-model-len=8192 --gpu-memory-utilization=0.8 --max-num-seqs=8 --language-model-only --enable-prefix-caching`.
  - Thinking tắt bằng `--default-chat-template-kwargs`.
- Ở mức `--gpu-memory-utilization=0.7`, vLLM không khởi động được: KV cache chỉ còn 0.03 GiB. Mức 0.8 cho KV cache 1.7 GiB, tức 21 504 token, đủ khoảng 2.6 request dài tối đa 8192 token cùng lúc. Batch dịch thật ngắn hơn nhiều nên 8 request vẫn chạy song song.
- Prompt, client và cách đếm giống hệt benchmark Ollama (`2026-12-14-ollama-concurrency.md`):
  - 10 batch dịch thật lấy từ sách Attention;
  - max(8, 2P) request, P request cùng lúc.

## Kết quả

| P | Request | Token ra/giây | Request/phút | Latency p50 | Latency p95 | VRAM tối đa | GPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 8 | 44.7 | 3.80 | 16.2 s | 18.1 s | 10.4 GB | 98% |
| 2 | 8 | 80.1 | 6.79 | 17.3 s | 18.7 s | 10.5 GB | 97% |
| 4 | 8 | 137.2 | 11.65 | 18.8 s | 19.9 s | 10.6 GB | 95% |
| 8 | 16 | **200.2** | **16.80** | 24.8 s | 30.3 s | 10.7 GB | 97% |
| 16 | 32 | 215.3 | 18.10 | 45.8 s | 56.0 s | 10.7 GB | 98% |

VRAM ở đây tính cả Ollama đang giữ model embedding cho translation memory.

So với Ollama (`qwen3.5:9b`, mức tốt nhất là P=1): 44.4 token/giây, 3.91 request/phút.

## Nhận xét

- Khi chạy 1 request, hai runtime nhanh như nhau (khoảng 44 token/giây).
- vLLM tăng throughput gần tuyến tính tới P=4, và gấp 4.5 lần Ollama ở P=8. Latency mỗi request chỉ tăng từ 16 s lên 25 s.
- P=16 không hơn P=8 bao nhiêu, vì `--max-num-seqs=8` khiến 8 request còn lại phải xếp hàng.
- Dịch cả cuốn truyện ngắn thử (147 đoạn, 2 chương) qua toàn bộ pipeline: 152–160 giây.

## Chất lượng

Phát hiện khi dịch thử cả cuốn:

1. **Lặp chữ tới giới hạn 3072 token.** Có 2 batch bị dừng vì chạm giới hạn đầu ra.
   - Nguyên nhân: `generation_config.json` của bản AWQ không có tham số sinh chữ, nên vLLM dùng mặc định trung tính. Ollama thì áp tham số của model.
   - Sửa: thêm `--override-generation-config={"presence_penalty": 1.5, "top_k": 20, "top_p": 0.95}`, đúng với tham số của Ollama.
   - Sau khi sửa: không còn batch nào chạm giới hạn, throughput ở P=8 vẫn 197 token/giây.
2. **Tiêu đề viết hoa toàn bộ bị dịch sai nghĩa.** Ví dụ "HILLS LIKE WHITE ELEPHANTS" thành "NGÃ SẮT GIỐNG VÔNG TRẮNG".
   - Ollama cũng mắc lỗi này: ra "HƯNG TƯỢNG", và làm rơi thẻ ở 2/3 lần.
   - Khi gửi cùng câu ở dạng chữ thường, bản AWQ dịch đúng nghĩa 3/3 lần và giữ thẻ.
   - Sửa trong pipeline (áp cho mọi runtime): đoạn văn hoặc cặp `<mN>` viết hoa toàn bộ, có từ `batching.min_capital_words` (2) từ trở lên, được gửi dưới dạng chỉ viết hoa chữ cái đầu mỗi từ. Bản dịch của đúng phần đó được viết hoa lại.
   - Từ viết tắt đơn lẻ (BERT, GPT) giữ nguyên.
3. **Model đổi `<m1>…</m1>` thành `<fn1>…</fn1>`.** Thẻ `fn` chỉ dùng ở dạng tự đóng, nên đây là thẻ lạ.
   - Sửa: nếu bản dịch thiếu đúng một cặp `<mN>` và thừa đúng một cặp thẻ khác tên, đổi tên cặp thừa về `mN`, rồi chỉ nhận khi kiểm tra thẻ đạt (`restore_pair_name`).

## Quyết định

- Thêm service `vllm` (profile `gpu-vllm`). Model được pin theo revision và tải bằng `scripts/download-vllm-model.sh`.
- `jobs.batch_concurrency` tách theo runtime: `{ollama: 1, vllm: 8, cloud: 4}`. Job lấy giá trị của runtime local đang chọn khi job bắt đầu.
- Ollama vẫn chạy cùng vLLM để phục vụ embedding (`qwen3-embedding:0.6b`). Model dịch của Ollama không được nạp khi runtime là vLLM.
- Mặc định vẫn là Ollama, vì vLLM giữ 80% VRAM suốt thời gian chạy. Bật vLLM theo các bước trong README.
