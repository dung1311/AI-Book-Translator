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
