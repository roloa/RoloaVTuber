import asyncio

from aiohttp import web

from ffmpeg_stream import FFmpegStream
from frame_generator import FrameGenerator


class StreamingSession:
    def __init__(
        self,
        frame_generator: FrameGenerator,
        ffmpeg_stream: FFmpegStream,
    ) -> None:
        self.frame_generator = frame_generator
        self.ffmpeg_stream = ffmpeg_stream

    async def run(self, response: web.StreamResponse) -> None:
        await self.ffmpeg_stream.start()
        producer = asyncio.create_task(
            self._produce_frames(),
            name="produce-animation-frames",
        )
        audio_producer = asyncio.create_task(
            self._produce_silent_audio(),
            name="produce-silent-audio",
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

        while True:
            frame = self.frame_generator.get_frame(frame_index)
            await self.ffmpeg_stream.write(frame.rgba)
            frame_index += 1

            scheduled_at = started_at + frame_index / self.frame_generator.fps
            delay = scheduled_at - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)

    async def _produce_silent_audio(self) -> None:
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

        while True:
            await self.ffmpeg_stream.write_audio(silence)
            chunk_index += 1

            scheduled_at = started_at + chunk_index * chunk_duration
            delay = scheduled_at - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)

    async def _send_webm(self, response: web.StreamResponse) -> None:
        while chunk := await self.ffmpeg_stream.read():
            await response.write(chunk)
