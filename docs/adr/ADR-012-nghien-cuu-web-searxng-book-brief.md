# ADR-012: Nghiên cứu web (SearXNG) sinh book brief làm gợi ý

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Với sách nổi tiếng, web có tóm tắt, danh sách nhân vật, quan hệ giữa họ: đúng loại context giúp dịch tên và xưng hô. Nhưng web phủ thấp với sách ít người biết và không đáng tin tuyệt đối.

## Các phương án

- **SearXNG tự host sinh book brief làm gợi ý; văn bản sách là bằng chứng chính** (chọn).
- Chỉ dựa vào web.
- Không dùng web.
- Khi triển khai (10/12/2026) loại thêm: API tìm kiếm trả phí; để model tự "nhớ" về sách.

## Quyết định

- Container `searxng` (API JSON); lấy nội dung trang bằng trafilatura, ưu tiên các domain như Wikipedia, Goodreads; giới hạn số trang đọc (10/12/2026).
- Model viết tóm tắt và danh sách nhân vật từ nội dung web cùng đoạn đầu sách. Tùy chọn "Tra cứu web" bật mặc định khi thêm sách.
- Brief cache trong bảng `book_briefs` theo SHA-256 của tên + tác giả; từ 15/12/2026 thêm ISBN: tìm sau chữ "ISBN" ở 8 trang đầu và cuối, kiểm tra số kiểm, thêm một lượt tìm `ISBN {isbn}` xếp sau lượt tìm theo tên, cache theo ISBN.
- Lỗi mạng khi tra cứu không làm hỏng job: lý do ghi vào `research_message` và hiện ở tab Tổng quan của trang Ghi chú dịch; chuẩn bị tiếp từ nội dung sách (10/12/2026, ghi trong DECISIONS).
- Không làm nguồn URL cho từng câu của tóm tắt, vì tóm tắt đi vào mọi prompt dịch (15/12/2026).

## Hệ quả

- Tóm tắt nằm trong khối ghi chú của prompt và trong khóa cache; sửa tóm tắt sẽ dịch lại các đoạn sau.
- Sách không có kết quả web vẫn có brief từ chính văn bản.

## Bằng chứng

- [Thiết kế chuẩn bị bản dịch](../design/phase-2/02-book-preparation.md).
- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md): chạy với tra cứu web bật, bước chuẩn bị khoảng 0:20.
