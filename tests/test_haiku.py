import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from bot.commands import load_commands
from bot.haiku import Answer, Haiku, SentCommand, Situation
from bot.speech import Sentence

NOW = datetime(2026, 1, 1, tzinfo=UTC)
SITUATION = Situation(
    now=NOW,
    setting="goblin fight in a cave",
    music="initiative",
    sent=(SentCommand(text="map bree", sent_at=NOW - timedelta(seconds=40)),),
    speech=(Sentence(text="The last goblin falls.", spoken_at=NOW - timedelta(seconds=12)),),
)


class FakeClaude:
    """Answers the real client's requests in place of the Claude API."""

    def __init__(self, text: str, stop_reason: str = "end_turn", status: int = 200) -> None:
        self.text, self.stop_reason, self.status = text, stop_reason, status
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            error = {"type": "error", "error": {"type": "api_error", "message": "Sorry"}}
            return httpx2.Response(self.status, json=error)
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "x"},
                    {"type": "text", "text": self.text},
                ],
                "stop_reason": self.stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 1000, "output_tokens": 100},
            },
        )


def ask(claude: FakeClaude) -> tuple[Answer | None, Haiku]:
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(claude))
    client = anthropic.AsyncAnthropic(api_key="test", http_client=http)
    haiku = Haiku(load_commands(), client)
    return asyncio.run(haiku.choose(SITUATION)), haiku


@pytest.mark.parametrize("commands", [["map bree", "mood tavern"], []])
def test_reads_the_answer(commands: list[str]) -> None:
    reply = {"setting": "an inn", "fighting": False, "commands": commands}
    answer, haiku = ask(FakeClaude(json.dumps(reply)))
    assert answer == Answer(setting="an inn", fighting=False, commands=commands)
    assert haiku.usage.calls == 1
    assert haiku.usage.dollars == pytest.approx(0.00015)


def test_haiku_gets_the_commands_and_the_speech() -> None:
    claude = FakeClaude('{"setting": "", "commands": []}')
    ask(claude)
    [request] = claude.requests
    assert request["model"] == "claude-haiku-5-5"
    for text, guidance in load_commands().complete():
        assert f"- {text}: {guidance.does}" in request["system"]
    prompt = request["messages"][0]["content"]
    assert "Setting so far: goblin fight in a cave" in prompt
    assert "Music set by: initiative" in prompt
    assert "[40 s ago] map bree" in prompt
    assert "[12 s ago] The last goblin falls." in prompt


@pytest.mark.parametrize(
    "claude",
    [
        FakeClaude("", status=400),
        FakeClaude("", status=401),
        FakeClaude('{"comm', stop_reason="max_tokens"),
        FakeClaude("", stop_reason="refusal"),
        FakeClaude('{"setting": "", "commands": 5}'),
    ],
    ids=["bad request", "not signed in", "cut off", "refused", "wrong shape"],
)
def test_failure_means_no_change(claude: FakeClaude) -> None:
    assert ask(claude)[0] is None


def test_unreachable_claude_means_no_change() -> None:
    def offline(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("offline")

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(offline))
    client = anthropic.AsyncAnthropic(api_key="test", http_client=http)
    assert asyncio.run(Haiku(load_commands(), client).choose(SITUATION)) is None


def test_missing_sign_in_means_no_change(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in [name for name in os.environ if name.startswith("ANTHROPIC_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    haiku = Haiku(load_commands(), anthropic.AsyncAnthropic())
    assert asyncio.run(haiku.choose(SITUATION)) is None
