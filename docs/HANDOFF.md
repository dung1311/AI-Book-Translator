# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (26/11/2026)

- **Xong và đã commit** (`a9811e3`, nhánh `feature/1.1-pdf-inspection`, chưa push):
  - Feature 1.1 Kiểm tra PDF: `abt-extract inspect`. Thiết kế: `docs/design/phase-1/01-pdf-inspection.md`.
  - Feature 1.1b Ảnh xem layout: `abt-extract layout`. Thiết kế: `docs/design/phase-1/02-layout-preview.md`.
- **Feature 1.2 Kiến trúc extractor: xong và đã commit.** Lệnh mới `abt-extract extract` ghi `source.ir.json`.
  - Thiết kế: `docs/design/phase-1/03-extractor-architecture.md`, mục 11 ghi kết quả chạy thử.
  - Quyết định: `docs/DECISIONS.md`, mục "Feature 1.2".
  - Tài liệu thiết kế của Feature 1.2 đã được người dùng commit trong `0cea4b2`.
- **Feature 1.3 Hậu xử lý thứ tự đọc: tạm dừng** theo yêu cầu người dùng, giữ thứ tự của Docling. Quyết định đã có và câu hỏi còn mở nằm trong `docs/DECISIONS.md`, mục "Feature 1.3". Lưu ý: vì thứ tự đọc sai ở trang 1 của bài YOLO, Docling cũng nối sai đoạn (`b_000019`, `b_000012`).
- **Feature 1.4 Cấu trúc bảng bằng VLM: xong và đã commit.** Thiết kế: `docs/design/phase-1/04-table-structure.md` (mục 11 ghi kết quả).
- **Feature 1.5 Chữ và định dạng trong vùng: xong và đã commit** trên nhánh `feature/1.5-text-in-regions` (chưa push, chưa merge). Thiết kế: `docs/design/phase-1/05-text-in-regions.md`.
- Đã thí nghiệm OCR thông thường (RapidOCR): `docs/benchmarks/2026-11-27-ocr-rapidocr.md`. PP-OCRv6 medium khớp 98.5–100% từ trên văn xuôi, khoảng 1 giây/trang GPU; không có định dạng, link, font.
- **Máy mới cần:**
  - `uv sync`;
  - tải model: `uv run docling-tools models download layout -o models/docling`;
  - Ollama đang chạy và đã có model: `ollama pull qwen3.5:9b` (bảng được nhận diện bằng VLM);
  - tự đặt PDF mẫu vào `data/`, ví dụ `data/1506.02640v5.pdf` (arXiv 1506.02640). Thư mục `data/` và `models/` bị gitignore.
- Nghiên cứu ONNX: `docs/benchmarks/2026-11-25-heron-onnx.md`. Tạm giữ torch.
- Spec không còn là ràng buộc cứng: khi người dùng quyết định khác spec thì sửa spec cho khớp.

## Câu hỏi mở

- Ý tưởng (chưa quyết): tách pipeline extraction cho sách kỹ thuật và sách văn học; xem `docs/FEATURES.md`, mục "Ý tưởng để sau".
- Gộp hay xóa package rỗng `abt_extraction/debug/` (trùng mục đích với `preview/`).
- Repo chưa có cấu hình ruff/pyright chung (đang chạy bằng `uvx` với tham số dòng lệnh).
- Chưa push hay mở PR cho nhánh `feature/1.1-pdf-inspection`. Feature 1.2 nên làm tiếp trên nhánh này hay tách nhánh mới?

## Việc tiếp theo

1. Feature kế tiếp đã chốt: "Công thức" (LaTeX bằng VLM).

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
