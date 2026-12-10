# Feature 4.1: Ứng dụng web (backend gọn + giao diện đầy đủ theo Figma v2)

Trạng thái: **Đã làm, chờ người dùng duyệt (10/12/2026).** Người dùng yêu cầu "build luôn production, làm giao diện đầy đủ" rồi để máy chạy một mình tới chiều, nên chưa qua phỏng vấn thiết kế. Mọi lựa chọn được ghi trong `docs/DECISIONS.md`, mục "Feature 4.1", kèm phương án bị loại.

Nguồn: `docs/FEATURES.md` → Giai đoạn 4 (API, Web UI) và một phần Giai đoạn 3 (QA, profile dàn trang); thiết kế Figma page v2 (`docs/screens/*.pdf`).

## 1. Phạm vi

Một lệnh chạy cả ứng dụng trên máy cá nhân:

```bash
uv run abt-app        # http://127.0.0.1:8765
```

| Màn hình (Figma v2) | Đã làm |
| --- | --- |
| Thư viện | Bảng sách (bìa là ảnh trang 1, tên, tác giả, số trang, thể loại, ngôn ngữ); tiến độ realtime qua SSE (bước, %, số đoạn, thời gian còn lại); tab Tất cả, Đang xử lý, Cần xem lại, Hoàn thành; tìm kiếm; tạm dừng, tiếp tục, tải PDF; menu thêm (mở màn duyệt, đổi model, chạy lại, hủy dịch, tải trang đối chiếu, xóa sách có xác nhận) |
| Thêm sách | Kéo thả hoặc chọn PDF; dung lượng, số trang, có lớp văn bản hay không; tên và tác giả từ metadata; ngôn ngữ nguồn tự nhận diện; thể loại; model |
| Duyệt bản dịch | PDF gốc bằng pdf.js (chuyển trang, thu phóng, bật khung trích xuất); khung theo `layout.boxes`; bản dịch liền mạch; hover đồng bộ hai chiều và tự cuộn; menu chuột phải (Sửa, Dịch lại, Đổi cách dịch thuật ngữ, Lịch sử, Sao chép; Shift + chuột phải ra menu trình duyệt); sửa tại chỗ (Ctrl+Enter, Esc); phím tắt Enter, R, Ctrl+C; đoạn cần xem lại (viền vàng, chấm vàng trên PDF gốc, kèm lý do) và điều hướng ‹ ›; đoạn chưa dịch được (khung đỏ); chọn mục theo tiêu đề; tìm kiếm; nút gạt xem PDF tiếng Việt; gạch chân thuật ngữ, rê chuột xem bản dịch thống nhất |
| Bảng Thuật ngữ | Danh sách thuật ngữ và số đoạn chứa; thêm hoặc đổi cách dịch; xem trước các đoạn bị ảnh hưởng; cảnh báo đoạn đã sửa tay (không bị ghi đè); "Dịch lại N đoạn" chạy nền |
| Xuất PDF | Kết quả QA (thiếu ký tự trong phông, trang trống, số đoạn khớp); cảnh báo đoạn cần xem lại kèm nút "Xem"; kiểu dàn trang Gọn, Cân bằng, Thoáng; khổ giấy; phông, cỡ chữ, lề; xuất lại và tải PDF |
| Cài đặt | AI local (Ollama/vLLM, địa chỉ API, model lấy từ `/v1/models`, kiểm tra kết nối); Cloud API (địa chỉ, model, API key lưu cục bộ, không hiển thị lại); model chọn sẵn |

Chưa làm (cần các feature trước đó): tab Xưng hô và Văn phong của bảng thuật ngữ (Giai đoạn 2 đầy đủ), tùy chọn "Tra cứu web" và "Duyệt thuật ngữ trước khi dịch" trong hộp thoại Thêm sách (Giai đoạn 4, `PreparationWorkflow`), hiển thị xung đột khi bản dịch lại khác đoạn đã sửa tay, glossary tự sinh. Các mục này **không** hiện trên giao diện, để không có nút không hoạt động.

## 2. Kiến trúc

```
Trình duyệt (React + Vite, pdf.js)
   │  REST + SSE (/api/...)
FastAPI (apps/api, abt_api) ── phục vụ luôn apps/web/dist ở "/"
   ├─ SQLite (data/app/library.db) qua SQLAlchemy (packages/storage)
   ├─ File của từng sách: data/app/books/<id>/{source.pdf, thumbnail.png, work/, export/}
   └─ JobRunner: 1 luồng nền, chạy lần lượt từng việc
        ├─ extract: tiến trình con `python -m abt_extraction.cli extract` (dừng được bằng terminate)
        ├─ translate: Translator trong tiến trình (báo tiến độ, dừng giữa các batch)
        └─ render: WeasyPrint + QA
```

Đây là bản "một máy, một người dùng". Spec gốc (Temporal, Postgres, MinIO, Redis, Kafka) chưa dựng được vì WSL chưa bật Docker, xem DECISIONS.

## 3. Dữ liệu

| Bảng | Nội dung |
| --- | --- |
| `books` | Thông tin sách và trạng thái job: `status` (`queued`, `running`, `paused`, `cancelled`, `done`, `failed`), `step` (`extract`, `translate`, `render`, `retranslate`), tiến độ, thời điểm bắt đầu bước, số đoạn dịch/lỗi/cần xem lại, thông báo lỗi |
| `block_revisions` | Lịch sử bản dịch của từng đoạn: `manual` (sửa tay) hoặc `retranslate` (model dịch lại), bản trước, bản sau, ghi chú |
| `glossary_terms` | Thuật ngữ của từng sách (`source`, `target`), duy nhất theo sách |
| `settings` | Profile model (JSON) và API key cloud |

`render.ir.json` vẫn là nơi giữ bản dịch hiện tại của mọi đoạn. Mỗi lần sửa hoặc dịch lại, file được ghi lại nguyên tử (ghi file tạm rồi đổi tên), có khóa theo sách. Đoạn sửa tay được áp lại sau mỗi lần chạy lại pipeline.

## 4. Job

- Một luồng nền chạy lần lượt (GPU 12 GB chỉ chạy được một model dịch lúc đó).
- **Tạm dừng / hủy**: bước dịch dừng sau batch đang chạy; bước trích xuất bị terminate tiến trình con (chạy lại sẽ trích xuất lại từ đầu). Tiếp tục thì dịch lại từ cache, không gọi model cho đoạn đã dịch.
- **Đổi model** khi đang chạy: dừng rồi xếp lại đầu hàng đợi; các đoạn còn lại dịch bằng model mới (model nằm trong cache key).
- **Khởi động lại server**: sách đang chờ hoặc đang chạy được xếp lại hàng đợi và chạy tiếp từ cache.
- Lỗi bất kỳ trong một việc: sách chuyển `failed`, thông báo lỗi hiện trên dòng của sách; nút "Thử lại" xếp lại hàng đợi.

## 5. Dịch

- Thêm vào `abt_translation`:
  - glossary: các thuật ngữ có mặt trong batch được đưa vào prompt (`glossary_prompt`, `glossary_entry` trong YAML) và vào cache key;
  - callback tiến độ và hàm kiểm tra dừng;
  - `translate_blocks()` dịch lại một số đoạn, context lấy từ các đoạn đứng trước trong cả cuốn;
  - API key cho cloud (`Authorization: Bearer`); `reasoning_effort: null` thì không gửi tham số này;
  - `list_models()` gọi `GET /models`.
- Prompt lên `app-1` (thêm chỗ cho glossary), nên cache cũ của bản thử không dùng lại được.
- "Dịch lại đoạn này": gọi model ngay trong request, bỏ qua cache.
- "Dịch lại N đoạn" theo thuật ngữ: việc nền `retranslate`, bỏ qua đoạn đã sửa tay, render lại sau khi xong.

## 6. Xuất PDF và QA

- Kiểu dàn trang và khổ giấy nằm trong `app.yaml` (`render.profiles`, `render.paper_sizes`, `render.body_fonts`). Cỡ chữ và lề có thể ghi đè.
- QA sau mỗi lần render, ghi vào `export/qa.json`:
  - ký tự của bản dịch không có trong phông thân bài (đọc cmap bằng fontTools; file phông lấy từ `fc-match`, báo lỗi nếu fontconfig thay bằng phông khác);
  - trang PDF không có chữ và không có ảnh;
  - số đoạn trong HTML so với IR (renderer chèn comment `<!--block:<id>-->` trước mỗi đoạn).

## 7. Nhận diện ngôn ngữ nguồn

Đọc chữ của 5 trang đầu. Ngôn ngữ không dùng chữ Latin được chọn khi chữ cái của hệ chữ đó chiếm ≥ 30% số chữ cái; thứ tự kiểm tra: Nga, Nhật (kana), Trung, Hàn. Còn lại chọn ngôn ngữ Latin có nhiều từ dừng (stopword) nhất. Danh sách và ngưỡng nằm trong `app.yaml`.

## 8. Cấu hình

- `apps/api/src/abt_api/config/app.yaml`: cổng, thư mục dữ liệu, giới hạn upload, chu kỳ SSE, biến môi trường cho extraction, ngôn ngữ, profile model ban đầu, tham số cloud, lựa chọn dàn trang.
- Model và địa chỉ API do người dùng lưu ở trang Cài đặt (bảng `settings`).
- Dev: `uv run abt-app --no-web` và `pnpm dev` trong `apps/web` (Vite proxy `/api` sang cổng 8765, đổi được bằng `ABT_API_URL`).

## 9. Kiểm tra đã chạy

- ruff, pyright (0 lỗi) cho `apps/api`, `packages/storage`, `packages/translation`, `packages/rendering`; `tsc -b` + `vite build` cho web.
- Chạy thật trên server: thêm sách bằng giao diện (truyện ngắn 17 trang, bài báo *Attention* 15 trang), tiến độ SSE, tạm dừng và tiếp tục giữa chừng, sửa đoạn, lịch sử, thuật ngữ và dịch lại, xuất PDF với QA. Ảnh chụp màn hình bằng Chromium headless.
- Chưa có test tự động (AGENTS.md: chỉ viết khi người dùng yêu cầu).
