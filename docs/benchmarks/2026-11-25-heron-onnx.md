# Heron: torch so với ONNX (25/11/2026)

Câu hỏi: có thể chạy layout model Heron bằng ONNX để bỏ phụ thuộc torch (khoảng 6 GB) không?

Môi trường: WSL2, RTX 3060 12GB, 12 nhân CPU, Python 3.12, `docling-slim 2.152.0`, `onnxruntime-gpu 1.32.0`. File đo: `data/1506.02640v5.pdf` (10 trang). Pipeline: chỉ parse và layout (`do_ocr=False`, `do_table_structure=False`).

## Không cần tự export

Docling đã phát hành bản ONNX chính thức `docling-project/docling-layout-heron-onnx`, và preset `layout_heron_default` khai báo sẵn nó làm `engine_overrides` cho `ONNXRUNTIME`. Lệnh `docling-tools models download layout` đã tải bản này vào `models/docling/docling-project--docling-layout-heron-onnx/model.onnx`.

## Độ chính xác

Engine ONNX (CPU) so với engine transformers (torch, GPU), cùng `score_threshold=0.3`:

- Khớp 184/184 vùng (IoU ≥ 0.9). IoU trung bình 1.0000, nhỏ nhất 0.9998.
- Không có nhãn nào khác nhau. Độ tin cậy chênh tối đa 0.002.

## Kích thước và tốc độ

Thời gian "ấm" là lần convert thứ hai trong cùng process, không tính thời gian nạp model.

| Cấu hình | Dung lượng venv | 10 trang (ấm) |
| --- | --- | --- |
| `docling` (torch + CUDA), đang dùng | 6.0 GB | 0.8 giây (GPU), 8.1 giây (CPU) |
| `docling-slim[format-pdf,convert-core,models-onnxruntime]` + `transformers` + `onnxruntime-gpu[cuda,cudnn]` | 2.8 GB | 0.7 giây (GPU) |
| Như trên, không cài thư viện CUDA | 0.8 GB | 5.6 giây (CPU) |

## Rào cản trong Docling 2.152

Chưa dùng được ONNX mà không có torch qua `DocumentConverter` tiêu chuẩn:

1. `StandardPdfPipeline._init_models` luôn nạp plugin bảng biểu. Plugin `table_structure_model_granite_vision.py` import `torch` ở đầu file, kể cả khi `do_table_structure=False`.
2. `OnnxRuntimeObjectDetectionEngine._resolve_providers` gọi `decide_device`, và hàm này import `torch` khi `providers == ["CPUExecutionProvider"]`.
3. Engine ONNX cần `transformers` để tiền xử lý ảnh (`preprocessor_config.json`). `transformers` không kéo theo torch.
4. Để chạy trên GPU, ONNX Runtime cần CUDA và cuDNN cài qua pip (`onnxruntime-gpu[cuda,cudnn]`, khoảng 2.1 GB), và phải gọi `onnxruntime.preload_dlls()` trước khi tạo session.
5. `providers` là danh sách thử theo thứ tự. Nếu áp dụng, phải kiểm tra `session.get_providers()` để tránh ONNX Runtime ngầm chạy trên CPU.

Kết quả đo ở trên có được là nhờ thay stage bảng biểu bằng một stage rỗng và liệt kê provider hai lần. Hai thủ thuật này chỉ dùng trong thử nghiệm, không đưa vào code dự án.
