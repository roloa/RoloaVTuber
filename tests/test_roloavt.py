import asyncio

from microphone_transcriber import TranscriptionEvent
from roloavt import RoloaVT


class FakeTranscriber:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.first_event_processed = asyncio.Event()
        self._event_sent = False

    async def start(self) -> None:
        self.started = True

    async def next_event(self) -> TranscriptionEvent:
        if not self._event_sent:
            self._event_sent = True
            return TranscriptionEvent(
                type="partial",
                text="テスト",
                is_final=False,
            )

        self.first_event_processed.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def stop(self) -> None:
        self.stopped = True


class FakeServer:
    def __init__(self, transcriber: FakeTranscriber) -> None:
        self.transcriber = transcriber
        self.started = False

    async def run(self) -> None:
        self.started = True
        await self.transcriber.first_event_processed.wait()


async def test_run_starts_streaming_and_transcription_together(
    capsys,
) -> None:
    transcriber = FakeTranscriber()
    server = FakeServer(transcriber)
    app = RoloaVT(server=server, transcriber=transcriber)

    await app.run()

    assert server.started
    assert transcriber.started
    assert transcriber.stopped
    assert (
        capsys.readouterr().out
        == '{"type": "partial", "text": "テスト", "isFinal": false}\n'
    )
