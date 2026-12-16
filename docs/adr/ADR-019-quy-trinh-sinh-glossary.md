# ADR-019: Quy trình sinh glossary: model đọc mẫu, tín hiệu định dạng, viết tắt, rà soát cả glossary

- Trạng thái: Chấp nhận
- Ngày: 10/12/2026 (bản đầu), 15/12/2026 (tín hiệu định dạng, rà soát)

## Bối cảnh

Glossary tự sinh ban đầu chỉ dựa vào model đọc tối đa `max_chunks` đoạn mẫu. Với sách dày nó sót thuật ngữ cốt lõi: DDIA (613 trang) có 300 thuật ngữ nhưng thiếu consumer, leader, replica, lost update…; cùng một trang vừa giữ "consumer" vừa dịch "người tiêu dùng". Glossary cũng có cặp dịch lệch nhau (leader/follower), dịch từng chữ, dịch tên sản phẩm, và từ thường lọt vào.

## Các phương án

- Ứng viên: **cụm nghiêng/đậm 1–4 từ mà lần đầu xuất hiện nằm trong vùng nhấn mạnh** (chọn); mọi cụm nhấn mạnh (DDIA 1 325 cụm, đầy "not", "is"); NER bằng spaCy; chỉ thuật ngữ người dùng nhập.
- Viết tắt: **chỉ dạng "tên đầy đủ (ABBR)" có chữ đầu khớp** (chọn); mọi từ viết hoa toàn bộ.
- Rà soát: **model viết lại mọi dòng theo lô 150 mục, reasoning tắt** (chọn); chỉ trả dòng cần sửa; bật reasoning (chậm gấp 10); gửi cả glossary mỗi request (vượt cửa sổ 8K của model local).

## Quyết định

1. Model trích thuật ngữ theo từng đoạn mẫu; giữ thuật ngữ xuất hiện ≥ 2 lần; xếp theo số chương có thuật ngữ rồi số lần xuất hiện (10/12, 15/12/2026).
2. Cụm nhấn mạnh (không gọi model) và viết tắt có định nghĩa thành ứng viên; model chọn trong danh sách, mỗi cụm kèm câu ví dụ; câu trả lời nhắc cụm ngoài danh sách bị bỏ. Thuật ngữ từ nhóm này xếp trước; `max_terms` 600.
3. Khớp đuôi số nhiều theo `term_suffixes` (tiếng Anh `s`, `es`) khi chọn glossary cho batch, khi đếm, khi tìm đoạn bị ảnh hưởng.
4. Dịch thuật ngữ theo lô, rồi rà soát cả glossary: model sửa cặp lệch, bản dịch từng chữ, tên sản phẩm bị dịch, trả `DROP` cho từ thường.
5. Các request độc lập gửi song song theo mức song song của hồ sơ; tóm tắt chạy trước.
6. Mục `manual` không bao giờ bị thay khi chuẩn bị lại.

## Hệ quả

- Thêm request ở bước chuẩn bị (Pro Git: token chuẩn bị 89k/12k lên 98k/16k).
- Chưa dùng font code làm tín hiệu glossary; code inline được giữ nguyên văn bằng dấu `code` riêng.

## Bằng chứng

- [Thiết kế glossary từ tín hiệu định dạng](../design/phase-2/03-formatting-term-signals.md).
- [DECISIONS.md](../DECISIONS.md), mục "Glossary từ tín hiệu định dạng": DDIA 595 ứng viên giữ 440 trong 3,2 giây; "consumer" thành 123 lần "người tiêu thụ" + 11 giữ tiếng Anh; "lost update" từ 0 thành 34 lần dịch.
- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md).
