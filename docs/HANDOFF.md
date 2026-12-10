# Bàn giao giữa các phiên làm việc

File này cho biết dự án đang ở đâu và phiên làm việc tiếp theo (người hoặc AI, máy nào cũng được) cần làm gì. Cập nhật ở cuối mỗi phiên.

## Đọc theo thứ tự

1. `AGENTS.md` — quy tắc làm việc bắt buộc với AI
2. `docs/HANDOFF.md` — file này
3. `docs/DECISIONS.md` — các quyết định đã chốt
4. Tài liệu thiết kế của feature đang làm (xem bên dưới)
5. Khi cần: `docs/AI_Book_Translator_Spec.md`, `docs/FEATURES.md`

## Trạng thái hiện tại (10/12/2026, chiều)

- **Đã có ứng dụng web chạy trên máy** (Feature 4.1, đã merge vào `main` theo quyền người dùng cho, các quyết định còn chờ duyệt): `uv run abt-app` → http://127.0.0.1:8765. Đủ 6 màn theo Figma v2: Thư viện, Thêm sách, Duyệt bản dịch, bảng Thuật ngữ, Xuất PDF, Cài đặt. Thiết kế: `docs/design/phase-4/01-web-app.md`; quyết định: `docs/DECISIONS.md`, mục "Feature 4.1".
  - Backend: FastAPI + SQLite + một luồng nền chạy extract → dịch → render; tạm dừng, tiếp tục, hủy, đổi model, chạy tiếp sau khi khởi động lại.
  - Không dùng Temporal/Postgres/Redis/Kafka vì WSL chưa bật Docker.
  - Dữ liệu: `data/app/` (gitignore).
- Feature 2.1, 3.1 (bản dùng thử CLI), sửa extraction, ghép đoạn tối thiểu: người dùng đã duyệt, đã merge vào `main` (10/12/2026).
- Trước đó: Feature 1.1, 1.1b, 1.2, 1.4, 1.5 đã merge; 1.3 tạm dừng.
- **Máy mới cần:** `uv sync`; tải model layout (`uv run docling-tools models download layout -o models/docling`); Ollama có `qwen3.5:9b`; `cd apps/web && pnpm install && pnpm build` (pnpm qua corepack).

## Câu hỏi mở

- Duyệt các quyết định của Feature 4.1 (DECISIONS, mục "Feature 4.1"), đặc biệt: kiến trúc một tiến trình + SQLite thay cho stack của spec; tự chạy tiếp job khi khởi động lại server; ẩn các phần chưa có chức năng.
- Có bật Docker Desktop WSL integration để dựng Postgres/Temporal theo spec không, hay giữ bản một máy?
- Ollama đang chạy với `num_ctx` = 4096. Có muốn đặt `OLLAMA_CONTEXT_LENGTH` lớn hơn để gửi batch lớn hơn không?
- Chất lượng dịch của `qwen3.5:9b`: xưng hô chưa nhất quán, đôi khi dịch sai tiêu đề hoặc thành ngữ. Cần bảng xưng hô, glossary tự sinh, hoặc model lớn hơn/cloud.
- Ý tưởng (chưa quyết): tách pipeline extraction cho sách kỹ thuật và văn học (`docs/FEATURES.md`, mục "Ý tưởng để sau").
- Gộp hay xóa package rỗng `abt_extraction/debug/`; các package scaffold chưa dùng (`abt_orchestration`, workers, services).
- Repo chưa có cấu hình ruff/pyright chung; chưa có test tự động.

## Việc tiếp theo

1. Người dùng dùng thử ứng dụng web, duyệt hoặc sửa các quyết định của Feature 4.1.
2. Feature "Công thức" (LaTeX bằng VLM), thay ảnh công thức cắt từ PDF.
3. Giai đoạn 2 đầy đủ: glossary tự sinh, bảng xưng hô, tóm tắt chương (sẽ hiện thêm tab Xưng hô, Văn phong).

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
