"""Temporal worker process serving one task queue."""

import argparse
import asyncio
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import httpx
from temporalio.worker import Worker

from abt_library.activities import Activities
from abt_library.errors import AppConfigError
from abt_library.infrastructure import connect
from abt_library.services.documents import BookStore
from abt_library.services.export import ExportService
from abt_library.services.memory import EmbeddingClient, MemoryRetriever
from abt_library.services.notes import NotesStore
from abt_library.services.profiles import ProfileStore
from abt_library.services.translation import TranslatorFactory
from abt_library.settings import AppSettings, load_app_settings
from abt_library.system_metrics import GpuMonitor, register_gpu_metrics
from abt_library.telemetry import connect_temporal, setup_telemetry
from abt_orchestration import WORKFLOW_QUEUE, TaskQueue
from abt_orchestration.workflows import WORKFLOWS
from abt_rendering.settings import load_render_settings
from abt_storage.streams import TokenBuckets
from abt_translation.settings import load_translation_settings

_CLOUD_BUCKETS = "cloud"

_log = logging.getLogger(__name__)


async def serve(settings: AppSettings, queue: TaskQueue) -> None:
    """Poll a task queue until the process is stopped.

    Args:
        settings: Application settings.
        queue: Task queue to serve; the workflow queue also runs the workflows.
    """
    infra = connect(settings)
    profiles = ProfileStore(infra.sessions, settings)
    buckets = TokenBuckets(
        infra.redis,
        _CLOUD_BUCKETS,
        settings.rate_limit.requests_per_minute,
        settings.rate_limit.tokens_per_minute,
    )
    http = httpx.Client()
    memory = MemoryRetriever(
        infra.sessions, EmbeddingClient(settings.kafka.memory, http), settings.kafka.memory
    )
    translators = TranslatorFactory(
        infra.sessions,
        profiles,
        load_translation_settings(None),
        buckets,
        settings.rate_limit,
        memory,
    )
    activities = Activities(
        settings,
        infra,
        BookStore(infra),
        translators,
        ExportService(load_render_settings(None), settings.render),
        NotesStore(infra.sessions),
    )
    concurrency = settings.jobs.worker_concurrency[queue.value]
    throttle = timedelta(seconds=settings.jobs.heartbeat_throttle_s)
    client = await connect_temporal(settings)
    gpu = GpuMonitor() if queue.value in settings.telemetry.gpu_metrics_queues else None
    if gpu is not None:
        register_gpu_metrics(gpu)
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        worker = Worker(
            client,
            task_queue=queue,
            activities=activities.for_queue(queue.value),
            workflows=WORKFLOWS if queue == WORKFLOW_QUEUE else [],
            activity_executor=executor,
            max_concurrent_activities=concurrency,
            max_heartbeat_throttle_interval=throttle,
            default_heartbeat_throttle_interval=throttle,
        )
        _log.info("Worker polling task queue %s", queue)
        try:
            await worker.run()
        finally:
            if gpu is not None:
                gpu.close()
            http.close()
            infra.close()


def run(queue: TaskQueue, argv: list[str] | None = None) -> int:
    """Entry point of a worker command.

    Args:
        queue: Task queue served by the command.
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=f"Temporal worker for the {queue} task queue")
    parser.add_argument("--config", type=Path, default=None, help="app.yaml to use")
    args = parser.parse_args(argv)
    try:
        settings = load_app_settings(args.config)
    except AppConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    telemetry = setup_telemetry(settings.telemetry, f"worker-{queue.value}")
    try:
        asyncio.run(serve(settings, queue))
    finally:
        if telemetry is not None:
            telemetry.shutdown()
    return 0
