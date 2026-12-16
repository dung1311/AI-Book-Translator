# ADR-009: Không dùng RabbitMQ

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Công việc (trích xuất, dịch batch, render) phải được chia cho worker theo loại tài nguyên: CPU, GPU local, I/O gọi cloud. Spec yêu cầu mỗi công nghệ giữ một nhiệm vụ mà nếu thiếu thì hệ thống thiếu thật.

## Các phương án

- **Không thêm message broker cho task routing** (chọn).
- Thêm RabbitMQ để định tuyến task: trùng vai trò với Temporal task queue.

## Quyết định

Định tuyến công việc bằng task queue của Temporal (`cpu`, `gpu`, `io`, xem ADR-004). Event fan-out đi qua Kafka (ADR-005). `docker-compose.yml` không có RabbitMQ.

## Hệ quả

- Worker chủ động poll Temporal; thêm worker là chạy thêm container.
- Activity dịch chọn hàng đợi theo hồ sơ của sách: `gpu` cho model local, `io` cho cloud. Bước chuẩn bị cũng chạy trên hàng đợi model của hồ sơ (10/12/2026).
- Số slot mỗi worker nằm trong `app.yaml` (`worker_concurrency: {cpu: 1, gpu: 16, io: 24}`).
