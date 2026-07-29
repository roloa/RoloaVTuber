import asyncio

from sample_video_generator import SampleVideoGenerator


async def main() -> None:
    generator = SampleVideoGenerator()
    await generator.run()


if __name__ == "__main__":
    asyncio.run(main())
