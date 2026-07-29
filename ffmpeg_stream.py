import asyncio
from pathlib import Path
from typing import BinaryIO


class FFmpegStream:
    def __init__(
        self,
        frame_size: tuple[int, int],
        fps: int,
        log_path: Path,
    ) -> None:
        self.frame_size = frame_size
        self.fps = fps
        self.log_path = log_path
        self.expected_frame_bytes = frame_size[0] * frame_size[1] * 4
        self.process: asyncio.subprocess.Process | None = None
        self._log_file: BinaryIO | None = None

    async def start(self) -> None:
        if self.process is not None:
            raise RuntimeError("FFmpeg is already running")

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_file = self.log_path.open("wb")

        width, height = self.frame_size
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
            "-an",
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
            )
        except BaseException:
            self._close_log()
            raise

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

    async def read(self, size: int = 64 * 1024) -> bytes:
        if self.process is None or self.process.stdout is None:
            raise RuntimeError("FFmpeg is not running")

        return await self.process.stdout.read(size)

    async def stop(self) -> None:
        process = self.process
        if process is None:
            self._close_log()
            return

        if process.stdin is not None and not process.stdin.is_closing():
            process.stdin.close()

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

    def _close_log(self) -> None:
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None
