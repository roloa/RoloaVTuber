import asyncio
from dataclasses import dataclass

from twitch_chat_client import TwitchComment
from voicevox_client import VOICEVOX_BASE_URL, VoicevoxClient


TWITCH_SPEAKER_ID = 3


@dataclass(frozen=True)
class TwitchSpeech:
    message_id: str
    user_name: str
    text: str
    wav: bytes
    speaker_id: int


class TwitchSpeechWorker:
    def __init__(
        self,
        client: VoicevoxClient | None = None,
    ) -> None:
        self.client = client or VoicevoxClient(
            base_url=VOICEVOX_BASE_URL,
            speaker_id=TWITCH_SPEAKER_ID,
        )
        self.comment_queue: asyncio.Queue[TwitchComment] = asyncio.Queue()
        self.audio_queue: asyncio.Queue[TwitchSpeech] = asyncio.Queue()

    async def submit(self, comment: TwitchComment) -> None:
        await self.comment_queue.put(comment)

    async def run(self) -> None:
        while True:
            comment = await self.comment_queue.get()
            try:
                wav = await self.client.synthesize_wav(comment.text)
                speech = TwitchSpeech(
                    message_id=comment.message_id,
                    user_name=comment.user_name,
                    text=comment.text,
                    wav=wav,
                    speaker_id=self.client.speaker_id,
                )
                await self.audio_queue.put(speech)
            finally:
                self.comment_queue.task_done()
