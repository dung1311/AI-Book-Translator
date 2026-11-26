# Nhận diện cấu trúc bảng: TableFormer so với VLM local (26/11/2026)

File đo: `data/nlp-book-chapter5.pdf`, 3 bảng do Heron khoanh vùng.

| Trang | Đặc điểm | Kích thước đúng |
| --- | --- | --- |
| 5 | Có kẻ ô | 11×3 |
| 30 | Có công thức trong ô | 6×2 |
| 49 | Không kẻ ô, mỗi hàng là đoạn chữ dài, các hàng chỉ khác nhau vài từ | 5×2 |

Môi trường: RTX 3060 12GB, Docling 2.152 (TableFormer chạy bằng torch), Ollama 0.21.0. Các VLM local dùng lượng tử hóa Q4_K_M, `temperature=0`, `think=false`.

## Cách làm

- **TableFormer:** chạy qua `DocumentConverter`, `do_table_structure=True`, `do_cell_matching=True` (mặc định). Chữ trong ô lấy từ text layer của PDF.
- **VLM:**
  - cắt vùng bảng (bbox Heron, nới 4 pt mỗi phía) thành ảnh PNG 200 DPI;
  - gửi tới `/api/chat` của Ollama;
  - prompt yêu cầu một `<table>` HTML: `<thead>`/`<th>` cho tiêu đề, `rowspan`/`colspan` cho ô gộp, giữ nguyên chữ, công thức viết bằng LaTeX trong `$…$`.

## Kết quả

Cột "ô sai" so với kết quả đúng (TableFormer V1 ở trang 5 và 49), sau khi chuẩn hóa chữ thường và bỏ dấu câu, khoảng trắng.

| Cấu hình | Trang 5 | Trang 30 | Trang 49 | Thời gian mỗi bảng |
| --- | --- | --- | --- | --- |
| TableFormer V1 `accurate` | ✅ 11×3 | ❌ dồn 5 hàng thành 1 | ✅ 5×2 | 0.2–4 giây |
| TableFormer V1 `fast` | ✅ 11×3 | ⚠️ 7×2: mẫu số phân số tách thành hàng thừa | ✅ 5×2 | 0.2–4 giây |
| TableFormer V2 | ❌ lệch cột, lặp chữ | ❌ | ❌ gộp tiêu đề | 0.3–4.4 giây |
| `qwen3.5:9b` (VLM) | ✅ 0/33 ô sai | ✅ 6×2, công thức đúng nghĩa nhưng viết dạng chữ thường, không có LaTeX hay `<thead>` | ✅ 0/10 ô sai | 10–15 giây (lần đầu 69 giây do nạp model) |
| `gemma4` 8B (VLM) | ❌ 12/33 ô sai: chép lặp "Text in One Language" | ⚠️ 6×2, LaTeX đúng định dạng nhưng sai một công thức (mất `^α`) | ❌ 3/10 ô sai: hàng 2, 3 chép y hàng 1, mất đúng các từ khác nhau | 10–11 giây (lần đầu 42 giây) |

## Nhận xét

- Trên mẫu này, `qwen3.5:9b` là cấu hình duy nhất cho cấu trúc đúng ở cả 3 bảng và đọc đúng công thức trong ô.
- VLM có thể **bịa chữ** mà nhìn vẫn hợp lý: `gemma4` chép lặp hàng và ô. Lỗi kiểu này không lộ ra qua cấu trúc bảng. Nếu dùng VLM thì cần một bước kiểm tra chữ do VLM sinh ra với text layer của PDF.
- VLM chậm hơn TableFormer khoảng 5–50 lần mỗi bảng, và cần Ollama đang chạy trong lúc extract.
- Mẫu chỉ có 3 bảng. Cần đo lại trên bộ fixture.

## Vòng 2: prompt chặt hơn, API tương thích OpenAI (26/11/2026)

- Gọi `qwen3.5:9b` qua `/v1/chat/completions` của Ollama, ảnh gửi dạng `image_url` data URL.
- Prompt gồm:
  - system message: chỉ trả về một `<table>`, không fence, không `<html>`/`<script>`;
  - 4 quy tắc: `<thead>`/`<th>`, span, chép đúng từng chữ và không lặp hàng, LaTeX trong `$…$`;
  - một ví dụ mẫu nhỏ.

| `reasoning_effort` | Trang 5 | Trang 30 | Trang 49 |
| --- | --- | --- | --- |
| `none` (tắt thinking) | ✅ 0/33 ô sai, 8.4 giây | ✅ 6×2, mọi công thức đúng bằng LaTeX (kể cả GNMT), 8.1 giây | ✅ 0/10 ô sai, 8.6 giây |
| mặc định (bật thinking) | ✅ 0/33 ô sai, 30.1 giây, 1030 token | ❌ quá 900 giây chưa xong | chưa chạy |

Cả 3 kết quả khi tắt thinking đều là đúng một `<table>` sạch, có `<thead>`. Lỗi nhỏ: ở vài ô, dấu `)` nằm ngoài cặp `$…$`.

Ở vòng 1 (prompt ngắn, không có system message và ví dụ), API tương thích OpenAI khi tắt thinking từng trả về cả một trang HTML có `<script>`. Prompt quyết định định dạng đầu ra.

## Vòng 3: chạy trong pipeline `extract` (26/11/2026)

Thêm 4 bảng của `data/1506.02640v5.pdf`: 3/4 đúng hoàn toàn. Bảng xếp hạng VOC 2012 (22 cột) bị thiếu khoảng 8 hàng (recall 0.76), và bước đối chiếu đã đánh dấu đúng `verified: false`. Chi tiết: `docs/design/phase-1/04-table-structure.md` mục 11.
