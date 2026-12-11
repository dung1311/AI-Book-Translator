# Failure drill: Postgres khởi động lại, Redis mất dữ liệu (12/12/2026)

Môi trường: Docker Compose trên WSL2, RTX 3060 12 GB, `qwen3.5:9b` qua Ollama. Sách thử "Attention copy" (15 trang, 208 đoạn), chạy lại toàn bộ bước chuẩn bị và dịch.

## 1. Postgres khởi động lại giữa lúc dịch

| Bước | Kết quả |
| --- | --- |
| `docker compose restart postgres` khi đã dịch 6/208 đoạn | Postgres tắt và healthy lại sau khoảng 10 giây |
| Temporal | Ghi lỗi `connection refused` / `database system is starting up` trong khoảng 4 giây rồi tự nối lại |
| Worker, API | Không có lỗi; `/api/ready` trả ok ngay sau đó |
| Job | Tiếp tục ngay: 18/208 sau 11 giây |

**Đạt.**

## 2. Redis mất toàn bộ dữ liệu giữa lúc dịch

| Bước | Kết quả |
| --- | --- |
| `redis-cli FLUSHALL` (xóa stream `library-events`, `notifications`, bucket rate limit) | DBSIZE về 0 |
| Job | Tiếp tục: 35/208 sau 11 giây, không lỗi |
| SSE `/api/events` đang mở | Vẫn nhận sự kiện mới (2 → 5) sau khi xóa; không cần kết nối lại |
| Thông báo khi xong | "Đã dịch xong “Attention copy”" vẫn vào stream `notifications` mới (notifier ghi lại từ đầu) |
| Kết thúc | 153 đoạn đã dịch, 0 lỗi, 3 đoạn cần xem lại |

**Đạt.** Redis chỉ giữ dữ liệu tạm; mất nó chỉ làm mất lịch sử thông báo và reset bucket rate limit.
