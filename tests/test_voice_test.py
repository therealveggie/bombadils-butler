import wave
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from discord.object import Object
from discord.voice import VoiceData

from bot.voice_test import OneSpeakerSink

SPEAKER = Object(id=1)
SOMEONE_ELSE = Object(id=2)
FRAME = b"\x01\x02\x03\x04" * 960  # 20 ms of 48 kHz stereo


def packet(sequence: int = 0, pcm: bytes = FRAME) -> VoiceData:
    return cast(VoiceData, SimpleNamespace(pcm=pcm, packet=SimpleNamespace(sequence=sequence)))


def test_keeps_only_the_speaker() -> None:
    sink = OneSpeakerSink(SPEAKER.id)
    sink.write(packet(0), SPEAKER)
    sink.write(packet(0, b"\xff" * len(FRAME)), SOMEONE_ELSE)
    sink.write(packet(0, b"\xff" * len(FRAME)), None)
    assert sink.pcm == FRAME
    assert sink.packets == 1


@pytest.mark.parametrize(
    ("sequences", "missing"),
    [
        ([5, 6, 7], 0),
        ([5, 8], 2),
        ([65535, 0, 1], 0),
        ([5, 7, 6, 8], 0),
    ],
    ids=["none", "gap", "counter starts over", "late packet"],
)
def test_counts_missing_packets(sequences: list[int], missing: int) -> None:
    sink = OneSpeakerSink(SPEAKER.id)
    for sequence in sequences:
        sink.write(packet(sequence), SPEAKER)
    assert sink.missing_packets == missing


def test_saves_a_playable_file(tmp_path: Path) -> None:
    sink = OneSpeakerSink(SPEAKER.id)
    for sequence in range(50):
        sink.write(packet(sequence), SPEAKER)
    path = tmp_path / "recordings" / "clip.wav"
    sink.save(path)
    with wave.open(str(path)) as file:
        assert file.getnframes() / file.getframerate() == sink.duration == 1
