import json

import pytest
from fastapi.testclient import TestClient

from bot.roll20.bridge import ROLL20_ORIGIN, CommandStream, create_app
from bot.roll20.maps import create_maps_route


class Bot:
    def __init__(self) -> None:
        self.maps: tuple[str, ...] | None = None
        app = create_app(CommandStream(), create_maps_route(self.on_maps))
        self.client = TestClient(app, base_url="http://localhost:8765")

    def on_maps(self, names: tuple[str, ...]) -> None:
        self.maps = names

    def report(self, body: str, origin: str = ROLL20_ORIGIN) -> int:
        return self.client.post("/maps", content=body, headers={"Origin": origin}).status_code


@pytest.fixture
def bot() -> Bot:
    return Bot()


def test_takes_in_the_map_names(bot: Bot) -> None:
    assert bot.report(json.dumps(["Bree", " Old Mine ", "", None])) == 204
    assert bot.maps == ("Bree", "Old Mine")


@pytest.mark.parametrize("body", ["", "Bree", '"Bree"', "[1]"])
def test_anything_else_is_refused(bot: Bot, body: str) -> None:
    assert bot.report(body) == 422
    assert bot.maps is None


def test_only_roll20_can_report(bot: Bot) -> None:
    assert bot.report('["Bree"]', origin="https://evil.example") == 403
    assert bot.maps is None
