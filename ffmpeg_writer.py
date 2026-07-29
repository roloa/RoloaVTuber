import asyncio
import json
from pathlib import Path
from typing import BinaryIO


class FFmpegWriter:
    def __init__(
        self,
        output_path: Path,
        frame_size: tuple[int, int],
        fps: int,
    ) -> None:
        self.output_path = output_path
        self.partial_path = output_path.with_name(
            f"{output_path.stem}.part{output_path.suffix}"
        )
        self.log_path = output_path.with_name("ffmpeg.log")
        self.preview_path = output_path.with_name("preview.html")
        self.frame_size = frame_size
        self.fps = fps
        self.expected_frame_bytes = frame_size[0] * frame_size[1] * 4
        self.process: asyncio.subprocess.Process | None = None
        self._log_file: BinaryIO | None = None

    async def start(self) -> None:
        if self.process is not None:
            raise RuntimeError("FFmpeg is already running")

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.partial_path.unlink(missing_ok=True)
        self._log_file = self.log_path.open("wb")

        width, height = self.frame_size
        command = [
            "ffmpeg",
            "-hide_banner",
            "-y",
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
            "-f",
            "webm",
            str(self.partial_path),
        ]

        try:
            self.process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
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
        try:
            await self.process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as error:
            return_code = await self.process.wait()
            raise RuntimeError(
                f"FFmpeg stopped while receiving frames with code {return_code}. "
                f"See {self.log_path}"
            ) from error

    async def close(self) -> dict[str, object]:
        if self.process is None or self.process.stdin is None:
            raise RuntimeError("FFmpeg is not running")

        self.process.stdin.close()
        try:
            await self.process.stdin.wait_closed()
        except (BrokenPipeError, ConnectionResetError):
            pass

        return_code = await self.process.wait()
        self.process = None
        self._close_log()

        if return_code != 0:
            raise RuntimeError(
                f"FFmpeg failed with code {return_code}. See {self.log_path}"
            )

        self.partial_path.replace(self.output_path)
        self._write_preview()
        return await self.probe()

    async def abort(self) -> None:
        if self.process is None:
            self._close_log()
            return

        if self.process.stdin is not None:
            self.process.stdin.close()

        await self.process.wait()
        self.process = None
        self._close_log()

    async def probe(self) -> dict[str, object]:
        process = await asyncio.create_subprocess_exec(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            (
                "stream=codec_name,width,height,pix_fmt,r_frame_rate,"
                "nb_read_frames:stream_tags:format=duration"
            ),
            "-of",
            "json",
            str(self.output_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(
                f"ffprobe failed: {stderr.decode('utf-8', errors='replace')}"
            )

        return json.loads(stdout)

    def _write_preview(self) -> None:
        self.preview_path.write_text(
            f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>RoloaVTuber WebM Preview</title>
  <style>
    html, body {{
      min-height: 100%;
      margin: 0;
    }}
    body {{
      display: grid;
      place-items: center;
      background-color: #aaa;
      background-image:
        linear-gradient(45deg, #777 25%, transparent 25%),
        linear-gradient(-45deg, #777 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, #777 75%),
        linear-gradient(-45deg, transparent 75%, #777 75%);
      background-position: 0 0, 0 16px, 16px -16px, -16px 0;
      background-size: 32px 32px;
    }}
    video {{
      width: {self.frame_size[0]}px;
      height: {self.frame_size[1]}px;
    }}
  </style>
</head>
<body>
  <video autoplay muted loop controls src="{self.output_path.name}"></video>
</body>
</html>
""",
            encoding="utf-8",
        )

    def _close_log(self) -> None:
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None
