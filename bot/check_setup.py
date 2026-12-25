"""Check that this computer can run the bot. Does not connect to Discord.

Run from the repo root:

    uv run python -m bot.check_setup
    uv run python -m bot.check_setup --model small.en --audio some_clip.wav
"""

import argparse
import hashlib
import math
import shutil
import struct
import subprocess
import time
import urllib.request
from importlib.metadata import version
from pathlib import Path

from bot.cuda import load_cuda_libraries

# 11 seconds of John F. Kennedy's 1961 inaugural address, a US government work in the public domain.
CLIP_URL = "https://raw.githubusercontent.com/SYSTRAN/faster-whisper/v1.2.1/tests/data/jfk.flac"
CLIP_SHA256 = "63a4b1e4c1dc655ac70961ffbf518acd249df237e5a0152faae9a4a836949715"
CLIP_PATH = Path.home() / ".cache" / "bombadils-butler" / "jfk.flac"


def get_clip() -> Path:
    if not CLIP_PATH.exists():
        with urllib.request.urlopen(CLIP_URL, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != CLIP_SHA256:
            raise RuntimeError("The test clip is not the expected file.")
        CLIP_PATH.parent.mkdir(parents=True, exist_ok=True)
        CLIP_PATH.write_bytes(data)
    return CLIP_PATH


def gpu_memory_mib() -> int:
    """Memory in use on the whole GPU, including Windows and other apps."""
    smi = shutil.which("nvidia-smi") or "/usr/lib/wsl/lib/nvidia-smi"
    command = [smi, "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    return int(subprocess.check_output(command, text=True).splitlines()[0])


def check_audio_tools() -> None:
    ffmpeg = subprocess.check_output(["ffmpeg", "-version"], text=True).split()[2]
    print(f"FFmpeg {ffmpeg}")

    import davey
    from discord import opus

    # A 20 ms, 440 Hz stereo tone at 48 kHz, which is the format Discord uses.
    samples = [int(8000 * math.sin(2 * math.pi * 440 * n / 48000)) for n in range(960)]
    pcm = struct.pack("<1920h", *(s for s in samples for _ in range(2)))
    encoded = opus.Encoder().encode(pcm, 960)
    decoded = opus.Decoder().decode(encoded)
    if len(decoded) != len(pcm):
        raise RuntimeError("Opus did not decode a full frame.")
    print(f"Opus works ({len(pcm)} bytes of audio became {len(encoded)})")
    print(
        f"Pycord {version('py-cord')}, davey {version('davey')}, "
        f"DAVE protocol {davey.DAVE_PROTOCOL_VERSION}"
    )


def check_transcription(model_name: str, compute_type: str, audio: Path) -> None:
    load_cuda_libraries()
    from faster_whisper import WhisperModel

    before = gpu_memory_mib()
    start = time.perf_counter()
    model = WhisperModel(model_name, device="cuda", compute_type=compute_type)
    print(f"\nModel {model_name} ({compute_type}) ready in {time.perf_counter() - start:.1f} s")

    peak = before
    # The first run is slower because the GPU warms up.
    for run in range(1, 5):
        start = time.perf_counter()
        segments, info = model.transcribe(str(audio), language="en", beam_size=5)
        text = " ".join(segment.text.strip() for segment in segments)
        seconds = time.perf_counter() - start
        peak = max(peak, gpu_memory_mib())
        print(
            f"Run {run}: {info.duration:.1f} s of audio in {seconds:.2f} s "
            f"({info.duration / seconds:.0f}x real time)"
        )
    print(f"GPU memory: {before} MiB before, {peak} MiB with the model (+{peak - before})")
    print(f"Text: {text}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="large-v3-turbo")
    parser.add_argument("--compute-type", default="float16")
    parser.add_argument("--audio", type=Path, help="your own clip instead of the test clip")
    args = parser.parse_args()

    check_audio_tools()
    check_transcription(args.model, args.compute_type, args.audio or get_clip())


if __name__ == "__main__":
    main()
