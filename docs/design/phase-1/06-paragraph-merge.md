# Feature 1.6 (tối thiểu) — Ghép đoạn bị ngắt trang

Trạng thái: **Đã làm bản tối thiểu, chờ người dùng duyệt (10/12/2026).** Làm qua đêm vì bản dịch thử truyện Jekyll bị cắt câu ở mỗi trang. Đây chỉ là một phần của feature "Ghép đoạn" trong `docs/FEATURES.md`.

## 1. Quy tắc

Chạy trên toàn bộ block sau khi extract, trước khi gán id (`abt_extraction/merge.py`, gọi trong `extract_book`).

Block A được nối với block B khi:
- A và B đều thuộc `merge.paragraph_types` (mặc định chỉ `paragraph`);
- giữa A và B chỉ có các block thuộc `merge.skip_types` (`page_header`, `page_footer`, `figure`, `caption`, `footnote`, `table`), hoặc đoạn có toàn bộ chữ khớp `merge.ignorable_pattern` (số trang lạc, mặc định `^[0-9]{1,4}$`);
- chữ của A (bỏ thẻ) khớp `merge.continue_end_pattern`: kết thúc bằng chữ cái, chữ số, `,`, `;`, `-` hoặc gạch nối mềm;
- chữ của B khớp `merge.continue_start_pattern`: bắt đầu bằng chữ thường.

Khi nối:
- chữ được nối bằng dấu cách; từ bị gạch nối (thường hoặc mềm) ở cuối A được nối liền, bỏ gạch;
- placeholder của B được đánh số lại tiếp theo số lớn nhất của A;
- box của B được nối vào sau box của A; `confidence` lấy giá trị nhỏ hơn;
- các block bị bỏ qua ở giữa được giữ thứ tự và đặt sau block đã nối;
- việc nối lặp lại được, cho đoạn trải qua nhiều trang.

`equation` và `list_item` không nằm trong `skip_types`, nên đoạn trước công thức hiển thị không bị nối với đoạn "where …" sau nó.

## 2. Kết quả

| File | Block trước → sau | Ghi chú |
| --- | --- | --- |
| Jekyll (96 trang) | 606 → 555 | Các đoạn ngắt trang được nối, ví dụ "…struck matches on" + "the panels; …" |
| YOLO | 172 → 170 (lần thử đầu) | Lần đầu nối sai dòng tác giả (kết thúc bằng URL) với đoạn ở cột phải. Đã đổi sang mẫu kết thúc dạng "phải khớp" để tránh |
| NLP | 798 → 791 | Các đoạn ngắt trang 15→16 được nối đúng |

## 3. Chưa làm (phần còn lại của "Ghép đoạn")

Nối đoạn khi thứ tự đọc sai (Feature 1.3 đang tạm dừng), nối `list_item`, nối qua cột trong cùng trang mà không dựa vào chữ thường đầu dòng.
