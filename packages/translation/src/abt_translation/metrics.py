"""OpenTelemetry instruments of model calls and translation replies."""

from opentelemetry import metrics

_meter = metrics.get_meter("abt.translation")

REQUEST_DURATION = _meter.create_histogram(
    "abt.inference.duration", unit="s", description="Duration of chat completion requests"
)
REQUESTS = _meter.create_counter(
    "abt.inference.requests", unit="{request}", description="Chat completion requests by outcome"
)
RATE_LIMITED = _meter.create_counter(
    "abt.inference.rate_limited",
    unit="{response}",
    description="HTTP 429 responses of the model endpoint",
)
TOKENS = _meter.create_counter(
    "abt.inference.tokens", unit="{token}", description="Tokens used, by direction"
)
REPLIES = _meter.create_counter(
    "abt.translation.replies",
    unit="{reply}",
    description="Translation replies by validation outcome",
)
CACHE_LOOKUPS = _meter.create_counter(
    "abt.translation.cache", unit="{item}", description="Translation cache lookups by result"
)
MEMORY_REFERENCES = _meter.create_counter(
    "abt.translation.memory_references",
    unit="{reference}",
    description="Translation memory references sent with batches",
)
