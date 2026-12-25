from bot.check_setup import check_audio_tools


def test_ffmpeg_opus_and_pycord_work() -> None:
    check_audio_tools()
