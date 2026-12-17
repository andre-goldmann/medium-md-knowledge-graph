"""The Agent clients the ideas command talks to.

The Agent is named on the command (--agent) and must be one of the accepted
values; a missing or unknown name refuses before any Article text is sent.
z.ai is asked through the installed ``pi`` CLI and Grok through the
installed ``agent`` CLI, each as one headless completion: tools off (web
search included), no memory, no kept session, this repo's agent instructions
not loaded, and the ideas prompt as the only system prompt. Article text
goes out as data in a prompt file, and the process stops at the configured
timeout. A missing CLI, a signed-out CLI, a timeout, or an unusable answer
fails with an explanation and leaves previous Idea artifacts in place.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

from ..settings import Settings

#: The Agents the ideas command can ask, keyed by the --agent spelling and
#: valued with the glossary name the Idea report shows.
AGENT_LABELS: dict[str, str] = {
    "zai": "z.ai",
    "grok": "Grok",
}


def accepted_agents() -> str:
    """The accepted --agent values, in a stable order."""
    return ", ".join(sorted(AGENT_LABELS))


def validate_agent(agent: str | None) -> str:
    """Check the Agent named on the command; refuse before any completion.

    Raises ``RuntimeError`` for a missing or unknown value, naming the
    accepted values and saying that no Ideas were written.
    """
    if agent is None or not agent.strip():
        raise RuntimeError(
            f"The ideas run needs an Agent: pass --agent with an accepted value "
            f"({accepted_agents()}). No Ideas were written."
        )
    agent = agent.strip().lower()
    if agent not in AGENT_LABELS:
        raise RuntimeError(
            f"Unknown Agent '{agent}': accepted values are {accepted_agents()}. "
            "No Ideas were written."
        )
    return agent


def agent_label(agent: str) -> str:
    """The glossary name an Idea report shows for the Agent."""
    return AGENT_LABELS[agent]


class ModelClient(Protocol):
    """The seam the ideas run depends on: one completion call, two prompts."""

    def complete(self, system: str, user: str) -> str: ...


class PiClient:
    """z.ai through the ``pi`` CLI: one headless completion, tools off.

    The user payload (Article texts as data) is written to a prompt file so
    no Article text travels on the command line; the file is removed when
    the call ends. ``runner`` stands in for ``subprocess.run`` in tests.
    """

    def __init__(self, *, model: str, timeout: float, runner=None):
        self._model = model
        self._timeout = timeout
        self._runner = runner if runner is not None else subprocess.run

    def complete(self, system: str, user: str) -> str:
        fd, prompt_path = tempfile.mkstemp(prefix="ideas-prompt-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(user)
            command = [
                "pi",
                "--print",
                "--mode", "text",
                "--model", self._model,
                "--thinking", "off",
                "--no-tools",
                "--no-mcp",
                "--no-session",
                "--no-context-files",
                "--no-extensions",
                "--no-skills",
                "--no-prompt-templates",
                "--system-prompt", system,
                "--",
                "@" + prompt_path,
            ]
            try:
                result = self._runner(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self._timeout,
                )
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "The pi CLI was not found; no Ideas were written. "
                    "Install pi and sign in with 'pi auth login'."
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"pi did not answer within {int(self._timeout)} seconds; "
                    "no Ideas were written."
                ) from exc
        finally:
            Path(prompt_path).unlink(missing_ok=True)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[:500]
            raise RuntimeError(
                f"pi exited with code {result.returncode} before completing; "
                "no Ideas were written."
                + (f" The CLI said: {detail}" if detail else "")
                + " If pi is signed out, run 'pi auth login'."
            )
        reply = result.stdout
        if not reply.strip():
            raise RuntimeError("pi returned an empty completion; no Ideas were written.")
        return reply


class GrokClient:
    """Grok through the ``agent`` CLI: one headless single-turn completion.

    No model flag is passed, so the CLI default is used (grok-4.7 with fast
    mode off). Tools are off, including web search; memory is off; the run
    works in a scratch directory so this repo's agent instructions are not
    loaded; the ideas prompt is the only system prompt. The user payload
    (Article texts as data) goes out in a prompt file, not on the command
    line. The single turn leaves a session behind, so the client deletes it
    once the reply is read; a failed deletion is ignored. ``runner`` stands
    in for ``subprocess.run`` in tests.
    """

    def __init__(self, *, timeout: float, runner=None):
        self._timeout = timeout
        self._runner = runner if runner is not None else subprocess.run

    def complete(self, system: str, user: str) -> str:
        scratch_dir = tempfile.mkdtemp(prefix="ideas-grok-cwd-")
        try:
            prompt_path = Path(scratch_dir) / "ideas-prompt.txt"
            prompt_path.write_text(user, encoding="utf-8")
            command = [
                "agent",
                "--output-format", "json",
                "--tools", "",
                "--disable-web-search",
                "--no-memory",
                "--cwd", scratch_dir,
                "--system-prompt", system,
                "--prompt-file", str(prompt_path),
            ]
            try:
                result = self._runner(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self._timeout,
                )
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "The agent CLI was not found; no Ideas were written. "
                    "Install the Grok CLI and sign in with 'agent login'."
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Grok did not answer within {int(self._timeout)} seconds; "
                    "no Ideas were written."
                ) from exc
        finally:
            shutil.rmtree(scratch_dir, ignore_errors=True)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[:500]
            raise RuntimeError(
                f"Grok exited with code {result.returncode} before completing; "
                "no Ideas were written."
                + (f" The CLI said: {detail}" if detail else "")
                + " If Grok is signed out, run 'agent login'."
            )
        try:
            payload = json.loads(result.stdout)
            reply = payload["text"]
            session_id = payload.get("sessionId")
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise RuntimeError(
                "Grok returned an unusable completion; no Ideas were written."
            ) from exc
        if session_id:
            self._delete_session(session_id)
        return reply

    def _delete_session(self, session_id: str) -> None:
        """Delete the session the single turn left behind, best effort."""
        try:
            self._runner(
                ["agent", "sessions", "delete", session_id],
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            pass


def build_client(settings: Settings, *, agent: str, client_factory=None) -> ModelClient:
    """Build the Agent client for one completion.

    ``client_factory`` (tests) overrides how the client is built; it still
    receives the Agent name, so tests can assert which Agent was asked.
    """
    if client_factory is not None:
        return client_factory(agent)
    if agent == "zai":
        return PiClient(
            model=settings.ideas.zai_model,
            timeout=settings.ideas.request_timeout_seconds,
        )
    if agent == "grok":
        return GrokClient(timeout=settings.ideas.request_timeout_seconds)
    raise RuntimeError(
        f"Unknown Agent '{agent}': accepted values are {accepted_agents()}. "
        "No Ideas were written."
    )
