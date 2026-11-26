# OCR thông thường: RapidOCR so với text layer (27/11/2026)

Câu hỏi của người dùng: với sách tiếng Anh, OCR thông thường (không phải LLM) cho chữ tốt đến mức nào?

## Cách đo

- Engine: RapidOCR 3.10.0, đã có sẵn trong venv vì Docling kéo theo. Chạy bằng torch trên GPU (`EngineType.TORCH`, `use_cuda`), RTX 3060.
- Không có Tesseract trên máy.
- 4 trang render ở 200 DPI, coi như ảnh scan sạch:
  - NLP trang 5: văn xuôi và bảng;
  - NLP trang 30: nhiều công thức;
  - YOLO trang 2: 2 cột;
  - YOLO trang 3: sơ đồ có nhãn số.
- Đáp án: text layer của chính trang đó (PyMuPDF, đã tách chữ ghép).
- Chỉ số tính theo tập từ (chữ thường, chữ/số), nên thứ tự đọc không ảnh hưởng:
  - **P** = số từ OCR có trong text layer / số từ OCR;
  - **R** = số từ text layer có trong OCR / số từ text layer.
- Thời gian: mỗi trang, sau khi đã nạp model.

## Kết quả

| Cấu hình | NLP trang 5 | NLP trang 30 (công thức) | YOLO trang 2 (2 cột) | YOLO trang 3 (sơ đồ) | Thời gian/trang |
| --- | --- | --- | --- | --- | --- |
| PP-OCRv4, rec tiếng Anh (`en_PP-OCRv4_rec_mobile`) | 1.000 / 1.000 | 0.961 / 0.847 | 0.997 / 0.973 | 0.985 / 0.941 | 0.8–1.4 giây |
| PP-OCRv5 server (rec tiếng Trung) | 0.966 / 0.947 | 0.923 / 0.889 | 0.977 / 0.958 | 0.905 / 0.895 | 0.9–2.9 giây |
| **PP-OCRv6 medium** (đa ngữ) | **1.000 / 1.000** | **0.955 / 0.955** | **0.997 / 0.985** | 0.964 / 0.969 | 0.9–1.4 giây |

Giá trị trong ô là P / R.

## Nhận xét

- **Văn xuôi tiếng Anh:** PP-OCRv6 medium và PP-OCRv4 tiếng Anh khớp 100% từ ở trang NLP 5, và khoảng 98.5–99.7% ở trang YOLO 2 cột.
- **Phần sai chủ yếu là:**
  - công thức (`logPr`, chỉ số dưới);
  - nhãn số trong sơ đồ;
  - từ bị gạch nối cuối dòng ("for-" + "mally").
- **OCR không cho được những thứ text layer có:**
  - in nghiêng, in đậm;
  - link;
  - font (để nhận công thức inline);
  - vị trí ký tự chính xác.

  Vì vậy, với PDF có text layer, OCR không thay được Feature 1.5.
- **Với trang scan:** PP-OCRv6 medium là ứng viên tốt cho feature "OCR theo vùng": khoảng 1 giây/trang trên GPU, không cần thêm phụ thuộc. Lưu ý: ảnh render từ PDF sạch hơn ảnh scan thật (nghiêng, nhiễu, mờ). Cần đo lại trên scan thật.
