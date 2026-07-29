import asyncio
from pathlib import Path

from ffmpeg_writer import FFmpegWriter
from frame_generator import CharacterState, FrameGenerator


class SampleVideoGenerator:
    def __init__(self) -> None:
        self.fps = 30
        self.duration = 10.0
        self.total_frames = int(self.fps * self.duration)
        self.frame_size = (512, 512)
        project_directory = Path(__file__).resolve().parent
        self.frame_generator = FrameGenerator(
            project_directory / "image",
            self.frame_size,
            self.fps,
        )
        output_path = project_directory / "output" / "blink.webm"
        self.ffmpeg_writer = FFmpegWriter(output_path, self.frame_size, self.fps)

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        previous_state: CharacterState | None = None
        completed = False

        print(
            f"Animation started: {self.duration:.0f}s, "
            f"{self.fps}fps, {self.total_frames} frames"
        )

        await self.ffmpeg_writer.start()
        try:
            for index in range(self.total_frames):
                scheduled_at = started_at + index / self.fps
                delay = scheduled_at - loop.time()
                if delay > 0:
                    await asyncio.sleep(delay)

                frame = self.frame_generator.get_frame(index)
                if frame.state is not previous_state:
                    print(
                        f"{frame.index:03d} {frame.timestamp:5.2f}s "
                        f"{frame.state.value}"
                    )
                    previous_state = frame.state

                await self.write_frame(frame.rgba, frame.timestamp)

            remaining = started_at + self.duration - loop.time()
            if remaining > 0:
                await asyncio.sleep(remaining)

            completed = True
        finally:
            if not completed:
                await self.ffmpeg_writer.abort()

        metadata = await self.ffmpeg_writer.close()
        stream = metadata["streams"][0]
        format_data = metadata["format"]
        alpha_mode = stream.get("tags", {}).get("alpha_mode", "missing")

        print(f"Animation completed: {self.total_frames} frames")
        print(
            "WebM created: "
            f"{self.ffmpeg_writer.output_path} "
            f"({stream['codec_name']}, {stream['width']}x{stream['height']}, "
            f"{stream['r_frame_rate']}, {format_data['duration']}s, "
            f"alpha_mode={alpha_mode})"
        )
        print(f"Preview: {self.ffmpeg_writer.preview_path}")

    async def write_frame(self, rgba: bytes, timestamp: float) -> None:
        await self.ffmpeg_writer.write(rgba)
