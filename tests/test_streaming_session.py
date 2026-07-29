import asyncio
from types import SimpleNamespace

from audio_data import SynthesizedSpeech
from frame_generator import AnimationMode
from streaming_session import StreamingSession
from subtitle_state import SubtitleState


class FakeFrameGenerator:
    frame_size = (1, 1)
    fps = 30

    def get_frame(
        self,
        frame_index: int,
        mode: AnimationMode = AnimationMode.IDLE,
    ) -> SimpleNamespace:
        return SimpleNamespace(rgba=b"\x00\x00\x00\x00")


class FakeFFmpegStream:
    audio_sample_rate = 24000
    audio_channels = 1
    audio_sample_width = 2

    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.audio_chunks: list[bytes] = []
        self.enough_audio = asyncio.Event()

    async def start(self) -> None:
        self.started = True

    async def write(self, rgba: bytes) -> None:
        await asyncio.sleep(0)

    async def write_audio(self, pcm: bytes) -> None:
        self.audio_chunks.append(pcm)
        if len(self.audio_chunks) == 2:
            self.enough_audio.set()

    async def read(self) -> bytes:
        await self.enough_audio.wait()
        return b""

    async def stop(self) -> None:
        self.stopped = True


class FakeResponse:
    async def write(self, chunk: bytes) -> None:
        raise AssertionError("No WebM chunk was expected")


async def test_session_produces_realtime_silent_pcm_and_stops() -> None:
    ffmpeg_stream = FakeFFmpegStream()
    session = StreamingSession(FakeFrameGenerator(), ffmpeg_stream)

    await session.run(FakeResponse())

    assert ffmpeg_stream.started
    assert ffmpeg_stream.stopped
    assert len(ffmpeg_stream.audio_chunks) >= 2
    assert all(chunk == bytes(960) for chunk in ffmpeg_stream.audio_chunks)


async def test_session_sends_queued_speech_then_silence() -> None:
    ffmpeg_stream = FakeFFmpegStream()
    speech_queue = asyncio.Queue()
    speech_queue.put_nowait(
        SynthesizedSpeech(
            text="テスト",
            pcm=b"\x01\x02" * 600,
            sample_rate=24000,
            channels=1,
            sample_width=2,
            speaker_id=60,
        )
    )
    session = StreamingSession(
        FakeFrameGenerator(),
        ffmpeg_stream,
        speech_queue,
    )

    await session.run(FakeResponse())

    assert ffmpeg_stream.audio_chunks[0] == b"\x01\x02" * 480
    assert ffmpeg_stream.audio_chunks[1] == (
        b"\x01\x02" * 120 + bytes(720)
    )
    assert session.animation_mode is AnimationMode.IDLE


async def test_audio_changes_animation_mode_while_pcm_is_playing() -> None:
    ffmpeg_stream = FakeFFmpegStream()
    speech_queue = asyncio.Queue()
    subtitle_state = SubtitleState()
    speech_queue.put_nowait(
        SynthesizedSpeech(
            text="テスト",
            pcm=b"\x01\x02" * 480,
            sample_rate=24000,
            channels=1,
            sample_width=2,
            speaker_id=60,
        )
    )
    session = StreamingSession(
        FakeFrameGenerator(),
        ffmpeg_stream,
        speech_queue,
        subtitle_state,
    )
    producer = asyncio.create_task(session._produce_audio())

    try:
        while not ffmpeg_stream.audio_chunks:
            await asyncio.sleep(0)

        assert session.animation_mode is AnimationMode.SPEAKING
        assert subtitle_state.current().text == "テスト"
        assert subtitle_state.current().revision == 1
        await asyncio.sleep(0.03)
        assert session.animation_mode is AnimationMode.IDLE
        assert subtitle_state.current().text == "テスト"
        assert subtitle_state.current().revision == 1
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
