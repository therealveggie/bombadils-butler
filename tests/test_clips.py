import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from bot.clips import (
    CHANNELS,
    LONGEST_CLIP,
    PAUSE,
    SAMPLE_RATE,
    Clip,
    ClipCutter,
    Packet,
    cut_clips,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
PACKET = timedelta(milliseconds=20)
SPEECH = 8000
NOISE = 100


def packets(seconds: float, loudness: int = SPEECH, after: float = 0) -> list[Packet]:
    """Make a steady tone that starts `after` seconds from the start."""
    count = round(seconds / PACKET.total_seconds())
    square_wave = np.tile([loudness] * 48 + [-loudness] * 48, 10).astype(np.int16)
    pcm = np.repeat(square_wave, CHANNELS).tobytes()
    return [Packet(pcm, START + timedelta(seconds=after) + i * PACKET) for i in range(count)]


def cut(packets: Iterable[Packet]) -> list[Clip]:
    cutter = ClipCutter()
    clips = [cutter.add(packet) for packet in packets] + [cutter.finish()]
    return [clip for clip in clips if clip]


def seconds(clip: Clip) -> float:
    return len(clip.samples) / SAMPLE_RATE


def test_a_gap_between_packets_is_a_pause() -> None:
    first, second = cut(packets(1) + packets(2, after=1.7))
    assert (seconds(first), first.started_at) == (1, START)
    assert (seconds(second), second.started_at) == (2, START + timedelta(seconds=1.7))


def test_a_short_gap_is_kept_as_silence() -> None:
    [clip] = cut(packets(1) + packets(1, after=1.4))
    assert seconds(clip) == pytest.approx(2.4)


def test_late_packets_add_no_silence() -> None:
    [clip] = cut(packets(1) + packets(1, after=1.05))
    assert seconds(clip) == 2


def test_background_noise_is_a_pause() -> None:
    first, second = cut(packets(1) + packets(1, NOISE, after=1) + packets(1, after=2))
    assert seconds(first) == pytest.approx(1 + PAUSE.total_seconds())
    assert first.started_at < second.started_at < START + timedelta(seconds=2)


def test_silence_gives_no_clips() -> None:
    assert cut(packets(5, loudness=0)) == []


def test_long_speech_is_cut_between_words() -> None:
    clips = cut(packets(7) + packets(0.2, NOISE, after=7) + packets(6, after=7.2))
    assert [seconds(clip) for clip in clips] == pytest.approx([7.1, 6.1], abs=0.03)
    assert clips[1].started_at == clips[0].started_at + timedelta(seconds=seconds(clips[0]))


def test_no_sound_is_lost_when_speech_never_pauses() -> None:
    clips = cut(packets(31))
    assert sum(map(seconds, clips)) == pytest.approx(31)
    assert all(seconds(clip) <= LONGEST_CLIP.total_seconds() for clip in clips)


def test_a_clip_ends_without_waiting_for_the_next_packet() -> None:
    async def scenario() -> Clip:
        queue: asyncio.Queue[Packet] = asyncio.Queue()
        for packet in packets(1):
            queue.put_nowait(packet)
        return await anext(cut_clips(queue))

    assert seconds(asyncio.run(asyncio.wait_for(scenario(), timeout=5))) == 1
