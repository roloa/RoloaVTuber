import asyncio
import json
from pathlib import Path

from frame_generator import FrameGenerator
from http_streaming_server import HTTPStreamingServer
from microphone_transcriber import MicrophoneTranscriber, TranscriptionEvent
from subtitle_state import SubtitleState
from voicevox_bridge import VoicevoxBridge


class RoloaVT:
    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8200,
        locale: str = "ja-JP",
        server: HTTPStreamingServer | None = None,
        transcriber: MicrophoneTranscriber | None = None,
        voicevox: VoicevoxBridge | None = None,
        subtitle_state: SubtitleState | None = None,
    ) -> None:
        project_directory = Path(__file__).resolve().parent
        voicevox = voicevox or VoicevoxBridge()
        subtitle_state = subtitle_state or SubtitleState()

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
            )

        self.server = server
        self.transcriber = transcriber or MicrophoneTranscriber(locale=locale)
        self.voicevox = voicevox
        self.subtitle_state = subtitle_state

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
        voicevox_task = asyncio.create_task(
            self.voicevox.run(),
            name="voicevox-synthesis",
        )
        tasks = {server_task, transcription_task, voicevox_task}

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
            if event.is_final and event.text:
                await self.voicevox.submit(event.text)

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
