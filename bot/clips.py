"""Cuts one person's audio into clips, at the pauses.

Some sources send nothing while the person is silent, as Discord does, so a gap between the
packets' arrival times is a pause. Others never stop sending, so quiet audio is a pause too.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from numpy.typing import NDArray

SAMPLE_RATE = 48_000

PAUSE = timedelta(seconds=0.6)
# Someone who doesn't pause is cut off here, so that the music doesn't lag behind.
LONGEST_CLIP = timedelta(seconds=10)
# Packets can be this late without it meaning anything.
JITTER = timedelta(seconds=0.1)

# Loudness is on the scale of 16-bit audio, where the loudest possible sound is 32768.
SILENCE = 50.0
# Sound below this share of the clip's loudest moment is background noise.
QUIET_SHARE = 0.05
# How many packets to compare when looking for a gap between two words, about 0.2 seconds.
WORD_GAP_PACKETS = 10

Samples = NDArray[np.int16]


@dataclass(frozen=True)
class Packet:
    """About 20 ms of raw audio. Every audio source has to deliver this format.

    `pcm` is 16-bit signed little-endian mono at 48 kHz, without a header.
    """

    pcm: bytes
    arrived_at: datetime


@dataclass(frozen=True)
class Clip:
    """A phrase, as mono audio at 48 kHz. It only ever exists in memory."""

    samples: Samples
    started_at: datetime


class ClipCutter:
    """Collects packets until they make up a clip."""

    def __init__(self) -> None:
        self._start: datetime | None = None
        self._parts: list[Samples] = []
        self._loudness: list[float] = []

    @property
    def is_empty(self) -> bool:
        return self._start is None

    def add(self, packet: Packet) -> Clip | None:
        """Add a packet, and return a clip if that finished one."""
        finished = None
        if self._start is not None:
            gap = packet.arrived_at - (self._start + _duration(self._parts))
            if gap >= PAUSE:
                finished = self.finish()
            elif gap > JITTER:
                self._append(np.zeros(int(gap.total_seconds() * SAMPLE_RATE), np.int16))
        if self._start is None:
            self._start = packet.arrived_at
        self._append(np.frombuffer(packet.pcm, "<i2").astype(np.int16))
        return finished or self._cut()

    def finish(self) -> Clip | None:
        """Return everything collected so far, or nothing if it was silence."""
        return self._take(len(self._parts))

    def _append(self, samples: Samples) -> None:
        self._parts.append(samples)
        self._loudness.append(float(np.sqrt(np.mean(np.square(samples, dtype=np.float64)))))

    def _cut(self) -> Clip | None:
        if self._quiet_ending() >= PAUSE:
            return self.finish()
        if _duration(self._parts) >= LONGEST_CLIP:
            return self._take(self._quietest_moment())
        return None

    def _quiet_ending(self) -> timedelta:
        limit = max(SILENCE, QUIET_SHARE * max(self._loudness))
        quiet = 0
        for loudness in reversed(self._loudness):
            if loudness >= limit:
                break
            quiet += 1
        return _duration(self._parts[len(self._parts) - quiet :])

    def _quietest_moment(self) -> int:
        """Find the likeliest gap between two words in the second half of the clip."""
        half = len(self._loudness) // 2
        window = np.ones(WORD_GAP_PACKETS)
        totals = np.convolve(self._loudness[half:], window, mode="valid")
        return half + int(np.argmin(totals)) + WORD_GAP_PACKETS // 2

    def _take(self, count: int) -> Clip | None:
        """Remove the first parts and return them as a clip, unless they are silence."""
        if self._start is None:
            return None
        parts, self._parts = self._parts[:count], self._parts[count:]
        loudness, self._loudness = self._loudness[:count], self._loudness[count:]
        start = self._start
        self._start = start + _duration(parts) if self._parts else None
        if max(loudness) < SILENCE:
            return None
        return Clip(np.concatenate(parts), start)


async def cut_clips(packets: asyncio.Queue[Packet]) -> AsyncIterator[Clip]:
    """Yield a clip each time the speaker pauses, or has talked for a while."""
    cutter = ClipCutter()
    while True:
        # Without a next packet, only the clock can tell that the speaker paused.
        timeout = None if cutter.is_empty else PAUSE.total_seconds()
        try:
            clip = cutter.add(await asyncio.wait_for(packets.get(), timeout))
        except TimeoutError:
            clip = cutter.finish()
        if clip:
            yield clip


def _duration(parts: list[Samples]) -> timedelta:
    return timedelta(seconds=sum(map(len, parts)) / SAMPLE_RATE)
