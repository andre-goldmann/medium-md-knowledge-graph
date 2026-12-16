"""The Agents on the ideas command: z.ai through pi, Grok through agent.

--agent is required and must be an accepted value (zai or grok); the refusal
happens before any Article text is sent and leaves previous artifacts in
place, and a graph that is not current keeps refusing with the currency
error even when --agent is also missing or unknown. z.ai is asked through
the pi CLI and Grok through the agent CLI, each as one headless completion
with tools off (web search included), no memory, no kept session, this
repo's agent instructions not loaded, and the ideas prompt as the only
system prompt; the Article text goes out as data in a prompt file. Grok's
single turn leaves a session behind, so its client deletes that session
once the reply is read. Tests fake the completion: neither pi nor agent is
started.
"""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from knowledge.ideas.client import (
    GrokClient,
    PiClient,
    accepted_agents,
    agent_label,
    validate_agent,
)
from knowledge.settings import IdeasSettings

from corpus_constants import ARTICLE_A


class FakeRunner:
    """Stands in for subprocess.run: records the command and the timeout,
    reads the prompt file before the client unlinks it, returns a canned
    result or raises."""

    def __init__(self, *, returncode: int = 0, stdout: str = "", stderr: str = "", error=None):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.commands: list[list[str]] = []
        self.timeouts: list[float | None] = []
        self.prompt_path: str | None = None
        self.prompt_content: str | None = None

    def __call__(self, command, capture_output=True, text=True, encoding=None, errors=None, timeout=None):
        self.commands.append(list(command))
        self.timeouts.append(timeout)
        if self.error is not None:
            raise self.error
        self.prompt_path = command[-1][1:]  # the last argument is "@<path>"
        self.prompt_content = Path(self.prompt_path).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def _client(runner, **kw) -> PiClient:
    return PiClient(model=kw.pop("model", "glm-5.4"), timeout=kw.pop("timeout", 600), runner=runner, **kw)


def test_pi_is_asked_as_one_headless_completion():
    runner = FakeRunner(stdout="a reply")
    reply = _client(runner).complete("THE IDEAS PROMPT", '{"articles": []}')

    assert reply == "a reply"
    assert len(runner.commands) == 1  # one completion, not a session
    command = runner.commands[0]
    assert command[0] == "pi"
    assert "--print" in command
    assert "--model" in command and command[command.index("--model") + 1] == "glm-5.4"
    assert "--thinking" in command and command[command.index("--thinking") + 1] == "off"
    for flag in (
        "--no-tools",
        "--no-mcp",
        "--no-session",
        "--no-context-files",
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
    ):
        assert flag in command
    assert (
        "--system-prompt" in command
        and command[command.index("--system-prompt") + 1] == "THE IDEAS PROMPT"
    )
    assert runner.timeouts[0] == 600  # the existing timeout stops the process


def test_article_text_goes_out_as_data_in_a_prompt_file():
    runner = FakeRunner(stdout="a reply")
    user = json.dumps({"articles": [{"path": "a.md", "text": "secret article body"}]})
    _client(runner).complete("SYSTEM", user)

    assert runner.prompt_content == user  # the payload travels as the file's data
    command = runner.commands[0]
    assert command[-2:] == ["--", "@" + runner.prompt_path]
    assert "secret article body" not in " ".join(command)  # never on the command line
    assert not Path(runner.prompt_path).exists()  # the file is cleaned up afterwards


def test_missing_pi_binary_refuses_without_writing():
    runner = FakeRunner(error=FileNotFoundError("pi"))
    with pytest.raises(RuntimeError) as excinfo:
        _client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "pi" in message
    assert "no Ideas were written" in message


def test_signed_out_cli_refuses_without_writing():
    runner = FakeRunner(returncode=1, stderr="Error: not signed in")
    with pytest.raises(RuntimeError) as excinfo:
        _client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "not signed in" in message
    assert "no Ideas were written" in message


def test_timeout_refuses_without_writing():
    runner = FakeRunner(error=subprocess.TimeoutExpired(cmd="pi", timeout=600))
    with pytest.raises(RuntimeError) as excinfo:
        _client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "600 seconds" in message
    assert "no Ideas were written" in message


def test_empty_completion_refuses_without_writing():
    runner = FakeRunner(returncode=0, stdout="   \n")
    with pytest.raises(RuntimeError) as excinfo:
        _client(runner).complete("SYSTEM", "USER")
    assert "empty completion" in str(excinfo.value)


def test_missing_agent_refuses_and_names_the_accepted_value():
    with pytest.raises(RuntimeError) as excinfo:
        validate_agent("")
    message = str(excinfo.value)
    assert "zai" in message
    assert "No Ideas were written" in message


def test_unknown_agent_refuses_and_names_the_accepted_values():
    with pytest.raises(RuntimeError) as excinfo:
        validate_agent("ollama")
    message = str(excinfo.value)
    assert "Unknown Agent 'ollama'" in message
    assert "zai" in message and "grok" in message
    assert "No Ideas were written" in message


def test_accepted_values_and_glossary_names():
    assert accepted_agents() == "grok, zai"
    assert validate_agent(" zai ") == "zai"
    assert validate_agent("GROK") == "grok"
    assert agent_label("zai") == "z.ai"
    assert agent_label("grok") == "Grok"


def test_currency_error_wins_over_the_agent_refusal(populated, article_snapshot, capsys):
    """A graph that is not current refuses with the currency error even when
    --agent is also unknown; no Agent is asked either way."""
    settings = populated

    (settings.paths.articles_dir / ARTICLE_A).write_text(
        (settings.paths.articles_dir / ARTICLE_A).read_text(encoding="utf-8")
        + "\nEdited after the graph run.\n",
        encoding="utf-8",
    )

    from knowledge.ideas.run import run_ideas

    class _NoAsk:
        def complete(self, system, user):
            raise AssertionError("no Agent was asked")

    with pytest.raises(RuntimeError) as excinfo:
        run_ideas(settings, agent="grok", client_factory=lambda agent: _NoAsk())
    assert "not current" in str(excinfo.value)
    assert "Unknown Agent" not in str(excinfo.value)


def test_leftover_endpoint_keys_in_an_old_config_are_ignored(
    populated, make_custom_settings, monkeypatch, tmp_path
):
    """An old config with ideas.model_endpoint / ideas.model_name still runs:
    the keys are ignored and z.ai goes out through pi with the default id."""
    settings = make_custom_settings(
        ideas=IdeasSettings(output_dir=make_custom_settings().paths.articles_dir.parent / "out")
    )
    from conftest import write_config_file
    from knowledge.ideas import client as client_module
    from knowledge import cli

    config = write_config_file(settings)
    payload = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    payload["ideas"]["model_endpoint"] = "http://localhost:11434/v1"
    payload["ideas"]["model_name"] = "llama3"
    old_config = tmp_path / "old-settings.yaml"
    old_config.write_text(yaml.safe_dump(payload), encoding="utf-8")

    captured = {}

    class _FakePi:
        def __init__(self, *, model, timeout):
            captured["model"] = model

        def complete(self, system, user):
            return json.dumps({"ideas": [], "briefs": []})

    monkeypatch.setattr(client_module, "PiClient", _FakePi)

    assert cli.main(["--config", str(old_config), "ideas", "--agent", "zai"]) == 0
    assert captured["model"] == "glm-5.4"  # the z.ai model id default


def test_ideas_command_help_describes_the_agent(capsys):
    from knowledge import cli

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["ideas", "--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--agent" in out
    assert "Agent to ask for Ideas" in out
    assert "zai" in out and "grok" in out


def test_settings_default_zai_model():
    assert IdeasSettings().zai_model == "glm-5.4"


class GrokFakeRunner:
    """Stands in for subprocess.run for GrokClient: records every command,
    reads the prompt file named by --prompt-file before the client removes
    it, answers the ask with a canned JSON envelope, and handles the
    follow-up session delete."""

    def __init__(self, *, returncode: int = 0, stdout: str = "", stderr: str = "",
                 error=None, delete_fails: bool = False):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.delete_fails = delete_fails
        self.commands: list[list[str]] = []
        self.timeouts: list[float | None] = []
        self.prompt_path: str | None = None
        self.prompt_content: str | None = None
        self.deleted: list[str] = []

    def __call__(self, command, **kwargs):
        command = list(command)
        self.commands.append(command)
        self.timeouts.append(kwargs.get("timeout"))
        if self.error is not None:
            raise self.error
        if command[1:3] == ["sessions", "delete"]:
            self.deleted.append(command[3])
            code = 1 if self.delete_fails else 0
            return subprocess.CompletedProcess(command, code, "", "boom" if code else "")
        idx = command.index("--prompt-file")
        self.prompt_path = command[idx + 1]
        self.prompt_content = Path(self.prompt_path).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def _grok_reply(text: str = "a reply", session: str = "session-1") -> str:
    return json.dumps({"text": text, "sessionId": session})


def _grok_client(runner, **kw) -> GrokClient:
    return GrokClient(timeout=kw.pop("timeout", 600), runner=runner, **kw)


def test_grok_is_asked_as_one_headless_completion():
    runner = GrokFakeRunner(stdout=_grok_reply())
    reply = _grok_client(runner).complete("THE IDEAS PROMPT", '{"articles": []}')

    assert reply == "a reply"
    command = runner.commands[0]
    assert command[0] == "agent"
    assert "--output-format" in command and command[command.index("--output-format") + 1] == "json"
    assert "--tools" in command and command[command.index("--tools") + 1] == ""
    assert "--disable-web-search" in command
    assert "--no-memory" in command
    # No model flag: the CLI default (grok-4.7, fast mode off) is used.
    assert "--model" not in command
    assert (
        "--system-prompt" in command
        and command[command.index("--system-prompt") + 1] == "THE IDEAS PROMPT"
    )
    assert "--prompt-file" in command
    # The ask runs in a scratch directory, not this repo.
    cwd = command[command.index("--cwd") + 1]
    assert cwd != str(Path.cwd())
    assert runner.timeouts[0] == 600  # the existing timeout stops the process


def test_grok_article_text_goes_out_as_data_in_a_prompt_file():
    runner = GrokFakeRunner(stdout=_grok_reply())
    user = json.dumps({"articles": [{"path": "a.md", "text": "secret article body"}]})
    _grok_client(runner).complete("SYSTEM", user)

    command = runner.commands[0]
    assert runner.prompt_content == user  # the payload travels as the file's data
    assert "secret article body" not in " ".join(command)  # never on the command line
    # The prompt file lives inside the scratch cwd; both are cleaned up.
    cwd = command[command.index("--cwd") + 1]
    assert runner.prompt_path.startswith(cwd)
    assert not Path(cwd).exists()


def test_grok_session_is_deleted_once_the_reply_is_read():
    runner = GrokFakeRunner(stdout=_grok_reply(text="ok", session="session-9"))
    reply = _grok_client(runner).complete("SYSTEM", "USER")

    assert reply == "ok"
    assert len(runner.commands) == 2  # the ask, then the delete; no other session
    assert runner.commands[1] == ["agent", "sessions", "delete", "session-9"]
    assert runner.deleted == ["session-9"]


def test_grok_session_delete_failure_is_ignored():
    """A failed session delete does not fail the run: the Ideas reply is
    already in hand."""
    runner = GrokFakeRunner(stdout=_grok_reply(), delete_fails=True)
    reply = _grok_client(runner).complete("SYSTEM", "USER")
    assert reply == "a reply"


def test_missing_grok_binary_refuses_without_writing():
    runner = GrokFakeRunner(error=FileNotFoundError("agent"))
    with pytest.raises(RuntimeError) as excinfo:
        _grok_client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "agent CLI was not found" in message
    assert "agent login" in message
    assert "no Ideas were written" in message


def test_grok_signed_out_refuses_without_writing():
    runner = GrokFakeRunner(returncode=1, stderr="Error: not signed in")
    with pytest.raises(RuntimeError) as excinfo:
        _grok_client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "Grok exited with code 1" in message
    assert "not signed in" in message
    assert "agent login" in message
    assert "no Ideas were written" in message


def test_grok_timeout_refuses_without_writing():
    runner = GrokFakeRunner(error=subprocess.TimeoutExpired(cmd="agent", timeout=600))
    with pytest.raises(RuntimeError) as excinfo:
        _grok_client(runner).complete("SYSTEM", "USER")
    message = str(excinfo.value)
    assert "600 seconds" in message
    assert "no Ideas were written" in message


def test_grok_unusable_completion_refuses_without_writing():
    for stdout in ("not json at all", json.dumps({"no_text": "here"})):
        runner = GrokFakeRunner(stdout=stdout)
        with pytest.raises(RuntimeError) as excinfo:
            _grok_client(runner).complete("SYSTEM", "USER")
        assert "unusable completion" in str(excinfo.value)


def test_build_client_asks_grok_through_the_grok_client(populated):
    """build_client routes --agent grok to the Grok client and zai to the pi
    client; the test factory still receives the Agent name."""
    from knowledge.ideas.client import build_client

    settings = populated
    grok = build_client(settings, agent="grok")
    assert isinstance(grok, GrokClient)
    assert grok._timeout == settings.ideas.request_timeout_seconds

    seen: list[str] = []

    def _factory(agent):
        seen.append(agent)
        return object()

    build_client(settings, agent="grok", client_factory=_factory)
    assert seen == ["grok"]  # the factory received the Agent name


def test_grok_run_publishes_and_names_the_agent_on_the_report(
    populated, monkeypatch, capsys
):
    """--agent grok on a current graph asks Grok; the report shows
    'Agent: Grok' once, directly under the title."""
    from conftest import write_config_file
    from knowledge.ideas import client as client_module, artifacts
    from knowledge import cli

    settings = populated
    config = write_config_file(settings)

    captured = {}

    class _FakeGrok:
        def __init__(self, *, timeout):
            captured["timeout"] = timeout

        def complete(self, system, user):
            return json.dumps({"ideas": [], "briefs": []})

    monkeypatch.setattr(client_module, "GrokClient", _FakeGrok)

    assert cli.main(["--config", str(config), "ideas", "--agent", "grok"]) == 0
    assert captured["timeout"] == settings.ideas.request_timeout_seconds
    report = settings.ideas.output_dir / artifacts.REPORT_NAME
    text = report.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "# Idea Report"
    assert text.splitlines()[1] == "Agent: Grok"
    assert text.count("Agent: Grok") == 1
