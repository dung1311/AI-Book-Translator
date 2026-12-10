"""Client for an OpenAI-compatible chat completions API."""

import time
from dataclasses import dataclass
from types import TracebackType

import httpx

from abt_contracts.ir.translation import ProviderSettings
from abt_translation.errors import OutputTruncatedError, ProviderError

_CHAT_PATH = "/chat/completions"
_FINISH_LENGTH = "length"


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


class OpenAICompatibleProvider:
    """Send chat messages to an OpenAI-compatible endpoint."""

    def __init__(self, settings: ProviderSettings) -> None:
        """Create a provider.

        Args:
            settings: Endpoint, model and sampling settings.
        """
        self._settings = settings
        self._http = httpx.Client(timeout=settings.timeout_s)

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
        payload = {
            "model": settings.model,
            "temperature": settings.temperature,
            "reasoning_effort": settings.reasoning_effort,
            "max_tokens": settings.max_output_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        url = settings.base_url.rstrip("/") + _CHAT_PATH
        started = time.monotonic()
        try:
            response = self._http.post(url, json=payload)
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
            raise ProviderError(
                f"Request to {url} failed with HTTP {exc.response.status_code}: "
                f"{exc.response.text[:300]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Request to {url} failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed response from {url}: {exc}") from exc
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
