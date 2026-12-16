# ADR-017: Nhận diện bảng bằng VLM local, đối chiếu với text layer

- Trạng thái: Chấp nhận
- Ngày: 26/11/2026

## Bối cảnh

Heron khoanh vùng bảng nhưng không cho cấu trúc hàng/cột. Bảng trong sách kỹ thuật có công thức trong ô, ô gộp, bảng không kẻ ô mà mỗi hàng là đoạn chữ dài. Docling mặc định dùng TableFormer. Spec ban đầu (ADR-014) không nói cách nhận cấu trúc bảng.

## Các phương án

- **VLM local `qwen3.5:9b` qua Ollama**: cắt vùng bảng thành ảnh, VLM trả HTML, chữ đối chiếu với text layer (chọn).
- TableFormer V1 `fast`/`accurate`: hỏng bảng có công thức.
- TableFormer V2: hỏng cả 3 bảng mẫu.
- Hỗ trợ cả TableFormer và VLM.
- `gemma4`: bịa chữ, chép lặp hàng.
- Khi triển khai (15/12/2026): vLLM đọc ảnh (không khởi động được trên 12 GB), Ollama 4 slot (không nhanh hơn), TensorRT-LLM.

## Quyết định

- Gọi VLM qua `/v1/chat/completions` (theo ADR-007), tắt thinking (`reasoning_effort: none`); prompt và ví dụ mẫu nằm trong `inspection.yaml`; `timeout_s` bắt buộc.
- HTML của VLM được phân tích thành cấu trúc ô trong IR (`table.rows`, mỗi ô có `text`, `header`, `row_span`, `col_span`); IR lên `1.1`.
- Đối chiếu chữ VLM với text layer bằng precision/recall trên multiset ký tự chữ/số, sau khi đổi LaTeX sang chữ bằng `pylatexenc`; ngưỡng khởi đầu 0,9.
- Không đạt ngưỡng: giữ kết quả VLM, ghi `table.verified: false` kèm hai tỷ lệ, hạ `confidence`, cảnh báo. HTML không hợp lệ: bảng rỗng, `verified: false`. Lỗi gọi API vẫn raise `TableRecognitionError`.
- Bảng được nhận dạng tuần tự qua Ollama; `OLLAMA_NUM_PARALLEL=1` (15/12/2026).

## Hệ quả

- Extraction cần Ollama đang chạy; VLM chậm hơn TableFormer khoảng 5–50 lần mỗi bảng.
- Nhận dạng bảng chiếm phần lớn thời gian trích xuất của sách nhiều bảng: 10 bảng DeepSeek-V3 mất 159,5 giây trên tổng 189 giây trích xuất; bảng dài nhất 49 giây (15/12/2026).
- Lỗi bịa chữ của VLM được đánh dấu thay vì bị che.

## Bằng chứng

- [Cấu trúc bảng: TableFormer so với VLM](../benchmarks/2026-11-26-table-structure.md): `qwen3.5:9b` là cấu hình duy nhất đúng cả 3 bảng; tắt thinking 8,1–8,6 giây mỗi bảng; bảng VOC 2012 thiếu khoảng 8 hàng (recall 0,76) được đánh dấu đúng `verified: false`.
- [Thiết kế cấu trúc bảng](../design/phase-1/04-table-structure.md).
- [DECISIONS.md](../DECISIONS.md), mục "Chuẩn bị song song, mức song song theo hồ sơ, công cụ đo" (thử vLLM đọc ảnh và Ollama 4 slot: 157,5 so với 159,5 giây).
