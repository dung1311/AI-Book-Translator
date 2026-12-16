# ADR-011: Prompt, glossary và QA tách theo thể loại (kỹ thuật, văn học)

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Sách kỹ thuật cần thuật ngữ chính xác, giữ nguyên code, số, trích dẫn, URL. Sách văn học cần giọng văn, nhịp câu và xưng hô nhất quán. Một prompt chung phải thỏa hiệp giữa hai mục tiêu này.

## Các phương án

- **Tách prompt, glossary và QA theo thể loại** (chọn).
- Một prompt chung cho mọi sách.

## Quyết định

Người dùng chọn thể loại khi thêm sách. Các phần đã làm theo thể loại:

- **Prompt dịch**: `translation.yaml` → `genres.technical` và `genres.literary`, mỗi thể loại một system prompt. System prompt nằm trong khóa cache (ADR-018).
- **Chuẩn bị**: xưng hô và văn phong chỉ sinh cho sách văn học (10/12/2026); hồ sơ nhân vật có tuổi tương đối (15/12/2026).
- **QA văn học**: kiểm tra xưng hô theo chương; mặc định chỉ chạy với hồ sơ cloud vì `qwen3.5` 9B cho 0, 0, 3 cờ qua 3 lần chạy trên cùng sách (15/12/2026).
- **QA kỹ thuật**: kiểm tra số bị mất chỉ áp dụng cho thể loại trong `review.number_genres` (`technical`); Qwen-SVG 0/157 đoạn bị đánh dấu nhầm (15/12/2026).

## Hệ quả

- Thêm thể loại mới là thêm một mục `genres` và cấu hình QA tương ứng.
- Quy tắc theo ngôn ngữ nguồn (`language_rules`, `length_ratios`, `leftover_words`) là trục cấu hình thứ hai, độc lập với thể loại.

## Bằng chứng

- [Dịch thử 5 cuốn](../benchmarks/2026-12-10-trial-translation.md), mục nhận xét chất lượng: văn học xưng hô chưa nhất quán khi chưa có bảng xưng hô; kỹ thuật giữ trích dẫn, URL, công thức.
- [Thiết kế chuẩn bị bản dịch](../design/phase-2/02-book-preparation.md).
