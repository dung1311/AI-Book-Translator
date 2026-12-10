"""Gauges of consumer group lag and dead letter topic sizes read from the Kafka cluster."""

import logging
from collections.abc import Iterable
from typing import Any

from confluent_kafka import (
    Consumer,
    ConsumerGroupTopicPartitions,
    KafkaException,
    TopicPartition,
)
from confluent_kafka.admin import AdminClient
from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Observation

from abt_contracts.events import DLQ_SUFFIX
from abt_library.settings import KafkaSettings

_INTERNAL_PREFIX = "__"
_GROUP_ID_SUFFIX = "-monitor"

_log = logging.getLogger(__name__)


class KafkaMonitor:
    """Read committed offsets and watermarks to observe lag and DLQ sizes."""

    def __init__(self, settings: KafkaSettings, timeout_s: float) -> None:
        """Create the admin and offset clients.

        Args:
            settings: Kafka settings.
            timeout_s: Timeout of each cluster request in seconds.
        """
        config: dict[str, Any] = {
            "bootstrap.servers": settings.bootstrap_servers,
            "client.id": f"{settings.client_id}{_GROUP_ID_SUFFIX}",
        }
        self._admin = AdminClient(config)
        self._offsets = Consumer(
            {
                **config,
                "group.id": f"{settings.client_id}{_GROUP_ID_SUFFIX}",
                "enable.auto.commit": False,
            }
        )
        self._timeout_s = timeout_s

    def close(self) -> None:
        """Close the offset client."""
        self._offsets.close()

    def _watermarks(self, partition: TopicPartition) -> tuple[int, int]:
        """Return the low and high watermark of a partition."""
        return self._offsets.get_watermark_offsets(partition, timeout=self._timeout_s)

    def lag(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Observe the lag of every consumer group per topic."""
        try:
            listing = self._admin.list_consumer_groups(request_timeout=self._timeout_s).result()
            observations: list[Observation] = []
            for group in listing.valid:
                if group.group_id.endswith(_GROUP_ID_SUFFIX):
                    continue
                futures = self._admin.list_consumer_group_offsets(
                    [ConsumerGroupTopicPartitions(group.group_id)],
                    request_timeout=self._timeout_s,
                )
                committed = futures[group.group_id].result()
                totals: dict[str, int] = {}
                for partition in committed.topic_partitions or []:
                    _low, high = self._watermarks(
                        TopicPartition(partition.topic, partition.partition)
                    )
                    behind = high - partition.offset if partition.offset >= 0 else high
                    totals[partition.topic] = totals.get(partition.topic, 0) + max(behind, 0)
                observations += [
                    Observation(value, {"group": group.group_id, "topic": topic})
                    for topic, value in totals.items()
                ]
        except KafkaException as exc:
            _log.warning("Consumer lag not observed: %s", exc)
            return []
        return observations

    def dead_letters(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Observe the number of retained messages in every dead letter topic."""
        try:
            topics = self._admin.list_topics(timeout=self._timeout_s).topics
            observations: list[Observation] = []
            for name, topic in topics.items():
                if name.startswith(_INTERNAL_PREFIX) or not name.endswith(DLQ_SUFFIX):
                    continue
                size = 0
                for partition_id in topic.partitions:
                    low, high = self._watermarks(TopicPartition(name, partition_id))
                    size += max(high - low, 0)
                observations.append(Observation(size, {"topic": name}))
        except KafkaException as exc:
            _log.warning("Dead letter topics not observed: %s", exc)
            return []
        return observations


def register_kafka_metrics(monitor: KafkaMonitor) -> None:
    """Register the ``abt.kafka.lag`` and ``abt.kafka.dlq.messages`` gauges.

    Args:
        monitor: Cluster monitor read at each metric collection.
    """
    meter = metrics.get_meter("abt.kafka")
    meter.create_observable_gauge(
        "abt.kafka.lag",
        callbacks=[monitor.lag],
        unit="{message}",
        description="Messages not yet committed by a consumer group, per topic",
    )
    meter.create_observable_gauge(
        "abt.kafka.dlq.messages",
        callbacks=[monitor.dead_letters],
        unit="{message}",
        description="Messages retained in a dead letter topic",
    )
