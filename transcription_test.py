import argparse
import asyncio
import json
import os
import sys

from microphone_transcriber import MicrophoneTranscriber, TranscriptionEvent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Print SpeechBridge transcription events to stdout."
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=30.0,
        help="number of seconds to listen (default: 30)",
    )
    parser.add_argument(
        "--locale",
        default="ja-JP",
        help="speech recognition locale (default: ja-JP)",
    )
    return parser.parse_args()


def print_event(event: TranscriptionEvent) -> None:
    payload = {
        "type": event.type,
        "text": event.text,
        "isFinal": event.is_final,
        "value": event.value,
        "message": event.message,
    }
    print(
        json.dumps(
            {key: value for key, value in payload.items() if value is not None},
            ensure_ascii=False,
        ),
        flush=True,
    )


async def run(duration: float, locale: str) -> None:
    transcriber = MicrophoneTranscriber(locale=locale)
    await transcriber.start()

    print(f"Python PID: {os.getpid()}", file=sys.stderr, flush=True)
    print(
        f"Temporary directory: {transcriber.temporary_directory}",
        file=sys.stderr,
        flush=True,
    )

    loop = asyncio.get_running_loop()
    deadline = loop.time() + duration

    while True:
        remaining = deadline - loop.time()
        if remaining <= 0:
            break

        try:
            event = await asyncio.wait_for(
                transcriber.next_event(),
                timeout=remaining,
            )
        except TimeoutError:
            break

        print_event(event)

    await transcriber.stop()


def main() -> None:
    args = parse_args()
    asyncio.run(run(args.duration, args.locale))


if __name__ == "__main__":
    main()
