# Danh sách chức năng cần làm

Chia theo 6 giai đoạn của lộ trình. Mỗi giai đoạn kết thúc bằng một điều kiện qua; chỉ sang giai đoạn sau khi điều kiện đó đạt.

---

## Giai đoạn 1 — Extraction

### Kiểm tra PDF
- [x] Đọc số trang, kích thước trang, metadata
- [x] Liệt kê font nhúng, đo mật độ ký tự mỗi trang
- [x] Phát hiện trang scan, trang nhiều cột, trang chữ dọc
- [x] Xuất báo cáo `inspection.json`

### Kiến trúc extractor
- [x] Interface `Extractor`, mọi backend xuất cùng định dạng IR
- [x] Backend `docling` (mặc định): Docling với layout model Heron, thiết bị cấu hình trong YAML (mặc định `cuda`)

### Bố cục (layout model)
- [x] Nhận vùng và loại vùng từ Docling: chữ, tiêu đề, tiêu đề mục, danh sách, bảng, hình, công thức, caption, footnote, header, footer (Feature 1.2)
- [x] Lấy thứ tự đọc từ Docling, gán `confidence` cho từng block (Feature 1.2)
- [x] Hậu xử lý thứ tự đọc theo cột, trái→phải (chỉ tiếng Anh), recursive XY-cut (12/12/2026, `docs/design/phase-1/07-reading-order.md`)
- [x] Thứ tự đọc cho sách phải→trái: trang có phần lớn chữ Ả Rập/Hebrew đọc cột từ phải sang trái; dấu câu cuối dòng bị text layer đặt ở đầu dòng được chuyển về cuối. Mẫu Ả Rập 2 cột khớp thứ tự từ 0,495 → 0,989, Hebrew 2 cột 0,999 (15/12/2026)
- [ ] Thứ tự đọc chữ dọc (Nhật/Trung): chưa có PDF mẫu có text layer để đo
- [x] Văn bản CJK: không chèn khoảng trắng khi nối dòng/đoạn có chữ Hán, Kana, Thái…; chuẩn hóa chữ Hán tương thích (U+F9xx) về chữ thường dùng. Mẫu tiếng Nhật khớp 37/37 đoạn (trước 3/37), tiếng Trung 48/62 (trước 2/62; phần lệch còn lại là U+200B trong nguồn) (15/12/2026)
- [x] Loại header, footer, số trang: thành block `page_header`/`page_footer`, khâu dịch và render bỏ qua (Feature 1.2). Heron không nhận ra số trang ở mọi trang
- [x] Nhận diện cấu trúc bảng bằng VLM local (`qwen3.5:9b`), kiểm tra chữ với text layer (Feature 1.4; TableFormer bị loại)

### Chữ trong vùng
- [x] PyMuPDF lấy span nằm trong bbox của từng vùng, kèm font và tọa độ (Feature 1.5)
- [x] Chuyển italic, bold, link, marker footnote thành placeholder (`<m1>…</m1>`, `<fn1/>`); công thức inline thành `<xN/>` (Feature 1.5)
- [x] Loại span nằm trong vùng hình khỏi thân bài (Feature 1.5; cả vùng bảng và công thức)
- [x] Ghép vùng chữ bị ngắt qua trang hoặc cột thành một block; nối từ bị gạch nối cuối dòng (`docs/design/phase-1/06-paragraph-merge.md`; `list_item` nối với `list_item`/`paragraph` tiếp theo từ 15/12/2026)
- [ ] Xem lại cách Docling tự nối đoạn: trên fixture, Docling nối các vùng không có dấu kết câu qua 4 trang, vắt qua trang scan và trang chữ dọc (Feature 1.2, mục 11)
- [x] Lưu `layout.boxes` (danh sách `{page, bbox}`) cho từng block, kể cả đoạn bị ngắt sang trang sau
- [x] Quy tắc ghép đoạn theo hệ chữ: Latin/Cyrillic (chữ thường), Trung/Nhật (không chèn khoảng trắng, nối qua trang khi đoạn sau bắt đầu bằng Hán/Kana), viết phải sang trái (15/12/2026)
- [x] Nhận diện chương, mục: theo outline của PDF (bỏ mục gốc trỏ trang 1 là tên sách), nếu không có thì theo cách đánh số (`3`, `3.2`, `Chapter N`); đúng trên 5 sách mẫu (15/12/2026). Caption và footnote đã gắn ở Feature 1.5

### Công thức
- [ ] Công thức hiển thị (block `equation`): cắt vùng thành ảnh, VLM chuyển sang LaTeX, đối chiếu với text layer (hiện `text = ""`). Người dùng chấp nhận giữ dạng ảnh (15/12/2026), không làm trừ khi có yêu cầu
- [ ] Công thức inline: điền LaTeX cho placeholder `<xN/>` từ bbox đã lưu ở Feature 1.5
- [ ] Chuẩn hóa đầu ra LaTeX (`\tag`, `\eqno`, `\[…\]`), loại chữ thường bị khoanh lẹm vào vùng công thức

### Hình ảnh và hình vẽ
- [x] Ảnh raster: figure là đúng một ảnh JPEG/PNG phủ ≥ 90% vùng (và ngược lại), không xoay, không mask, không có chữ đè thì dùng nguyên byte gốc (`extract_image`, `get_image_info`); còn lại cắt vùng 200 dpi (15/12/2026)
- [x] Hình (raster và vector) và công thức: cắt vùng từ PDF gốc bằng `get_pixmap(clip=…)` lúc render, theo `render.image_dpi`
- [ ] Công thức phức tạp: cắt vùng thành ảnh (xem mục "Công thức": hướng chính là LaTeX bằng VLM)
- [ ] Block `figure` có `asset_key`, `asset_kind`, `dpi`; lưu ảnh vào MinIO
- [ ] Loại ảnh trùng lặp bằng hash nội dung

### OCR theo vùng
- [x] OCR cho trang scan (ảnh phủ trang, gần như không có chữ): RapidOCR PP-OCRv6 medium trên GPU, ghi lớp chữ ẩn vào bản sao PDF rồi chạy pipeline như PDF thường; khoảng 1.7 giây/trang, khớp 98–100% từ trên bản scan giả lập của Attention (14/12/2026)
- [x] OCR theo vùng: block có từ 3 ký tự hỏng và tỷ lệ hỏng ≥ 10% được đọc lại bằng OCR trên vùng của block, `confidence` hạ theo điểm OCR. Trên PDF chỉ tiêu đề in đậm bị hỏng font (cả trang chỉ 0,2–0,3% ký tự hỏng): 3/3 tiêu đề đọc và dịch đúng (15/12/2026)
- [x] Text layer ra ký tự rác (từ 10% ký tự là U+FFFD, PUA ngoài vùng font Symbol, ký tự điều khiển hoặc `(cid:N)`): cả trang được thay bằng ảnh render, xóa lớp chữ hỏng, rồi OCR như trang scan. Thử trên PDF tạo lỗi mã hóa font ("The" ra "7KH"): nhận đủ 3/3 trang, dịch 8/8 đoạn; 0 trang nhận nhầm trên 5 PDF mẫu (15/12/2026). Trang chỉ có vài block hỏng: xem mục OCR theo vùng
- [x] Phát hiện ngôn ngữ lúc upload (tỷ lệ hệ chữ, rồi từ dừng), cảnh báo kèm nút sửa nếu người dùng chọn ngôn ngữ khác; bản scan thì nhắc chọn đúng (15/12/2026)

### Đầu ra
- [ ] Lưu block vào Postgres (append-only)
- [x] Sinh `source.ir.json` có `schema_version` và SHA-256 của file nguồn
- [ ] Vẽ ảnh debug từng trang: bounding box, thứ tự đọc, loại block, khung vùng hình
- [x] CLI: `abt-extract extract book.pdf --out ./output` (ngôn ngữ chọn ở bước dịch, không cần lúc trích)

### Kiểm thử
- [x] Bộ PDF mẫu có đáp án: 6 fixture sinh từ sách public domain (1 cột, 2 cột, A6, footnote/danh sách/bảng/hình/công thức, bản scan), đáp án đúng tuyệt đối; `scripts/generate-fixtures.sh`, `scripts/evaluate-extraction.sh` (`docs/benchmarks/2026-12-15-extraction-fixtures.md`, 15/12/2026). Chưa đủ 30–50 PDF
- [x] Đo text completeness, độ đúng reading order, ghép đoạn, heading, footnote, hình/bảng/công thức, header lọt vào thân bài (`abt-extract evaluate`, 15/12/2026)
- [ ] Fixture có sách nhiều sơ đồ và sách tiếng Trung, tiếng Nhật (đã có mẫu tạo từ Cuồng nhân nhật ký, Rashomon, Kalila wa Dimna, Sáng thế ký trong thư mục tạm, chưa đưa vào fixture)
- [x] Viết ADR-014 (Docling cho layout): `docs/adr/ADR-014-extraction-docling-pymupdf-ocr.md` (16/12/2026)
- [ ] Nếu Heron yếu với sách CJK: thử PP-DocLayout làm layout model thay thế

### Ý tưởng để sau (chưa quyết, ghi 27/11/2026)
- [ ] Tách pipeline extraction theo thể loại (spec ADR-011 mới tách prompt dịch). Sách **kỹ thuật**: đủ các bước (bảng bằng VLM, công thức, link, footnote). Sách **văn học**: thường không có bảng phức tạp hay công thức, có thể dùng pipeline nhẹ hơn (bỏ bước VLM cho bảng/công thức, có thể dùng OCR thông thường cho bản scan). Kết quả OCR để tham khảo: `docs/benchmarks/2026-11-27-ocr-rapidocr.md` (PP-OCRv6 medium khớp 98.5–100% từ trên văn xuôi, khoảng 1 giây/trang GPU)

**Điều kiện qua:** bộ fixture đạt ngưỡng đã đặt trước.

---

## Giai đoạn 2 — Dịch lõi

### Provider
- [x] Một provider `openai_compatible` dùng chung cho Ollama, vLLM và cloud (không cần interface riêng khi chỉ có một cài đặt)
- [x] Provider `openai_compatible` dùng chung cho Ollama, vLLM, cloud (bản thử, Feature 2.1)
- [x] Chuẩn hóa lỗi: `ProviderError`, `RateLimitedError`, `OutputTruncatedError`, `InvalidOutputError` (timeout và mất kết nối là `ProviderError`)
- [x] Coi `finish_reason = length` là lỗi
- [x] Ghi token vào, token ra, latency cho mỗi lần gọi (metric OpenTelemetry `abt.inference.*`, dashboard Inference; token theo sách qua consumer `cost-meter`)
- [x] Provider giả (trả bản dịch cố định, giả lập lỗi) cho test: `tests/fakes.py` (16/12/2026)

### Dịch
- [ ] Chia segment theo section, gom vài đoạn liền nhau thành một batch (bản thử: gom đoạn liền nhau theo giới hạn ký tự, chưa theo section)
- [x] Kiểm tra ngân sách token trước khi gửi: ước lượng prompt theo `batching.min_chars_per_token` (3; đo được khoảng 4.2 với prompt tiếng Anh), cộng `max_output_tokens` vượt `context_window` thì tách đôi batch trước khi gửi; vẫn giữ kiểm tra sau khi nhận (15/12/2026)
- [x] Prompt template có version (`prompt_version`, nằm trong cache key); lưu trong file cấu hình thay vì bảng `prompt_templates`
- [x] Đầu ra có cấu trúc: khối `@@ <id>` thay cho JSON schema (DECISIONS: model hay để dấu `"` không escape trong lời thoại làm hỏng JSON)
- [x] Tính `cache_key`, bỏ qua đoạn đã dịch (cache bản dịch theo nguồn + prompt + model)

- [x] Giữ nguyên ngôn ngữ gốc cho mục References/Bibliography/Works Cited (`untranslated_sections`), heading vẫn dịch (15/12/2026)
- [x] Nút "Dịch lại N đoạn lỗi" ở trang duyệt (`POST /api/books/{id}/retranslate-failed`) (15/12/2026)
- [x] Hồ sơ cloud tắt reasoning (`reasoning_effort: none`), thử với OpenRouter `deepseek/deepseek-v4.1-flash-1214` (15/12/2026)

- [x] Mục lục gốc của sách (nhãn Docling `document_index`) thành block `toc` cùng tiêu đề ngay trước nó: không dịch, không dựng; PDF chỉ giữ mục lục app sinh (15/12/2026)
- [x] Cloud chạy 16 batch song song, worker io 24 slot, token bucket 300 request và 1,5 triệu token mỗi phút (15/12/2026); ba giới hạn này sửa được ở trang Cài đặt

- [x] Bước chuẩn bị gửi request độc lập song song; mức song song của local và cloud sửa ở Cài đặt, có nút đo và gợi ý (15/12/2026)

- [x] Worker dùng chung bản sách đã đọc và kết quả chia batch; lọc glossary bằng so chuỗi trước regex; 16 batch song song từ 69–90 giây xuống 7,9 giây (15/12/2026)

- [x] Glossary từ tín hiệu định dạng: cụm in nghiêng hoặc đậm ở lần xuất hiện đầu, model lọc, ưu tiên khi xếp hạng; glossary khớp dạng số nhiều (15/12/2026)

- [x] PDF giống sách in: không lặp dấu đầu dòng, footer chẵn/lẻ có tên chương và mục, nhận diện Chapter dưới Part, hình mở chương đi cùng chương (15/12/2026)

### Validation
- [x] Đủ ID, không thừa, không trùng
- [x] Placeholder khớp với nguồn
- [x] Tỷ lệ độ dài bản dịch so với nguồn
- [x] Phát hiện câu còn sót ngôn ngữ nguồn: đếm từ chức năng của ngôn ngữ nguồn (Anh, Pháp, Đức, Tây Ban Nha) trong bản dịch, từ 3 từ thì gắn cờ "cần xem lại" (14/12/2026)
- [x] Bản dịch còn chữ Hán/Kana/Hangul/Kirin/Ả Rập/Hebrew của bản gốc, hoặc chữ CJK lạ không có trong bản gốc: dịch lại, hết số lần thử thì gắn cờ "cần xem lại"; tỷ lệ độ dài theo ngôn ngữ nguồn (Trung, Nhật) (15/12/2026)
- [x] Retry theo loại lỗi, tách nhỏ batch khi lỗi lặp lại

### Script
- [x] Script dịch một chương từ `source.ir.json`, không cần Temporal (`abt-translate`, `scripts/translate-book.sh`)

**Điều kiện qua:** một chương dịch đủ đoạn, placeholder khớp 100%.

---

## Giai đoạn 3 — Render

- [x] Chọn WeasyPrint (DECISIONS: Feature 3.1); không làm prototype Typst
- [x] Sinh `render.ir.json` từ nguồn + bản dịch đã chọn
- [x] Dàn trang: heading, đoạn, list, bảng, hình + caption, code (bản thử WeasyPrint, Feature 3.1)
- [x] Footnote cuối trang (`float: footnote` của WeasyPrint, 12/12/2026)
- [x] Mục lục, header, footer, số trang: số trang, mục lục có số trang khi có từ 3 heading, bookmark PDF, header là heading gần nhất (14/12/2026)
- [x] Hạn chế widow/orphan, giữ heading cùng đoạn sau (`orphans`/`widows` 2, `break-after: avoid` cho heading)
- [x] Ba profile: `compact`, `balanced`, `comfortable` (Feature 4.1)
- [x] Xử lý bảng quá rộng: chữ trong ô được ngắt ở bất kỳ đâu khi cần, QA báo trang tràn lề (12/12/2026); chưa thu nhỏ hay xoay ngang (chưa gặp bảng nào cần)
- [x] QA: glyph thiếu, trang trống, tràn lề, số đoạn khớp IR, heading cuối trang (14/12/2026)
- [x] Lưu kết quả QA vào `renders.qa_report` (Feature 4.2)

**Điều kiện qua:** PDF chương mẫu không có lỗi QA.

---

## Giai đoạn 4 — Temporal, Redis, UI

### Workflow
- [x] `BookJobWorkflow`: extract → chuẩn bị → dịch từng chương → render. Batch không vắt qua chương, thư viện hiện "Chương i/n" (15/12/2026)
- [x] Extract theo lô 20 trang (`extract.batch_pages`) rồi gộp, trong activity `extract`: lô xong được lưu ra đĩa và dùng lại khi activity thử lại; tiến độ trang hiện ở thư viện; converter Docling dựng một lần mỗi tiến trình (15/12/2026). Không tách thành workflow riêng
- [x] Bước chuẩn bị (activity `prepare` trong `BookJobWorkflow`, Feature 2.2): nghiên cứu web, tóm tắt sách, glossary, bảng xưng hô, tự duyệt, chỉ chờ duyệt khi bật tùy chọn. Không tách workflow riêng
- [x] Không dùng child workflow theo chương: chương chạy lần lượt trong `BookJobWorkflow`, giới hạn số batch cùng lúc dùng chung (DECISIONS 15/12/2026)
- [x] `RenderWorkflow`: render lại được với profile khác (Feature 4.2)
- [x] `ApplyRevisionWorkflow`: dịch lại có chọn lọc các đoạn bị ảnh hưởng sau khi sửa toàn cục (Feature 4.2: `RevisionWorkflow`)
- [x] Ba task queue `cpu`, `gpu`, `io` với worker riêng (Feature 4.2)
- [x] Heartbeat cho activity gọi model (Feature 4.2)
- [x] Retry policy theo loại lỗi (Feature 4.2)
- [x] Continue-as-new ở ranh giới chương khi Temporal gợi ý (lịch sử dài); đã thử bằng ngưỡng 40 event: chạy tiếp đúng từ chương sau, không mất tiến độ (15/12/2026)
- [x] Signal: pause, resume, cancel, đổi provider, duyệt glossary (Feature 4.2: pause, resume, cancel, đổi provider qua Temporal; Feature 2.2: duyệt ghi chú dịch bằng resume)

### Nghiên cứu sách trên web
- [x] SearXNG tự host trong Docker Compose (Feature 2.2)
- [x] Định danh sách: ISBN (kiểm tra số kiểm) ở 8 trang đầu và 8 trang cuối, ưu tiên ISBN-13; có ISBN thì tra thêm theo ISBN và cache book brief theo ISBN, không có thì theo tên sách và tác giả (15/12/2026)
- [x] Tìm kiếm trong activity `prepare`, đọc trước các trang thuộc `research.preferred_domains` (Wikipedia, fandom, Britannica, Goodreads) (Feature 2.2)
- [x] Đọc nội dung chính bằng trafilatura (Feature 2.2)
- [x] Tổng hợp book brief theo định dạng dòng `SUMMARY`/`CHARACTER`, lưu danh sách nguồn của cả brief (Feature 2.2). Không gắn URL cho từng câu (DECISIONS 15/12/2026)
- [x] Cache book brief theo định danh sách (`book_briefs`) (Feature 2.2)
- [x] Bỏ qua bước này khi lỗi mạng hoặc không có kết quả (Feature 2.2; ghi lý do vào `research_message`)
- [ ] Test: trang web chứa prompt injection, sách không có thông tin trên web

### Glossary
- [x] Map: LLM trích tên riêng, thuật ngữ từ từng đoạn khoảng 3K token (Feature 2.2)
- [x] Tín hiệu từ extraction: in đậm/nghiêng lần đầu xuất hiện, LLM duyệt ứng viên (15/12/2026, `docs/design/phase-2/03-formatting-term-signals.md`)
- [x] Tín hiệu từ extraction: font monospace thành dấu `code` (cờ monospace của PDF hoặc tên font khớp `text.code_fonts`); chữ trong dấu code được trả về nguyên văn sau khi dịch, đoạn chỉ có code không gửi đi dịch, khối code giữ xuống dòng và thụt lề (15/12/2026)
- [x] Tín hiệu từ extraction: viết tắt được định nghĩa dạng "tên đầy đủ (VIẾT TẮT)" (chữ đầu của tên đầy đủ, bỏ `abbreviation_skip_words`, khớp chữ viết tắt) được đưa vào danh sách cụm cho model duyệt cùng chữ in nghiêng/đậm; Pro Git: VCS, CVCS, DVCS, GPG, ACL, CRLF (16/12/2026)
- [ ] Reduce: chuẩn hóa, gộp alias, đếm toàn văn bằng Aho-Corasick, lemmatize
- [x] Lọc theo tần suất và xếp theo số chương: giữ thuật ngữ có từ `min_term_count` (2) lần, xếp theo số chương có thuật ngữ rồi số lần, giữ `max_terms` (300) mục (15/12/2026). Không loại thuật ngữ chỉ ở một chương: tuyển tập truyện ngắn mất tên nhân vật chính ("Jig", 2 lần, 1 truyện)
- [x] Đề xuất bản dịch theo lô kèm câu ví dụ đầu tiên và tóm tắt sách (Feature 2.2)
- [x] Rà soát cả glossary sau khi dịch thuật ngữ: thuật ngữ cùng từ gửi chung một request (150 mục), model sửa cặp thuật ngữ lệch nhau, bản dịch từng chữ khó hiểu, tên sản phẩm bị dịch, và xoá mục chỉ là từ thường (15/12/2026)
- [ ] Tra từ điển Hán-Việt cho tên tiếng Trung (hiện chỉ có quy tắc trong prompt: tên tiếng Trung đọc Hán-Việt, Nhật Hepburn, Hàn Revised Romanization, Ả Rập/Hebrew phiên âm Latin)
- [x] Tự duyệt glossary; tùy chọn duyệt trước khi dịch (Feature 2.2)

### Bảng xưng hô (sách văn học)
- [x] Danh sách nhân vật và hồ sơ: giới tính, vai trò, tuổi tương đối (trẻ em, trẻ tuổi, trưởng thành, lớn tuổi), gửi kèm khi suy luận xưng hô và hiện ở trang Ghi chú dịch (15/12/2026)
- [x] Tìm cặp nhân vật xuất hiện cùng nhau trong `pair_window_blocks` đoạn, giữ `max_pairs` (24) cặp nhiều nhất (Feature 2.2)
- [x] Suy luận xưng hô theo cặp, theo khoảng chương, kèm evidence: 3 đoạn trích rải đều trong sách, ghi số chương; model thêm dòng "từ chương N" khi cách xưng hô đổi; khi dịch, mỗi batch chỉ nhận mục đang có hiệu lực ở chương của nó; người dùng nhập/sửa "Từ chương" ở Ghi chú dịch (15/12/2026)
- [ ] Dùng dấu hiệu kính ngữ của ngôn ngữ nguồn (không làm: người dùng dịch tiếng Anh, DECISIONS 15/12/2026)
- [x] Thiết lập cấp cả cuốn: cách người kể gọi nhân vật, văn phong (Feature 2.2)

### Dịch theo thể loại
- [x] Prompt và quy tắc QA riêng cho sách kỹ thuật và văn học: prompt hệ thống theo thể loại (Feature 2.1), QA xưng hô chỉ cho văn học, kiểm tra số bị mất chỉ cho kỹ thuật (`review.number_genres`, 15/12/2026)
- [x] Translation memory: tìm đoạn tương tự trong pgvector, đưa vào prompt (11/12/2026)
- [x] Chỉ đưa vào prompt glossary và cặp xưng hô xuất hiện trong batch (Feature 2.2)
- [x] QA xưng hô theo từng chương bằng LLM, đánh dấu "cần xem lại" (15/12/2026). Chạy một lần sau khi dịch xong cả sách, không chen giữa các chương. Model phải nêu từ sai và từ đúng; chỉ giữ cờ khi từ sai nằm trong lời thoại, không theo sau bởi "ấy/ta/kia/nọ" (ngôi thứ ba), và từ đúng là từ trong bảng của đúng cặp nhân vật và vai (model chỉ khai cặp, vai, từ đã dùng; code tự tra bảng); bỏ từ số nhiều (chúng/bọn/các/mấy) và danh xưng trước tên. Mặc định chỉ chạy với hồ sơ cloud: với qwen3.5 9B cục bộ, 3 lần chạy trên cùng sách cho 0, 0 và 3 cờ (cờ sai người nói), lần chạy đầu với prompt cũ cho 21 cờ, đa số nhầm

### Redis
- [x] Token bucket RPM/TPM bằng Lua cho mỗi cloud provider (Feature 4.2)
- [x] Tiến độ qua Redis Stream `library-events` chung cho cả thư viện (Feature 4.2), thay cho `progress:{job_id}`
- [x] Glossary và book brief lưu ở Postgres (`glossary_terms`, `book_briefs`); không cần cache Redis

### API
- [x] Upload PDF, tạo document (Feature 4.1)
- [x] Tạo job: ngôn ngữ nguồn, thể loại, provider, model, profile render, tùy chọn tra cứu web, tùy chọn duyệt trước (Feature 2.2)
- [x] Điều khiển job: pause, resume, cancel, đổi provider (Feature 4.1)
- [x] Xem và sửa glossary, bảng xưng hô (Feature 2.2)
- [x] Xem và sửa bản dịch theo đoạn (Feature 4.1)
- [x] Dịch lại một đoạn (Feature 4.1)
- [x] Lịch sử chỉnh sửa của một đoạn (Feature 4.1)
- [x] Trả `layout.boxes` của block để frontend vẽ khung trên PDF gốc (Feature 4.1)
- [x] Sửa toàn cục: tạo revision, liệt kê đoạn bị ảnh hưởng, trả diff, chấp nhận hoặc bỏ (15/12/2026). Đổi thuật ngữ có dịch lại thì bản dịch mới thành đề xuất; nút "Đề xuất (N)" ở trang duyệt mở panel diff theo từ, nhận/bỏ từng đoạn hoặc tất cả; đoạn đã đổi sau khi đề xuất chỉ bỏ được
- [x] Xem book brief và nguồn (Feature 2.2)
- [x] SSE tiến độ, hỗ trợ kết nối lại từ ID cuối (Feature 4.2: Redis stream + `Last-Event-ID`)
- [x] Tải PDF kết quả và báo cáo QA (Feature 4.1)

### Web UI (React) — theo thiết kế Figma page v2

Khung chung
- [x] Thanh trên cùng: logo, Thư viện, Cài đặt (không dùng sidebar) (Feature 4.1)
- [x] Component dùng chung: Button (Primary, Secondary, Ghost), Chip (Neutral, Success, Warning) (Feature 4.1)

Thư viện
- [x] Bảng sách: bìa, tên, tác giả, số trang, thể loại, ngôn ngữ nguồn (Feature 4.1)
- [x] Tiến độ realtime qua SSE ngay trên dòng (bước hiện tại, phần trăm, thời gian còn lại) (Feature 4.1)
- [x] Nút tạm dừng, tải PDF, menu thêm trên từng dòng (Feature 4.1)
- [x] Tab lọc: Tất cả, Đang xử lý, Cần xem lại, Hoàn thành; ô tìm kiếm (Feature 4.1)
- [x] Nhấn vào dòng để mở màn Duyệt bản dịch (Feature 4.1)

Hộp thoại Thêm sách
- [x] Kéo thả hoặc chọn PDF, hiện dung lượng, số trang, có lớp văn bản hay không (Feature 4.1)
- [x] Hiện tên sách và tác giả nhận diện từ metadata (Feature 4.1)
- [x] Ngôn ngữ nguồn (điền sẵn theo nhận diện), thể loại, model (điền sẵn model mặc định) (Feature 4.1)
- [x] Mục "Tùy chọn khác": tra cứu web (bật), duyệt thuật ngữ trước khi dịch (tắt) (Feature 2.2)

Duyệt bản dịch
- [x] Thanh công cụ: quay lại, tên sách, chọn chương, tìm kiếm, nút "Cần xem lại" với điều hướng ‹ ›, mở bảng thuật ngữ, Xuất PDF (Feature 4.1; chọn theo tiêu đề vì chưa có cấu trúc chương)
- [x] Khung trái: PDF gốc bằng pdf.js, chuyển trang, thu phóng (Feature 4.1)
- [x] Lớp khung trong suốt theo `layout.boxes` đè lên trang PDF (Feature 4.1)
- [x] Khung phải: bản dịch dạng liền mạch; nút gạt xem PDF tiếng Việt (Feature 4.1)
- [x] Rê chuột đồng bộ hai chiều theo `block_id`; tự cuộn khi đoạn bên kia đang khuất (Feature 4.1)
- [x] Menu chuột phải: Sửa đoạn này, Dịch lại đoạn này, Đổi cách dịch thuật ngữ…, Lịch sử chỉnh sửa, Sao chép bản dịch (Feature 4.1)
- [x] Shift + chuột phải mở menu mặc định của trình duyệt (Feature 4.1)
- [x] Sửa tại chỗ: ô sửa ngay trong đoạn, Ctrl+Enter lưu, Esc hủy (Feature 4.1)
- [x] Gạch chân chấm cho thuật ngữ trong glossary; rê chuột xem bản dịch thống nhất (Feature 4.1)
- [x] Đánh dấu đoạn cần xem lại: viền vàng bên bản dịch, chấm vàng trên PDF gốc, kèm lý do (Feature 4.1)
- [x] Bảng Thuật ngữ & xưng hô trượt ra bên phải: tab Thuật ngữ, Xưng hô, Văn phong (15/12/2026; xưng hô và văn phong áp dụng cho các đoạn dịch sau, đoạn đã dịch dùng "Dịch lại đoạn này")
- [x] Sửa toàn cục: nhập cách dịch mới, xem số đoạn bị ảnh hưởng và diff, cảnh báo đoạn đã sửa tay, nút dịch lại (Feature 4.1, glossary tay; diff và nhận/bỏ từ 15/12/2026)
- [x] Hiển thị xung đột khi bản dịch lại khác đoạn đã sửa tay: dịch lại đoạn đã sửa tay phải xác nhận; Lịch sử chỉnh sửa có nút "Dùng bản này" để khôi phục mọi phiên bản (14/12/2026). Đổi thuật ngữ toàn sách vẫn bỏ qua đoạn đã sửa tay
- [x] Tùy chọn hiện khung trích xuất (ảnh debug) trên PDF gốc (Feature 4.1)

Hộp thoại Xuất PDF
- [x] Kết quả QA: thiếu font, trang trống, số đoạn khớp (Feature 4.1)
- [x] Cảnh báo số đoạn còn cần xem lại, có link quay về đoạn đó (Feature 4.1)
- [x] Kiểu dàn trang (Gọn, Cân bằng, Thoáng), khổ giấy, tùy chỉnh phông chữ, cỡ chữ, lề (Feature 4.1)
- [x] Render lại và tải PDF (Feature 4.1)

Cài đặt
- [x] AI local: chọn Ollama hoặc vLLM, địa chỉ API, model, kiểm tra kết nối (Feature 4.1)
- [x] Cloud API: địa chỉ API, model, API key (lưu cục bộ, không hiển thị lại), kiểm tra kết nối (Feature 4.1)
- [x] Model chọn sẵn khi thêm sách (Feature 4.1)

**Điều kiện qua:** dịch xong một cuốn; kill worker giữa chừng vẫn resume đúng.

---

## Giai đoạn 5 — Kafka

- [x] Cluster 3 broker KRaft, `replication.factor=3`, `min.insync.replicas=2` (Feature 5.1)
- [x] Bảng `outbox`, ghi event cùng transaction với dữ liệu nghiệp vụ (Feature 5.1)
- [x] Outbox relay (`FOR UPDATE SKIP LOCKED`) (Feature 5.1)
- [x] Topic `book.document.events`, `book.translation.events`, `inference.usage`, `*.dlq` (Feature 5.1)
- [ ] Event envelope và schema Pydantic có test tương thích ngược (Feature 5.1: envelope, schema và xuất JSON Schema; chưa có test tương thích)
- [x] Consumer `cost-meter`: cộng dồn token và chi phí (Feature 5.1)
- [x] Consumer `tm-indexer`: tính embedding cho đoạn đã duyệt, ghi pgvector (Feature 5.1)
- [x] Consumer `audit-log`: ghi nhật ký thay đổi (Feature 5.1)
- [x] Consumer `notifier`: báo job xong hoặc lỗi (Feature 5.1)
- [x] Chống trùng bằng `processed_events`, đẩy lỗi quá 5 lần sang DLQ (Feature 5.1)
- [x] Kafka UI (Feature 5.1)

**Điều kiện qua:** 4 drill Kafka đạt kết quả mong đợi. (10/12/2026: đạt 4/4, drill tắt hẳn rút gọn còn 3 phút; `docs/drills/2026-12-10-kafka.md`)

---

## Giai đoạn 6 — Hoàn thiện

### Observability
- [x] Trang Hệ thống trong web: trạng thái dịch vụ, dashboard Grafana nhúng, dung lượng lưu trữ theo sách và tải tệp; Temporal UI, Kafka UI, SeaweedFS filer mở tab mới (15/12/2026)
- [x] OpenTelemetry trace từ API tới worker và Kafka (Feature 6.1)
- [x] Dashboard: tổng quan, pipeline, inference (token, chi phí theo model ở thẻ Mức sử dụng), Kafka (Feature 6.1), hệ thống: GPU, Redis, chờ rate limit (11/12/2026); chưa có CPU/RAM của WSL2
- [x] Cảnh báo: outbox tồn đọng, DLQ có message, consumer lag, tỷ lệ `InvalidOutput` cao (Feature 6.1)

### Benchmark
- [x] Ollama ở mức đồng thời 1, 2, 4, 8, 16: `docs/benchmarks/2026-12-14-ollama-concurrency.md` (song song không tăng throughput, đã chỉnh về 1). vLLM: `docs/benchmarks/2026-12-15-vllm-concurrency.md` (8 request cùng lúc, nhanh gấp 4.5 lần Ollama; service `vllm` profile `gpu-vllm`, `batch_concurrency` theo runtime)
- [ ] Chất lượng dịch theo cặp ngôn ngữ và thể loại (chấm tay)
- [x] Chi phí cloud cho một cuốn 300 trang: đo trên Pro Git 501 trang, khoảng 0,07 USD (`docs/benchmarks/2026-12-15-progit-500-pages.md`)
- [x] Thời gian end-to-end và peak RAM: Pro Git 501 trang 5 phút 40 giây, RAM WSL cao nhất 13 GB (cùng tài liệu)

### Failure drill
- [x] Worker chết giữa chừng (Feature 6.1: worker bị tạo lại hai lần giữa lúc chạy, workflow hoàn thành)
- [x] Mất 1 broker Kafka (Feature 5.1)
- [x] Mất 2 broker Kafka (Feature 5.1)
- [x] Kafka tắt hẳn 30 phút (thực tế tắt gần 3 ngày, đạt; `docs/drills/2026-12-10-kafka.md`)
- [x] Redis mất dữ liệu (`docs/drills/2026-12-12-postgres-redis.md`)
- [x] Cloud API trả 429 liên tục (`docs/drills/2026-12-12-model-output-and-429.md`)
- [x] Model trả JSON hỏng (`docs/drills/2026-12-12-model-output-and-429.md`)
- [x] Postgres khởi động lại (`docs/drills/2026-12-12-postgres-redis.md`)

### Tài liệu và CI
- [x] ADR cho mọi quyết định lớn: `docs/adr/` (ADR-001 đến ADR-020, mục lục trong `docs/adr/README.md`) (16/12/2026)
- [x] CI chạy `uv run pytest`: unit test trong `packages/*/tests` (bảng HTML, ghép chữ và code, khôi phục code/chữ hoa/LaTeX, ISBN, viết tắt, thứ tự thuật ngữ, đọc reply) và integration `tests/integration` (Translator với provider giả: dịch, giữ code, thử lại khi reply hỏng, mất footnote, kiểm tra số, cache) (16/12/2026)
- [ ] End-to-end qua API và worker với provider giả (cần stack Docker; chưa làm)
- [x] README có sơ đồ kiến trúc (mermaid, 12/12/2026)
- [ ] Video demo

**Điều kiện qua:** đạt Definition of Done trong spec.
