# Bộ PDF mẫu có đáp án cho bước trích xuất (15/12/2026)

Câu hỏi: trích xuất đúng tới đâu trên sách tiếng Anh, và mỗi lần sửa có làm hỏng chỗ khác không?

## Bộ mẫu

- Nguồn chữ (`tests/fixtures/sources`), đều là public domain:
  - *The Strange Case of Dr Jekyll and Mr Hyde*: hai chương đầu (Gutenberg #43).
  - *Relativity: The Special and General Theory*: mục I–IV (Gutenberg #30155), có 6 footnote.
  - Mục V của Relativity do tôi viết thêm để có danh sách đánh số, danh sách gạch đầu dòng, công thức, bảng, hình và caption.
- PDF sinh bằng WeasyPrint từ chính nguồn đó (`tests/fixtures/generate.py`, cấu hình `tests/fixtures/fixtures.yaml`), nên đáp án (`tests/fixtures/ground_truth`) đúng tuyệt đối.
- Đoạn văn chỉ phân biệt bằng thụt đầu dòng, không có khoảng cách giữa đoạn (như sách in). Header là tên sách, footer là số trang, chương mới sang trang mới.

| Fixture | Bố cục |
| --- | --- |
| `jekyll-a5` | A5, 1 cột, căn đều, ngắt từ bằng gạch nối |
| `jekyll-a4-2col` | A4, 2 cột, ngắt từ |
| `jekyll-a6` | A6, 30 trang nhỏ, không ngắt từ |
| `relativity-a4` | A4, 1 cột, footnote cuối trang, danh sách, bảng, hình, công thức |
| `relativity-a4-2col` | Như trên, 2 cột, ngắt từ |
| `jekyll-scan` | Ảnh của `jekyll-a5`: 150 dpi, nghiêng 0,6°, nhiễu, JPEG; không có lớp chữ |

Sinh lại: `scripts/generate-fixtures.sh`. Chấm điểm: `scripts/evaluate-extraction.sh <thư mục ra>`; lệnh này chạy `abt-extract evaluate` trong `worker-cpu` và ghi `report.md`, `report.json` cùng IR của từng mẫu.

## Chỉ số

- **Words recall / precision:** tỷ lệ từ của đáp án có trong thân bài, và tỷ lệ từ trong thân bài có trong đáp án. Thân bài không tính header, footer, footnote.
- **Order:** tỷ lệ từ của đáp án tìm thấy đúng thứ tự.
- **Paragraphs exact:** tỷ lệ đoạn văn, mục danh sách và caption trích ra đúng thành một block.
  - So sánh bỏ thẻ định dạng và số thứ tự danh sách, coi nháy cong và nháy thẳng là như nhau.
- **Split:** số đoạn bị tách thành nhiều block. **Merged:** số block chứa từ hai đoạn trở lên.
- **Headings:** tỷ lệ tiêu đề tìm thấy, tỷ lệ đúng cấp chương/mục, và precision.
- Ngoài ra đếm footnote, hình/bảng/công thức, và số block chỉ chứa header hoặc số trang lọt vào thân bài.

## Kết quả

Trước khi sửa:

| Fixture | Words recall | Order | Paragraphs exact | Split | Merged | Heading level | Header leaks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| jekyll-a4-2col | 98.4% | 98.0% | 58% | 6 | 0 | 100% | 0 |
| jekyll-a5 | 98.6% | 98.6% | 40% | 7 | 4 | 100% | 1 |
| jekyll-a6 | 99.9% | 99.9% | 82% | 5 | 1 | 100% | 1 |
| jekyll-scan | 95.4% | 93.0% | 6% | 12 | 0 | 0% | 0 |
| relativity-a4-2col | 96.2% | 96.2% | 12% | 8 | 0 | 0% | 0 |
| relativity-a4 | 99.8% | 99.8% | 61% | 0 | 2 | 0% | 1 |

Sau khi sửa:

| Fixture | Words recall | Order | Paragraphs exact | Split | Merged | Heading level | Header leaks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| jekyll-a4-2col | 99.9% | 99.6% | 95% | 1 | 0 | 100% | 0 |
| jekyll-a5 | 99.9% | 99.9% | 91% | 2 | 1 | 100% | 0 |
| jekyll-a6 | 99.9% | 99.9% | 88% | 4 | 0 | 100% | 0 |
| jekyll-scan | 95.4% | 93.0% | 67% | 9 | 0 | 0% | 0 |
| relativity-a4-2col | 99.8% | 99.8% | 85% | 0 | 0 | 100% | 0 |
| relativity-a4 | 100.0% | 100.0% | 97% | 0 | 0 | 100% | 0 |

Footnote 6/6, hình, bảng và công thức 1/1 ở cả hai mẫu Relativity, trước và sau khi sửa.

## Lỗi tìm ra và cách sửa

1. **Gạch nối U+2010 không được nối:** một số trình dàn trang (ở đây là WeasyPrint) ngắt từ bằng U+2010 HYPHEN thay vì `-`, nên ra "counten‐ ance". Giờ U+2010 và U+2011 được chuẩn hóa về `-` khi đọc span.
2. **Đoạn chỉ phân biệt bằng thụt đầu dòng bị gộp:** Docling gom nhiều đoạn vào một vùng.
   - Giờ vùng `paragraph` được tách trước dòng thụt 7–36 pt so với lề trái nhỏ nhất trong ±3 dòng, khi dòng trước ngắn (cách lề phải ≥ 12 pt) hoặc kết thúc câu.
   - Không tách vùng mà dưới một nửa số dòng bám lề trái (chữ căn giữa).
3. **Từ bị ngắt qua hai vùng của cùng một block không được nối:** đã bật nối từ qua ranh giới vùng.
4. **Từ ghép có gạch nối sẵn bị ngắt đúng chỗ gạch nối** ("co-ordinates" thành "coordinates"): giữ gạch nối khi trong tài liệu, dạng có gạch xuất hiện nhiều hơn dạng viết liền.
5. **Số thứ tự và dấu đầu dòng của danh sách nằm ở cuối câu:** chúng là một dòng riêng trong text layer. Giờ các dòng của một vùng được xếp theo vị trí trên trang, và dòng cùng hàng được gộp theo chiều ngang.
6. **Đoạn bị cắt qua cột khi cột kết thúc bằng dấu nháy** (`“true”`): mẫu `continue_end_pattern` nhận thêm dấu đóng ngoặc/nháy sau chữ.
7. **"Part I" bị coi là tên sách:** quy tắc bỏ mục outline gốc duy nhất ở trang 1 giờ chỉ áp dụng khi PDF không có metadata title, hoặc mục đó khớp metadata title.
8. **Số trang ở trang không có header lọt vào thân bài:** block chỉ có số (Ả Rập hoặc La Mã) nằm trong 12% chiều cao trang tính từ mép trên hoặc dưới được đổi thành header/footer.

## Giới hạn còn lại

- **Đoạn sang trang mới bắt đầu bằng dấu mở ngoặc kép và chữ hoa** (“Enfield,” said…) không được nối với phần trước. Muốn biết đó là đoạn tiếp hay đoạn mới phải xét dòng đầu trang sau có thụt hay không; bước nối đoạn hiện không có thông tin hình học đó.
- **Từ ghép chỉ xuất hiện một lần và bị ngắt đúng chỗ gạch nối** ("good-nature", "well-known") vẫn mất gạch nối.
- **Bản scan:** người dùng ít dùng nên không tối ưu thêm.
  - Docling ghép sai vùng trên trang nghiêng.
  - Tiêu đề chỉ ra `heading` vì bản scan không có outline và tiêu đề không đánh số.
