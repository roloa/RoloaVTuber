from console_command_reader import ConsoleCommandReader


class FakeTranscriber:
    def __init__(self) -> None:
        self.locale = "ja-JP"
        self.locales: list[str] = []

    async def switch_locale(self, locale: str) -> bool:
        if locale == self.locale:
            return False
        self.locale = locale
        self.locales.append(locale)
        return True


async def test_numeric_commands_switch_between_japanese_and_english() -> None:
    transcriber = FakeTranscriber()
    reader = ConsoleCommandReader(transcriber)  # type: ignore[arg-type]

    await reader.handle_command("2")
    await reader.handle_command("1")

    assert transcriber.locales == ["en-US", "ja-JP"]


async def test_unknown_command_does_not_switch_locale() -> None:
    transcriber = FakeTranscriber()
    reader = ConsoleCommandReader(transcriber)  # type: ignore[arg-type]

    await reader.handle_command("9")

    assert transcriber.locales == []
