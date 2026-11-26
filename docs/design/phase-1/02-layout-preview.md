# Feature 1.1b — Ảnh xem layout (`abt-extract layout`)

Trạng thái: **Xong (duyệt 25/11/2026).**

Mục đích: xem bằng mắt kết quả thô của layout model Heron trên từng trang. Quyết định: `docs/DECISIONS.md`, mục "Feature 1.1b".

## 1. Phạm vi

- Vẽ khung mọi vùng Heron trả về (`page.predictions.layout.clusters`), kể cả header, footer và số trang. Mỗi khung có nhãn và độ tin cậy, tô màu theo nhãn.
- Không vẽ thứ tự đọc. Phần này sẽ thêm khi feature "Bố cục" có hậu xử lý thứ tự đọc.
- Không xuất JSON hay HTML.

## 2. CLI

```bash
abt-extract layout book.pdf --out ./output [--config my.yaml]
```

- Ghi `./output/layout/page-001.png`, `page-002.png`, … Số chữ số trong tên file bằng số chữ số của tổng số trang, tối thiểu 3.
- Trước khi ghi, xóa các file `page-*.png` cũ trong `./output/layout/`, để không còn ảnh thừa từ lần chạy trước với một PDF khác. Chỉ xóa file khớp đúng mẫu tên này.
- Khi xong, in đường dẫn thư mục ảnh. Lỗi thì in ra stderr và thoát mã 1, giống `inspect`.

## 3. Vị trí code

| Thành phần | Vị trí |
| --- | --- |
| Schema `PreviewSettings`, thêm vào `InspectionSettings` | `packages/contracts/src/abt_contracts/ir/inspection.py` |
| Vẽ ảnh | `packages/extraction/src/abt_extraction/preview/` (`render.py`, `palette.py`) |
| Chạy Docling | Dùng lại `inspect/layout.py`; `analyse_layout` (từ Feature 1.2 là `run_docling`) nhận thêm tham số `page_image_scale: float \| None`. Khi khác `None` thì bật `generate_page_images` với `images_scale` bằng giá trị này |
| CLI | Thêm subcommand `layout` vào `cli.py` |

## 4. Cấu hình (mục `preview` trong `inspection.yaml`, bắt buộc)

```yaml
preview:
  image_scale: 2.0        # 1.0 = 72 DPI
  box_line_width_px: 3
  label_font_size_px: 20
  fill_alpha: 40          # 0–255, độ đậm của màu tô bên trong khung
```

Lệnh `inspect` vẫn kiểm tra đủ key của mục này nhưng không dùng tới nó.

## 5. Vẽ

- Ảnh trang lấy bằng `Page.get_image(scale=image_scale)` của Docling. Bbox của vùng (gốc tọa độ `TOPLEFT`, đơn vị point) được nhân với `image_scale`.
- Mỗi vùng: viền màu theo nhãn, nền cùng màu với độ đậm `fill_alpha`, và một thẻ nhãn `"<label> <confidence:.2f>"` ở góc trên bên trái.
- Bảng màu (`palette.py`) là hằng số, gán một màu cho **mỗi** giá trị của `DocItemLabel` (31 nhãn). Lúc import, nếu thiếu nhãn nào thì raise lỗi; không có màu mặc định dự phòng.
- Font chữ: `PIL.ImageFont.load_default(size=label_font_size_px)`.
- Trang thiếu ảnh hoặc thiếu kết quả layout → `LayoutAnalysisError`.

## 6. Phụ thuộc

Thêm `pillow>=13.0,<14` vào `abt-extraction`, vì code import Pillow trực tiếp. Bản 13.0.0 đã có sẵn trong venv (Docling kéo vào).

## 7. Hạn chế đã biết

Docling giữ ảnh của mọi trang trong bộ nhớ cho tới khi convert xong. Với `image_scale: 2.0`, mỗi trang Letter tốn khoảng 4 MB, tức khoảng 1.2 GB cho sách 300 trang. Chấp nhận được cho một lệnh xem thử. Nếu cần xử lý sách lớn hơn thì chuyển sang render từng trang bằng PyMuPDF.

## 8. Kiểm tra sau khi code xong

Lint, type-check, build, import. Chạy thử `abt-extract layout` trên `data/1506.02640v5.pdf` và PDF fixture, rồi xem ảnh. Không viết test, không chạy test suite. Sau đó viết Production Readiness Report.

## 9. Ghi chú triển khai

- `_open_pdf` trong `inspect/inspector.py` được đổi thành hàm public `open_pdf` để `preview` dùng lại.
- Scaffold có sẵn một package rỗng `abt_extraction/debug/`. Feature này dùng `abt_extraction/preview/` theo đúng thiết kế đã duyệt; chưa quyết định số phận của `debug/`.
- Kết quả chạy thử: `data/1506.02640v5.pdf` ra 10 ảnh trong 10.8 giây (CUDA, đã tính thời gian nạp model). Ảnh có cả `page_header` (watermark arXiv) và `page_footer` (số trang).
