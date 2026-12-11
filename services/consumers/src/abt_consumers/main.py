"""Command line entry point running one consumer group."""

import argparse
import logging
import signal
import sys
import threading
from contextlib import ExitStack
from pathlib import Path
from types import FrameType

import httpx
import redis
from confluent_kafka import Consumer, Producer

from abt_consumers.handlers import AuditLog, CostMeter, MemoryIndexer, Notifier
from abt_consumers.runtime import ConsumerRunner, Handler
from abt_library.errors import AppConfigError
from abt_library.services.memory import EmbeddingClient
from abt_library.settings import AppSettings, load_app_settings
from abt_library.telemetry import setup_telemetry
from abt_storage.db import make_engine, make_session_factory

GROUPS = ("cost-meter", "tm-indexer", "audit-log", "notifier")

_log = logging.getLogger(__name__)


def build_handler(name: str, settings: AppSettings, resources: ExitStack) -> Handler:
    """Return the handler of a consumer group.

    Args:
        name: Consumer group name, one of ``GROUPS``.
        settings: Application settings.
        resources: Stack that closes the clients created for the handler.

    Returns:
        The handler.
    """
    kafka = settings.kafka
    if name == "cost-meter":
        return CostMeter(kafka.prices)
    if name == "tm-indexer":
        return MemoryIndexer(EmbeddingClient(kafka.memory, resources.enter_context(httpx.Client())))
    if name == "notifier":
        client = redis.Redis.from_url(settings.infrastructure.redis_url, decode_responses=True)
        resources.callback(client.close)
        return Notifier(kafka.notifier, client, resources.enter_context(httpx.Client()))
    return AuditLog()


def main(argv: list[str] | None = None) -> int:
    """Run one consumer group until SIGTERM or SIGINT.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Run a Kafka consumer group")
    parser.add_argument("group", choices=GROUPS, help="consumer group to run")
    parser.add_argument("--config", type=Path, default=None, help="app.yaml to use")
    args = parser.parse_args(argv)
    try:
        settings = load_app_settings(args.config)
    except AppConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    telemetry = setup_telemetry(settings.telemetry, f"consumer-{args.group}")
    kafka = settings.kafka
    client_id = f"{kafka.client_id}-{args.group}"
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    engine = make_engine(settings.infrastructure.database_url)
    with ExitStack() as resources:
        if telemetry is not None:
            resources.callback(telemetry.shutdown)
        resources.callback(engine.dispose)
        handler = build_handler(args.group, settings, resources)
        consumer = Consumer(
            {
                "bootstrap.servers": kafka.bootstrap_servers,
                "client.id": client_id,
                "group.id": handler.name,
                "enable.auto.commit": False,
                "auto.offset.reset": "earliest",
                "session.timeout.ms": kafka.consumers.session_timeout_ms,
            }
        )
        producer = Producer(
            {
                "bootstrap.servers": kafka.bootstrap_servers,
                "client.id": client_id,
                "acks": "all",
                "enable.idempotence": True,
            }
        )
        _log.info("Consumer %s started on %s", handler.name, ", ".join(handler.topics))
        ConsumerRunner(
            handler, make_session_factory(engine), consumer, producer, kafka.consumers
        ).run(stop)
    return 0
