import asyncio
from dataclasses import dataclass

import httpx


VOICEVOX_BASE_URL = "http://127.0.0.1:50021"
DEFAULT_SPEAKER_ID = 60


@dataclass(frozen=True)
class SynthesizedSpeech:
    text: str
    wav: bytes
    speaker_id: int


class VoicevoxBridge:
    def __init__(
        self,
        base_url: str = VOICEVOX_BASE_URL,
        speaker_id: int = DEFAULT_SPEAKER_ID,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url
        self.speaker_id = speaker_id
        self.transport = transport
        self.text_queue: asyncio.Queue[str] = asyncio.Queue()
        self.speech_queue: asyncio.Queue[SynthesizedSpeech] = asyncio.Queue()

    async def submit(self, text: str) -> None:
        await self.text_queue.put(text)

    async def run(self) -> None:
        async with httpx.AsyncClient(
            base_url=self.base_url,
            transport=self.transport,
        ) as client:
            while True:
                text = await self.text_queue.get()
                try:
                    speech = await self._synthesize(client, text)
                    await self.speech_queue.put(speech)
                finally:
                    self.text_queue.task_done()

    async def _synthesize(
        self,
        client: httpx.AsyncClient,
        text: str,
    ) -> SynthesizedSpeech:
        query_response = await client.post(
            "/audio_query",
            params={
                "text": text,
                "speaker": self.speaker_id,
            },
        )
        query_response.raise_for_status()

        synthesis_response = await client.post(
            "/synthesis",
            params={"speaker": self.speaker_id},
            json=query_response.json(),
        )
        synthesis_response.raise_for_status()

        return SynthesizedSpeech(
            text=text,
            wav=synthesis_response.content,
            speaker_id=self.speaker_id,
        )
