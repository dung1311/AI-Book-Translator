# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (10/12/2026, sau phiên làm qua đêm)

- **Đã có bản dùng thử end-to-end** trên nhánh `feature/2.1-translation-trial` (tách từ `feature/1.5-text-in-regions`; cả hai chưa push, chưa merge):
  - `scripts/translate-book.sh <pdf> <technical|literary> <thư mục>`: extract → dịch → render, ra `book.pdf`, `book.html`, `review.html`. Hướng dẫn trong `README.md`, mục "Dịch thử cả cuốn".
  - Feature 2.1 Dịch thử: `docs/design/phase-2/01-translation-trial.md`.
  - Feature 3.1 Render thử: `docs/design/phase-3/01-render-trial.md`.
  - Sửa extraction: Feature 1.5 bị mất dòng đầu đoạn trên PDF Word; gạch nối mềm; bản tối thiểu của "Ghép đoạn" (`docs/design/phase-1/06-paragraph-merge.md`).
  - Kết quả dịch thử 5 cuốn: `docs/benchmarks/2026-12-10-trial-translation.md`, file đầu ra trong `output/trial/<sách>/` (gitignore).
- **Tất cả quyết định của phiên qua đêm đều "chờ người dùng duyệt"**: `docs/DECISIONS.md`, mục "Bản dùng thử end-to-end". Có một fallback hiển thị cần xác nhận: block dịch lỗi được render bằng chữ gốc trong khung đỏ "Chưa dịch được".
- Trước đó: Feature 1.1, 1.1b, 1.2, 1.4 đã merge vào `main`; 1.5 trên nhánh riêng; 1.3 tạm dừng.
- **Máy mới cần:** `uv sync`; tải model layout (`uv run docling-tools models download layout -o models/docling`); Ollama có `qwen3.5:9b`; PDF mẫu đặt trong `data/` (sách thử tải về nằm ở `data/downloads/`).

## Câu hỏi mở

- Duyệt các quyết định của phiên qua đêm (DECISIONS, mục "Bản dùng thử end-to-end"), đặc biệt là fallback hiển thị block lỗi.
- Ollama đang chạy với `num_ctx` = 4096. Có muốn đặt `OLLAMA_CONTEXT_LENGTH` lớn hơn để gửi batch lớn hơn không?
- Chất lượng dịch của `qwen3.5:9b`: xưng hô chưa nhất quán, đôi khi dịch sai tiêu đề hoặc thành ngữ. Cần glossary, bảng xưng hô hoặc model lớn hơn/cloud.
- Ý tưởng (chưa quyết): tách pipeline extraction cho sách kỹ thuật và văn học (`docs/FEATURES.md`, mục "Ý tưởng để sau").
- Gộp hay xóa package rỗng `abt_extraction/debug/`.
- Repo chưa có cấu hình ruff/pyright chung.

## Việc tiếp theo

1. Người dùng xem kết quả trong `output/trial/*/book.pdf` và `review.html`, duyệt hoặc sửa các quyết định.
2. Feature đã chốt trước đó: "Công thức" (LaTeX bằng VLM), thay ảnh công thức cắt từ PDF.
3. Giai đoạn 2 đầy đủ: glossary, bảng xưng hô, tóm tắt chương.

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
