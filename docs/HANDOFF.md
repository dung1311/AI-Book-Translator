# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (16/11/2026)

- Scaffold monorepo đã xong (commit `First commit`).
- `abt-contracts` đã có phụ thuộc `pydantic`; `uv.lock` đã cập nhật.
- **Đang làm:** Giai đoạn 1 → Feature 1.1 Kiểm tra PDF. Thiết kế đã duyệt tại `docs/design/phase-1/01-pdf-inspection.md`, **chưa viết code**.

## Việc tiếp theo

1. Chốt phiên bản PyMuPDF (mục 9 trong tài liệu thiết kế), ghi vào `docs/DECISIONS.md`.
2. Thêm phụ thuộc cho `abt-extraction`:
   `uv add --package abt-extraction "pymupdf<phiên bản đã chốt>" "pyyaml>=6.0.3,<7" "regex>=2026.11.15"`
3. Triển khai đúng tài liệu thiết kế, kiểm tra bằng build/import/lint và chạy thử CLI, rồi viết Production Readiness Report.

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
