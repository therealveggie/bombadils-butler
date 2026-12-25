import asyncio
import socket

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bot.bridge import ROLL20_ORIGIN, Command, CommandStream, create_app, serve

client = TestClient(create_app(CommandStream()), base_url="http://localhost:8765")


def test_command_is_trimmed() -> None:
    assert Command(text=" mood combat\n").text == "mood combat"


@pytest.mark.parametrize("text", ["", "   ", "mood a\nmood b", "mood\u2028combat", "x" * 201])
def test_command_must_be_one_short_line(text: str) -> None:
    with pytest.raises(ValidationError):
        Command(text=text)


def test_stream_reaches_every_tab_until_it_disconnects() -> None:
    async def scenario() -> None:
        stream = CommandStream()
        command = Command(text="mood combat")
        assert stream.send(command) == 0

        tabs = [stream.listen(), stream.listen()]
        waiting = [asyncio.ensure_future(anext(tab)) for tab in tabs]
        await asyncio.sleep(0)
        assert stream.send(command) == 2
        assert await asyncio.gather(*waiting) == [command, command]

        await tabs[0].aclose()  # type: ignore[attr-defined]
        assert stream.send(command) == 1

    asyncio.run(scenario())


def test_bot_command_reaches_the_extension() -> None:
    async def scenario() -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        stream = CommandStream()
        server = asyncio.create_task(serve(stream, port))
        transport = httpx2.AsyncHTTPTransport(retries=5)
        async with (
            httpx2.AsyncClient(
                base_url=f"http://localhost:{port}", transport=transport
            ) as extension,
            extension.stream("GET", "/events", headers={"Origin": ROLL20_ORIGIN}) as response,
        ):
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["access-control-allow-origin"] == ROLL20_ORIGIN
            while stream.send(Command(text="mood combat")) == 0:
                await asyncio.sleep(0.01)
            assert await anext(response.aiter_lines()) == "data: mood combat"
        server.cancel()

    asyncio.run(asyncio.wait_for(scenario(), timeout=15))


def test_send_without_a_tab() -> None:
    assert client.post("/send", content="mood combat").status_code == 503


def test_send_refuses_bad_text() -> None:
    assert client.post("/send", content="mood a\nmood b").status_code == 422


@pytest.mark.parametrize("origin", ["https://evil.example", ROLL20_ORIGIN])
def test_websites_cannot_send(origin: str) -> None:
    response = client.post("/send", content="mood combat", headers={"Origin": origin})
    assert response.status_code == 403


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://evil.example"}])
def test_only_roll20_can_listen(headers: dict[str, str]) -> None:
    assert client.get("/events", headers=headers).status_code == 403


def test_other_host_names_are_refused() -> None:
    response = client.post("/send", content="mood combat", headers={"Host": "evil.example"})
    assert response.status_code == 400
