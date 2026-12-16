"""The local model client the ideas command talks to.

The endpoint is a configured, OpenAI-compatible chat-completions URL; no
model name is baked in. A missing endpoint or model name refuses the run
before any Article text leaves the machine; an unreachable endpoint fails
with an explanation and leaves previous Idea artifacts in place.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol

from ..settings import Settings


class ModelClient(Protocol):
    """The seam the engine depends on: one completion call, two prompts."""

    def complete(self, system: str, user: str) -> str: ...


class HttpModelClient:
    """A minimal OpenAI-compatible /chat/completions client (stdlib only)."""

    def __init__(self, endpoint: str, model_name: str, timeout: float):
        self._endpoint = endpoint
        self._model_name = model_name
        self._timeout = timeout

    def complete(self, system: str, user: str) -> str:
        url = self._endpoint.rstrip("/") + "/chat/completions"
        payload = {
            "model": self._model_name,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"The configured model endpoint '{self._endpoint}' answered "
                f"HTTP {exc.code}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise RuntimeError(
                f"The configured model endpoint '{self._endpoint}' is unreachable: {reason}"
            ) from exc
        except (TimeoutError, OSError) as exc:
            raise RuntimeError(
                f"The configured model endpoint '{self._endpoint}' did not answer "
                f"within the configured timeout: {exc}"
            ) from exc
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                f"The configured model endpoint '{self._endpoint}' returned a response "
                "without a chat completion."
            ) from exc
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                f"The configured model endpoint '{self._endpoint}' returned an empty completion."
            )
        return content


def build_client(settings: Settings, client_factory=None) -> ModelClient:
    """Validate the model configuration, then build the client.

    ``client_factory`` (tests) overrides how the client is built; it still
    receives the validated endpoint and model name.
    """
    ideas = settings.ideas
    missing = []
    if not ideas.model_endpoint:
        missing.append("ideas.model_endpoint")
    if not ideas.model_name:
        missing.append("ideas.model_name")
    if missing:
        raise RuntimeError(
            "The ideas model is not configured; no Ideas were written. "
            "Configure " + " and ".join(missing) + " in settings.yaml."
        )
    if client_factory is not None:
        return client_factory(ideas.model_endpoint, ideas.model_name)
    return HttpModelClient(
        ideas.model_endpoint, ideas.model_name, ideas.request_timeout_seconds
    )
