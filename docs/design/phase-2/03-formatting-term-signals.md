# Feature 2.3: Glossary từ tín hiệu định dạng

Trạng thái: **xong** (15/12/2026)

## Mục tiêu

Glossary tự sinh chỉ dựa vào model đọc tối đa `max_chunks` đoạn mẫu, nên với sách dày nó bỏ sót các thuật ngữ cốt lõi. Sách "Designing Data-Intensive Applications" (613 trang) có glossary 300 thuật ngữ nhưng thiếu consumer, leader, replica, dirty write, lost update, phantom, idempotent, memtable. Hậu quả là trong bản dịch, cùng một trang vừa giữ "consumer" vừa dịch thành "người tiêu dùng".

Sách kỹ thuật thường in nghiêng hoặc đậm một thuật ngữ ở chỗ định nghĩa nó. IR đã lưu các dấu này (`StyleMark`), nên có thể đọc toàn bộ sách mà không cần gọi model.

## Cách làm

1. **Ứng viên** (`emphasized_phrases`, không gọi model):
   - Chỉ đọc paragraph và list_item, bỏ qua các mục giữ nguyên ngôn ngữ nguồn (`untranslated_sections`, ví dụ References).
   - Lấy mọi cụm chữ nghiêng hoặc đậm có từ 1 đến `signal_max_words` từ và ít nhất `signal_min_letters` chữ cái.
   - Chỉ giữ cụm nếu **lần đầu nó xuất hiện** trong sách nằm trong vùng nhấn mạnh. Đây là dấu hiệu của định nghĩa, nên loại được phần lớn chữ nhấn giọng ("not", "is").
2. **Dạng gốc** (`_base_form`): bỏ đuôi khớp `term_suffixes` của ngôn ngữ nguồn (tiếng Anh: `s`, `es`), nhưng chỉ khi dạng ngắn hơn có xuất hiện nguyên từ trong sách. Ví dụ "dirty writes" thành "dirty write", "processes" thành "process"; "access" giữ nguyên.
3. **Lọc bằng model** (`_signalled_terms`):
   - Gửi các cụm theo lô `signal_batch`, mỗi cụm kèm một câu ví dụ trong sách, chạy song song theo mức song song của hồ sơ.
   - Model giữ thuật ngữ, tên riêng và chữ viết tắt; bỏ chữ nhấn giọng, tên biến, tên sách, bài báo, hội nghị và địa chỉ web.
   - Câu trả lời nhắc tới cụm không có trong danh sách đã gửi thì bị bỏ.
4. **Xếp hạng**:
   - Thuật ngữ do model giữ lại từ cụm nhấn mạnh đứng trước; bên trong mỗi nhóm vẫn xếp theo số chương có thuật ngữ, rồi số lần xuất hiện.
   - `max_terms` tăng từ 300 lên 600.
   - Thuật ngữ vẫn phải xuất hiện ít nhất `min_term_count` lần.
5. **Khớp số nhiều**:
   - `term_pattern(term, suffix)` chấp nhận thêm đuôi tùy chọn theo `translation.yaml` → `term_suffixes`.
   - Áp dụng khi chọn glossary cho batch, khi đếm thuật ngữ ở bước chuẩn bị, và khi tìm các đoạn bị ảnh hưởng lúc sửa thuật ngữ.
   - Nhờ vậy glossary "consumer" cũng áp dụng cho câu chứa "consumers".

## Cấu hình

- `app.yaml` → `preparation`:
  - `signal_max_words: 4`
  - `signal_min_letters: 3`
  - `signal_batch: 60`
  - `max_terms: 600`
  - prompt `signals_system`, `signals_user`
- `translation.yaml`: `term_suffixes: {English: "(?:s|es)"}`

## Ngoài phạm vi

- **Font code/monospace:** IR chưa lưu loại font này. Muốn làm phải sửa bước trích xuất và trích xuất lại sách.
- **Mẫu viết tắt "Full Name (ABBR)":** đo trên DDIA, 108 lần khớp mà phần lớn là tên hội nghị trong tài liệu tham khảo. Prompt trích thuật ngữ đã yêu cầu lấy chữ viết tắt.
