import io
import wave

import pytest

from audio_data import SynthesizedSpeech


def create_wav(
    pcm: bytes,
    sample_rate: int = 24000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setframerate(sample_rate)
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.writeframes(pcm)
    return output.getvalue()


def test_synthesized_speech_extracts_pcm_from_wav() -> None:
    speech = SynthesizedSpeech.from_wav(
        text="テスト",
        wav=create_wav(b"\x01\x02\x03\x04"),
        speaker_id=60,
    )

    assert speech.pcm == b"\x01\x02\x03\x04"
    assert speech.sample_rate == 24000
    assert speech.channels == 1
    assert speech.sample_width == 2


def test_synthesized_speech_rejects_wrong_sample_rate() -> None:
    with pytest.raises(ValueError, match="must be 24000 Hz"):
        SynthesizedSpeech.from_wav(
            text="テスト",
            wav=create_wav(b"\x00\x00", sample_rate=48000),
            speaker_id=60,
        )
