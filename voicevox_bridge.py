import asyncio

import httpx

from audio_data import SynthesizedSpeech
from voicevox_client import (
    DEFAULT_SPEAKER_ID,
    VOICEVOX_BASE_URL,
    VoicevoxClient,
)


class VoicevoxBridge:
    def __init__(
        self,
        base_url: str = VOICEVOX_BASE_URL,
        speaker_id: int = DEFAULT_SPEAKER_ID,
        transport: httpx.AsyncBaseTransport | None = None,
        client: VoicevoxClient | None = None,
    ) -> None:
        self.client = client or VoicevoxClient(
            base_url=base_url,
            speaker_id=speaker_id,
            transport=transport,
        )
        self.base_url = self.client.base_url
        self.speaker_id = self.client.speaker_id
        self.transport = self.client.transport
        self.text_queue: asyncio.Queue[str] = asyncio.Queue()
        self.speech_queue: asyncio.Queue[SynthesizedSpeech] = asyncio.Queue()

    async def submit(self, text: str) -> None:
        await self.text_queue.put(text)

    async def run(self) -> None:
        while True:
            text = await self.text_queue.get()
            try:
                wav = await self.client.synthesize_wav(text)
                speech = SynthesizedSpeech.from_wav(
                    text=text,
                    wav=wav,
                    speaker_id=self.speaker_id,
                )
                await self.speech_queue.put(speech)
            finally:
                self.text_queue.task_done()
