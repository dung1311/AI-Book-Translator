"""Measurement of the request concurrency an endpoint serves fastest."""

import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from abt_contracts.ir.translation import ProviderSettings
from abt_library.settings import ProbeSettings
from abt_translation.errors import ProviderError
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider


@dataclass(frozen=True)
class ProbeLevel:
    """Measurement of one concurrency level.

    Attributes:
        concurrency: Requests sent at the same time.
        requests: Requests sent.
        errors: Requests that failed, including HTTP 429 answers.
        seconds: Wall time of the level.
        tokens_per_s: Completion tokens per second over the level.
        latency_p50_s: Median latency of the successful requests.
        error: Message of the first failed request, empty when none failed.
    """

    concurrency: int
    requests: int
    errors: int
    seconds: float
    tokens_per_s: float
    latency_p50_s: float
    error: str


@dataclass(frozen=True)
class ProbeResult:
    """Measured levels and the suggested concurrency.

    Attributes:
        levels: Levels in increasing concurrency.
        suggested: Lowest error-free concurrency within ``min_gain`` of the best
            throughput, or ``None`` when every level failed.
    """

    levels: list[ProbeLevel]
    suggested: int | None


class ConcurrencyProbe:
    """Send the same translation request at increasing concurrency levels."""

    def __init__(self, settings: ProbeSettings) -> None:
        """Create the probe.

        Args:
            settings: Probe settings.
        """
        self._settings = settings

    def run(self, provider: ProviderSettings, api_key: str | None, max_level: int) -> ProbeResult:
        """Measure throughput level by level.

        One unmeasured request first loads the model. Stops after a level with errors,
        or when a level adds less than ``min_gain`` throughput over the best level so
        far.

        Args:
            provider: Endpoint and model; requests are not retried on HTTP 429.
            api_key: Bearer token, or ``None``.
            max_level: Highest concurrency measured.

        Returns:
            Measured levels and the suggested concurrency.

        Raises:
            ProviderError: If the warm-up request fails.
        """
        settings = self._settings
        provider = provider.model_copy(
            update={"max_output_tokens": settings.max_output_tokens, "rate_limit_max_wait_s": 0.0}
        )
        levels: list[ProbeLevel] = []
        with OpenAICompatibleProvider(provider, api_key) as client:
            client.complete(settings.system, settings.user)
            for level in (value for value in settings.levels if value <= max_level):
                measured = self._level(client, level)
                levels.append(measured)
                best = max(item.tokens_per_s for item in levels[:-1]) if len(levels) > 1 else 0.0
                if measured.errors or (
                    best and measured.tokens_per_s < best * (1 + settings.min_gain)
                ):
                    break
        return ProbeResult(levels=levels, suggested=self._suggest(levels))

    def _level(self, client: OpenAICompatibleProvider, level: int) -> ProbeLevel:
        """Send ``max(min_requests, requests_per_level * level)`` requests, ``level`` at a time."""
        settings = self._settings
        count = max(settings.min_requests, settings.requests_per_level * level)

        def send(_index: int) -> tuple[float, int, str]:
            started = time.monotonic()
            try:
                result = client.complete(settings.system, settings.user)
            except ProviderError as exc:
                return time.monotonic() - started, -1, str(exc)
            return time.monotonic() - started, result.tokens_out, ""

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=level) as pool:
            outcomes = list(pool.map(send, range(count)))
        seconds = time.monotonic() - started
        succeeded = [(latency, tokens) for latency, tokens, _error in outcomes if tokens >= 0]
        errors = [error for _latency, tokens, error in outcomes if tokens < 0]
        return ProbeLevel(
            concurrency=level,
            requests=count,
            errors=len(errors),
            seconds=round(seconds, 1),
            tokens_per_s=round(sum(tokens for _latency, tokens in succeeded) / seconds, 1),
            latency_p50_s=round(statistics.median(latency for latency, _ in succeeded), 1)
            if succeeded
            else 0.0,
            error=errors[0] if errors else "",
        )

    def _suggest(self, levels: list[ProbeLevel]) -> int | None:
        """Return the lowest error-free level within ``min_gain`` of the best throughput."""
        clean = [level for level in levels if not level.errors]
        if not clean:
            return None
        best = max(level.tokens_per_s for level in clean)
        threshold = best / (1 + self._settings.min_gain)
        return min(level.concurrency for level in clean if level.tokens_per_s >= threshold)
