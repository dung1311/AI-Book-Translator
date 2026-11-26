"""Client for an OpenAI-compatible chat completions API with image input."""

import base64

import httpx

from abt_contracts.ir.inspection import VlmSettings
from abt_extraction.errors import TableRecognitionError

_CHAT_PATH = "/chat/completions"
_PNG_DATA_URL_PREFIX = "data:image/png;base64,"


class VlmClient:
    """Send an image with fixed prompts to a vision-language model and return its reply."""

    def __init__(self, settings: VlmSettings) -> None:
        """Create a client.

        Args:
            settings: Endpoint, model, sampling and prompt settings.
        """
        self._settings = settings
        self._http = httpx.Client(timeout=settings.timeout_s)

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._http.close()

    def describe_png(self, png: bytes) -> str:
        """Send a PNG image with the configured prompts and return the reply text.

        Args:
            png: PNG image bytes.

        Returns:
            Content of the first choice's message.

        Raises:
            TableRecognitionError: If the request fails, times out, returns a non-2xx
                status, or the response lacks message content.
        """
        settings = self._settings
        image_url = _PNG_DATA_URL_PREFIX + base64.b64encode(png).decode("ascii")
        payload = {
            "model": settings.model,
            "temperature": settings.temperature,
            "reasoning_effort": settings.reasoning_effort,
            "messages": [
                {"role": "system", "content": settings.system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": settings.user_prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
        }
        url = settings.base_url.rstrip("/") + _CHAT_PATH
        try:
            response = self._http.post(url, json=payload)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except httpx.TimeoutException as exc:
            raise TableRecognitionError(
                f"VLM request to {url} timed out after {settings.timeout_s}s"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise TableRecognitionError(
                f"VLM request to {url} failed with HTTP {exc.response.status_code}: "
                f"{exc.response.text[:300]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise TableRecognitionError(f"VLM request to {url} failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise TableRecognitionError(f"Malformed VLM response from {url}: {exc}") from exc
        if not isinstance(content, str):
            raise TableRecognitionError(f"VLM response from {url} has no text content")
        return content
