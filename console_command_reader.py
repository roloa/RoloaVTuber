import asyncio
import sys
from typing import TextIO

from microphone_transcriber import MicrophoneTranscriber


LOCALE_COMMANDS = {
    "1": "ja-JP",
    "2": "en-US",
}

LOCALE_LABELS = {
    "ja-JP": "日本語",
    "en-US": "English",
}


class ConsoleCommandReader:
    def __init__(
        self,
        transcriber: MicrophoneTranscriber,
        input_stream: TextIO = sys.stdin,
    ) -> None:
        self.transcriber = transcriber
        self.input_stream = input_stream
        self._line_queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def run(self) -> None:
        self._print_help()
        loop = asyncio.get_running_loop()
        try:
            file_descriptor = self.input_stream.fileno()
            loop.add_reader(file_descriptor, self._readline)
        except (AttributeError, OSError, NotImplementedError):
            print("標準入力を利用できないため、言語切り替えを無効にします。")
            await asyncio.Event().wait()
            return

        try:
            while True:
                line = await self._line_queue.get()
                if line is None:
                    loop.remove_reader(file_descriptor)
                    await asyncio.Event().wait()
                await self.handle_command(line.strip())
        finally:
            loop.remove_reader(file_descriptor)

    async def handle_command(self, command: str) -> None:
        locale = LOCALE_COMMANDS.get(command)
        if locale is None:
            if command:
                print(f"不明な言語コマンドです: {command}")
            self._print_prompt()
            return

        try:
            changed = await self.transcriber.switch_locale(locale)
        except (OSError, RuntimeError) as error:
            print(f"音声認識言語の切り替えに失敗しました: {error}")
        else:
            label = LOCALE_LABELS[locale]
            if changed:
                print(f"音声認識言語を切り替えます: {label} ({locale})")
            else:
                print(f"音声認識言語はすでに{label}です。")
        self._print_prompt()

    def _readline(self) -> None:
        line = self.input_stream.readline()
        self._line_queue.put_nowait(line if line else None)

    def _print_help(self) -> None:
        print("音声認識言語をテンキーから切り替えられます。")
        print("  1 + Enter: 日本語 (ja-JP)")
        print("  2 + Enter: English (en-US)")
        self._print_prompt()

    def _print_prompt(self) -> None:
        label = LOCALE_LABELS.get(self.transcriber.locale, self.transcriber.locale)
        print(f"現在の音声認識言語: {label}")
