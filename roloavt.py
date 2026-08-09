import asyncio
import json
from pathlib import Path

from console_command_reader import ConsoleCommandReader
from frame_generator import FrameGenerator
from http_streaming_server import HTTPStreamingServer
from mac_audio_player import MacAudioPlayer
from microphone_transcriber import MicrophoneTranscriber, TranscriptionEvent
from subtitle_state import SubtitleState
from twitch_auth_manager import TwitchAuthManager
from twitch_chat_client import TwitchChatClient, TwitchComment
from twitch_speech_worker import TwitchSpeechWorker
from voicevox_bridge import VoicevoxBridge


class RoloaVT:
    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8200,
        locale: str = "ja-JP",
        server: HTTPStreamingServer | None = None,
        transcriber: MicrophoneTranscriber | None = None,
        console_commands: ConsoleCommandReader | None = None,
        voicevox: VoicevoxBridge | None = None,
        subtitle_state: SubtitleState | None = None,
        twitch_auth_manager: TwitchAuthManager | None = None,
        twitch_chat: TwitchChatClient | None = None,
        twitch_speech: TwitchSpeechWorker | None = None,
        mac_audio_player: MacAudioPlayer | None = None,
    ) -> None:
        project_directory = Path(__file__).resolve().parent
        voicevox = voicevox or VoicevoxBridge()
        subtitle_state = subtitle_state or SubtitleState()
        twitch_speech = twitch_speech or TwitchSpeechWorker()
        mac_audio_player = mac_audio_player or MacAudioPlayer()

        if server is None:
            frame_generator = FrameGenerator(
                project_directory / "image",
                frame_size=(512, 512),
                fps=30,
            )
            server = HTTPStreamingServer(
                frame_generator=frame_generator,
                host=host,
                port=port,
                output_directory=project_directory / "output",
                speech_queue=voicevox.speech_queue,
                subtitle_state=subtitle_state,
                twitch_audio_queue=twitch_speech.audio_queue,
                mac_audio_player=mac_audio_player,
            )

        self.server = server
        self.transcriber = transcriber or MicrophoneTranscriber(locale=locale)
        self.console_commands = console_commands or ConsoleCommandReader(
            self.transcriber
        )
        self.voicevox = voicevox
        self.subtitle_state = subtitle_state
        if twitch_chat is None:
            twitch_auth_manager = twitch_auth_manager or TwitchAuthManager()
            twitch_chat = TwitchChatClient(twitch_auth_manager)
        self.twitch_auth_manager = twitch_auth_manager
        self.twitch_chat = twitch_chat
        self.twitch_speech = twitch_speech
        self.mac_audio_player = mac_audio_player

    async def run(self) -> None:
        await self.transcriber.start()

        server_task = asyncio.create_task(
            self.server.run(),
            name="http-streaming-server",
        )
        transcription_task = asyncio.create_task(
            self._process_transcription_events(),
            name="microphone-transcription",
        )
        console_commands_task = asyncio.create_task(
            self.console_commands.run(),
            name="console-language-commands",
        )
        voicevox_task = asyncio.create_task(
            self.voicevox.run(),
            name="voicevox-synthesis",
        )
        twitch_receiver_task = asyncio.create_task(
            self.twitch_chat.run(),
            name="twitch-chat-receiver",
        )
        twitch_processor_task = asyncio.create_task(
            self._process_twitch_comments(),
            name="twitch-chat-processor",
        )
        twitch_speech_task = asyncio.create_task(
            self.twitch_speech.run(),
            name="twitch-speech-synthesis",
        )
        mac_audio_player_task = asyncio.create_task(
            self.mac_audio_player.run(),
            name="mac-audio-player",
        )
        tasks = {
            server_task,
            transcription_task,
            console_commands_task,
            voicevox_task,
            twitch_receiver_task,
            twitch_processor_task,
            twitch_speech_task,
            mac_audio_player_task,
        }
        if self.twitch_auth_manager is not None:
            tasks.add(
                asyncio.create_task(
                    self.twitch_auth_manager.run(),
                    name="twitch-auth-validation",
                )
            )

        try:
            done, _ = await asyncio.wait(
                tasks,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await self.transcriber.stop()

    async def _process_transcription_events(self) -> None:
        while True:
            event = await self.transcriber.next_event()
            print(self._event_json(event), flush=True)
            if event.is_final is not None and event.text:
                if event.is_final:
                    self.subtitle_state.confirm(event.text)
                    await self.voicevox.submit(event.text)
                else:
                    self.subtitle_state.update_live(event.text)

    async def _process_twitch_comments(self) -> None:
        while True:
            comment = await self.twitch_chat.next_comment()
            print(self._twitch_comment_json(comment), flush=True)
            await self.twitch_speech.submit(comment)

    @staticmethod
    def _event_json(event: TranscriptionEvent) -> str:
        payload = {
            "type": event.type,
            "text": event.text,
            "isFinal": event.is_final,
            "value": event.value,
            "message": event.message,
        }
        return json.dumps(
            {key: value for key, value in payload.items() if value is not None},
            ensure_ascii=False,
        )

    @staticmethod
    def _twitch_comment_json(comment: TwitchComment) -> str:
        return json.dumps(
            {
                "type": "twitch_comment",
                "messageId": comment.message_id,
                "userId": comment.user_id,
                "userName": comment.user_name,
                "text": comment.text,
            },
            ensure_ascii=False,
        )
