# Nhật ký quyết định

Ghi nối tiếp mọi quyết định đã thống nhất giữa người dùng và AI. Mỗi dòng: ngày, quyết định, phương án bị loại. Quyết định lớn về kiến trúc vẫn viết ADR riêng trong `docs/adr/`.

AI phải đọc file này trước khi đề xuất thiết kế, và không được đề xuất lại phương án đã bị loại trừ khi người dùng yêu cầu.

## Cấu trúc dự án (11/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Scaffold gồm folder + file khung (pyproject, `__init__.py`, package.json), chưa có logic | Chỉ folder; scaffold chi tiết |
| Python monorepo quản lý bằng **uv workspace**, một `uv.lock` ở gốc | Conda + pip -e; Poetry |
| Layout `src/`, tên import có tiền tố `abt_` | Namespace `abt.*`; tên trơn |
| 4 consumer Kafka trong **một** package `abt_consumers`, 4 entrypoint | 4 package riêng |
| Thêm `packages/storage` (DB, MinIO, Redis) và `packages/orchestration` (Temporal) | Gộp vào `core`; đặt trong `apps/api` |
| Thêm `packages/preparation` (research, glossary, xưng hô, tóm tắt) | Gộp vào `translation` |
| Frontend **TypeScript + pnpm** | npm; JavaScript |
| Unit test trong từng package, `tests/` gốc cho integration, e2e, fixtures | Toàn bộ test ở `tests/` gốc |
| Chưa tạo Dockerfile; viết khi service có code thật | Dockerfile rỗng |

## Feature 1.1 — Kiểm tra PDF (16/11/2026)

Chi tiết: `docs/design/phase-1/01-pdf-inspection.md`.

| Quyết định | Phương án bị loại |
| --- | --- |
| Schema đặt trong `abt_contracts.ir` | Đặt trong `abt_extraction` |
| Báo cáo đủ 4 nhóm: tài liệu + trang, font, cờ trang, hệ chữ | Bỏ bớt nhóm |
| Trang scan: ảnh phủ + (chữ ít hoặc chữ ẩn), phân biệt 2 loại | Chỉ theo số ký tự |
| Nhiều cột: heuristic tìm gutter theo dòng chữ | Phân cụm mép trái block; để Docling lo |
| Chữ dọc: hướng dòng + tỷ lệ ký tự theo ngưỡng | Có một dòng dọc là đánh dấu |
| Ngưỡng trong **file YAML** đi kèm package, bắt buộc đủ key, không có default trong code | Pydantic settings + env; tham số hàm |
| CLI `abt-extract inspect`, dùng argparse | Typer; chỉ có hàm thư viện |
| Lỗi raise rõ ràng; PDF được tự sửa vẫn chạy, ghi `repaired: true` | Từ chối PDF đã tự sửa |
| Phân loại hệ chữ bằng thư viện `regex` | fontTools; tự viết bảng dải Unicode |
| **Chưa chốt:** phiên bản PyMuPDF (2.1 hay 1.28.x) | — |
