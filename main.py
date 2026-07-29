import asyncio
from pathlib import Path

from frame_generator import FrameGenerator
from http_streaming_server import HTTPStreamingServer


async def main() -> None:
    project_directory = Path(__file__).resolve().parent
    frame_generator = FrameGenerator(
        project_directory / "image",
        frame_size=(512, 512),
        fps=30,
    )
    server = HTTPStreamingServer(
        frame_generator=frame_generator,
        host="0.0.0.0",
        port=8200,
        output_directory=project_directory / "output",
    )
    await server.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
