import asyncio

from microphone_transcriber import TranscriptionEvent
from roloavt import RoloaVT


class FakeTranscriber:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self._event_sent = False

    async def start(self) -> None:
        self.started = True

    async def next_event(self) -> TranscriptionEvent:
        if not self._event_sent:
            self._event_sent = True
            return TranscriptionEvent(
                type="final",
                text="テスト",
                is_final=True,
            )

        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def stop(self) -> None:
        self.stopped = True


class FakeServer:
    def __init__(self, voicevox: "FakeVoicevox") -> None:
        self.voicevox = voicevox
        self.started = False

    async def run(self) -> None:
        self.started = True
        await self.voicevox.submitted.wait()


class FakeVoicevox:
    def __init__(self) -> None:
        self.started = False
        self.texts: list[str] = []
        self.submitted = asyncio.Event()

    async def run(self) -> None:
        self.started = True
        await asyncio.Event().wait()

    async def submit(self, text: str) -> None:
        self.texts.append(text)
        self.submitted.set()


async def test_run_starts_streaming_and_transcription_together(
    capsys,
) -> None:
    transcriber = FakeTranscriber()
    voicevox = FakeVoicevox()
    server = FakeServer(voicevox)
    app = RoloaVT(
        server=server,
        transcriber=transcriber,
        voicevox=voicevox,
    )

    await app.run()

    assert server.started
    assert transcriber.started
    assert transcriber.stopped
    assert voicevox.started
    assert voicevox.texts == ["テスト"]
    assert (
        capsys.readouterr().out
        == '{"type": "final", "text": "テスト", "isFinal": true}\n'
    )
