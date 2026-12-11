# Failure drill: model trả output hỏng, cloud API trả 429 liên tục (12/12/2026)

Công cụ: `infrastructure/drills/openai_stub.py`, một endpoint giả tương thích OpenAI chạy trong mạng Compose. Hành vi được đổi bằng cách ghi `ok`, `garbage`, `notags` hoặc `429` vào file `/stub/mode`:

```bash
mkdir -p /tmp/stub && echo ok > /tmp/stub/mode
docker run -d --name abt-drill-stub --network ai-book-translator_default \
  -v /tmp/stub:/stub:ro -v "$PWD/infrastructure/drills:/drills:ro" \
  --entrypoint python ai-book-translator-app:local /drills/openai_stub.py
```

Trong Cài đặt, đặt cloud API thành `http://abt-drill-stub:8000/v1`, model `drill-model`, key bất kỳ. Sách thử là trang 2–4 của bài Attention (30 đoạn), bắt đầu dịch bằng model local; khi tới bước dịch thì đổi sách sang profile cloud. Sau bài thử, sách thử đã bị xóa và cấu hình cloud được trả về như trước.

## 1. Model trả output hỏng (`garbage`)

| Bước | Kết quả |
| --- | --- |
| Mỗi reply có câu dẫn trước dòng `@@ <id>` | Mỗi lô thử 3 lần, rồi từng đoạn thử riêng 3 lần, ghi `InvalidOutput` vào metric và log |
| Kết thúc | Job `done`, 30/30 đoạn "Chưa dịch được" (hiện bản gốc, có nút Dịch lại/Sửa/Giữ bản gốc) |
| Thông báo | **Lỗi tìm thấy:** thông báo vẫn là "Đã dịch xong" mức success. **Đã sửa:** `JobCompleted` mang `failed_blocks`, notifier gửi mức `warning` "Đã dịch xong “…”, còn 30 đoạn chưa dịch được" |

**Đạt** sau khi sửa.

## 2. Cloud API trả 429 liên tục

| Lần | Kết quả |
| --- | --- |
| Trước khi sửa | Mỗi lỗi 429 thành `ProviderError`; Temporal thử lại 5 lần (5, 10, 20, 40 giây) rồi job **thất bại sau khoảng 90 giây**, thông báo là lỗi thô của httpx |
| Sau khi sửa | Provider chờ theo `Retry-After` (không có thì 5 giây, nhân đôi), tối đa `rate_limit_max_wait_s` = 900 giây mỗi request, rồi mới báo `RateLimitedError`. 429 liên tục 4 phút (106 lần 429): job vẫn chạy; khi endpoint hồi phục, dịch xong 30/30 đoạn |

Metric mới `abt_inference_rate_limited_total` (panel "Request/phút theo kết quả" của dashboard Inference).

**Đạt** sau khi sửa.
