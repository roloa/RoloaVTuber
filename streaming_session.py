import asyncio

from aiohttp import web

from audio_data import SynthesizedSpeech
from ffmpeg_stream import FFmpegStream
from frame_generator import AnimationMode, FrameGenerator
from subtitle_state import SubtitleState


class StreamingSession:
    def __init__(
        self,
        frame_generator: FrameGenerator,
        ffmpeg_stream: FFmpegStream,
        speech_queue: asyncio.Queue[SynthesizedSpeech] | None = None,
        subtitle_state: SubtitleState | None = None,
    ) -> None:
        self.frame_generator = frame_generator
        self.ffmpeg_stream = ffmpeg_stream
        self.speech_queue = speech_queue or asyncio.Queue()
        self.subtitle_state = subtitle_state or SubtitleState()
        self.animation_mode = AnimationMode.IDLE

    async def run(self, response: web.StreamResponse) -> None:
        await self.ffmpeg_stream.start()
        producer = asyncio.create_task(
            self._produce_frames(),
            name="produce-animation-frames",
        )
        audio_producer = asyncio.create_task(
            self._produce_audio(),
            name="produce-audio",
        )
        consumer = asyncio.create_task(
            self._send_webm(response),
            name="send-webm-stream",
        )
        tasks = {producer, audio_producer, consumer}

        try:
            done, _ = await asyncio.wait(
                tasks,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await self.ffmpeg_stream.stop()

    async def _produce_frames(self) -> None:
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        frame_index = 0
        animation_frame_index = 0
        previous_mode = self.animation_mode

        while True:
            current_mode = self.animation_mode
            if current_mode is not previous_mode:
                animation_frame_index = 0
                previous_mode = current_mode

            frame = self.frame_generator.get_frame(
                animation_frame_index,
                current_mode,
            )
            await self.ffmpeg_stream.write(frame.rgba)
            frame_index += 1
            animation_frame_index += 1

            scheduled_at = started_at + frame_index / self.frame_generator.fps
            delay = scheduled_at - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)

    async def _produce_audio(self) -> None:
        chunk_duration = 0.02
        samples_per_chunk = int(
            self.ffmpeg_stream.audio_sample_rate * chunk_duration
        )
        chunk_size = (
            samples_per_chunk
            * self.ffmpeg_stream.audio_channels
            * self.ffmpeg_stream.audio_sample_width
        )
        silence = bytes(chunk_size)

        loop = asyncio.get_running_loop()
        started_at = loop.time()
        chunk_index = 0
        current_speech: SynthesizedSpeech | None = None
        pcm_offset = 0

        try:
            while True:
                speech_ends_after_chunk = False
                if current_speech is None:
                    try:
                        current_speech = self.speech_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        chunk = silence
                    else:
                        self._validate_speech_format(current_speech)
                        pcm_offset = 0
                        self.subtitle_state.update(current_speech.text)
                        self.animation_mode = AnimationMode.SPEAKING

                if current_speech is not None:
                    pcm_end = pcm_offset + chunk_size
                    chunk = current_speech.pcm[pcm_offset:pcm_end]
                    pcm_offset = pcm_end

                    if len(chunk) < chunk_size:
                        chunk += bytes(chunk_size - len(chunk))

                    speech_ends_after_chunk = (
                        pcm_offset >= len(current_speech.pcm)
                    )

                await self.ffmpeg_stream.write_audio(chunk)
                chunk_index += 1

                scheduled_at = started_at + chunk_index * chunk_duration
                delay = scheduled_at - loop.time()
                if delay > 0:
                    await asyncio.sleep(delay)

                if speech_ends_after_chunk:
                    self.speech_queue.task_done()
                    current_speech = None
                    self.animation_mode = AnimationMode.IDLE
        finally:
            if current_speech is not None:
                self.speech_queue.task_done()
            self.animation_mode = AnimationMode.IDLE

    def _validate_speech_format(self, speech: SynthesizedSpeech) -> None:
        expected = (
            self.ffmpeg_stream.audio_sample_rate,
            self.ffmpeg_stream.audio_channels,
            self.ffmpeg_stream.audio_sample_width,
        )
        actual = (
            speech.sample_rate,
            speech.channels,
            speech.sample_width,
        )
        if actual != expected:
            raise ValueError(
                f"PCM format must be {expected}, got {actual}"
            )

    async def _send_webm(self, response: web.StreamResponse) -> None:
        while chunk := await self.ffmpeg_stream.read():
            await response.write(chunk)
