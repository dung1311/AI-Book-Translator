"""Redis stream of library change notifications and cloud API token buckets."""

import time

import redis

_EVENT_FIELD = "book"

# Refills the RPM and TPM buckets, then takes the requested amounts when both have
# enough tokens. Returns 0 on success or the milliseconds to wait otherwise.
_TAKE_SCRIPT = """
local now = tonumber(ARGV[1])
local wait = 0
local states = {}
for i = 1, 2 do
  local capacity = tonumber(ARGV[2 * i])
  local amount = tonumber(ARGV[2 * i + 1])
  local state = redis.call('HMGET', KEYS[i], 'tokens', 'updated')
  local tokens = tonumber(state[1]) or capacity
  local updated = tonumber(state[2]) or now
  tokens = math.min(capacity, tokens + (now - updated) * capacity / 60000)
  if tokens < amount then
    wait = math.max(wait, math.ceil((amount - tokens) * 60000 / capacity))
  end
  states[i] = {tokens, amount}
end
for i = 1, 2 do
  local tokens = states[i][1]
  if wait == 0 then tokens = tokens - states[i][2] end
  redis.call('HSET', KEYS[i], 'tokens', tokens, 'updated', now)
  redis.call('PEXPIRE', KEYS[i], 120000)
end
return wait
"""

# Adds the difference between the estimated and the actual tokens back to the TPM
# bucket, capped at its capacity.
_SETTLE_SCRIPT = """
local capacity = tonumber(ARGV[1])
local delta = tonumber(ARGV[2])
local tokens = tonumber(redis.call('HGET', KEYS[1], 'tokens')) or capacity
tokens = math.min(capacity, tokens + delta)
redis.call('HSET', KEYS[1], 'tokens', tokens)
redis.call('PEXPIRE', KEYS[1], 120000)
return 0
"""


class LibraryEvents:
    """Publish library change notifications on a Redis stream."""

    def __init__(self, client: redis.Redis, stream: str, max_len: int) -> None:
        """Create the publisher.

        Args:
            client: Redis client with decoded responses.
            stream: Stream name.
            max_len: Approximate maximum entries kept.
        """
        self._client = client
        self._stream = stream
        self._max_len = max_len

    def publish(self, book_id: str) -> None:
        """Append a change notification for a book."""
        self._client.xadd(
            self._stream, {_EVENT_FIELD: book_id}, maxlen=self._max_len, approximate=True
        )


class TokenBuckets:
    """Requests-per-minute and tokens-per-minute buckets shared through Redis."""

    def __init__(self, client: redis.Redis, name: str, rpm: int, tpm: int) -> None:
        """Create the buckets of one provider.

        Args:
            client: Redis client.
            name: Provider name used in the keys ``rl:<name>:rpm`` and ``rl:<name>:tpm``.
            rpm: Requests allowed per minute.
            tpm: Tokens allowed per minute.
        """
        self._keys = [f"rl:{name}:rpm", f"rl:{name}:tpm"]
        self._rpm = rpm
        self._tpm = tpm
        self._take = client.register_script(_TAKE_SCRIPT)
        self._settle = client.register_script(_SETTLE_SCRIPT)

    def acquire(self, tokens: int) -> float:
        """Take one request and an estimated number of tokens, waiting until available.

        Args:
            tokens: Estimated prompt plus completion tokens, capped at the TPM capacity.

        Returns:
            Seconds spent waiting.
        """
        amount = min(tokens, self._tpm)
        waited = 0.0
        while True:
            now_ms = int(time.time() * 1000)
            wait_ms = int(self._take(self._keys, [now_ms, self._rpm, 1, self._tpm, amount]))
            if wait_ms == 0:
                return waited
            time.sleep(wait_ms / 1000)
            waited += wait_ms / 1000

    def settle(self, estimated: int, actual: int) -> None:
        """Correct the TPM bucket after a request with its actual token use.

        Args:
            estimated: Tokens taken by ``acquire``.
            actual: Tokens reported by the provider.
        """
        delta = min(estimated, self._tpm) - actual
        if delta:
            self._settle([self._keys[1]], [self._tpm, delta])
