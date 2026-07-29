import asyncio

from roloavt import RoloaVT


async def main() -> None:
    app = RoloaVT()
    await app.run()


if __name__ == "__main__":
    asyncio.run(main())
