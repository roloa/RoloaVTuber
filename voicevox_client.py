import httpx


VOICEVOX_BASE_URL = "http://127.0.0.1:50021"
DEFAULT_SPEAKER_ID = 60


class VoicevoxClient:
    def __init__(
        self,
        base_url: str = VOICEVOX_BASE_URL,
        speaker_id: int = DEFAULT_SPEAKER_ID,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url
        self.speaker_id = speaker_id
        self.transport = transport

    async def synthesize_wav(self, text: str) -> bytes:
        async with httpx.AsyncClient(
            base_url=self.base_url,
            transport=self.transport,
        ) as client:
            query_response = await client.post(
                "/audio_query",
                params={
                    "text": text,
                    "speaker": self.speaker_id,
                },
            )
            query_response.raise_for_status()
            audio_query = query_response.json()
            audio_query["outputSamplingRate"] = 24000
            audio_query["outputStereo"] = False

            synthesis_response = await client.post(
                "/synthesis",
                params={"speaker": self.speaker_id},
                json=audio_query,
            )
            synthesis_response.raise_for_status()

            return synthesis_response.content
