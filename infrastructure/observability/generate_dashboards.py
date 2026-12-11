"""Generate the Grafana dashboards of infrastructure/observability/dashboards.

Usage: python infrastructure/observability/generate_dashboards.py infrastructure/observability/dashboards
"""

import json
import pathlib
import sys

OUT = pathlib.Path(sys.argv[1])
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}


def panel(
    pid, title, exprs, x, y, w=12, h=8, kind="timeseries", unit=None, legend=None, ds=PROM, desc=""
):
    targets = []
    for i, e in enumerate(exprs):
        expr, fmt = e if isinstance(e, tuple) else (e, None)
        t = {"refId": chr(65 + i), "expr": expr, "datasource": ds}
        if fmt:
            t["legendFormat"] = fmt
        if kind == "table":
            t.update({"instant": True, "format": "table"})
        targets.append(t)
    p = {
        "id": pid,
        "type": kind,
        "title": title,
        "description": desc,
        "datasource": ds,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": targets,
        "fieldConfig": {"defaults": {}, "overrides": []},
        "options": {},
    }
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    if kind == "timeseries":
        p["fieldConfig"]["defaults"]["custom"] = {"lineWidth": 2, "fillOpacity": 10}
        p["options"] = {
            "legend": {"displayMode": "list", "placement": "bottom"},
            "tooltip": {"mode": "multi"},
        }
    if kind == "stat":
        p["options"] = {
            "reduceOptions": {"calcs": ["lastNotNull"]},
            "colorMode": "value",
            "graphMode": "area",
        }
    if kind == "table":
        p["transformations"] = [
            {
                "id": "organize",
                "options": {"excludeByName": {"Time": True}, "renameByName": {"Value": "tokens"}},
            }
        ]
    if kind == "logs":
        p["options"] = {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending"}
    return p


def dash(uid, title, panels, tags):
    return {
        "uid": uid,
        "title": title,
        "tags": ["abt", *tags],
        "timezone": "browser",
        "schemaVersion": 41,
        "version": 1,
        "refresh": "30s",
        "time": {"from": "now-6h", "to": "now"},
        "editable": False,
        "panels": panels,
        "links": [
            {
                "type": "dashboards",
                "tags": ["abt"],
                "asDropdown": True,
                "title": "AI Book Translator",
            }
        ],
    }


R = "$__rate_interval"
dashboards = {
    "overview": dash(
        "abt-overview",
        "AI Book Translator — Tổng quan",
        [
            panel(
                1,
                "Sách đang xử lý",
                [
                    (
                        'sum(max by (status, step) (abt_books{status=~"running|queued"})) or vector(0)',
                        None,
                    )
                ],
                0,
                0,
                6,
                4,
                "stat",
            ),
            panel(
                2,
                "Sách lỗi",
                [('sum(max by (status, step) (abt_books{status="failed"})) or vector(0)', None)],
                6,
                0,
                6,
                4,
                "stat",
            ),
            panel(
                3,
                "Outbox chưa gửi",
                [('max(abt_outbox_backlog{measure="pending"}) or vector(0)', None)],
                12,
                0,
                6,
                4,
                "stat",
            ),
            panel(
                4,
                "Message trong DLQ",
                [("sum(max by (topic) (abt_kafka_dlq_messages)) or vector(0)", None)],
                18,
                0,
                6,
                4,
                "stat",
            ),
            panel(
                5,
                "Sách theo trạng thái",
                [("max by (status, step) (abt_books)", "{{status}} {{step}}")],
                0,
                4,
            ),
            panel(
                6,
                "Token/giây theo model",
                [(f"sum by (model) (rate(abt_inference_tokens_total[{R}]))", "{{model}}")],
                12,
                4,
                unit="short",
            ),
            panel(
                7,
                "API: request/giây theo mã",
                [
                    (
                        f"sum by (http_status_code) (rate(http_server_duration_milliseconds_count[{R}]))",
                        "{{http_status_code}}",
                    )
                ],
                0,
                12,
            ),
            panel(
                8,
                "API: latency p95",
                [
                    (
                        f"histogram_quantile(0.95, sum by (le, http_target) (rate(http_server_duration_milliseconds_bucket[{R}])))",
                        "{{http_target}}",
                    )
                ],
                12,
                12,
                unit="ms",
            ),
            panel(
                9,
                "Log lỗi gần đây",
                [('{service_namespace="abt"} | severity_text=~"ERROR|CRITICAL|WARNING"', None)],
                0,
                20,
                24,
                10,
                "logs",
                ds=LOKI,
            ),
        ],
        ["overview"],
    ),
    "pipeline": dash(
        "abt-pipeline",
        "Pipeline (Temporal)",
        [
            panel(
                1,
                "Sách theo bước",
                [
                    (
                        'sum by (step) (max by (status, step) (abt_books{status="running"}))',
                        "{{step}}",
                    )
                ],
                0,
                0,
            ),
            panel(
                2,
                "Thời gian activity p95",
                [
                    (
                        f"histogram_quantile(0.95, sum by (le, activity_type) (rate(temporal_activity_execution_latency_seconds_bucket[{R}])))",
                        "{{activity_type}}",
                    )
                ],
                12,
                0,
                unit="s",
            ),
            panel(
                3,
                "Activity lỗi (sẽ retry)/phút",
                [
                    (
                        f"sum by (activity_type) (rate(temporal_activity_execution_failed_total[{R}])) * 60",
                        "{{activity_type}}",
                    )
                ],
                0,
                8,
            ),
            panel(
                4,
                "Chờ worker nhận activity p95",
                [
                    (
                        f"histogram_quantile(0.95, sum by (le, task_queue) (rate(temporal_activity_schedule_to_start_latency_seconds_bucket[{R}])))",
                        "{{task_queue}}",
                    )
                ],
                12,
                8,
                unit="s",
            ),
            panel(
                5,
                "Slot worker đang dùng",
                [
                    (
                        "sum by (task_queue, worker_type) (temporal_worker_task_slots_used)",
                        "{{task_queue}} {{worker_type}}",
                    )
                ],
                0,
                16,
            ),
            panel(
                6,
                "Workflow hoàn thành/lỗi",
                [
                    (
                        "sum by (workflow_type) (increase(temporal_workflow_completed_total[1h]))",
                        "xong {{workflow_type}}",
                    ),
                    (
                        "sum by (workflow_type) (increase(temporal_workflow_failed_total[1h]))",
                        "lỗi {{workflow_type}}",
                    ),
                ],
                12,
                16,
            ),
        ],
        ["pipeline"],
    ),
    "inference": dash(
        "abt-inference",
        "Inference (model)",
        [
            panel(
                1,
                "Token/giây",
                [
                    (
                        f"sum by (model, direction) (rate(abt_inference_tokens_total[{R}]))",
                        "{{model}} {{direction}}",
                    )
                ],
                0,
                0,
            ),
            panel(
                2,
                "Latency request p50/p95",
                [
                    (
                        f"histogram_quantile(0.5, sum by (le, model) (rate(abt_inference_duration_seconds_bucket[{R}])))",
                        "p50 {{model}}",
                    ),
                    (
                        f"histogram_quantile(0.95, sum by (le, model) (rate(abt_inference_duration_seconds_bucket[{R}])))",
                        "p95 {{model}}",
                    ),
                ],
                12,
                0,
                unit="s",
            ),
            panel(
                3,
                "Request/phút theo kết quả",
                [
                    (
                        f"sum by (model, outcome) (rate(abt_inference_requests_total[{R}])) * 60",
                        "{{model}} {{outcome}}",
                    ),
                    (
                        f"sum by (model) (rate(abt_inference_rate_limited_total[{R}])) * 60",
                        "{{model}} HTTP 429",
                    ),
                ],
                0,
                8,
            ),
            panel(
                4,
                "Tỷ lệ InvalidOutput",
                [
                    (
                        f'sum(rate(abt_translation_replies_total{{outcome="invalid"}}[{R}])) / sum(rate(abt_translation_replies_total[{R}]))',
                        "invalid",
                    )
                ],
                12,
                8,
                unit="percentunit",
            ),
            panel(
                5,
                "Cache bản dịch: tỷ lệ trúng",
                [
                    (
                        f'sum(rate(abt_translation_cache_total{{result="hit"}}[{R}])) / sum(rate(abt_translation_cache_total[{R}]))',
                        "hit rate",
                    )
                ],
                0,
                16,
                unit="percentunit",
            ),
            panel(
                6,
                "Token 24 giờ theo model",
                [("sum by (model, direction) (increase(abt_inference_tokens_total[24h]))", None)],
                12,
                16,
                kind="table",
            ),
        ],
        ["inference"],
    ),
    "kafka": dash(
        "abt-kafka",
        "Kafka và outbox",
        [
            panel(
                1,
                "Outbox chưa gửi",
                [('max(abt_outbox_backlog{measure="pending"})', "pending")],
                0,
                0,
            ),
            panel(
                2,
                "Tuổi dòng outbox cũ nhất",
                [('max(abt_outbox_backlog{measure="age"})', "age")],
                12,
                0,
                unit="s",
            ),
            panel(
                3,
                "Consumer lag",
                [("max by (group, topic) (abt_kafka_lag)", "{{group}} ← {{topic}}")],
                0,
                8,
            ),
            panel(
                4,
                "Message trong DLQ",
                [("max by (topic) (abt_kafka_dlq_messages)", "{{topic}}")],
                12,
                8,
            ),
            panel(
                5,
                "Consumer: message/phút theo kết quả",
                [
                    (
                        f"sum by (consumer, outcome) (rate(abt_consumer_messages_total[{R}])) * 60",
                        "{{consumer}} {{outcome}}",
                    )
                ],
                0,
                16,
            ),
            panel(
                6,
                "Outbox gửi/phút, batch lỗi/phút",
                [
                    (f"sum(rate(abt_outbox_published_total[{R}])) * 60", "gửi"),
                    (f"sum(rate(abt_outbox_failures_total[{R}])) * 60", "batch lỗi"),
                ],
                12,
                16,
            ),
        ],
        ["kafka"],
    ),
    "system": dash(
        "abt-system",
        "Hệ thống (GPU, Redis)",
        [
            panel(
                1,
                "GPU: tải",
                [("max by (gpu, unit) (abt_gpu_utilization_percent)", "GPU {{gpu}} {{unit}}")],
                0,
                0,
                unit="percent",
            ),
            panel(
                2,
                "GPU: bộ nhớ",
                [("max by (gpu, kind) (abt_gpu_memory_mebibytes)", "GPU {{gpu}} {{kind}}")],
                12,
                0,
                unit="mbytes",
            ),
            panel(
                3,
                "Redis: bộ nhớ",
                [('max(abt_redis{measure="memory_bytes"})', "used")],
                0,
                8,
                unit="bytes",
            ),
            panel(
                4,
                "Redis: client và thao tác/giây",
                [
                    ('max(abt_redis{measure="clients"})', "clients"),
                    ('max(abt_redis{measure="ops_per_second"})', "ops/s"),
                ],
                12,
                8,
            ),
            panel(
                5,
                "Redis: tỷ lệ trúng keyspace",
                [
                    (
                        'max(abt_redis{measure="keyspace_hits"}) / (max(abt_redis{measure="keyspace_hits"}) + max(abt_redis{measure="keyspace_misses"}))',
                        "hit rate",
                    )
                ],
                0,
                16,
                unit="percentunit",
            ),
            panel(
                6,
                "Cloud API: chờ rate limit p95",
                [
                    (
                        f"histogram_quantile(0.95, sum by (le) (rate(abt_ratelimit_wait_seconds_bucket[{R}])))",
                        "p95",
                    )
                ],
                12,
                16,
                unit="s",
            ),
        ],
        ["system"],
    ),
}
OUT.mkdir(parents=True, exist_ok=True)
for name, d in dashboards.items():
    (OUT / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
print("ok", list(dashboards))
