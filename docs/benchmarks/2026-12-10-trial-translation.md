# Dịch thử end-to-end 5 cuốn (10/12/2026)

Người dùng yêu cầu: tìm vài sách kỹ thuật và văn học để dịch thử bằng bản dùng thử.

## Cấu hình

- Pipeline: `abt-extract extract` → `abt-translate` → `abt-render` (`scripts/translate-book.sh`).
- Model dịch `qwen3.5:9b` (Q4_K_M) qua Ollama 0.21, thinking tắt, `num_ctx` 4096. Máy RTX 3060 12 GB, WSL2.
- Prompt `trial-3`, batch tối đa 2.500 ký tự / 12 item, context 2 đoạn trước.
- Đầu ra: `output/trial/<sách>/` (gitignore). Mỗi thư mục có `book.pdf`, `book.html`, `review.html`, `render.ir.json`, log.

## Sách

| Sách | Thể loại | Nguồn | Trang |
| --- | --- | --- | --- |
| `stories`: `data/May-Short-Stories.pdf` (Hemingway và các truyện khác, PDF Word) | Văn học | Có sẵn | 17 |
| `jekyll`: *The Strange Case of Dr Jekyll and Mr Hyde*, R. L. Stevenson | Văn học | Planet eBook (văn bản public domain), `data/downloads/jekyll.pdf` | 96 |
| `attention`: *Attention Is All You Need* | Kỹ thuật | arXiv 1706.03762v7, `data/downloads/attention.pdf` | 15 |
| `yolo`: YOLO | Kỹ thuật | arXiv 1506.02640v5, có sẵn | 10 |
| `nlp`: chương 5 sách NLP (NiuTrans) | Kỹ thuật | Có sẵn | 68 |

## Kết quả lần chạy cuối

| Sách | Block dịch | Lỗi | Cần xem lại | Thời gian dịch | Token ra | PDF |
| --- | --- | --- | --- | --- | --- | --- |
| stories | 147 | 0 | 0 | 302 giây (+1 lần gọi khi chạy lại) | 12.435 | 15 trang |
| jekyll | 357 | 0 | 1 | 1.095 giây | 45.385 | 52 trang |
| attention | 153 | 0 | 3 | 340 giây | 14.143 | 20 trang |
| yolo | 160 | 0 | 2 | 388 giây | 16.166 | 19 trang |
| nlp | 516 | 1 (câu thơ chữ Hán, model tự thêm `<fn1/>`) | 2 | 1.579 giây | 65.713 | 71 trang |

- Tốc độ: khoảng 41 token/giây, tương đương 10–12 trang sách/phút với văn xuôi.
- Extract: 7–108 giây/cuốn. Lâu nhất là YOLO, vì nhận diện bảng bằng VLM. Render: 3–9 giây/cuốn.
- Chạy lại lệnh dịch chỉ gọi model cho đoạn chưa có trong cache. Ví dụ stories chạy lại: 1 lần gọi, 146 item từ cache.

## Lỗi gặp khi chạy và cách đã sửa

| Lỗi | Sửa |
| --- | --- |
| PDF Word: mất dòng đầu mọi đoạn (box Docling thấp hơn span) | Gán span theo độ chồng dọc (Feature 1.5, mục 12) |
| Gạch nối mềm làm vỡ từ (`coun tenance`) | Nối dòng qua gạch nối mềm |
| Đoạn bị cắt ở mỗi trang (Jekyll) | Ghép đoạn tối thiểu (`06-paragraph-merge.md`) |
| JSON hỏng vì dấu `"` thẳng trong lời thoại | Đổi định dạng trao đổi sang khối `@@ <id>` |
| Model viết hoa thẻ `<M1>` trong tiêu đề viết hoa | Sửa chữ hoa/thường của tên thẻ trước khi kiểm tra |
| Ô bảng công thức thành "Do not translate." | Che LaTeX trong ô bằng `<xN/>`; sửa câu prompt bị model chép lại |

## Nhận xét chất lượng (đọc mẫu, chưa chấm điểm có hệ thống)

- **Văn học:**
  - lời kể trôi chảy, giữ được nhịp câu ngắn của Hemingway;
  - xưng hô chưa nhất quán: cùng một cặp nhân vật lúc "anh/em", lúc "tôi/bạn". Cần bảng xưng hô (spec 7.8);
  - đôi khi dịch sai tiêu đề hoặc thành ngữ, ví dụ "Hills Like White Elephants".
- **Kỹ thuật:**
  - thuật ngữ phần lớn đúng (cơ chế chú ý, bộ mã hóa/giải mã, hồi tiếp);
  - giữ nguyên trích dẫn `[13]`, URL và công thức;
  - nhãn in đậm đầu đoạn đôi khi để nguyên tiếng Anh ("Decoder:").
- **Render:**
  - công thức hiển thị và inline là ảnh cắt từ PDF gốc, nên giữ nguyên hình dạng;
  - ảnh inline đôi khi dính một nét của ký tự bên cạnh (do khoảng đệm), và chỉ số dưới viết bằng font chữ thường bị tách ra (`d model`).
- **Đánh dấu cần xem lại:** đã bắt đúng một bản dịch rác ("(Vuông vức)") cho một mảnh câu Jekyll mà bước ghép đoạn không nối được.
- **Lỗi còn lại:** đôi khi model tự thêm `<fn1/>` vào câu không có thẻ. Validator chặn lại; block được dịch lại riêng, sau 3 lần vẫn sai thì hiện bản gốc trong khung đỏ.

## Hạn chế của bản thử

Chưa có glossary, bảng xưng hô, tóm tắt chương, LaTeX cho công thức, footnote cuối trang, mục lục, thứ tự đọc cho trang 2 cột có tiêu đề rộng (Feature 1.3 tạm dừng), UI.
