# Nhật ký quyết định

Ghi nối tiếp mọi quyết định đã thống nhất giữa người dùng và AI. Mỗi dòng: ngày, quyết định, phương án bị loại. Quyết định lớn về kiến trúc vẫn viết ADR riêng trong `docs/adr/`.

AI phải đọc file này trước khi đề xuất thiết kế, và không được đề xuất lại phương án đã bị loại trừ khi người dùng yêu cầu.

## Cấu trúc dự án (11/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Scaffold gồm folder + file khung (pyproject, `__init__.py`, package.json), chưa có logic | Chỉ folder; scaffold chi tiết |
| Python monorepo quản lý bằng **uv workspace**, một `uv.lock` ở gốc | Conda + pip -e; Poetry |
| Layout `src/`, tên import có tiền tố `abt_` | Namespace `abt.*`; tên trơn |
| 4 consumer Kafka trong **một** package `abt_consumers`, 4 entrypoint | 4 package riêng |
| Thêm `packages/storage` (DB, MinIO, Redis) và `packages/orchestration` (Temporal) | Gộp vào `core`; đặt trong `apps/api` |
| Thêm `packages/preparation` (research, glossary, xưng hô, tóm tắt) | Gộp vào `translation` |
| Frontend **TypeScript + pnpm** | npm; JavaScript |
| Unit test trong từng package, `tests/` gốc cho integration, e2e, fixtures | Toàn bộ test ở `tests/` gốc |
| Chưa tạo Dockerfile; viết khi service có code thật | Dockerfile rỗng |

## Feature 1.1 — Kiểm tra PDF (16/11/2026)

Chi tiết: `docs/design/phase-1/01-pdf-inspection.md`.

| Quyết định | Phương án bị loại |
| --- | --- |
| Schema đặt trong `abt_contracts.ir` | Đặt trong `abt_extraction` |
| Báo cáo đủ 4 nhóm: tài liệu + trang, font, cờ trang, hệ chữ | Bỏ bớt nhóm |
| Trang scan: ảnh phủ + (chữ ít hoặc chữ ẩn), phân biệt 2 loại (nguồn dữ liệu đổi ở phiên bản 2) | Chỉ theo số ký tự |
| ~~Nhiều cột: heuristic tìm gutter theo dòng chữ~~ (thay bởi phiên bản 2) | Phân cụm mép trái block; để Docling lo |
| Chữ dọc: hướng dòng + tỷ lệ ký tự theo ngưỡng (nguồn dữ liệu đổi ở phiên bản 2) | Có một dòng dọc là đánh dấu |
| Ngưỡng trong **file YAML** đi kèm package, bắt buộc đủ key, không có default trong code | Pydantic settings + env; tham số hàm |
| CLI `abt-extract inspect`, dùng argparse | Typer; chỉ có hàm thư viện |
| Lỗi raise rõ ràng; PDF được tự sửa vẫn chạy, ghi `repaired: true` | Từ chối PDF đã tự sửa |
| Phân loại hệ chữ bằng thư viện `regex` | fontTools; tự viết bảng dải Unicode |
| PyMuPDF `>=1.28.2,<1.29` (25/11/2026) | `pymupdf>=2.1,<3` (kéo theo onnxruntime, pymupdf-layout, pymupdf4llm; không có wheel macOS Intel) |

## Feature 1.1 phiên bản 2 — Đổi sang layout model (25/11/2026)

Lý do: thử Docling + Heron trên `data/1506.02640v5.pdf` (bài báo 2 cột) cho kết quả vùng tốt hơn hẳn heuristic gutter (heuristic sót 4/9 trang 2 cột).

| Quyết định | Phương án bị loại |
| --- | --- |
| Thay cả 3 heuristic (nhiều cột, scan, chữ dọc) bằng kết quả Docling | Chỉ thay heuristic nhiều cột; bỏ phát hiện nhiều cột khỏi inspect |
| Tín hiệu: vùng của Heron + lớp chữ của `docling-parse` (`rendering_mode`, hướng khung chữ). PyMuPDF chỉ còn đọc thông tin tài liệu (font, metadata, outline, `repaired`, ảnh) | Chỉ dùng vùng của layout model (không phân biệt được trang scan với ảnh toàn trang, mất phân loại 2 kiểu scan) |
| Số cột = số vùng thân bài lớn nhất đứng cạnh nhau trên cùng một dải ngang; gutter là khoảng trống giữa chúng | Chiếu gutter trên vùng Heron; không tính số cột |
| Hậu xử lý thứ tự đọc (trang 1 bị đọc cột phải trước) làm ở feature "Bố cục", theo hệ chữ chính, không làm trong 1.1 | Gộp vào Feature 1.1 |
| Thiết bị chạy Heron là key bắt buộc `device` trong YAML; file mặc định để `cuda` theo yêu cầu người dùng (máy có RTX 3060), khác spec 6.2 (CPU). `cuda` mà không có GPU thì báo lỗi | Tự chọn `auto` (dự phòng ngầm); luôn CPU |
| Trọng số Heron tải trước bằng `docling-tools models download layout`, trỏ bằng key bắt buộc `artifacts_path`; chạy offline, thiếu model thì báo lỗi | Docling tự tải từ Hugging Face lần đầu (cần mạng, nhánh `main` không ghim) |
| `docling>=2.152.0,<2.153` | `docling>=2.152,<3` |
| Cờ scan dùng độ phủ ảnh nhúng của `docling-parse` + chữ hiện/ẩn của `docling-parse`. Đã kiểm chứng: trên trang scan thật Heron chỉ khoanh hình minh họa (7–13% trang), ảnh nhúng phủ 100% | Dùng vùng `picture` của Heron phủ kín trang |
| Số ảnh và độ phủ ảnh cùng lấy từ `docling-parse` | Số ảnh từ PyMuPDF |
| Nhãn thân bài để đếm cột: `text`, `list_item`, `section_header`, `formula`, `footnote`, `caption`; `min_shared_height_pt: 24`; `score_threshold: 0.3` (trong YAML) | — |
| Chữ ẩn = `rendering_mode` 3 hoặc 7 | — |
| `artifacts_path` tương đối tính từ thư mục chạy lệnh | Tương đối theo vị trí file YAML |
| Tọa độ và hướng chữ theo trang đã xoay | Theo trang chưa xoay (phiên bản 1) |
| `schema_version` giữ `"1.0"` | Tăng lên `"2.0"` |
| Tạm giữ engine torch (transformers) cho Heron; chưa chuyển sang ONNX. Kết quả nghiên cứu: `docs/benchmarks/2026-11-25-heron-onnx.md`. Xem lại khi Docling bỏ được import torch bắt buộc, hoặc khi quyết định về TableFormer (cần torch) (25/11/2026) | ONNX chạy GPU qua pipeline tự viết (2.8 GB); ONNX chỉ chạy CPU (0.8 GB) |

## Feature 1.1b — Ảnh xem layout (25/11/2026)

Chi tiết: `docs/design/phase-1/02-layout-preview.md`.

| Quyết định | Phương án bị loại |
| --- | --- |
| Subcommand riêng `abt-extract layout`, dùng lại `analyse_layout` | Cờ `--debug-images` trong `inspect`; để tới mục "ảnh debug" của phần Đầu ra |
| Vẽ vùng thô của Heron: nhãn, độ tin cậy, màu theo nhãn; chưa vẽ thứ tự đọc | Vẽ phần tử sau khi ráp kèm thứ tự đọc của Docling; vẽ cả hai |
| Chỉ xuất PNG, mỗi trang một file trong `<out>/layout/` | Thêm `layout.json`; thêm `index.html` |
| Tham số vẽ là mục bắt buộc `preview` trong `inspection.yaml` | File `layout_preview.yaml` riêng; đổi tên thành `extraction.yaml` |

## Repo (25/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| `data/` (PDF mẫu) và `models/` không commit, nằm trong `.gitignore` | Commit PDF mẫu vào repo |

## Feature 1.2 — Kiến trúc extractor (25/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Phạm vi: lát cắt chạy được từ đầu đến cuối gồm schema IR phiên bản đầu (`BookDocument`, `Block`, `Layout`), interface `Extractor` và cơ chế chọn backend, backend `docling` tối thiểu (mỗi vùng layout là một block), lệnh `abt-extract extract` ghi `source.ir.json` | Chỉ schema và interface; làm đủ cả hai backend |
| Bỏ hoàn toàn backend `pymupdf-heuristic`, sửa spec và FEATURES; ADR-014 dẫn chứng bằng so sánh ở Feature 1.1 | Hoãn sang phần Kiểm thử; làm bản tối thiểu ngay |
| Interface hai bước: `extract_pages(pdf, first_page, last_page) -> list[PageExtraction]` cho một lô trang, `assemble(source, pages) -> BookDocument` cho các bước toàn cuốn; CLI chạy cả sách trong một lô | Một hàm `extract(pdf) -> BookDocument` |
| Schema `Block` phiên bản đầu chỉ có các trường tính được: `id`, `seq`, `type`, `text`, `layout.boxes`, `layout.confidence`; thêm trường khác theo minor version | Khai báo đủ trường theo spec, để giá trị rỗng |
| Ánh xạ nhãn Docling → `type` nằm trong YAML, phủ đủ 31 nhãn, không có mặc định. Header/footer giữ thành block `page_header`/`page_footer` (spec đã cập nhật) | Bỏ header/footer ngay khi extract |
| Block lấy từ tài liệu Docling đã ráp: `seq` theo thứ tự đọc của Docling, `text` là chữ của Docling, bỏ phần tử nằm trong hình/bảng, phần tử nhiều `prov` thành block nhiều box, `confidence` = nhỏ nhất của các vùng thô ghép theo trang + bbox, header/footer lấy từ lớp furniture | Vùng thô sắp trên→dưới, trái→phải; vùng thô theo thứ tự model |
| Cấu hình của `extract` là mục bắt buộc `extract` trong `inspection.yaml` (có `label_map`) | File `extract.yaml` riêng |
| Chọn backend bằng key bắt buộc `extract.backend`; tên lạ → `InspectionConfigError` | Tham số CLI `--backend` |
| Chi tiết khi duyệt thiết kế (26/11/2026): kết quả trung gian tên `BatchExtraction` (block có thể trải qua 2 trang trong một lô); `SourceInfo` chuyển sang `ir/common.py`; `analyse_layout` tách thành `run_docling(...) -> ConversionResult`; `figure`/`table` có `text = ""`; `id` = `b_` + tối thiểu 6 chữ số; xóa package rỗng `backends/pymupdf_heuristic/` | `PageExtraction` gắn theo trang |

## Feature 1.3 — Hậu xử lý thứ tự đọc (26/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Feature "Bố cục" chỉ làm hậu xử lý thứ tự đọc; các mục nhận vùng, thứ tự Docling + `confidence`, header/footer coi như xong qua Feature 1.2; TableFormer là feature riêng làm sau | Làm cả thứ tự đọc và TableFormer; TableFormer trước |
| Đơn vị sắp xếp là từng vùng thô của Heron (chữ từ cell của vùng), mỗi vùng một block một box; nối đoạn chuyển sang feature "Ghép đoạn". Thay phần "block lấy từ tài liệu Docling đã ráp" của Feature 1.2. Lý do: trên `data/1506.02640v5.pdf`, thứ tự sai ở trang 1 làm Docling nối sai đoạn (`b_000019`, `b_000012`) | Giữ block Docling, sắp theo box đầu; tách vùng rồi tự nối lại ngay trong feature này |
| Tạm thời chỉ hỗ trợ sách tiếng Anh: thứ tự đọc luôn trái→phải, không có tham số ngôn ngữ hay hướng đọc. Đa ngôn ngữ (phải→trái, chữ dọc) làm sau khi có nhu cầu | Tham số `--lang` + danh sách `rtl_languages`; tự suy từ hệ chữ chính; key `reading_order.direction` trong YAML |
| Thuật toán (đã chọn, chưa làm): recursive XY-cut ưu tiên cắt ngang; header đầu trang, footer cuối trang | Chia dải + `count_columns` |
| **Tạm dừng feature này (26/11/2026)** theo yêu cầu người dùng: giữ thứ tự đọc của Docling. Câu hỏi còn mở khi làm tiếp: cách tránh cắt nhầm ở khe ngang thẳng hàng giữa hai cột (ngưỡng độ cao khe; chỉ cắt ngang khi vùng rộng chặn khe dọc; chấp nhận rủi ro) | — |
| **Làm tiếp (12/12/2026, người dùng cho làm, AI tự quyết chi tiết)**: XY-cut trên block Docling (box đầu), sau khi lấy block, trước bước lấy chữ; header đầu trang, footer cuối trang. Khe ngang thẳng hàng: một hàng được đọc chung với nhóm hàng trước khi một trong hai có ≥2 cột và khi gộp vẫn giữ số cột đó. Thiết kế: `docs/design/phase-1/07-reading-order.md` | Dùng vùng thô của Heron rồi tự ráp lại (phải viết lại bước nối dòng của Docling); ngưỡng độ cao khe ngang (cắt nhầm vẫn xảy ra khi khe hai cột trùng nhau); gộp mọi hàng có khe dọc chung (dòng "where" ngắn dưới công thức bị coi là một cột) |

## Feature 1.4 — Cấu trúc bảng (26/11/2026)

Số liệu: `docs/benchmarks/2026-11-26-table-structure.md`.

| Quyết định | Phương án bị loại |
| --- | --- |
| Nhận diện bảng bằng VLM local `qwen3.5:9b` qua Ollama (cắt vùng bảng thành ảnh, VLM trả HTML), kèm bước kiểm tra chữ với text layer của PDF. Trên mẫu 3 bảng, đây là cấu hình duy nhất đúng cả 3 | TableFormer V1 `fast`/`accurate` (hỏng bảng có công thức); TableFormer V2 (hỏng cả 3); hỗ trợ cả TableFormer và VLM; `gemma4` (bịa chữ, chép lặp hàng) |
| Nội dung bảng lưu thành cấu trúc ô trong IR (`table.rows`, mỗi ô có `text`, `header`, `row_span`, `col_span`), IR lên `1.1`; HTML của VLM được phân tích khi extract | Lưu nguyên HTML vào `text`; lưu Markdown |
| Kiểm tra chữ VLM với text layer (độ chính xác và độ phủ theo tập từ, ngưỡng trong YAML). Không đạt thì giữ kết quả VLM, ghi `table.verified: false` kèm hai tỷ lệ, hạ `confidence`, cảnh báo ra stderr | Báo lỗi dừng extract; gọi lại VLM rồi mới đánh dấu |
| Gọi VLM qua API tương thích OpenAI (`/v1/chat/completions`), theo ADR-007; `base_url` và model trong YAML | API riêng của Ollama `/api/chat` |
| Tắt thinking (`table.vlm.reasoning_effort: none`); system/user prompt (kèm ví dụ mẫu) nằm trong YAML; `table.vlm.timeout_s` bắt buộc, quá hạn thì raise `TableRecognitionError` | Bật thinking (chậm gấp 4, có lần chạy quá 15 phút); prompt trong file riêng |
| Chi tiết khi duyệt thiết kế (26/11/2026): HTML của VLM không hợp lệ → lưu bảng rỗng (`rows: []`, `verified: false`, `precision = recall = 0`) và cảnh báo, không dừng pipeline. Lỗi gọi API (kết nối, HTTP, timeout, JSON sai) vẫn raise `TableRecognitionError`. Giữ thẻ trình bày trong ô (bỏ thẻ, giữ chữ); bảng nhiều box xử lý từng box rồi nối hàng; `confidence` khi không đạt = min(vùng, precision, recall); ngưỡng khởi đầu 0.9; dùng `httpx`; gửi tuần tự | HTML không hợp lệ thì dừng extract |
| Đối chiếu chữ (26/11/2026): đổi LaTeX sang chữ trước khi so (chữ Hy Lạp → ký tự Unicode, lệnh định dạng/cấu trúc bị bỏ, lệnh khác giữ tên như `log`, `max`, `Pr`), và so trên multiset **ký tự** chữ/số thay vì từ. Lý do: bảng công thức trang 30 bị hạ recall 0.80 dù VLM đọc đúng | Chỉ đổi LaTeX, vẫn so theo từ; giữ nguyên cách bỏ lệnh LaTeX |
| Đổi LaTeX sang chữ bằng `pylatexenc` (`LatexNodes2Text`, `math_mode="text"`), cấu hình lệnh lạ giữ nguyên tên (`set_unknown_macro_spec`) vì mặc định nó xóa im lặng lệnh lạ như `\Pr` (26/11/2026) | Giữ code tự viết (chỉ biết chữ Hy Lạp và khoảng 40 lệnh định dạng) |

## Feature 1.5 — Chữ và định dạng trong vùng (26/11/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Phạm vi: chỉ lấy chữ kèm định dạng (PyMuPDF span trong vùng, placeholder, loại chữ trong hình). Ghép đoạn và cấu trúc (chương, caption, footnote) là hai feature riêng làm sau | Làm cả ghép đoạn; làm cả ba nhóm |
| Định dạng: in nghiêng, in đậm, link, dấu chú thích (theo spec), cộng công thức inline thành placeholder tự đóng (`<x1/>`); `marks` lưu chữ gốc từ PDF và bbox của cụm công thức | Chỉ 4 loại của spec; thêm cả code inline |
| Chuyển công thức (hiển thị và inline) sang LaTeX bằng VLM là feature riêng "Công thức", làm ngay sau feature này. Thử nghiệm: `qwen3.5:9b` đọc đúng 4/4 công thức hiển thị, 1–2 giây mỗi công thức; hiện mọi block `equation` đều có `text = ""` | Làm LaTeX ngay trong feature này; bỏ qua công thức inline |
| Nhận diện công thức inline bằng hai danh sách font trong YAML: `math_fonts` (chỉ dùng cho toán: `CMMI`, `CMSY`, `CMEX`, `MSAM`, `MSBM`…) luôn là toán; `ambiguous_fonts` (`CMR`, `CMBX`…) chỉ là toán khi nằm liền span toán trên cùng dòng. Span toán liền nhau gộp thành một cụm | Một danh sách font toán (`CM*`, `MS*`); cờ italic + ký tự toán Unicode |
| In nghiêng/đậm theo cờ PyMuPDF (`flags & 2`, `flags & 16`) cho span không phải toán (kiểm chứng khớp tên font trên 3 file mẫu). Kiểu phủ toàn bộ chữ của block thì không tạo placeholder | Mẫu tên font trong YAML; tạo placeholder cả khi phủ toàn block |
| Link: placeholder cho cả link URL (`href`) và link nội bộ (`page`, `point`); feature "Cấu trúc" đổi đích nội bộ thành `id` block | Chỉ link URL; không xử lý link |
| Dấu chú thích: span không phải toán, cờ superscript, chỉ gồm ký tự theo mẫu trong YAML (số, `*†‡§¶`) → `<fnN/>` với `label`. Số đầu của block `footnote` tách ra trường `footnote_label` (IR tăng minor) và xóa khỏi `text` | Để nguyên số đầu trong `text`; coi số đầu cũng là `<fnN/>` |
| Nối dòng trong một vùng: dòng trước kết thúc bằng chữ cái + `-` và dòng sau bắt đầu bằng chữ thường thì nối liền; giữ `-` nếu từ đã chứa `-` khác (từ ghép), ngược lại bỏ `-`; các dòng khác nối bằng dấu cách. Nối qua ranh giới vùng thuộc feature "Ghép đoạn". (`TEXT_DEHYPHENATE` của PyMuPDF không tác dụng trên file mẫu) | Tra từ điển; để nguyên gạch nối |
| Duyệt thiết kế (27/11/2026) kèm các chi tiết: gán span theo tâm, chọn box nhỏ nhất, loại span trong vùng bảng/hình/công thức; block không có span thì `text = ""`; lồng thẻ link > đậm > nghiêng; một bộ đếm chung cho `m`/`fn`/`x`; bỏ qua link không phải URI/nội bộ; danh sách font mặc định như thiết kế | — |
| Điều chỉnh khi triển khai (27/11/2026, báo trong Production Readiness Report): (1) số đầu của block `footnote` được nhận theo mẫu ký tự ngay cả khi không có cờ superscript (số đầu footnote trong file mẫu chỉ cao hơn 2 pt, PyMuPDF không gắn cờ); (2) đọc span với cờ tách chữ ghép (bỏ `TEXT_PRESERVE_LIGATURES`), vì `ﬁ`/`ﬂ` làm YOLO chỉ khớp 98.4% với chữ cũ; (3) link được gộp theo đích (URL hoặc trang + điểm), không theo ô link | — |

## Bản dùng thử end-to-end — Feature 2.1 Dịch thử, 3.1 Render thử (10/12/2026)

**Người dùng đã duyệt toàn bộ (10/12/2026), kể cả fallback khung đỏ.** Người dùng giao việc qua đêm ("sáng mai có bản dùng thử, kiếm vài sách kỹ thuật và văn học dịch thử") nên không phỏng vấn được; các quyết định dưới đây do AI chọn rồi được duyệt lại sau.

| Quyết định (AI chọn, đã duyệt) | Phương án bị loại |
| --- | --- |
| Làm bản thử chạy bằng 3 lệnh CLI nối nhau (`abt-extract extract` → `abt-translate` → `abt-render`), chưa có Temporal/Postgres/UI | Dựng ngay workflow Temporal; làm UI trước |
| Model dịch `qwen3.5:9b` qua Ollama, thinking tắt. Thử cùng 3 đoạn: `qwen3.5:9b` 9 giây, `gpt-oss:20b` 64 giây (không vừa 12 GB VRAM) và dịch sai "corpus" thành "korpus" | `gpt-oss:20b`; `gemma4` (đã bịa chữ ở Feature 1.4) |
| Không dùng ràng buộc JSON schema của Ollama: với `qwen3.5:9b`, `response_format` bị bỏ qua khi tắt thinking, còn khi bật thinking thì model sinh rác ("The 1990s was…") sau 123 giây. Thay bằng yêu cầu JSON trong prompt + kiểm tra chặt + retry. Chấp nhận JSON nằm trong đúng một khối ```` ```json ```` (model hay bọc như vậy) | `response_format: json_schema`; API riêng `/api/chat` với `format` (cũng bị bỏ qua khi `think: false`) |
| Batch: các item liền nhau, tối đa 2.500 ký tự hoặc 12 item; context = 2 đoạn nguồn trước đó | Batch theo section (chưa có cấu trúc chương/mục); mỗi đoạn một lần gọi |
| Ollama đang chạy với `num_ctx` = 4096 (API OpenAI-compatible không đặt được `num_ctx` theo request). Thêm `provider.context_window: 4096`: lời gọi có prompt + đầu ra chạm ngưỡng thì coi là lỗi đầu ra (retry, tách batch). Không tự sửa cấu hình Ollama của máy | Đặt `OLLAMA_CONTEXT_LENGTH` cho service; bỏ qua |
| Retry: batch lỗi định dạng/id → gửi lại tối đa 3 lần rồi dịch từng item; item sai placeholder → dịch lại riêng tối đa 3 lần | Tách đôi batch dần dần |
| Item vẫn lỗi sau mọi lần thử: ghi `status: failed`, `text: null`, kèm lỗi; lệnh chạy tiếp các block khác. Lỗi gọi API (mạng, HTTP, timeout) thì dừng lệnh ngay | Dừng cả lệnh khi một block lỗi (một đoạn khó làm hỏng cả đêm chạy) |
| **Fallback hiển thị, người dùng đã xác nhận (10/12/2026):** block `failed` được render bằng nội dung gốc trong khung đỏ có nhãn "Chưa dịch được" (không giấu lỗi). | Renderer từ chối render; bỏ trống block |
| Đánh dấu "cần xem lại" (không retry): tỷ lệ độ dài ngoài `[0.5, 3.0]` (nguồn ≥ 40 ký tự) hoặc bản dịch giống hệt nguồn. Chưa phát hiện câu còn sót tiếng Anh | Thêm thư viện phát hiện ngôn ngữ |
| Ô bảng: dịch từng ô có chữ (từ ≥ 2 chữ cái), ô số/ký hiệu giữ nguyên. Một ô lỗi → cả bảng `failed` | Dịch cả bảng dạng HTML một lần |
| Cache: file `translation-cache.jsonl` cạnh `render.ir.json`; key gồm chữ nguồn, system prompt, user template, model, context; chỉ ghi bản dịch đã qua kiểm tra | Không cache; SQLite |
| Render IR mới `RenderDocument` `1.0` (`abt_contracts/ir/translation.py`): IR nguồn + `translation` cho từng block (`status`, `text`, `cells`, `review`, `error`) | Ghi bản dịch vào file riêng, renderer đọc 2 file |
| Render bằng WeasyPrint 70 (HTML + CSS Paged Media), xuất cả `book.html`, `book.pdf` và trang đối chiếu `review.html`. Chưa prototype Typst | Typst; chỉ xuất HTML |
| Hình, công thức hiển thị và công thức inline được cắt thành ảnh từ PDF gốc (chưa có feature "Công thức") | Ghi chữ gốc của công thức; bỏ trống |
| Font: dùng font có sẵn trên máy có đủ dấu tiếng Việt (DejaVu Serif, Ubuntu Sans, DejaVu Sans Mono), khai báo trong YAML; chưa tải Noto như spec | Tải Noto Serif/Sans vào `packages/rendering/fonts` |
| Footnote đặt tại chỗ, chưa đưa xuống cuối trang; bỏ `page_header`/`page_footer` | Footnote cuối trang bằng `float: footnote` (chưa nối được dấu chú thích với footnote) |
| Sách thử (public domain hoặc mở, lưu ở `data/downloads/`, đã gitignore): *The Strange Case of Dr Jekyll and Mr Hyde* (Planet eBook, 96 trang, văn học); *Attention Is All You Need* (arXiv 1706.03762v7, 15 trang, kỹ thuật); cộng 3 file mẫu sẵn có | Wikisource export (máy chủ không trả lời); Project Gutenberg (không có PDF) |

### Sửa extraction khi chạy thử (10/12/2026, đã duyệt)

| Quyết định (AI chọn, đã duyệt) | Phương án bị loại |
| --- | --- |
| Gán span vào box theo khoảng ngang chứa tâm span + độ chồng dọc lớn nhất (≥ `text.min_vertical_overlap` = 0.3 tính theo chiều cao nhỏ hơn); hòa thì box nhỏ nhất. Lý do: PDF xuất từ Word có box Docling thấp hơn span nhiều, nên quy tắc "tâm nằm trong box" làm mất dòng đầu mọi đoạn (truyện mất 910 từ). YOLO và NLP không đổi chữ | Nới box thêm một khoảng cố định; dùng điểm baseline của span |
| Gạch nối mềm U+00AD: luôn nối liền dòng (kể cả qua box), xóa gạch mềm còn lại trong chữ | Giữ nguyên U+00AD trong `text` |
| Làm bản tối thiểu của "Ghép đoạn": nối đoạn bị ngắt trang/vùng khi đoạn trước kết thúc bằng chữ cái/số/`,`/`;`/gạch nối và đoạn sau bắt đầu bằng chữ thường, bỏ qua header/footer/hình/caption/footnote/bảng và số trang lạc ở giữa; cấu hình ở mục `merge` của `inspection.yaml`. Thiết kế: `docs/design/phase-1/06-paragraph-merge.md` | Chờ làm đủ feature "Ghép đoạn"; danh sách ký tự kết thúc câu (`terminal_chars`, lần thử đầu nối sai dòng kết thúc bằng URL ở YOLO) |
| Sau lần chạy đầu (10/12/2026): `json.loads(..., strict=False)` để nhận xuống dòng thô trong chuỗi JSON (model hay viết lời thoại nhiều dòng); thêm quy tắc prompt "item không có thẻ thì bản dịch không có thẻ" (model tự thêm `<m1>` vào câu không có thẻ) | Giữ JSON chặt; để validator bắt và retry |
| Đổi định dạng trao đổi với model từ JSON sang khối có đánh dấu: mỗi item là một dòng `@@ <id>` rồi đến chữ, model trả đúng định dạng đó (`item_marker` trong YAML). Lý do: model hay viết dấu `"` thẳng trong lời thoại tiếng Việt mà không escape, làm JSON hỏng (truyện 1/147 block, Jekyll 1 lỗi trong 8 batch đầu dù đã retry 3 lần). Đã cập nhật spec 7.2, 7.3 | Giữ JSON và tăng số lần retry; JSON schema của Ollama (bị bỏ qua với `qwen3.5:9b`, xem trên) |
| Sửa tự động chữ hoa/thường của tên thẻ trước khi kiểm tra placeholder (`<M1>` → `<m1>` khi nguồn có `<m1>`). Lý do: model viết hoa thẻ trong tiêu đề viết hoa toàn bộ, retry 3 lần vẫn sai | Để validator báo lỗi và retry |
| Ô bảng chứa LaTeX inline (`$...$`): thay mỗi đoạn LaTeX bằng `<xN/>` trước khi gửi, gắn lại sau khi dịch; ô chỉ có LaTeX (không có từ bên ngoài) không gửi. Lý do: với bảng công thức chương NLP, model trả "Do not translate." cho 4/6 hàng mà vẫn qua kiểm tra placeholder | Gửi nguyên LaTeX; thêm quy tắc prompt |
| Đổi câu prompt kỹ thuật "Never translate code, …" thành "Copy … unchanged …, never reply with a comment or instruction instead of a translation" (`trial-3`). Lý do: model trả nguyên văn "Do not translate." cho các ô chữ thường ("Method", "Length Reward") của bảng công thức | Thêm kiểm tra chuỗi cố định "Do not translate" |

## Feature 4.1 — Ứng dụng web: backend gọn + giao diện đầy đủ (10/12/2026)

**Chờ người dùng duyệt.** Người dùng yêu cầu "build luôn production, làm giao diện đầy đủ", cho phép tự push và merge, rồi vắng tới chiều nên không phỏng vấn được. Thiết kế: `docs/design/phase-4/01-web-app.md`.

| Quyết định (AI chọn) | Phương án bị loại |
| --- | --- |
| Backend một tiến trình: FastAPI + SQLite (SQLAlchemy, `packages/storage`) + một luồng nền chạy job lần lượt. Lý do: WSL chưa bật Docker Desktop integration (`docker` không chạy được trong WSL), máy không có Postgres, Redis, Temporal cài sẵn | Dựng ngay Temporal + Postgres + MinIO + Redis theo spec (không chạy được trên máy hiện tại); chỉ làm UI với dữ liệu giả |
| Tạo bảng bằng `create_all`, chưa dùng Alembic | Alembic migration ngay từ đầu |
| Trích xuất chạy trong tiến trình con (terminate được khi tạm dừng/hủy); dịch và render chạy trong tiến trình server | Mọi bước trong tiến trình server (không dừng được extraction); mọi bước là tiến trình con (khó báo tiến độ dịch) |
| `render.ir.json` vẫn giữ bản dịch hiện tại; bảng `block_revisions` giữ lịch sử. Ghi file nguyên tử, khóa theo sách. Đoạn sửa tay được áp lại sau khi chạy lại pipeline | Lưu từng block vào DB (đổi cả renderer); lưu bản sửa ra file riêng |
| Khởi động lại server: sách đang chờ/đang chạy tự xếp lại hàng đợi và chạy tiếp từ cache | Đánh dấu tạm dừng, chờ người dùng bấm tiếp tục |
| Lỗi bất kỳ trong job: sách chuyển `failed`, hiện thông báo lỗi trên dòng sách, nút "Thử lại" | Dừng luồng nền; bỏ qua lỗi |
| Glossary tay (người dùng thêm/đổi thuật ngữ trong màn duyệt); thuật ngữ có trong batch được đưa vào prompt và cache key. Đổi thuật ngữ thì dịch lại các đoạn chứa nó, trừ đoạn đã sửa tay | Chờ làm glossary tự sinh (Giai đoạn 4) rồi mới có bảng thuật ngữ; dịch lại cả đoạn đã sửa tay |
| "Dịch lại đoạn này" gọi model ngay trong request, bỏ qua cache; "Dịch lại N đoạn" theo thuật ngữ chạy nền và render lại sau khi xong | Mọi việc dịch lại đều chạy nền |
| Sửa tay: ô sửa là văn bản thô, thẻ định dạng (`<m1>…</m1>`) hiện nguyên; server kiểm tra thẻ khớp nguồn trước khi lưu, sai thì báo lỗi | Trình sửa WYSIWYG (contentEditable) |
| Không hiện các phần chưa có chức năng: tab Xưng hô, Văn phong; tùy chọn Tra cứu web, Duyệt thuật ngữ trước khi dịch | Hiện nút/tùy chọn bị vô hiệu hóa (placeholder UI, trái AGENTS.md mục 3) |
| Model khi thêm sách: model đã chọn của từng profile ở trang Cài đặt (AI local, Cloud API). Đổi model của sách: chuyển giữa các profile này | Lấy danh sách model trực tiếp từ server mỗi lần mở hộp thoại |
| Cloud: gửi `Authorization: Bearer <key>`, bỏ `reasoning_effort`, `context_window` 128.000, `max_output_tokens` 8.192 (`app.yaml`). `ProviderSettings.reasoning_effort` cho phép `null` | Dùng chung tham số Ollama cho cloud |
| API key lưu trong SQLite trên máy, API không bao giờ trả lại key (chỉ `has_api_key`) | Lưu vào file `.env`; hiển thị lại key đã che |
| Kiểu dàn trang (Gọn/Cân bằng/Thoáng), khổ giấy, phông thân bài nằm trong `app.yaml`; cỡ chữ và lề ghi đè được trong hộp thoại | Thêm profile vào `render.yaml` của package rendering |
| QA: ký tự thiếu trong phông thân bài (fontTools + `fc-match`), trang trống (PyMuPDF), số đoạn HTML so với IR (comment `<!--block:id-->` do renderer chèn). Thiếu ký tự là cảnh báo (WeasyPrint dùng phông khác của máy nếu có) | Kiểm tra glyph qua log của WeasyPrint; không làm QA |
| Nhận diện ngôn ngữ nguồn: tỷ lệ chữ cái theo hệ chữ, rồi đếm stopword cho ngôn ngữ Latin (danh sách trong `app.yaml`) | Thêm thư viện phát hiện ngôn ngữ |
| Routing bằng hash (`#/books/<id>`), không thêm thư viện router; icon `lucide-react`; pdf.js bản `legacy` (bản thường dùng `Map.getOrInsertComputed`, Chromium hiện tại chưa có) | react-router; tự vẽ icon SVG; pdf.js bản thường |
| Màn duyệt tải lười (code-split) để trang Thư viện không phải tải pdf.js | Một bundle duy nhất |
| Prompt lên `app-1` (thêm `{glossary}`), cache của bản thử không dùng lại | Giữ nguyên template, ghép glossary vào system prompt |

## Feature 4.2 — Backend phân tán: Postgres, S3, Temporal, Redis (10/12/2026)

**AI tự quyết theo quyền người dùng cho** ("bật docker rồi, tự quyết và làm ra sản phẩm hoàn chỉnh nhất"). Thiết kế: `docs/design/phase-4/02-distributed-backend.md`.

| Quyết định (AI chọn) | Phương án bị loại |
| --- | --- |
| Chạy toàn bộ bằng `docker compose`: postgres (pgvector pg18), temporal 1.32 + temporal-ui + job tạo schema/namespace, redis 8, s3, migrate, api, worker-cpu/gpu/io, ollama | Giữ bản một tiến trình + SQLite (Feature 4.1); chạy API/worker trên máy, chỉ infra trong Docker |
| S3 bằng SeaweedFS (`weed server -s3`), path-style, access key lấy từ `.env` | MinIO (image cộng đồng ngừng phát hành); Garage; lưu file trên volume chung |
| Ollama chạy trong container (profile `gpu-ollama`, mount thư mục model có sẵn của máy, `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_NUM_PARALLEL=2`); `context_window` của profile local lên 8192 | Gọi Ollama của máy qua `host.docker.internal` (Ollama của máy chỉ nghe 127.0.0.1); đổi cấu hình systemd của Ollama máy |
| Package mới `packages/library` (`abt_library`): domain dùng chung cho API và worker (settings, services, activities, worker runner). API và worker chỉ còn lớp mỏng | Để services trong `apps/api` và worker import từ API; mỗi worker tự chép code |
| `abt_orchestration` chỉ chứa workflow, enum, dataclass input; activity gọi theo tên (`Activity` StrEnum), không import code thực thi | Workflow import trực tiếp hàm activity (kéo theo docling/torch vào sandbox workflow) |
| Hàng đợi Temporal: `io` (workflow, trạng thái, lập kế hoạch, ghép bản dịch, dịch qua cloud), `gpu` (dịch qua model local), `cpu` (trích xuất, render). worker-cpu được cấp GPU vì docling dùng CUDA | Một hàng đợi cho tất cả; worker-gpu chạy docling |
| Input workflow chỉ mang ID và tùy chọn; dữ liệu lớn nằm trong Postgres/S3 | Truyền IR qua payload Temporal |
| Tạm dừng = signal; khi đang trích xuất thì hủy activity (chờ tiến trình con dừng) và chạy lại sau khi tiếp tục; khi đang dịch thì không bắt đầu batch mới. Hủy = cancel workflow. Đổi model = signal `set_profile`, batch chưa chạy dùng model mới | Terminate workflow khi tạm dừng rồi tạo workflow mới; chờ trích xuất xong mới dừng |
| Giữ tên bảng `books`, thêm cột khóa S3 (`source_ir_key`, `render_ir_key`, `render_id`, `workflow_id`, `source_sha256`); thêm bảng `jobs`, `translations` (cache), `batch_failures`, `renders`. Migration bằng Alembic (`abt-migrate`) | Đổi tên/tách bảng theo spec (`documents`, `document_versions`); `create_all` |
| Render IR lưu thành snapshot bất biến trên S3 (mỗi lần ghi một khóa mới), con trỏ `books.render_ir_key` đổi dưới `SELECT … FOR UPDATE` | Chuẩn hóa block/bản dịch thành bảng (đổi cả renderer); ghi đè một khóa S3 |
| Cache bản dịch chuyển vào bảng Postgres `translations` (`INSERT … ON CONFLICT DO NOTHING`) | Cache file trên S3; Redis |
| Redis: một stream `library-events` để SSE đẩy thư viện khi có thay đổi (thay polling DB), hỗ trợ `Last-Event-ID`; token bucket RPM/TPM (Lua) cho cloud API | Stream tiến độ riêng cho từng job như spec; polling DB như 4.1 |
| "Dịch lại đoạn này" và "Xuất PDF" chạy thành workflow, API chờ kết quả (giới hạn `wait_timeout_s`) | Gọi model/render ngay trong tiến trình API; trả job id rồi để UI tự theo dõi |
| Cấu hình infra qua biến môi trường `${VAR}` trong `app.yaml`; thiếu biến thì báo lỗi khi khởi động | Giá trị mặc định trong code; file cấu hình riêng cho Docker |
| Không chuyển dữ liệu SQLite cũ (`data/app/`) sang hệ mới | Viết script migrate dữ liệu 4.1 |
| Một image chung `ai-book-translator-app` (ubuntu 24.04, Python 3.12 qua uv, web build sẵn, phông DejaVu/Noto, pango) cho api, migrate và các worker | Image riêng cho từng service |
| Phông: bỏ "Ubuntu Sans" (bản 0.869 thiếu chữ Việt dựng sẵn như "ạ", "ệ"; QA của hộp thoại Xuất PDF báo 42 ký tự thiếu). Tiêu đề dùng "Noto Sans", lựa chọn thân bài thêm "Noto Serif", "Noto Sans"; image cài `fonts-noto-core` | Giữ Ubuntu Sans và để WeasyPrint tự lấy ký tự từ phông khác (tiêu đề lẫn hai phông) |

## Feature 2.2 — Chuẩn bị bản dịch: tóm tắt, thuật ngữ, xưng hô, văn phong (10/12/2026)

**AI tự quyết** (người dùng: "bỏ follow agent file đi, giờ hãy build production luôn"). Thiết kế: `docs/design/phase-2/02-book-preparation.md`.

| Quyết định (AI chọn) | Phương án bị loại |
| --- | --- |
| Bước `prepare` chạy giữa trích xuất và dịch, là một activity trên hàng đợi model của profile (gpu cho local, io cho cloud), có heartbeat; chạy một lần cho mỗi sách (`books.prepared_at`) | Chuẩn bị trong API khi upload; mỗi lần dịch lại đều chuẩn bị lại |
| Tra cứu web qua SearXNG tự host (container `searxng`, API JSON), lấy nội dung trang bằng trafilatura, ưu tiên Wikipedia/Goodreads…; kết quả cache theo định danh sách (SHA-256 của tên + tác giả, bảng `book_briefs`) | Gọi API tìm kiếm trả phí; để model tự "nhớ" về sách |
| Lỗi mạng khi tra cứu không làm hỏng job: ghi lý do vào `research_message`, chuẩn bị tiếp từ nội dung sách; lý do hiện rõ ở tab Tổng quan của trang Ghi chú dịch | Fail cả job khi SearXNG lỗi |
| Thuật ngữ tự sinh: model trích theo từng đoạn sách, đếm tần suất (giữ từ xuất hiện ≥ 2 lần, tối đa 150), rồi dịch theo lô; lưu `kind` (nhân vật/địa danh/tổ chức/thuật ngữ) và `origin` (manual/auto) | Chỉ dùng thuật ngữ người dùng nhập; NER bằng spaCy |
| Xưng hô (bảng `address_terms`, cặp người nói → người nghe) và văn phong chỉ sinh cho sách văn học; prompt dịch chỉ đưa các cặp có nhân vật xuất hiện trong lô (tối đa 8) | Đưa toàn bộ bảng xưng hô vào mọi prompt |
| Ghi chú (tóm tắt, văn phong, xưng hô) nằm trong prompt người dùng `app-2` và trong khóa cache bản dịch | Đặt trong system prompt; không đưa vào khóa cache |
| Chuẩn bị lại chỉ thay mục `auto`, giữ mục `manual` | Xóa hết rồi sinh lại |
| Tùy chọn "Duyệt thuật ngữ trước khi dịch": workflow tự tạm dừng ở bước `prepare` với thông báo "Chờ duyệt ghi chú dịch"; nút "Duyệt và bắt đầu dịch" gửi signal resume | Màn hình duyệt chặn riêng ngoài Temporal |
| Workflow đang chạy từ bản trước vẫn chạy tiếp: `workflow.patched("book-preparation")`, trường mới của input có giá trị mặc định | Terminate các workflow cũ khi nâng cấp |
| Trang "Ghi chú dịch" (`#/books/<id>/notes`) gồm 4 tab Tổng quan / Thuật ngữ / Xưng hô / Văn phong | Nhét vào bảng Thuật ngữ của màn duyệt |

## Feature 5.1 — Kafka: outbox, relay, consumer, DLQ (10/12/2026)

**AI tự quyết** (người dùng: "build production luôn"). Thiết kế: `docs/design/phase-5/01-kafka-events.md`.

| Quyết định (AI chọn) | Phương án bị loại |
| --- | --- |
| 3 node Kafka 4.4 (image `apache/kafka`) chạy chế độ kết hợp broker + controller (KRaft), RF=3, `min.insync.replicas=2`, heap 512MB, tắt auto-create topic; topic tạo bằng job `kafka-init` | 3 controller riêng + 3 broker (tốn RAM); Redpanda; Confluent image |
| Toàn bộ đường event nằm trong profile `kafka` (bật sẵn trong `COMPOSE_PROFILES` của `.env.example`); tắt profile thì outbox chỉ dồn lại, dịch vẫn chạy | Bắt buộc chạy Kafka |
| Outbox ghi cùng transaction với thay đổi nghiệp vụ qua `abt_storage.outbox.add_events`; `BookStore.update(events=...)`, `write_render` tự sinh `TranslationEdited` từ revision | Publish thẳng từ activity; trigger Postgres |
| Relay: `SELECT … FOR UPDATE SKIP LOCKED` theo thứ tự id, producer idempotent `acks=all`, flush rồi mới đánh dấu `published_at`; lỗi thì purge hàng đợi producer và rollback | Debezium/CDC; đánh dấu trước rồi gửi |
| Envelope và payload Pydantic trong `abt_contracts.events`, xuất JSON Schema bằng `abt-event-schemas` (lưu ở `packages/contracts/schemas/events`) | Avro + schema registry |
| `InferenceCompleted` gửi một lần cho mỗi activity (batch dịch, chuẩn bị, dịch lại đoạn), key là `job_id` | Một event cho mỗi request model |
| Consumer là một lệnh `abt-consumer <group>`, mỗi group một container; at-least-once, commit offset sau khi xử lý; chống trùng bằng `INSERT … ON CONFLICT DO NOTHING` vào `processed_events` trong cùng transaction với tác dụng; retry 5 lần (backoff ×2) rồi sang `<topic>.dlq` kèm header lý do | Auto commit; một tiến trình chạy cả 4 group |
| `cost-meter` cộng vào `usage_daily`; giá model cấu hình trong `kafka.prices` (USD/1M token), model không có giá tính 0 | Ghi cứng bảng giá provider |
| `tm-indexer` chỉ nhúng đoạn người dùng sửa tay (`kind=manual`), model `qwen3-embedding:0.6b` (1024 chiều) qua API `/v1/embeddings` của Ollama, chỉ mục HNSW cosine | Nhúng mọi đoạn đã dịch; dùng model embedding cloud |
| `notifier` chỉ báo job loại `book` (xong / lỗi): ghi Redis stream `notifications` → SSE `/api/notifications` → toast trên web; webhook tùy chọn `NOTIFY_WEBHOOK_URL` | Desktop notification của hệ điều hành; báo cả job dịch lại đoạn và xuất PDF |
| Trang Cài đặt có thẻ "Mức sử dụng model" (30 ngày, `/api/usage`) và số event outbox chưa gửi | Chỉ xem qua Kafka UI |
| Kafka UI: kafbat/kafka-ui v1.5.1 ở `127.0.0.1:8081` | Redpanda Console; AKHQ |

## Feature 6.1 — Observability và hoàn thiện production (10/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Một container `grafana/otel-lgtm` (Collector, Prometheus, Tempo, Loki, Grafana) trong profile `observability` | Năm container riêng (nặng và nhiều cấu hình hơn cho máy một người dùng); Grafana Cloud (dữ liệu ra ngoài) |
| Mọi process đẩy OTLP/HTTP (push), không có endpoint `/metrics` để scrape | Prometheus scrape từng process (worker không có HTTP server) |
| Lag và kích thước DLQ đọc bằng AdminClient trong `outbox-relay` | `kafka-exporter` (dùng sarama, rủi ro với Kafka 4); tính trong từng consumer (thiếu khi consumer chết) |
| Trace context lưu trong cột `outbox.trace_context`, relay chuyển thành header Kafka | Thêm trường vào `Envelope` (đổi schema event); không nối trace qua Kafka |
| Log JSON ra stderr luôn bật; OTLP chỉ bật khi có `OTLP_ENDPOINT` | Bắt buộc có lgtm mới chạy được |
| Cảnh báo gửi bằng webhook Grafana tới `POST /api/alerts` (token `ALERTS_TOKEN`), hiện thành toast trên web (11/12/2026) | Alertmanager riêng; chỉ xem trong Grafana; gửi thẳng `NOTIFY_WEBHOOK_URL` |
| GPU đọc bằng NVML trong `worker-cpu` (đã có quyền GPU), Redis đọc `INFO` trong `api` | `dcgm-exporter` (không chạy ổn trên WSL2); `redis_exporter` thêm một container |
| Dashboard provision chỉ đọc, sinh từ một script | Sửa tay trong UI (mất khi tạo lại container) |

## Translation memory trong prompt (11/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Tra memory theo từng batch chưa có cache, gửi tối đa 4 bản đã duyệt trong khối ghi chú | Tra cho cả batch đã cache (tốn embedding vô ích); tự chép bản đã duyệt khi trùng hệt (bỏ qua ngữ cảnh) |
| Dùng memory chéo sách cùng ngôn ngữ nguồn | Chỉ trong một sách (ít dữ liệu) |
| Bản tham khảo không vào khóa cache | Đưa vào khóa (memory đổi là mất cache cả sách) |
| Lỗi embedding làm activity lỗi và thử lại | Bỏ qua memory khi lỗi (che mất sự cố) |
| Healthcheck `ollama` kiểm có model (thư mục model mount trống sau khi Docker Desktop khởi động lại) | Không kiểm (lỗi chỉ lộ ra khi dịch) |

## Hình nằm cạnh nhau (11/12/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Các hình liên tiếp cùng trang, chồng nhau theo chiều dọc ≥ 50% hình thấp hơn và không chồng theo chiều ngang thì xếp một hàng (PDF, HTML, màn duyệt) | Mỗi hình một dòng; cắt cả vùng chứa các hình thành một ảnh (mất ID khối) |
| Hàng dùng `inline-block`, giữ cỡ gốc nếu vừa, thu nhỏ theo tỷ lệ nếu không | Flexbox (WeasyPrint hỗ trợ chưa ổn định) |

## CI (12/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| GitHub Actions: ruff, pyright, kiểm schema event và dashboard sinh ra khớp với mã, build web, `docker compose config` | Chạy test (chưa có test; AGENTS.md: chỉ viết test khi người dùng yêu cầu); build image Docker trong CI (lâu, cần model) |
| Cấu hình ruff/pyright đặt ở `pyproject.toml` gốc | Cờ dòng lệnh trong script riêng |

## Duyệt đoạn cần xem lại, PDF giật khi mở Thuật ngữ (12/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Đoạn bị gắn cờ có nút "Giữ nguyên" (lưu lại chính bản dịch như một lần sửa tay, xóa cờ) và "Sửa"; thanh "Cần xem lại" hiện vị trí `i/n`, bấm nhãn để tới đoạn kế, đoạn đích nháy viền | Endpoint riêng để bỏ cờ; bỏ cờ "giống hệt bản gốc" cho tên riêng (vẫn cần người xác nhận) |
| Khung PDF giữ chỗ thanh cuộn (`scrollbar-gutter: stable`), bỏ qua thay đổi bề rộng < 4px, vẽ trang vào canvas phụ rồi mới chép sang | Debounce theo thời gian (vẫn giật khi thanh cuộn bật/tắt liên tục) |
| Đoạn "Chưa dịch được" có nút Dịch lại, Sửa, Giữ bản gốc (lưu bản gốc như một lần sửa tay); trang HTML trả `Cache-Control: no-cache` để trình duyệt luôn lấy bản web mới | Chỉ cho dịch lại qua phím R/menu chuột phải |

## Công thức LaTeX trong ô bảng (12/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Đoạn `$...$` trong ô bảng được chuyển sang HTML đơn giản (chữ nghiêng, `<sup>`/`<sub>`, ký hiệu Unicode, phân số `a/b`) bằng một bộ chuyển Python (`abt_rendering.tex`) dùng cho PDF; API gửi sẵn HTML của từng đoạn (`math`) cho web | KaTeX/MathJax (WeasyPrint không chạy JS, cần thêm Node); MathML (WeasyPrint không hỗ trợ); viết bộ chuyển thứ hai bằng TypeScript |

## Footnote và mục lục trong PDF (12/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Footnote dùng `float: footnote` của WeasyPrint: nằm cuối trang chứa đoạn đứng trước nó, ẩn số gọi tự sinh vì nhãn gốc đã có trong chữ | Gom footnote cuối chương; giữ footnote ngay sau đoạn |
| Mục lục ở trang đầu khi sách có từ `toc_min_headings` (3) heading `h1`/`h2`, số trang bằng `target-counter`, nhãn "Mục lục" trong `render.yaml` | Luôn có mục lục; chỉ dựa vào bookmark PDF |
| Bảng rộng: ô bảng cho phép ngắt chữ ở bất kỳ đâu (`overflow-wrap: anywhere`); QA thêm `overflow_pages` (chữ, ảnh, đường kẻ vượt lề trái/phải, dung sai 1pt), hiện trong hộp thoại Xuất PDF. Lề trang phải là 1–4 độ dài `mm/cm/in/pt/px`, sai thì báo lỗi ngay. Báo cáo QA lưu trước đó không có trường này, API coi là danh sách rỗng | Tự thu nhỏ hoặc xoay ngang bảng (trên các sách mẫu chưa có bảng nào tràn: WeasyPrint tự co bảng 13 cột của Attention) |

## Drill output hỏng và 429 (12/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Gặp HTTP 429, provider chờ theo `Retry-After` (giây), không có thì `rate_limit_backoff_s` nhân đôi, tổng tối đa `rate_limit_max_wait_s` (900 giây) mỗi request, rồi báo `RateLimitedError` | Để Temporal retry (job thất bại sau khoảng 90 giây khi 429 kéo dài); tăng `max_attempts` của Temporal (ảnh hưởng mọi loại lỗi) |
| `JobCompleted` thêm `failed_blocks` (mặc định 0 cho event cũ); job xong mà còn đoạn chưa dịch thì thông báo mức `warning` kèm số đoạn | Coi là job thất bại; giữ thông báo "Đã dịch xong" |
| Endpoint giả cho drill nằm trong repo (`infrastructure/drills/openai_stub.py`) | Chỉ để trong thư mục tạm |

## Phát hiện chữ chưa dịch (14/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Đếm từ chức năng của ngôn ngữ nguồn (`review.leftover_words` theo tên ngôn ngữ) trong bản dịch; từ `min_leftover_words` (3) trở lên thì gắn lý do `leftover source words: …`. Danh sách bỏ các từ trùng chữ tiếng Việt không dấu (to, an, do, in, can, con, que…). Trên 506 đoạn đã dịch (Attention, Jekyll) không có cờ sai | Phát hiện theo hệ chữ (tiếng Việt cũng dùng chữ Latin); gọi model phát hiện ngôn ngữ cho từng đoạn (chậm, cần thêm phụ thuộc) |
| Dịch lại một đoạn đã sửa tay: hỏi xác nhận trước (bản sửa giữ trong lịch sử); Lịch sử chỉnh sửa cho khôi phục bất kỳ bản trước/sau nào bằng một lần sửa tay mới (14/12/2026) | Hiện diff hai bản và bắt chọn mỗi lần dịch lại; chặn hẳn việc dịch lại đoạn đã sửa tay |
| Header trang là heading `h1`/`h2` gần nhất (`string-set`), bỏ ở trang đầu và trang mục lục. QA "tiêu đề sát cuối trang": vị trí heading lấy từ named destination của id heading trong PDF; dưới heading còn ít hơn `min_lines_after_heading` (2) dòng chữ trước lề dưới thì báo trang đó (14/12/2026) | Tìm heading trong PDF theo cỡ chữ (dễ nhầm); bỏ kiểm tra vì đã có `break-after: avoid` |
| Ollama chạy 1 request một lúc (`OLLAMA_NUM_PARALLEL=1`, `batch_concurrency.local: 1`), theo benchmark 14/12/2026: song song không tăng throughput, chỉ làm tăng latency (14/12/2026) | Giữ 2; tăng lên 4–8 |
| OCR trang scan: phát hiện trang có ảnh phủ ≥ `scan.min_image_coverage` và có ít hơn `scan.max_visible_chars` chữ; RapidOCR PP-OCRv6 medium (torch, GPU) đọc từng dòng; mỗi dòng được ghi thành chữ ẩn (render mode 3, DejaVu Sans) vào bản sao PDF, khớp chiều cao và bề ngang của khung dòng; pipeline trích xuất chạy trên bản sao, còn PDF gốc giữ nguyên để xem lại. Model nằm trong `models/rapidocr` (script tải có kiểm tra SHA-256) (14/12/2026) | Bật OCR của Docling (chỉ cho text cell, không qua TextComposer); đưa span OCR trực tiếp vào TextComposer (phải sửa nhiều chỗ); onnxruntime trên CPU (thêm phụ thuộc, chậm); OCR mọi trang (text layer luôn tốt hơn OCR) |
| Nối `list_item` bị ngắt: `merge.continuations` cho biết loại block nào nối được với loại nào (`paragraph → paragraph`, `list_item → list_item, paragraph`), block nối giữ loại của phần đầu; phần sau không được bắt đầu bằng dấu mục kiểu `a.`/`b)`. Trên 5 sách mẫu nối đúng 5 chỗ (4 tài liệu tham khảo vắt trang ở NLP, 1 câu bị tách ở Jekyll), không nối sai chỗ nào (15/12/2026) | Nối mọi `list_item` liền nhau không có dấu kết câu (nhầm mục `a.`, `b.`) |
| Ngôn ngữ nguồn khác với ngôn ngữ nhận diện lúc upload: cảnh báo ngay trong hộp thoại Thêm sách, kèm nút dùng ngôn ngữ đã nhận diện; không nhận diện được (bản scan) thì nhắc chọn đúng (15/12/2026) | Chặn tạo sách; tự đổi ngôn ngữ sau khi trích xuất |
| Công thức display giữ dạng ảnh cắt từ PDF gốc, không chuyển sang LaTeX (15/12/2026): WeasyPrint không hỗ trợ MathML, nên LaTeX phải dựng lại thành ảnh hoặc HTML đơn giản, kém trung thực hơn ảnh gốc; công thức không cần dịch | Chuyển LaTeX bằng VLM rồi dựng bằng `tex.py` (mất phân số lớn, ma trận, tổng) hoặc thêm phụ thuộc dựng công thức |
| Chia chương: bước `structure` sau khi nối đoạn đổi heading thành `chapter`/`section` theo outline PDF (so khớp tiêu đề theo ký tự ≥ 0,9 hoặc phủ từ ≥ 0,8, trong ±1 trang, chọn ứng viên điểm cao nhất; bỏ mục gốc duy nhất trỏ trang 1 vì đó là tên sách; dùng outline khi khớp ≥ 60% mục) hoặc theo đánh số khi không có outline. Render: chương `h1`, mục `h2`, heading khác `h3`; mục lục liệt kê chương và mục (hoặc heading khi sách không có cấu trúc); chương sang trang mới khi trung bình ≥ 4 trang nguồn mỗi chương. Batch dịch luôn bắt đầu ở tiêu đề chương; workflow dịch lần lượt theo chương, ghi "Chương i/n: tên" vào thông báo trạng thái, và `continue-as-new` ở ranh giới chương khi Temporal gợi ý (15/12/2026) | Child workflow mỗi chương (phải chia giới hạn batch đồng thời giữa các child, lịch sử chưa tới mức cần); nhận diện chương bằng cỡ chữ (IR chưa lưu cỡ chữ) |
| Bản dịch chỉ mất trọn cặp thẻ định dạng `<mN>…</mN>` sau mọi lần thử: nhận bản dịch không có định dạng đó, ghi cache như bản dịch thường (bước ghép sách chỉ đọc cache; bản đầu tiên không ghi cache nên đoạn vẫn bị tính là lỗi khi dịch cả cuốn), gắn lý do xem lại `lost formatting`. Nguyên nhân gặp thật: thuật ngữ glossary trùng đúng phần in đậm của tiêu đề, model thay cả cụm và bỏ thẻ (15/12/2026) | Để đoạn ở trạng thái lỗi (tiêu đề chương không được dịch); tự chèn lại thẻ quanh bản dịch glossary (model hay đổi chữ hoa, gõ sai) |
| Trích xuất lại sách đã có (`POST /books/{id}/extract-again`, activity `reextract`): khớp block cũ với block mới cùng loại và cùng chữ (bỏ thẻ, gộp khoảng trắng), trùng nhiều thì chọn vị trí tương đối gần nhất; chuyển revision và translation memory sang id mới trong cùng transaction với việc đổi `source_ir_key`. Revision không khớp được giữ với id `detached-<id cũ>` để không đè lên block khác; memory không khớp bị xóa (sinh lại khi duyệt). Đã thử: đổi toàn bộ id IR cũ → bản sửa tay theo đúng block mới; IR không khớp → bản sửa tay được tách riêng (15/12/2026) | Xóa toàn bộ bản sửa tay khi trích xuất lại; giữ nguyên block id (id mới phụ thuộc thứ tự block, sẽ đè nhầm) |
| vLLM là runtime local tùy chọn (profile `gpu-vllm`): image `vllm/vllm-openai:v0.35.0`, model `cyankiwi/Qwen3.5-9B-AWQ-4bit` pin revision, `--gpu-memory-utilization=0.8` (0.7 không đủ chỗ cho KV cache), `--max-num-seqs=8`, tham số sinh chữ giống Ollama (`presence_penalty 1.5, top_k 20, top_p 0.95`). `jobs.batch_concurrency` theo runtime `{ollama: 1, vllm: 8, cloud: 4}`; job lấy giá trị của runtime đang chọn khi bắt đầu. Mặc định vẫn Ollama. Benchmark: 200 token/giây ở P=8, gấp 4.5 lần Ollama (15/12/2026) | Đổi mặc định sang vLLM (giữ 80% VRAM liên tục); bản `Intel/Qwen3.5-9B-int4-AutoRound` và AWQ của QuantTrio (có báo cáo crash với lớp DeltaNet); mức đồng thời 16 (chỉ thêm 7%, latency gấp đôi) |
| Lưu Cài đặt mà model của runtime local đổi: mọi sách profile local chuyển sang model đó trong cùng transaction (15/12/2026) | Giữ model cũ theo từng sách (runtime mới không có model đó, mọi thao tác dịch lỗi 404) |
| Đoạn văn hoặc cặp `<mN>` viết hoa toàn bộ, có từ `batching.min_capital_words` (2) từ trở lên: gửi dạng chỉ viết hoa chữ cái đầu, viết hoa lại phần tương ứng trong bản dịch. Lý do đo được: cả Ollama và vLLM dịch sai nghĩa tiêu đề viết hoa, đúng khi viết thường (15/12/2026) | Thêm chỉ dẫn vào prompt; để nguyên |
| Bản dịch thiếu đúng một cặp `<mN>` và thừa đúng một cặp thẻ khác tên: đổi tên cặp thừa về `mN`, nhận khi kiểm tra thẻ đạt (`restore_pair_name`) (15/12/2026) | Coi là lỗi và chỉ nhận bản mất định dạng |
| Kiểm tra ngân sách token trước khi gửi bằng ước lượng theo ký tự (`batching.min_chars_per_token: 3`, đo được khoảng 4.2 ký tự/token trên prompt tiếng Anh); batch nhiều đoạn vượt ngân sách được tách đôi đệ quy; một đoạn đơn vẫn gửi và dựa vào kiểm tra sau khi nhận (15/12/2026) | Đếm token chính xác bằng tokenizer (mỗi model/provider một tokenizer, cloud không công bố); gọi endpoint đếm token trước mỗi request (thêm một request) |
| Trang có lớp chữ hỏng (`scan.min_broken_ratio: 0.1` ký tự không giải mã được, trang có từ `min_broken_chars: 50` ký tự): làm phẳng cả trang thành ảnh render (xóa lớp chữ bằng redaction, giữ ảnh và hình vẽ, vẽ ảnh render lên trên), rồi OCR như trang scan. Ký tự PUA U+F8E5–U+F8FF (mảnh ngoặc của font Symbol) không tính là rác; trang công thức của sách NLP có 5.3% ký tự này (15/12/2026) | OCR theo từng vùng và so với lớp chữ (cần căn khớp vùng Docling với vùng OCR; để sau); chỉ OCR mà giữ lớp chữ cũ (Docling đọc cả hai lớp, ra chữ lặp và rác) |
| Glossary tự sinh xếp hạng theo số chương có thuật ngữ, rồi số lần xuất hiện; giới hạn 300 mục (spec) thay vì 150; ngưỡng giữ vẫn là 2 lần (15/12/2026) | Chỉ xếp theo số lần (thuật ngữ dày đặc trong một chương chiếm chỗ của thuật ngữ trải cả cuốn); thuật ngữ chỉ ở một chương cần từ 4 lần: đã làm rồi bỏ, vì trên tuyển tập truyện ngắn nó loại "Jig" (nhân vật chính, 2 lần, 1 truyện), trên Jekyll loại "Harry Jekyll", "Richard" |

## OCR theo vùng, CJK và RTL (15/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| OCR theo vùng: block chữ có từ `scan.min_broken_block_chars` (3) ký tự hỏng và tỷ lệ hỏng ≥ `min_broken_ratio` được đọc lại bằng OCR trên vùng cắt của chính block (dòng xếp theo y rồi x, `confidence` = min(layout, điểm OCR trung bình)); dùng khi cả trang không đủ ngưỡng làm phẳng (ví dụ chỉ tiêu đề in đậm dùng font hỏng) | Chỉ làm phẳng cả trang (bỏ sót trang có 0,2–0,3% ký tự hỏng); OCR mọi block rồi so với text layer (chậm, OCR tệ hơn text layer tốt) |
| Nối dòng/đoạn theo hệ chữ: không chèn khoảng trắng khi một trong hai ký tự giáp nhau thuộc Hán, Kana, Thái, Lào, Khmer, Myanmar hoặc dấu câu CJK/toàn hình (`writing_systems.separator`) | Luôn chèn khoảng trắng (168–212 khoảng trắng thừa trên mẫu Trung/Nhật) |
| Chuẩn hóa ký tự Hán tương thích (U+F900–FAFF, bộ thủ Khang Hy, U+2F800–2FA1F) và presentation form Ả Rập/Hebrew về dạng NFKC ngay khi đọc span; không NFKC cả chuỗi (giữ dấu câu toàn hình) | NFKC toàn bộ văn bản |
| Đoạn văn tiếng Trung/Nhật nối qua trang khi đoạn trước kết thúc bằng chữ hoặc `、，；`, đoạn sau bắt đầu bằng Hán/Kana | Chỉ dùng quy tắc chữ thường của tiếng Latin |
| Tỷ lệ độ dài bản dịch theo ngôn ngữ nguồn (`review.length_ratios`): Trung 1,5–9, Nhật 1–6,5, đo bằng qwen3.5:9b trên 20 đoạn (Trung 3,1–4,3, Nhật 2,1–2,9). Ả Rập đo 1,2–2,2, dùng ngưỡng chung 0,5–3 | Một ngưỡng chung cho mọi ngôn ngữ (mọi đoạn tiếng Trung đều bị gắn cờ) |
| Bản dịch còn chữ của hệ chữ nguồn (`review.leftover_letters`) hoặc chữ CJK/Ả Rập/Hebrew không có trong bản gốc (`stray_letters`), từ 2 ký tự: dịch lại như bản trả lời hỏng; hết số lần thử thì nhận bản có thẻ đúng (ghi cache như bản dịch thường), gắn cờ cần xem lại | Chỉ gắn cờ (qwen3.5:9b chèn chữ Hán giản thể vào 14/65 đoạn); coi là lỗi, bỏ trống đoạn |
| Quy tắc tên riêng theo ngôn ngữ nguồn (`language_rules` trong translation.yaml và prompt dịch glossary): Trung đọc Hán-Việt, Nhật Hepburn, Hàn Revised Romanization, Ả Rập/Hebrew phiên âm Latin thông dụng | Để model tự chọn |
| Thêm tiếng Ả Rập và Hebrew vào danh sách ngôn ngữ nguồn | Chỉ hỗ trợ CJK |
| Trang có phần lớn chữ thuộc hệ viết phải sang trái: XY-cut đọc cột từ phải sang trái; block cạnh nhau xếp theo cạnh phải. Dòng RTL: dấu câu cuối câu mà text layer đặt ở đầu dòng được chuyển về cuối, nối dấu kết hợp bị tách bởi khoảng trắng | Giữ thứ tự trái sang phải (mẫu Ả Rập 2 cột chỉ khớp 49,5% thứ tự từ) |
| Không chuyển dấu tanwin ở đầu dòng về cuối dòng | Chuyển (trên mẫu WeasyPrint chữ căn đều, dấu đầu dòng không thuộc từ cuối dòng một cách nhất quán) |
| Bỏ block chữ không có chữ mà mọi hộp đều rộng hoặc cao 0 pt (Docling sinh ra trên trang Ả Rập) | Giữ block rỗng |
| Chưa làm chữ dọc tiếng Nhật/Trung: không có PDF mẫu chữ dọc có text layer đúng để đo; trang chữ dọc vẫn được phát hiện ở bước kiểm tra | Viết thứ tự đọc dọc mà không có dữ liệu đo |

## Bộ PDF mẫu và sửa trích xuất cho sách tiếng Anh (15/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Fixture sinh bằng WeasyPrint từ văn bản public domain (Jekyll, Relativity) cùng một file nguồn, nên đáp án đúng tuyệt đối; commit cả PDF (bản scan 3,2 MB, JPEG 150 dpi) | Gắn nhãn tay trên PDF thật (tốn công, không chắc đúng, sách có bản quyền không commit được) |
| Người dùng chủ yếu dịch sách tiếng Anh có lớp chữ, ít dùng bản scan: không tối ưu thêm OCR/bản scan; công thức giữ dạng ảnh, không chuyển LaTeX | Deskew/khử nhiễu trước OCR; VLM chuyển công thức sang LaTeX |
| Chuẩn hóa U+2010/U+2011 về `-` khi đọc span | Thêm U+2010 vào từng quy tắc nối từ |
| Tách vùng `paragraph` trước dòng thụt 7–36 pt so với lề trái nhỏ nhất trong ±3 dòng, khi dòng trước ngắn ≥ 12 pt hoặc kết thúc câu, và dòng đó không chồng lên dòng trước quá 30%; bỏ qua vùng có dưới nửa số dòng bám lề trái | So với lề trái của cả vùng (tách nhầm trên trang nghiêng); ngưỡng 4 pt (tách nhầm do khung chữ OCR); không có điều kiện chồng dòng (tách phân số inline) |
| Nối từ ngắt dòng cả qua ranh giới vùng trong một block; giữ gạch nối khi dạng có gạch xuất hiện trong tài liệu nhiều hơn dạng viết liền | Không nối qua vùng; chỉ giữ khi phần trước đã có gạch nối |
| Gộp dòng text layer cùng hàng (chồng ≥ 80% chiều cao dòng cao hơn) theo chiều ngang, giữ thứ tự text layer cho các hàng | Xếp lại mọi dòng theo y (làm lệch tử số phân số); ngưỡng 50% so với dòng thấp hơn |
| Mục outline gốc duy nhất ở trang 1 chỉ là tên sách khi PDF không có metadata title hoặc mục đó khớp title | Luôn coi là tên sách (mất "Part I") |
| Block chỉ có số trang (Ả Rập/La Mã) trong 12% chiều cao trang sát mép trên/dưới thành header/footer | Để nguyên (số trang trang đầu lọt vào bản dịch) |
| Nối đoạn qua cột khi đoạn trước kết thúc bằng chữ rồi dấu đóng nháy/ngoặc | Chỉ khi kết thúc bằng chữ |

## Xưng hô theo chương, kiểm tra xưng hô, sửa toàn cục có duyệt (15/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Mỗi mục xưng hô có `from_chapter` (0 = cả sách); mục sau của cùng cặp thay mục trước từ chương của nó. Số chương đếm heading `chapter` như batch dịch, nên khớp số "Chương N/M" ở trạng thái job | Khoảng chương có cả điểm đầu và điểm cuối (dễ hở/chồng khoảng); gắn xưng hô theo block |
| Model tự thêm dòng "from chapter: N" khi thấy quan hệ đổi, dựa trên 3 đoạn trích rải đều trong sách có ghi số chương; mục sớm nhất luôn áp dụng từ đầu sách, mục trùng từ với mục trước bị bỏ | Hỏi model riêng cho từng chương (tốn N lần request) |
| Kiểm tra xưng hô chạy một activity sau khi dịch xong và trước khi dựng PDF, xét từng chương với bảng đang hiệu lực ở chương đó; kết quả là lý do review `address: …` | Chạy sau mỗi chương trong lúc dịch (các batch của nhiều chương chạy song song nên "chương xong" không rõ thời điểm; thêm phức tạp cho workflow) |
| Model chỉ khai `<id> \| người nói -> người nghe \| self/listener \| từ đã dùng`; code tra từ đúng trong bảng của đúng cặp và vai, chỉ giữ cờ khi từ đã dùng khác từ đúng, nằm giữa dấu thoại, không theo sau bởi `third_person_words` hay chữ viết hoa (danh xưng trước tên), không bắt đầu bằng `plural_prefixes`; lý do review do code viết | Tin nguyên văn model (lần thử đầu với qwen3.5 9B: 21 cờ, đa số nhầm lời kể, "ông ấy", "chúng tôi"); để model tự nêu từ đúng (model so nhầm vai: lấy "tôi" so với từ gọi người nghe) |
| Kiểm tra xưng hô mặc định chỉ chạy với hồ sơ cloud (`address_check.profiles`) | Chạy cả với model cục bộ (qwen3.5 9B cho 0, 0, 3 cờ qua 3 lần chạy trên cùng sách, đôi khi lặp tới giới hạn token; tốn GPU mà không đáng tin) |
| Reply bị cắt ở giới hạn token: bỏ qua nhóm đoạn đó, ghi log cảnh báo kèm số request bỏ qua, như bước chuẩn bị | Làm hỏng cả job |
| Đổi thuật ngữ có dịch lại tạo đề xuất (`revision_proposals`), không ghi thẳng vào bản dịch; nhận thì ghi revision vào lịch sử; đề xuất của đoạn đã đổi sau đó không nhận được | Ghi thẳng như trước (không xem được diff); hỏi lại từng đoạn trước khi dịch |
| Diff theo từ, tính ở trình duyệt (LCS) | Diff theo ký tự (khó đọc với tiếng Việt có dấu); diff ở server |
| Dịch lại một đoạn (menu chuột phải) vẫn áp dụng ngay | Cũng qua đề xuất (thêm một bước cho thao tác người dùng đã chủ động chọn) |

## Dịch bằng cloud qua OpenRouter (15/12/2026, AI tự quyết)

| Quyết định | Phương án bị loại |
| --- | --- |
| Hồ sơ cloud mặc định gửi `reasoning_effort: none`: DeepSeek V4.1 Flash trên OpenRouter tự suy nghĩ nếu không tắt (130 so với 34 token đầu ra cho cùng một câu, bản dịch giống nhau) | Để model tự quyết (`null`) |
| Giữ nguyên ngôn ngữ gốc cho phần sau heading khớp `untranslated_sections` (References, Bibliography, Works Cited, có thể có số mục) tới heading kế tiếp; heading vẫn dịch | Dịch cả danh mục tài liệu tham khảo (model để nguyên phần lớn, sinh cờ review giả và tốn token); đánh dấu theo thể loại |
| Cờ review `unchanged` chỉ bật khi nguồn có từ chức năng của ngôn ngữ nguồn (`leftover_words`); tên riêng, URL, email, tên bộ dữ liệu giữ nguyên là đúng | Giữ cờ cho mọi đoạn không đổi |
| Nút "Dịch lại N đoạn lỗi" ở trang duyệt: dịch lại mọi đoạn `failed` bằng model của sách, ghi thẳng (không qua đề xuất) | Dịch lại từng đoạn bằng tay; tự động thử lại trong pipeline (đã có `max_attempts`) |
| Mục lục gốc (Docling `document_index`, độ tin cậy 0,99 trên DeepSeek-V3) thành block `toc`, cả heading ngay trước nó; không dịch, không dựng, ẩn ở trang duyệt. `BOOK_SCHEMA_VERSION` 1.3 | Dịch mục lục gốc (một khối dài vượt giới hạn token, trùng mục lục app sinh); nhận diện mục lục bằng dòng chấm |
| Trích xuất theo lô 20 trang trong cùng activity `extract`, lô xong ghi ra thư mục làm việc theo book và job, attempt sau dùng lại; xoá khi xong | Workflow con mỗi lô (thêm nhiều lịch sử Temporal cho lợi ích nhỏ); giữ một lượt cả cuốn (315 trang làm WSL 15 GB hết RAM và swap, lần thử timeout) |
| Figure dùng byte ảnh gốc chỉ khi vùng là đúng một ảnh JPEG/PNG không xoay, không mask, không có chữ đè; còn lại cắt vùng như cũ | Luôn dùng ảnh gốc (mất nhãn chữ vẽ đè, mất phần vector); lưu ảnh vào MinIO và loại trùng bằng hash (chưa cần với data URL) |
| Cloud: 16 batch song song, worker io 24, 300 request và 1,5 triệu token mỗi phút; key OpenRouter không giới hạn request, nhà cung cấp khác trả 429 thì app chờ và thử lại | Giữ 4 batch |
| Bỏ benchmark 300 trang theo yêu cầu người dùng; chỉ ghi lần chạy cũ thất bại do RAM và lần kiểm tra DeepSeek-V3 (trích xuất 3:09, tổng 5:50, RAM máy tối đa 9,1 GB, worker trích xuất 3,45 GB) | Chạy benchmark đầy đủ |
| Giới hạn cloud (batch song song, request/phút, token/phút) nằm trong hồ sơ cloud đã lưu, sửa ở trang Cài đặt; hồ sơ lưu trước đó thiếu trường thì nhận giá trị trong `profiles.cloud` của app.yaml. Token bucket đọc giới hạn mỗi lần mở provider; số batch song song chốt khi job bắt đầu | Để trong app.yaml (đổi nhà cung cấp phải sửa file và build lại) |

## Trang Hệ thống (15/12/2026, AI tự quyết theo yêu cầu người dùng)

| Quyết định | Phương án bị loại |
| --- | --- |
| Trang `#/system` trong web: trạng thái dịch vụ (API kiểm tra `probe_url` trong mạng Docker), dashboard Grafana nhúng bằng iframe (`GF_SECURITY_ALLOW_EMBEDDING`, chế độ kiosk, chọn 5 dashboard), dung lượng kho lưu trữ theo sách, xem và tải từng tệp | Chỉ có nút mở tab mới |
| Temporal UI và Kafka UI chặn nhúng (`X-Frame-Options` SAMEORIGIN/DENY) nên mở tab mới | Proxy qua API để gỡ header (thêm bề mặt tấn công, vỡ đường dẫn tài nguyên) |
| Kho lưu trữ là SeaweedFS (người dùng gọi là MinIO): trình duyệt file làm sẵn trong app qua S3 API; filer UI của SeaweedFS mở cổng 127.0.0.1:8888 để mở tab mới | Nhúng filer UI (không có thông tin theo sách, cho phép xoá tệp đang dùng); chuyển sang MinIO (đã loại ở trên) |
| Địa chỉ mở bằng trình duyệt nằm trong biến môi trường `*_PUBLIC_URL` (mặc định localhost) | Ghi cứng trong code |

## Chuẩn bị song song, mức song song theo hồ sơ, công cụ đo (15/12/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Các request độc lập của bước chuẩn bị (trích thuật ngữ theo đoạn, dịch thuật ngữ theo lô, xưng hô theo lô) gửi song song theo mức song song của hồ sơ; tóm tắt chạy trước vì các bước sau cần nó. DeepSeek-V3 bằng cloud: 60 giây xuống 7 giây, glossary tương đương (300 so với 291 thuật ngữ) | Giữ tuần tự |
| Mức song song của từng runtime local (`concurrency`) nằm trong hồ sơ đã lưu như cloud, sửa ở Cài đặt; bỏ `jobs.batch_concurrency`; worker gpu 16 slot | Giữ trong app.yaml |
| Nút "Đo mức song song": một request khởi động không tính, rồi gửi cùng một đoạn dịch ở mức 1, 2, 4… 32, dừng khi có lỗi hoặc tăng dưới 10%; gợi ý mức thấp nhất đạt trong 10% của tốc độ tốt nhất; không chờ khi bị 429. Đo được: OpenRouter tăng tới 32 (2 657 token/giây), Ollama gợi ý 1 (55,8 token/giây, mức 2 bằng mức 1) | Tự đặt mức song song khi lưu (người dùng nên thấy số đo trước khi đổi) |
| Ollama giữ `OLLAMA_NUM_PARALLEL=1`: thử 4 slot cho nhận dạng bảng, 10 bảng DeepSeek-V3 mất 157,5 giây so với 159,5 giây khi 1 slot | 4 slot |
| Nhận dạng bảng vẫn dùng Ollama tuần tự. Đo trên 10 bảng DeepSeek-V3: 159,5 giây, gần hết thời gian trích xuất (189 giây); bảng dài nhất 49 giây, thời gian tăng theo độ dài HTML trả về. vLLM bật đọc ảnh (bỏ `--language-model-only`) không khởi động được trên RTX 3060 12 GB: KV cache âm ở `gpu-memory-utilization` 0,8 và 0,85, kể cả khi giới hạn ảnh 1,6 triệu pixel và 2048 token mỗi bước. Đã hoàn tác thử nghiệm | vLLM đọc ảnh cho bảng (không đủ VRAM); Ollama 4 slot (không nhanh hơn); TensorRT-LLM (phải build engine riêng cho từng GPU, khó dựng trên WSL, chưa rõ hỗ trợ Qwen3.5 đọc ảnh; vLLM đã dùng CUDA graph và kernel AWQ Marlin) |

## Hiệu năng dịch song song trong một worker (15/12/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| Mỗi tiến trình giữ lại bản sách nguồn đã đọc và kết quả chia batch (`jobs.source_cache_size: 4`, loại cái dùng lâu nhất trước); các model IR đều `frozen` nên dùng chung an toàn. Trước đây batch nào cũng đọc lại toàn bộ sách và chia lại 4 222 đoạn. Thư viện `regex` nhả GIL ở mỗi lần gọi nên khi 16 luồng chạy cùng lúc thì chúng tranh nhau GIL: 16 batch tốn 101 giây CPU và 69–90 giây chạy | Chia batch lại trong mỗi activity; tách worker thành nhiều tiến trình |
| Khi chọn glossary cho một batch, so chuỗi thường (đã `casefold`) trước rồi mới kiểm tra ranh giới từ bằng regex. 16 batch song song sau khi sửa: 7,9 giây, 1,3 giây CPU | Regex cho mọi cặp thuật ngữ và đoạn |
| `worker-io` được 1 536 MB RAM thay vì 768 MB: khi 16 batch cloud chạy cùng lúc, worker này đã phải dùng thêm 318 MB swap | Giữ 768 MB |
| Sách 613 trang "Designing Data-Intensive Applications" dịch bằng cloud: trích xuất 2 phút 13 giây, chuẩn bị 33 giây, 4 189 đoạn dịch, 0 lỗi, 13 đoạn cần xem lại. Sau khi sửa, khoảng 1 800 đoạn cuối dịch trong chưa đầy 4 phút | |

## Glossary từ tín hiệu định dạng (15/12/2026)

Thiết kế ở `docs/design/phase-2/03-formatting-term-signals.md`.

| Quyết định | Phương án bị loại |
| --- | --- |
| Cụm chữ nghiêng hoặc đậm (1–4 từ) mà lần đầu xuất hiện trong phần nội dung nằm trong vùng nhấn mạnh được đưa vào làm ứng viên; bỏ qua các mục giữ nguyên ngôn ngữ nguồn | Mọi cụm nhấn mạnh (DDIA: 1 325 cụm, đầy "not", "is", tên biến); chỉ lọc theo số lần xuất hiện |
| Model chọn trong các ứng viên, mỗi cụm kèm câu ví dụ; câu trả lời nhắc tới cụm không có trong danh sách bị bỏ. DDIA: 595 ứng viên, giữ lại 440, mất 3,2 giây bằng cloud | Đưa thẳng vào glossary không lọc |
| Thuật ngữ được chọn từ cụm nhấn mạnh xếp trước thuật ngữ model tìm khi đọc từng đoạn; `max_terms` từ 300 lên 600 | Giữ 300 (thuật ngữ từ cụm nhấn mạnh sẽ đẩy mất thuật ngữ khác) |
| Glossary khớp cả đuôi số nhiều theo `translation.yaml` → `term_suffixes` (tiếng Anh: `s`, `es`), khi chọn glossary cho batch, khi đếm, khi tìm đoạn bị ảnh hưởng; cụm nhấn mạnh được đưa về dạng gốc nếu dạng gốc có trong sách | Chỉ khớp nguyên văn (glossary "consumer" không áp dụng cho "consumers") |
| Chưa làm: font code (IR chưa lưu loại font này, phải trích xuất lại sách); mẫu "Full Name (ABBR)" (DDIA: 108 lần khớp, phần lớn là tên hội nghị trong tài liệu tham khảo) | |
| Kết quả trên DDIA: "consumer" từ 44 "người tiêu dùng" + 3 "người tiêu thụ" + 58 giữ tiếng Anh thành 123 "người tiêu thụ" + 11 giữ tiếng Anh; "lost update" từ 0 thành 34 lần dịch "cập nhật bị mất"; "follower" thống nhất "người theo dõi" (137). Cả cuốn 613 trang chạy 6 phút, 0 lỗi | |

## Trình bày PDF giống sách in (15/12/2026)

| Quyết định | Phương án bị loại |
| --- | --- |
| List item có ký hiệu đầu dòng trong chữ (•, ◦, –…) thì bỏ ký hiệu đó để danh sách tự vẽ; mục có nhãn số hoặc chữ (1., a), [34]) thì giữ nhãn gốc và không vẽ thêm. Mẫu nằm trong `render.yaml` (`list_bullet`, `list_number`); chỉ cần dựng lại PDF | Bỏ ký hiệu ở bước trích xuất (phải trích xuất lại mọi sách); đổi số gốc thành số tự đánh |
| Footer kiểu sách in (`running_style: book`, mặc định): trang chẵn "số trang \| tên chương" căn trái, trang lẻ "tên mục \| số trang" căn phải, trang mở chương chỉ có số trang (nhóm trang `:nth(1 of chapter)` của WeasyPrint); kiểu cũ là `centered`. Số trang không trùng bản gốc vì bản dịch dài ngắn khác | Header ở giữa phía trên như trước |
| Outline có Part chứa Chapter (DDIA): các mục dưới Part được nâng lên một cấp, nên Chapter là chương và Part là mục phân tách. Chỉ áp dụng khi con trực tiếp của Part có chữ "Chapter …"; PDF mẫu relativity (Part → "I. …") giữ nguyên cách cũ | Luôn nâng cấp mục dưới Part (làm cấp tiêu đề của relativity tụt từ 100% xuống 17%) |
| Khi so tiêu đề với outline, bỏ chữ "Chapter n" ở đầu; dòng chỉ có "CHAPTER 2" được gộp vào tiêu đề chương ngay sau nó trên cùng trang. DDIA từ 8 lên 20 mục cấp chương (12 chương, 3 Part, phần đầu và cuối sách); bộ PDF mẫu giữ nguyên điểm | |
| Hình ngay trước tiêu đề chương, ở cùng trang hoặc trang trước, mở đầu chương đó; đoạn bắt đầu bằng "—" (dòng tác giả) không bị tách khỏi đoạn trước (`attribution` trong `render.yaml`) | |
| Sau khi WSL có 23 GiB RAM + 8 GiB swap (15/12/2026): nâng `mem_limit` worker-cpu 6g→10g, worker-io 1536m→3g, worker-gpu 768m→2g, api 1g→2g, lgtm 2g→3g (lgtm đã dùng 80% giới hạn cũ). Ollama giữ 10g | Giữ giới hạn cũ |
| Rà soát glossary sau khi dịch thuật ngữ (`review_system`, 150 mục mỗi request, thuật ngữ chung từ đứng cạnh nhau): model viết lại mọi dòng, sửa cặp lệch nhau, bản dịch từng chữ, tên sản phẩm bị dịch, trả `DROP` cho từ thường. Thử trên glossary giả kiểu DDIA: sửa leader/follower, consumer/producer, ZooKeeper; Pro Git: xoá get/help/Go/store/edit, sửa 9 mục. Reasoning tắt | Chỉ trả dòng cần sửa (model bỏ sót nhiều hơn); bật reasoning (chậm gấp 10, không tốt hơn rõ); gửi cả glossary làm ngữ cảnh mỗi request (vượt cửa sổ 8K của model cục bộ) |
| Code inline: span có cờ monospace hoặc font khớp `text.code_fonts` thành dấu `code`; model vẫn thấy chữ code, sau khi dịch chữ trong dấu được thay bằng nguyên văn; đoạn chỉ có code (trừ tiêu đề chương) không gửi đi dịch; dấu code phủ cả đoạn được giữ. Khối code (`code`) ghép từng dòng bằng xuống dòng, thụt lề theo vị trí x. Pro Git: 3129/3129 đoạn code giữ nguyên, bộ PDF mẫu giữ nguyên điểm | Thay code bằng placeholder tự đóng như công thức (model mất nghĩa câu); dựa riêng cờ monospace (Pro Git dùng font `mplus1mn` không bật cờ) |
| Kiểm tra số bị mất (chỉ sách kỹ thuật, `review.number_genres`): số của bản gốc, bỏ dấu phân cách, không có trong bản dịch thì đánh dấu "cần xem lại"; bỏ qua số thứ tự 1st/2nd. Qwen-SVG: 0/157 đoạn bị đánh dấu nhầm | Áp dụng cho cả sách văn học |
| Không làm: nguồn URL cho từng câu của tóm tắt sách (tóm tắt đi vào mọi prompt dịch, chèn nguồn làm prompt dài và nhiễu); kính ngữ ngôn ngữ nguồn (người dùng dịch tiếng Anh); Redis Stream tiến độ và cache glossary (đã thay bằng stream `library-events` và Postgres) | |
| ISBN: tìm sau chữ "ISBN" ở 8 trang đầu và cuối, kiểm tra số kiểm, ưu tiên ISBN-13; có ISBN thì thêm một lượt tìm `ISBN {isbn}` (kết quả xếp sau lượt tìm theo tên) và cache brief theo ISBN | Đọc ISBN từ metadata PDF (thường trống); chỉ tìm theo ISBN (trang bán sách ít nội dung) |
| Hồ sơ nhân vật thêm tuổi tương đối (child, young, adult, elderly), đặt cuối dòng `CHARACTER` để dữ liệu cũ vẫn đọc được; gửi kèm khi suy luận xưng hô | Đặt tuổi trước vai trò (đổi thứ tự trường) |
| Viết tắt cho glossary: chỉ lấy viết tắt được định nghĩa "tên đầy đủ (ABBR)" có chữ đầu khớp, đưa cả hai vào danh sách cụm cho model duyệt | Lấy mọi từ viết hoa toàn bộ (nhiều nhiễu: tiêu đề, biến môi trường, code) |
| Test: pytest là dev dependency của workspace gốc (image dùng `--no-dev`), `--import-mode=importlib`; unit test trong `packages/<pkg>/tests`, integration trong `tests/integration` với `tests/fakes.py` (provider giả, cache trong bộ nhớ) và `tests/builders.py`; CI chạy `uv run pytest` | Test end-to-end qua Docker trong CI (cần GPU và model) |
| Tăng tốc đọc bảng: giữ `qwen3.5:9b`, đọc tuần tự sau layout của mỗi lô (16/12/2026). Đo trên 10 bảng Pro Git | `qwen3.5:4b`: 87 so với 95 giây nhưng 2/10 bảng trả HTML hỏng, bảng lớn nhất chậm hơn (39 so với 27 giây). Đọc bảng của lô trước song song với layout lô sau: trích xuất 138 so với 136 giây vì layout và VLM dùng chung GPU. Bỏ thẻ đóng trong HTML: số token gần như không đổi (`</td>` là 1 token) |
| Trang Hệ thống không nhúng Grafana bằng iframe nữa; Grafana mở ở tab riêng qua thẻ dịch vụ (16/12/2026) | Giữ iframe: cookie đăng nhập Grafana bị chặn trong iframe nên trang tự tải lại sau khi đăng nhập; bật anonymous viewer: lộ dashboard không cần mật khẩu |
| Chọn runtime dịch local bằng file compose: `docker-compose.yml` chung (Ollama luôn chạy vì đọc bảng và embedding), `compose.ollama.yml` và `compose.vllm.yml` (thêm container vLLM); `scripts/up.sh ollama|vllm` build image một lần rồi `up -d --remove-orphans`. API đọc `profiles.startup_runtime` (biến `ABT_LOCAL_RUNTIME` do file compose đặt) khi khởi động, lưu runtime đó vào Cài đặt và chuyển sách local sang model của runtime; model vLLM mặc định lấy từ `VLLM_MODEL`. Profile `gpu-ollama` và `gpu-vllm` bị bỏ (16/12/2026). Đo: vLLM giữ 9,9 GB, Ollama `qwen3.5:9b` vẫn chạy 100% GPU cạnh nó; trích xuất và dịch Qwen-SVG ở chế độ vLLM không lỗi | Giữ profile và chọn runtime tay trong Cài đặt; một file compose riêng chứa cả Ollama cho mỗi chế độ (Ollama bị khai báo hai lần); `docker compose up --build` (build cùng image cho mọi service song song, bị treo ở bước xuất image) |
| Cặp thẻ `<mN>` mà model tự thêm (tên không có trong bản gốc, mở và đóng cân bằng) bị bỏ, giữ chữ bên trong, trước khi kiểm tra placeholder; thẻ lẻ vẫn bị coi là lỗi. Gặp với `qwen3.5:9b` trên Harry Potter (đoạn không có thẻ nào bị gắn `<m1>…</m1>`, thử lại vẫn hỏng) (16/12/2026) | Đánh dấu đoạn lỗi như trước; nhận nguyên reply kèm thẻ lạ |
| Tra web gửi `User-Agent` cấu hình được (`RESEARCH_USER_AGENT` trong `.env`, mặc định `AI-Book-Translator/0.1 (self-hosted book research)`); Wikimedia trả 403 cho User-Agent mặc định của thư viện và yêu cầu kèm URL hoặc email liên hệ, người dùng tự thêm (16/12/2026) | Giả User-Agent trình duyệt (vi phạm chính sách của trang); tự điền email người dùng |
| Màn duyệt: cột điều hướng bên phải (tab Mục lục và Cần xem lại; bấm một mục thì PDF mở đúng trang, cuộn tới khung của đoạn và bản dịch cuộn tới đoạn); nút mở PDF gốc ở tab mới (`source.pdf#page=N`). Đồng bộ PDF theo bản dịch: rê chuột vào bản dịch thì PDF đổi trang và cuộn tới khung của đoạn nếu khung ngoài khung nhìn; sau khi nhảy, trang PDF giữ nguyên tới khi người dùng tự cuộn (lăn chuột, chạm, bấm), khi cuộn tay trang theo đoạn ở giữa khung bản dịch, tìm bằng tìm nhị phân (16/12/2026). Lỗi cũ: chỉ đổi trang mà không cuộn PDF; khoảng chờ 600 ms hết giữa chừng vì mỗi sự kiện cuộn đo hơn 5.000 đoạn nên trang bị kéo về trang khác | Chặn theo thời gian (khoảng chờ kéo dài theo sự kiện cuộn: vẫn lệch vì sự kiện cách nhau 300–400 ms); đồng bộ theo đoạn ở mép trên |
| Trang Cài đặt hiện key đã lưu dạng `sk-or-v1-xxx****`: API trả `api_key_hint` gồm tối đa 12 ký tự đầu (không quá 1/3 độ dài key) rồi `****`; key đầy đủ không bao giờ rời máy chủ (16/12/2026) | Dòng chữ "Đã lưu một API key"; hiện vài ký tự cuối |
| API thuật ngữ đếm số đoạn chứa mỗi thuật ngữ bằng một lượt quét cả sách (`term_block_counts`: tìm chuỗi con đã gấp hoa thường trên toàn văn bản, định vị đoạn bằng tìm nhị phân, chỉ chạy regex nguyên từ trên các đoạn ứng viên); kết quả trùng khớp từng byte với cách cũ trên cả 4 sách; thời gian 6–7 s xuống 0,8 s (19/12/2026) | Chạy regex của từng thuật ngữ trên mọi đoạn (khoảng 600 × 5.000 lần, giữ CPU của API nên mọi request khác cũng chậm theo); lưu đệm số đếm (phải xoá khi bản dịch hoặc thuật ngữ đổi) |
