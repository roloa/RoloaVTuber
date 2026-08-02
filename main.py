import argparse
import asyncio
from collections.abc import Sequence

from roloavt import RoloaVT


def parse_args(args: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="RoloaVTuberを起動します。",
    )
    parser.add_argument(
        "--locale",
        default="ja-JP",
        help="音声認識に使用するロケール（既定値: ja-JP）",
    )
    return parser.parse_args(args)


async def main(locale: str = "ja-JP") -> None:
    app = RoloaVT(locale=locale)
    await app.run()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        asyncio.run(main(locale=arguments.locale))
    except KeyboardInterrupt:
        pass
