# ADR-015: Chạy layout model Heron trên GPU

- Trạng thái: Chấp nhận, đã điều chỉnh 25/11/2026
- Ngày: 11/11/2026

## Bối cảnh

Heron (layout model của Docling) chạy được trên CPU hoặc GPU. GPU duy nhất (RTX 3060 12 GB) cũng phục vụ model dịch, VLM đọc bảng và embedding. Spec chọn chạy Heron trên CPU để không tranh VRAM với vLLM, PP-DocLayout làm phương án thay thế.

## Các phương án

- Chạy trên CPU, PP-DocLayout dự phòng (spec chọn).
- Chạy trên GPU song song với vLLM (spec loại).
- Khi triển khai (25/11/2026): tự chọn `auto` (loại, là dự phòng ngầm); chạy Heron bằng ONNX trên GPU qua pipeline tự viết, hoặc ONNX chỉ CPU (loại tạm thời).

## Quyết định

Ngày 25/11/2026, theo yêu cầu người dùng:

- Thiết bị là key bắt buộc `device` trong `inspection.yaml`; file mặc định để `cuda`. Chọn `cuda` mà không có GPU thì báo lỗi, không tự chuyển sang CPU.
- Trọng số tải trước bằng `docling-tools models download layout`, trỏ bằng `artifacts_path`; chạy offline.
- Giữ engine torch (transformers) cho Heron; xem lại ONNX khi Docling bỏ được import torch bắt buộc.
- 10/12/2026: `worker-cpu` được cấp GPU (`gpus: all`) vì Docling dùng CUDA; OCR (RapidOCR) cũng chạy `cuda`.
- PP-DocLayout chưa được thử; chỉ còn là phương án nếu Heron yếu với sách CJK.

## Hệ quả

- Extraction nhanh hơn khoảng 10 lần so với CPU trên mẫu 10 trang.
- Extraction và dịch dùng chung GPU. Extraction chạy trước khi dịch cùng một sách, nhưng hai sách khác nhau có thể chạy chồng lên nhau; chưa có số đo cho trường hợp chạy đồng thời với vLLM (giữ 80% VRAM).
- Hàng đợi `cpu` thực chất là hàng đợi của worker có GPU cho extraction và render; tên giữ nguyên.

## Bằng chứng

- [Heron torch so với ONNX](../benchmarks/2026-11-25-heron-onnx.md): 10 trang (ấm) 0,8 giây trên GPU, 8,1 giây trên CPU; ONNX CPU khớp 184/184 vùng nhưng chưa dùng được với `DocumentConverter` mà không có torch.
- [DECISIONS.md](../DECISIONS.md), mục "Feature 1.1 phiên bản 2".
