import asyncio

from microphone_transcriber import TranscriptionEvent
from roloavt import RoloaVT
from subtitle_state import SubtitleState
from twitch_chat_client import TwitchComment


class FakeTranscriber:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self._events = [
            TranscriptionEvent(
                type="partial",
                text="テ",
                is_final=False,
            ),
            TranscriptionEvent(
                type="final",
                text="テスト",
                is_final=True,
            ),
        ]

    async def start(self) -> None:
        self.started = True

    async def next_event(self) -> TranscriptionEvent:
        if self._events:
            return self._events.pop(0)

        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def stop(self) -> None:
        self.stopped = True


class FakeServer:
    def __init__(
        self,
        voicevox: "FakeVoicevox",
        twitch_speech: "FakeTwitchSpeech",
    ) -> None:
        self.voicevox = voicevox
        self.twitch_speech = twitch_speech
        self.started = False

    async def run(self) -> None:
        self.started = True
        await self.voicevox.submitted.wait()
        await self.twitch_speech.submitted.wait()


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


class FakeTwitchChat:
    def __init__(self) -> None:
        self.started = False
        self.comment_sent = False

    async def run(self) -> None:
        self.started = True
        await asyncio.Event().wait()

    async def next_comment(self) -> TwitchComment:
        if not self.comment_sent:
            self.comment_sent = True
            return TwitchComment(
                message_id="message-1",
                user_id="viewer-1",
                user_name="Viewer",
                text="コメント",
            )
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


class FakeTwitchSpeech:
    def __init__(self) -> None:
        self.started = False
        self.comments: list[TwitchComment] = []
        self.submitted = asyncio.Event()

    async def run(self) -> None:
        self.started = True
        await asyncio.Event().wait()

    async def submit(self, comment: TwitchComment) -> None:
        self.comments.append(comment)
        self.submitted.set()


class FakeMacAudioPlayer:
    def __init__(self) -> None:
        self.started = False

    async def run(self) -> None:
        self.started = True
        await asyncio.Event().wait()


class FakeConsoleCommands:
    def __init__(self) -> None:
        self.started = False

    async def run(self) -> None:
        self.started = True
        await asyncio.Event().wait()


async def test_run_starts_streaming_and_transcription_together(
    capsys,
) -> None:
    transcriber = FakeTranscriber()
    voicevox = FakeVoicevox()
    twitch_chat = FakeTwitchChat()
    twitch_speech = FakeTwitchSpeech()
    mac_audio_player = FakeMacAudioPlayer()
    console_commands = FakeConsoleCommands()
    subtitle_state = SubtitleState()
    server = FakeServer(voicevox, twitch_speech)
    app = RoloaVT(
        server=server,
        transcriber=transcriber,
        console_commands=console_commands,
        voicevox=voicevox,
        subtitle_state=subtitle_state,
        twitch_chat=twitch_chat,
        twitch_speech=twitch_speech,
        mac_audio_player=mac_audio_player,
    )

    await app.run()

    assert server.started
    assert transcriber.started
    assert transcriber.stopped
    assert console_commands.started
    assert voicevox.started
    assert twitch_chat.started
    assert twitch_speech.started
    assert mac_audio_player.started
    assert voicevox.texts == ["テスト"]
    assert subtitle_state.current().confirmed == "テスト"
    assert subtitle_state.current().live == ""
    assert subtitle_state.current().revision == 2
    assert twitch_speech.comments == [
        TwitchComment(
            message_id="message-1",
            user_id="viewer-1",
            user_name="Viewer",
            text="コメント",
        )
    ]
    assert (
        capsys.readouterr().out
        == '{"type": "partial", "text": "テ", "isFinal": false}\n'
        '{"type": "final", "text": "テスト", "isFinal": true}\n'
        '{"type": "twitch_comment", "messageId": "message-1", '
        '"userId": "viewer-1", "userName": "Viewer", "text": "コメント"}\n'
    )
