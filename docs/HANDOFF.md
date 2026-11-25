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
- **Đang làm: Feature 1.2 Kiến trúc extractor. Đã phỏng vấn xong 8 câu, tài liệu thiết kế chờ duyệt, chưa code.**
  - Thiết kế: `docs/design/phase-1/03-extractor-architecture.md`.
  - Quyết định: `docs/DECISIONS.md`, mục "Feature 1.2".
  - Tóm tắt đã chốt:
    1. Phạm vi là một lát cắt chạy được từ đầu đến cuối: schema IR, interface `Extractor`, bảng tra backend, backend `docling` tối thiểu, lệnh `abt-extract extract` ghi `source.ir.json`.
    2. Bỏ hẳn backend `pymupdf-heuristic`. Spec mục 6.4 và FEATURES đã sửa.
    3. Interface hai bước: `extract_pages(pdf, first_page, last_page)` cho một lô, `assemble(...) -> BookDocument` cho các bước toàn cuốn.
    4. `Block` chỉ có các trường tính được: `id`, `seq`, `type`, `text`, `layout.boxes`, `layout.confidence`. Thêm trường khác theo minor version.
    5. Ánh xạ nhãn Docling → `type` nằm trong YAML, phủ đủ 31 nhãn. Header/footer giữ thành block `page_header`/`page_footer` (spec mục 5.1 và 6.1 đã cập nhật).
    6. Block lấy từ tài liệu Docling đã ráp: thứ tự đọc của Docling, chữ của Docling, bỏ phần tử trong bảng/hình, phần tử nhiều `prov` thành nhiều box, `confidence` lấy từ vùng thô ghép theo trang + bbox.
    7. Cấu hình là mục bắt buộc `extract` trong `inspection.yaml`.
    8. Chọn backend bằng key bắt buộc `extract.backend`.
  - Còn chờ người dùng xác nhận 6 điểm mình tự chọn:
    1. đổi tên `PageExtraction` → `BatchExtraction`;
    2. chuyển `SourceInfo` sang `ir/common.py`;
    3. tách `analyse_layout` thành `run_docling(...) -> ConversionResult`;
    4. `figure` và `table` có `text = ""`;
    5. `id` dạng `b_` + tối thiểu 6 chữ số;
    6. xóa package rỗng `backends/pymupdf_heuristic/`.
  - Các thay đổi tài liệu của Feature 1.2 (DECISIONS, FEATURES, spec, thiết kế 03, HANDOFF) **chưa commit**, đang nằm trên nhánh `feature/1.1-pdf-inspection`.
- **Máy mới cần:**
  - `uv sync`;
  - tải model: `uv run docling-tools models download layout -o models/docling`;
  - tự đặt PDF mẫu vào `data/`, ví dụ `data/1506.02640v5.pdf` (arXiv 1506.02640). Thư mục `data/` và `models/` bị gitignore.
- Nghiên cứu ONNX: `docs/benchmarks/2026-11-25-heron-onnx.md`. Tạm giữ torch.
- Spec không còn là ràng buộc cứng: khi người dùng quyết định khác spec thì sửa spec cho khớp.

## Câu hỏi mở

- Duyệt thiết kế Feature 1.2, kèm 6 điểm ở trên.
- Gộp hay xóa package rỗng `abt_extraction/debug/` (trùng mục đích với `preview/`).
- Repo chưa có cấu hình ruff/pyright chung (đang chạy bằng `uvx` với tham số dòng lệnh).
- Chưa push hay mở PR cho nhánh `feature/1.1-pdf-inspection`. Feature 1.2 nên làm tiếp trên nhánh này hay tách nhánh mới?

## Việc tiếp theo

1. Người dùng duyệt `docs/design/phase-1/03-extractor-architecture.md`.
2. Triển khai Feature 1.2 theo đúng tài liệu thiết kế, kiểm tra theo mục 10, viết Production Readiness Report, chờ duyệt.

## Câu mở đầu gợi ý cho phiên mới

> Đọc docs/HANDOFF.md và làm theo thứ tự đọc trong đó. Tóm tắt lại trạng thái và việc tiếp theo, rồi hỏi tôi câu hỏi mở còn lại trước khi viết code.

## Môi trường

- Python 3.12 qua uv (`uv sync` ở thư mục gốc). Nếu cần conda: env `py312`.
- Frontend: `pnpm install` trong `apps/web`.
- Máy chạy chính theo spec: Windows + WSL2 (mã nguồn nằm trong `~/` của WSL, không đặt trong `/mnt/c`).
