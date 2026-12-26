"""Turns clips into text on the GPU."""

from datetime import timedelta
from threading import Lock

import av
import numpy as np
from faster_whisper import WhisperModel
from numpy.typing import NDArray

from bot.clips import SAMPLE_RATE, Clip, Samples
from bot.cuda import load_cuda_libraries
from bot.speech import Sentence

MODEL = "large-v3-turbo"
COMPUTE_TYPE = "float16"
WHISPER_SAMPLE_RATE = 16_000


class Transcriber:
    """Holds the speech model. Creating it takes a few seconds."""

    def __init__(self) -> None:
        self._lock = Lock()
        load_cuda_libraries()
        self._model = WhisperModel(MODEL, device="cuda", compute_type=COMPUTE_TYPE)
        # The first run is slower because the GPU warms up, so don't leave it to GV's first words.
        warm_up, _ = self._model.transcribe(np.zeros(WHISPER_SAMPLE_RATE, np.float32), "en")
        list(warm_up)

    def transcribe(self, clip: Clip) -> list[Sentence]:
        """Return what was said, in order. Noise without speech gives nothing."""
        # Two people can finish a phrase at the same time.
        with self._lock:
            return self._transcribe(clip)

    def _transcribe(self, clip: Clip) -> list[Sentence]:
        segments, _ = self._model.transcribe(
            to_whisper_audio(clip.samples),
            language="en",
            # Whisper makes up words when it is given only noise.
            vad_filter=True,
        )
        return [
            Sentence(text=text, spoken_at=clip.started_at + timedelta(seconds=segment.start))
            for segment in segments
            if (text := segment.text.strip())
        ]


def to_whisper_audio(samples: Samples) -> NDArray[np.float32]:
    """Convert to the 16 kHz audio that Whisper expects."""
    frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
    frame.sample_rate = SAMPLE_RATE
    resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
    frames = [*resampler.resample(frame), *resampler.resample(None)]
    audio: Samples = np.concatenate([frame.to_ndarray()[0] for frame in frames])
    return audio.astype(np.float32) / np.float32(32768)
