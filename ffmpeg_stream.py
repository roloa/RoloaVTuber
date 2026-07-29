import asyncio
import os
from pathlib import Path
from typing import BinaryIO


class FFmpegStream:
    def __init__(
        self,
        frame_size: tuple[int, int],
        fps: int,
        log_path: Path,
        audio_sample_rate: int = 24000,
        audio_channels: int = 1,
    ) -> None:
        self.frame_size = frame_size
        self.fps = fps
        self.log_path = log_path
        self.audio_sample_rate = audio_sample_rate
        self.audio_channels = audio_channels
        self.audio_sample_width = 2
        self.expected_frame_bytes = frame_size[0] * frame_size[1] * 4
        self.process: asyncio.subprocess.Process | None = None
        self._log_file: BinaryIO | None = None
        self._audio_write_fd: int | None = None

    async def start(self) -> None:
        if self.process is not None:
            raise RuntimeError("FFmpeg is already running")

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_file = self.log_path.open("wb")

        width, height = self.frame_size
        audio_read_fd, audio_write_fd = os.pipe()
        os.set_blocking(audio_write_fd, False)
        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "info",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgba",
            "-video_size",
            f"{width}x{height}",
            "-framerate",
            str(self.fps),
            "-i",
            "pipe:0",
            "-f",
            "s16le",
            "-ar",
            str(self.audio_sample_rate),
            "-ac",
            str(self.audio_channels),
            "-i",
            f"pipe:{audio_read_fd}",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-row-mt",
            "1",
            "-lag-in-frames",
            "0",
            "-auto-alt-ref",
            "0",
            "-g",
            str(self.fps),
            "-crf",
            "18",
            "-b:v",
            "0",
            "-c:a",
            "libopus",
            "-b:a",
            "96k",
            "-flush_packets",
            "1",
            "-f",
            "webm",
            "-live",
            "1",
            "-cluster_time_limit",
            "250",
            "pipe:1",
        ]

        try:
            self.process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=self._log_file,
                pass_fds=(audio_read_fd,),
            )
            self._audio_write_fd = audio_write_fd
        except BaseException:
            os.close(audio_write_fd)
            self._close_log()
            raise
        finally:
            os.close(audio_read_fd)

    async def write(self, rgba: bytes) -> None:
        if len(rgba) != self.expected_frame_bytes:
            raise ValueError(
                f"RGBA frame has {len(rgba)} bytes; "
                f"expected {self.expected_frame_bytes}"
            )

        if self.process is None or self.process.stdin is None:
            raise RuntimeError("FFmpeg is not running")

        self.process.stdin.write(rgba)
        await self.process.stdin.drain()

    async def write_audio(self, pcm: bytes) -> None:
        if self.process is None or self._audio_write_fd is None:
            raise RuntimeError("FFmpeg is not running")

        remaining = memoryview(pcm)
        while remaining:
            try:
                written = os.write(self._audio_write_fd, remaining)
            except BlockingIOError:
                await self._wait_until_audio_pipe_is_writable()
            else:
                remaining = remaining[written:]

    async def read(self, size: int = 64 * 1024) -> bytes:
        if self.process is None or self.process.stdout is None:
            raise RuntimeError("FFmpeg is not running")

        return await self.process.stdout.read(size)

    async def stop(self) -> None:
        process = self.process
        if process is None:
            self._close_audio_pipe()
            self._close_log()
            return

        if process.stdin is not None and not process.stdin.is_closing():
            process.stdin.close()
        self._close_audio_pipe()

        if process.returncode is None:
            process.terminate()

        try:
            await asyncio.wait_for(process.wait(), timeout=2.0)
        except TimeoutError:
            process.kill()
            await process.wait()
        finally:
            self.process = None
            self._close_log()

    async def _wait_until_audio_pipe_is_writable(self) -> None:
        if self._audio_write_fd is None:
            raise RuntimeError("FFmpeg audio pipe is closed")

        loop = asyncio.get_running_loop()
        writable = loop.create_future()

        def mark_writable() -> None:
            if not writable.done():
                writable.set_result(None)

        loop.add_writer(self._audio_write_fd, mark_writable)
        try:
            await writable
        finally:
            loop.remove_writer(self._audio_write_fd)

    def _close_audio_pipe(self) -> None:
        if self._audio_write_fd is not None:
            os.close(self._audio_write_fd)
            self._audio_write_fd = None

    def _close_log(self) -> None:
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None
