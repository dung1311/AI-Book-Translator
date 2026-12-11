# Feature 1.3 — Thứ tự đọc theo cột (recursive XY-cut)

Trạng thái: **Xong (12/12/2026).** Người dùng cho làm tiếp sau khi tạm dừng ngày 26/11/2026. AI tự quyết các chi tiết còn mở (DECISIONS mục Feature 1.3).

## 1. Vấn đề

Docling đôi khi đọc cột phải trước cột trái. Ví dụ trang 1 của `data/1506.02640v5.pdf`: hình và các đoạn cột phải đứng trước "Abstract" và cả cột trái. Bản dịch vì vậy bị xáo đoạn, và bước ghép đoạn có thể nối sai.

## 2. Thuật toán

Chạy trong `DoclingExtractor.extract_pages`, sau khi lấy block từ Docling và trước bước lấy chữ (`abt_extraction/layout/reading_order.py`).

1. Gom block theo trang của box đầu tiên; giữ thứ tự trang.
2. Trong một trang: `top_types` (`page_header`) đứng đầu, `bottom_types` (`page_footer`) đứng cuối, theo thứ tự cũ của Docling. Các block còn lại sắp bằng recursive XY-cut trên box đầu.
3. XY-cut cho một tập block:
   - Có dải dọc trống rộng hơn `min_column_gap_pt` chạy suốt tập thì chia thành các cột, đọc từ trái sang phải, rồi đệ quy từng cột.
   - Nếu không, chia theo dải ngang trống rộng hơn `min_row_gap_pt` thành các hàng, từ trên xuống.
   - Một hàng được gộp với nhóm hàng trước nó khi một trong hai có từ 2 cột trở lên và khi gộp vẫn giữ đúng số cột đó. Vì vậy hai cột có khe ngang thẳng hàng không bị đọc xen kẽ, còn dòng ngắn lệch trái (như "where" dưới công thức) không bị coi là một cột.
   - Không chia được nữa thì sắp theo (trên, trái).

Cấu hình: mục `reading_order` trong `inspection.yaml`.

| Khóa | Giá trị |
| --- | --- |
| `top_types` | `[page_header]` |
| `bottom_types` | `[page_footer]` |
| `min_column_gap_pt` | 8.0 |
| `min_row_gap_pt` | 0.0 |

## 3. Giới hạn

- Chỉ đọc trái→phải (sách tiếng Anh), như quyết định ngày 26/11/2026.
- Block nhiều box (Docling đã nối qua vùng) được xếp theo box đầu.
- Hình chen giữa danh sách ở đầu cột phải được đặt theo vị trí trên trang (trước các mục còn lại của danh sách).
