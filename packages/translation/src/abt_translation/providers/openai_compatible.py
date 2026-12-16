"""Client for an OpenAI-compatible chat completions API."""

import time
from dataclasses import dataclass
from types import TracebackType
from typing import Protocol

import httpx

from abt_contracts.ir.translation import ProviderSettings
from abt_translation.errors import OutputTruncatedError, ProviderError, RateLimitedError
from abt_translation.metrics import RATE_LIMITED, REQUEST_DURATION, REQUESTS, TOKENS

_CHAT_PATH = "/chat/completions"
_MODELS_PATH = "/models"
_KEY_PATH = "/key"
_FINISH_LENGTH = "length"
_OUTCOME_OK = "ok"
_OUTCOME_TRUNCATED = "truncated"
_OUTCOME_ERROR = "error"
_OUTCOME_RATE_LIMITED = "rate_limited"
_TOO_MANY_REQUESTS = 429
_RETRY_AFTER = "retry-after"


def _headers(api_key: str | None) -> dict[str, str]:
    """Return the authorization header for an API key, or no headers."""
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def list_models(base_url: str, api_key: str | None, timeout_s: float) -> list[str]:
    """List the model identifiers served by an OpenAI-compatible endpoint.

    Args:
        base_url: API base URL ending before ``/models``.
        api_key: Bearer token, or ``None`` for endpoints without authentication.
        timeout_s: HTTP timeout in seconds.

    Returns:
        Model identifiers in server order.

    Raises:
        ProviderError: If the request fails or the response is malformed.
    """
    url = base_url.rstrip("/") + _MODELS_PATH
    try:
        response = httpx.get(url, headers=_headers(api_key), timeout=timeout_s)
        response.raise_for_status()
        return [str(model["id"]) for model in response.json()["data"]]
    except httpx.HTTPStatusError as exc:
        raise ProviderError(
            f"Request to {url} failed with HTTP {exc.response.status_code}: "
            f"{exc.response.text[:300]}"
        ) from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"Request to {url} failed: {exc}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise ProviderError(f"Malformed response from {url}: {exc}") from exc


def check_key(base_url: str, api_key: str, timeout_s: float) -> None:
    """Check an OpenRouter API key with ``GET /key``, which uses no tokens.

    Args:
        base_url: OpenRouter API base URL, such as ``https://openrouter.ai/api/v1``.
        api_key: Bearer token.
        timeout_s: HTTP timeout in seconds.

    Raises:
        ProviderError: If the request fails or the key is rejected.
    """
    url = base_url.rstrip("/") + _KEY_PATH
    try:
        response = httpx.get(url, headers=_headers(api_key), timeout=timeout_s)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ProviderError(
            f"Request to {url} failed with HTTP {exc.response.status_code}: "
            f"{exc.response.text[:300]}"
        ) from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"Request to {url} failed: {exc}") from exc


@dataclass(frozen=True)
class CompletionResult:
    """Reply of one chat completion.

    Attributes:
        text: Content of the first choice's message.
        tokens_in: Prompt tokens reported by the server.
        tokens_out: Completion tokens reported by the server.
        latency_ms: Wall-clock request time in milliseconds.
        finish_reason: Finish reason reported by the server.
    """

    text: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    finish_reason: str


class RequestLimiter(Protocol):
    """Rate limit applied before each request."""

    def acquire(self, prompt_chars: int, max_output_tokens: int) -> int:
        """Wait until a request may be sent and return the tokens reserved for it."""
        ...

    def settle(self, reserved: int, used: int) -> None:
        """Correct the reservation of a sent request with its actual token use."""
        ...


def _retry_after(response: httpx.Response) -> float | None:
    """Return the ``Retry-After`` delay of a response in seconds, or ``None``.

    Only the delay-seconds form is read; an HTTP date or a missing header gives ``None``.
    """
    value = response.headers.get(_RETRY_AFTER, "").strip()
    try:
        seconds = float(value)
    except ValueError:
        return None
    return seconds if seconds > 0 else None


class OpenAICompatibleProvider:
    """Send chat messages to an OpenAI-compatible endpoint."""

    def __init__(
        self,
        settings: ProviderSettings,
        api_key: str | None = None,
        limiter: RequestLimiter | None = None,
    ) -> None:
        """Create a provider.

        Args:
            settings: Endpoint, model and sampling settings.
            api_key: Bearer token, or ``None`` for endpoints without authentication.
            limiter: Rate limit applied before each request, or ``None`` for none.
        """
        self._settings = settings
        self._limiter = limiter
        self._http = httpx.Client(timeout=settings.timeout_s, headers=_headers(api_key))

    def __enter__(self) -> "OpenAICompatibleProvider":
        """Return the provider for use in a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the HTTP connection pool."""
        self._http.close()

    def complete(self, system: str, user: str) -> CompletionResult:
        """Send a system and a user message and return the reply.

        Args:
            system: System message.
            user: User message.

        Returns:
            Completion result.

        Raises:
            ProviderError: If the request fails, times out, returns a non-2xx status,
                or the response is malformed.
            OutputTruncatedError: If the reply stopped at the output token limit.
        """
        settings = self._settings
        payload: dict[str, object] = {
            "model": settings.model,
            "temperature": settings.temperature,
            "max_tokens": settings.max_output_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if settings.reasoning_effort is not None:
            payload["reasoning_effort"] = settings.reasoning_effort
        url = settings.base_url.rstrip("/") + _CHAT_PATH
        reserved = (
            self._limiter.acquire(len(system) + len(user), settings.max_output_tokens)
            if self._limiter is not None
            else 0
        )
        started = time.monotonic()
        try:
            result = self._post_waiting(url, payload, started, reserved)
        except OutputTruncatedError:
            self._record(started, _OUTCOME_TRUNCATED)
            raise
        except RateLimitedError:
            self._record(started, _OUTCOME_RATE_LIMITED)
            raise
        except ProviderError:
            self._record(started, _OUTCOME_ERROR)
            raise
        self._record(started, _OUTCOME_OK)
        attributes = {"model": settings.model}
        TOKENS.add(result.tokens_in, {**attributes, "direction": "in"})
        TOKENS.add(result.tokens_out, {**attributes, "direction": "out"})
        return result

    def _record(self, started: float, outcome: str) -> None:
        """Record the duration and outcome of one request."""
        attributes = {"model": self._settings.model, "outcome": outcome}
        REQUEST_DURATION.record(time.monotonic() - started, attributes)
        REQUESTS.add(1, attributes)

    def _post_waiting(
        self, url: str, payload: dict[str, object], started: float, reserved: int
    ) -> CompletionResult:
        """Send a request, waiting and sending it again while the endpoint answers 429.

        Each wait follows the ``Retry-After`` header in seconds, or doubles from
        ``rate_limit_backoff_s`` without it, and is cut to the remaining
        ``rate_limit_max_wait_s`` budget.

        Raises:
            RateLimitedError: If the endpoint still answers 429 when the budget is spent.
            ProviderError: If the request fails otherwise or the response is malformed.
            OutputTruncatedError: If the reply stopped at the output token limit.
        """
        settings = self._settings
        waited = 0.0
        backoff = settings.rate_limit_backoff_s
        while True:
            try:
                return self._post(url, payload, started, reserved)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != _TOO_MANY_REQUESTS:
                    raise ProviderError(
                        f"Request to {url} failed with HTTP {exc.response.status_code}: "
                        f"{exc.response.text[:300]}"
                    ) from exc
                RATE_LIMITED.add(1, {"model": settings.model})
                remaining = settings.rate_limit_max_wait_s - waited
                delay = min(_retry_after(exc.response) or backoff, remaining)
                if delay <= 0:
                    raise RateLimitedError(
                        f"{settings.model} at {url} kept answering HTTP 429 (rate limit) "
                        f"for {waited:.0f}s"
                    ) from None
                time.sleep(delay)
                waited += delay
                backoff *= 2

    def _post(
        self, url: str, payload: dict[str, object], started: float, reserved: int
    ) -> CompletionResult:
        """Send a chat completion request, settle the reserved tokens and parse the reply.

        Raises:
            httpx.HTTPStatusError: If the endpoint answers HTTP 429.
            ProviderError: If the request fails or the response is malformed.
            OutputTruncatedError: If the reply stopped at the output token limit.
        """
        settings = self._settings
        try:
            response = self._http.post(url, json=payload)
            if response.status_code == _TOO_MANY_REQUESTS:
                response.raise_for_status()
            response.raise_for_status()
            data = response.json()
            choice = data["choices"][0]
            text = choice["message"]["content"]
            finish_reason = choice["finish_reason"]
            usage = data["usage"]
            tokens_in = int(usage["prompt_tokens"])
            tokens_out = int(usage["completion_tokens"])
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Request to {url} timed out after {settings.timeout_s}s") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == _TOO_MANY_REQUESTS:
                raise
            raise ProviderError(
                f"Request to {url} failed with HTTP {exc.response.status_code}: "
                f"{exc.response.text[:300]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Request to {url} failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed response from {url}: {exc}") from exc
        if self._limiter is not None:
            self._limiter.settle(reserved, tokens_in + tokens_out)
        if not isinstance(text, str) or not isinstance(finish_reason, str):
            raise ProviderError(f"Response from {url} has no text content or finish reason")
        if finish_reason == _FINISH_LENGTH:
            raise OutputTruncatedError(
                f"Reply from {settings.model} reached max_output_tokens "
                f"({settings.max_output_tokens})"
            )
        return CompletionResult(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=round((time.monotonic() - started) * 1000),
            finish_reason=finish_reason,
        )
