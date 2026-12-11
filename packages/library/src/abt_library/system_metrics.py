"""Gauges of the GPU and the Redis server."""

import logging
from collections.abc import Iterable

import pynvml
import redis
from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Observation

_BYTES_PER_MIB = 1024 * 1024
_REDIS_FIELDS = {
    "used_memory": "memory_bytes",
    "connected_clients": "clients",
    "keyspace_hits": "keyspace_hits",
    "keyspace_misses": "keyspace_misses",
    "instantaneous_ops_per_sec": "ops_per_second",
}

_log = logging.getLogger(__name__)


class GpuMonitor:
    """Read utilization and memory of every NVIDIA GPU through NVML."""

    def __init__(self) -> None:
        """Initialize NVML.

        Raises:
            pynvml.NVMLError: If no NVIDIA driver is reachable.
        """
        pynvml.nvmlInit()
        self._handles = [
            (index, pynvml.nvmlDeviceGetHandleByIndex(index))
            for index in range(pynvml.nvmlDeviceGetCount())
        ]

    def close(self) -> None:
        """Release NVML."""
        pynvml.nvmlShutdown()

    def utilization(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Observe the GPU and memory controller utilization in percent."""
        observations: list[Observation] = []
        for index, handle in self._handles:
            rates = pynvml.nvmlDeviceGetUtilizationRates(handle)
            observations.append(Observation(float(rates.gpu), {"gpu": str(index), "unit": "core"}))
            observations.append(
                Observation(float(rates.memory), {"gpu": str(index), "unit": "memory"})
            )
        return observations

    def memory(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Observe used and total GPU memory in MiB."""
        observations: list[Observation] = []
        for index, handle in self._handles:
            info = pynvml.nvmlDeviceGetMemoryInfo(handle)
            observations.append(
                Observation(int(info.used) / _BYTES_PER_MIB, {"gpu": str(index), "kind": "used"})
            )
            observations.append(
                Observation(int(info.total) / _BYTES_PER_MIB, {"gpu": str(index), "kind": "total"})
            )
        return observations


def register_gpu_metrics(monitor: GpuMonitor) -> None:
    """Register the ``abt.gpu.utilization`` and ``abt.gpu.memory`` gauges.

    Args:
        monitor: GPU monitor read at each metric collection.
    """
    meter = metrics.get_meter("abt.system")
    meter.create_observable_gauge(
        "abt.gpu.utilization", callbacks=[monitor.utilization], unit="%", description="GPU load"
    )
    meter.create_observable_gauge(
        "abt.gpu.memory", callbacks=[monitor.memory], unit="MiBy", description="GPU memory"
    )


def register_redis_metrics(client: redis.Redis) -> None:
    """Register the ``abt.redis`` gauge with memory, clients, keyspace hits and misses.

    Args:
        client: Redis client queried with ``INFO`` at each metric collection.
    """

    def observe(_options: CallbackOptions) -> Iterable[Observation]:
        try:
            info = client.info()
        except redis.RedisError as exc:
            _log.warning("Redis metrics not observed: %s", exc)
            return []
        return [
            Observation(float(info[field]), {"measure": measure})
            for field, measure in _REDIS_FIELDS.items()
            if field in info
        ]

    metrics.get_meter("abt.system").create_observable_gauge(
        "abt.redis", callbacks=[observe], description="Redis server statistics by measure"
    )
