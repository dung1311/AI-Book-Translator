# ADR-001: Chạy hoàn toàn local bằng Docker Compose trong WSL2

- Trạng thái: Chấp nhận
- Ngày: 11/11/2026

## Bối cảnh

Một người dùng, một máy (WSL2, RTX 3060 12 GB). Hệ thống gồm Postgres, Temporal, Redis, object storage, Kafka 3 broker, observability, model local và các worker. Dự án vừa là sản phẩm dịch sách, vừa là nơi học Temporal, Kafka, Redis, vLLM (spec mục 1).

## Các phương án

- **Chạy hoàn toàn local, Docker Compose trong WSL2** (chọn).
- VPS 2 GB: không chứa nổi stack.
- Lai VPS + máy nhà: máy nhà không bật thường xuyên.

## Quyết định

Toàn bộ hệ thống là `docker-compose.yml`, chia profile (`kafka`, `observability`); runtime dịch local chọn bằng `compose.ollama.yml` hoặc `compose.vllm.yml` qua `scripts/up.sh` (16/12/2026, trước đó là profile `gpu-ollama`, `gpu-vllm`). Mỗi container có `mem_limit`. Model cloud (API key trong `.env` hoặc trang Cài đặt) chỉ là một provider được gọi ra ngoài, không đổi nơi chạy hệ thống.

Diễn biến:

- 10/12/2026 (Feature 4.1): WSL chưa bật Docker Desktop integration, nên tạm chạy một tiến trình FastAPI + SQLite.
- 10/12/2026 (Feature 4.2): chuyển sang chạy toàn bộ bằng `docker compose` như spec; bỏ bản SQLite, không chuyển dữ liệu cũ.
- 15/12/2026: WSL có 23 GiB RAM + 8 GiB swap; nâng `mem_limit` worker-cpu 6g→10g, worker-io 1536m→3g, worker-gpu 768m→2g, api 1g→2g, lgtm 2g→3g; Ollama giữ 10g.

## Hệ quả

- Không có chi phí hạ tầng; giới hạn là RAM và VRAM của một máy.
- Sách dày phải trích xuất theo lô 20 trang: một lượt cả cuốn 315 trang từng làm WSL 15 GB hết RAM và swap (DECISIONS, 15/12/2026).
- Broker bị `docker compose stop` không tự chạy lại sau khi khởi động lại máy (`restart: unless-stopped`); cảnh báo outbox là dấu hiệu để bật lại.

## Bằng chứng

- [Pro Git 501 trang](../benchmarks/2026-12-15-progit-500-pages.md): RAM WSL cao nhất 13,4 GB, swap 0; worker-cpu 3,5 GB, Ollama 5,5 GB.
- [Drill Kafka](../drills/2026-12-10-kafka.md): ghi chú vận hành về `restart: unless-stopped`.
- [Thiết kế backend phân tán](../design/phase-4/02-distributed-backend.md).
