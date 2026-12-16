# ADR-013: Glossary và xưng hô tự duyệt; người dùng duyệt ở cuối, sửa toàn cục qua đề xuất

- Trạng thái: Chấp nhận, đã điều chỉnh 15/12/2026
- Ngày: 11/11/2026

## Bối cảnh

Duyệt glossary trước khi dịch tốn thao tác và chặn pipeline. Nếu duyệt ở cuối, đổi một thuật ngữ phải biết chính xác đoạn nào cần dịch lại, không dịch lại cả cuốn.

## Các phương án

- **Tự sinh và tự duyệt; người dùng duyệt ở cuối, sửa toàn cục, dịch lại có chọn lọc** (chọn).
- Bắt buộc duyệt glossary trước khi dịch.
- Khi triển khai (15/12/2026): ghi thẳng bản dịch lại vào sách (loại, không xem được diff); hỏi lại từng đoạn trước khi dịch (loại).

## Quyết định

- Glossary, xưng hô, văn phong tự sinh ở bước `prepare` (ADR-019). Tùy chọn "Duyệt thuật ngữ trước khi dịch" (mặc định tắt) làm workflow tạm dừng ở bước này, nút "Duyệt và bắt đầu dịch" gửi signal resume (10/12/2026).
- Chuẩn bị lại chỉ thay mục `auto`, giữ mục `manual`.
- Khóa cache chứa các dòng glossary và ghi chú đã gửi cùng đoạn đó (ADR-018), không phải một số `glossary_version` chung như spec. Đổi một thuật ngữ chỉ làm mất cache của đoạn chứa thuật ngữ đó.
- Sửa toàn cục (15/12/2026): đổi thuật ngữ có dịch lại sinh `revision_proposals`; người dùng xem diff theo từ (LCS, tính ở trình duyệt) và nhận từng đề xuất; nhận thì ghi revision. Đoạn đã sửa tay không bị dịch lại; đề xuất của đoạn đã đổi sau đó không nhận được.
- Dịch lại một đoạn (menu chuột phải) áp dụng ngay; đoạn đã sửa tay thì hỏi xác nhận trước, bản sửa giữ trong lịch sử (14/12/2026).

## Hệ quả

- Mặc định người dùng không thao tác gì giữa lúc thêm sách và lúc duyệt bản dịch.
- Sửa toàn cục thêm một bước duyệt, đổi lại không ghi đè âm thầm.
- Glossary khớp cả đuôi số nhiều (`term_suffixes`) khi tìm đoạn bị ảnh hưởng.

## Bằng chứng

- [Thiết kế chuẩn bị bản dịch](../design/phase-2/02-book-preparation.md).
- [DECISIONS.md](../DECISIONS.md), mục "Xưng hô theo chương, kiểm tra xưng hô, sửa toàn cục có duyệt".
