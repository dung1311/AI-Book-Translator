# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (25/11/2026)

- **Xong và đã commit trên nhánh `feature/1.1-pdf-inspection`:**
  - Feature 1.1 Kiểm tra PDF, phiên bản 2 (Docling + Heron): `abt-extract inspect`. Thiết kế: `docs/design/phase-1/01-pdf-inspection.md`.
  - Feature 1.1b Ảnh xem layout: `abt-extract layout`. Thiết kế: `docs/design/phase-1/02-layout-preview.md`.
- **Máy mới cần:**
  - `uv sync`;
  - tải model: `uv run docling-tools models download layout -o models/docling`;
  - tự đặt PDF mẫu vào `data/`, ví dụ `data/1506.02640v5.pdf` (arXiv 1506.02640). Thư mục `data/` và `models/` bị gitignore.
- Nghiên cứu ONNX: `docs/benchmarks/2026-11-25-heron-onnx.md`. Tạm giữ torch.
- Yêu cầu hậu xử lý thứ tự đọc đã ghi vào feature "Bố cục" trong `docs/FEATURES.md`.

## Câu hỏi mở

- Gộp hay xóa package rỗng `abt_extraction/debug/` (trùng mục đích với `abt_extraction/preview/`).
- Repo chưa có cấu hình ruff/pyright chung (đang chạy bằng `uvx` với tham số dòng lệnh).
- Chưa có PR/merge nhánh `feature/1.1-pdf-inspection` vào `main`.

## Việc tiếp theo

1. Phỏng vấn thiết kế cho feature "Kiến trúc extractor" (`docs/FEATURES.md`, Giai đoạn 1).

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
