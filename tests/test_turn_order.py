import pytest
from fastapi.testclient import TestClient

from bot.roll20.bridge import ROLL20_ORIGIN, CommandStream, create_app
from bot.roll20.turn_order import create_turn_order_route


class Bot:
    def __init__(self) -> None:
        self.times_closed = 0
        app = create_app(CommandStream(), create_turn_order_route(self.on_closed))
        self.client = TestClient(app, base_url="http://localhost:8765")

    def on_closed(self) -> None:
        self.times_closed += 1

    def report(self, turn_order: str, **headers: str) -> int:
        headers = headers or {"Origin": ROLL20_ORIGIN}
        return self.client.post("/turn-order", content=turn_order, headers=headers).status_code


@pytest.fixture
def bot() -> Bot:
    return Bot()


@pytest.mark.parametrize(
    ("reports", "times_closed"),
    [
        (["closed"], 0),
        (["open"], 0),
        (["open", "closed"], 1),
        (["open", "open", "closed", "closed"], 1),
        (["open", "closed", "open", "closed"], 2),
    ],
)
def test_only_closing_an_open_turn_order_counts(
    bot: Bot, reports: list[str], times_closed: int
) -> None:
    assert [bot.report(report) for report in reports] == [204] * len(reports)
    assert bot.times_closed == times_closed


@pytest.mark.parametrize("text", ["", "shut", "open\nclosed"])
def test_anything_else_is_refused(bot: Bot, text: str) -> None:
    assert bot.report(text) == 422


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"X-No-Origin": "1"}])
def test_only_roll20_can_report(bot: Bot, headers: dict[str, str]) -> None:
    bot.report("open")
    assert bot.report("closed", **headers) == 403
    assert bot.times_closed == 0
