# ADR-010: Web UI là SPA React (Vite), nhận cập nhật qua SSE

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Người dùng thao tác ở đầu (thêm sách, cấu hình) và cuối (duyệt side-by-side, sửa đoạn, sửa toàn cục, xuất PDF). Backend đã là FastAPI. Cần cập nhật tiến độ realtime.

## Các phương án

- **SPA React build bằng Vite, cập nhật qua SSE** (chọn).
- Next.js: không cần server-side rendering.
- Khi triển khai (10/12/2026) loại thêm: npm, JavaScript thuần, react-router, tự vẽ icon SVG.

## Quyết định

- TypeScript + pnpm (11/11/2026). React + Vite; web build sẵn trong image và được API phục vụ.
- Routing bằng hash (`#/books/<id>`), không thêm thư viện router; icon `lucide-react`; pdf.js bản `legacy`; màn duyệt tải lười để trang Thư viện không tải pdf.js (Feature 4.1).
- SSE `/api/events` từ stream Redis `library-events`, `/api/notifications` cho toast (xem ADR-006). Không làm stream tiến độ theo từng job.
- Không hiện chức năng chưa có (không placeholder UI, theo AGENTS.md mục 3).
- Trang HTML trả `Cache-Control: no-cache` để luôn lấy bản web mới (12/12/2026).

## Hệ quả

- Một tiến trình FastAPI phục vụ cả API và web.
- Kết nối lại SSE với `Last-Event-ID` đọc tiếp, không mất cập nhật.
- Temporal UI và Kafka UI chặn nhúng (`X-Frame-Options`), nên trang Hệ thống mở chúng ở tab mới; dashboard Grafana nhúng bằng iframe (15/12/2026).

## Bằng chứng

- [Thiết kế ứng dụng web](../design/phase-4/01-web-app.md).
- [Drill Postgres/Redis](../drills/2026-12-12-postgres-redis.md): SSE đang mở vẫn nhận sự kiện sau `FLUSHALL`.
