from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from bot.commands import load_commands
from bot.controls import create_controls
from bot.director import Director, DirectorSettings
from bot.haiku import Answer, Situation
from bot.roll20.bridge import ROLL20_ORIGIN, Command, CommandStream, create_app


class NoHaiku:
    async def choose(self, situation: Situation) -> Answer | None:
        raise AssertionError("Haiku must not be asked")


class Bot:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.tabs = 1
        self.director = Director(load_commands(), self.send, NoHaiku(), DirectorSettings())
        app = create_app(CommandStream(), create_controls(self.director))
        self.client = TestClient(app, base_url="http://localhost:8765")

    def send(self, command: Command) -> int:
        if self.tabs:
            self.sent.append(command.text)
        return self.tabs

    def post(self, path: str, text: str = "", **headers: str) -> int:
        return self.client.post(path, content=text, headers=headers).status_code


@pytest.fixture
def bot() -> Bot:
    return Bot()


def test_send_forces_a_command(bot: Bot) -> None:
    bot.director.force("mood tavern", datetime.now(UTC))
    assert bot.post("/send", "mood combat\n") == 200
    assert bot.sent == ["mood tavern", "mood combat"]


@pytest.mark.parametrize("text", ["", "mood a\nmood b", "mood party"])
def test_send_refuses_anything_else(bot: Bot, text: str) -> None:
    assert bot.post("/send", text) == 422
    assert bot.sent == []


def test_send_without_a_tab(bot: Bot) -> None:
    bot.tabs = 0
    assert bot.post("/send", "mood combat") == 503


def test_hear_pause_and_resume(bot: Bot) -> None:
    assert bot.post("/pause") == 200
    assert bot.post("/hear", "Roll initiative!") == 200
    assert bot.sent == []
    assert bot.post("/resume") == 200
    assert bot.post("/hear", "Roll initiative!") == 200
    assert bot.sent == ["initiative"]


@pytest.mark.parametrize("path", ["/send", "/hear", "/pause", "/resume"])
@pytest.mark.parametrize("origin", ["https://evil.example", ROLL20_ORIGIN])
def test_websites_cannot_control_the_bot(bot: Bot, path: str, origin: str) -> None:
    assert bot.post(path, "mood combat", Origin=origin) == 403


def test_other_host_names_are_refused(bot: Bot) -> None:
    assert bot.post("/send", "mood combat", Host="evil.example") == 400
