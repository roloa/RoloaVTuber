import io
import wave
from dataclasses import dataclass


@dataclass(frozen=True)
class SynthesizedSpeech:
    text: str
    pcm: bytes
    sample_rate: int
    channels: int
    sample_width: int
    speaker_id: int

    @classmethod
    def from_wav(
        cls,
        text: str,
        wav: bytes,
        speaker_id: int,
    ) -> "SynthesizedSpeech":
        with wave.open(io.BytesIO(wav), "rb") as source:
            if source.getcomptype() != "NONE":
                raise ValueError(
                    f"VOICEVOX WAV must contain uncompressed PCM, "
                    f"got {source.getcomptype()}"
                )

            sample_rate = source.getframerate()
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            pcm = source.readframes(source.getnframes())

        if sample_rate != 24000:
            raise ValueError(
                f"VOICEVOX WAV must be 24000 Hz, got {sample_rate} Hz"
            )
        if channels != 1:
            raise ValueError(
                f"VOICEVOX WAV must be mono, got {channels} channels"
            )
        if sample_width != 2:
            raise ValueError(
                f"VOICEVOX WAV must be 16-bit, got {sample_width * 8}-bit"
            )

        return cls(
            text=text,
            pcm=pcm,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
            speaker_id=speaker_id,
        )
