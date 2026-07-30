import asyncio

from twitch_chat_client import TwitchComment
from twitch_speech_worker import (
    TWITCH_SPEAKER_ID,
    TwitchSpeech,
    TwitchSpeechWorker,
)


class FakeVoicevoxClient:
    def __init__(self) -> None:
        self.speaker_id = TWITCH_SPEAKER_ID
        self.texts: list[str] = []

    async def synthesize_wav(self, text: str) -> bytes:
        self.texts.append(text)
        return b"test-wav"


async def test_comment_is_synthesized_into_separate_audio_queue() -> None:
    client = FakeVoicevoxClient()
    worker = TwitchSpeechWorker(client=client)  # type: ignore[arg-type]
    task = asyncio.create_task(worker.run())

    try:
        await worker.submit(
            TwitchComment(
                message_id="message-1",
                user_id="viewer-1",
                user_name="Viewer",
                text="こんにちは",
            )
        )
        speech = await asyncio.wait_for(
            worker.audio_queue.get(),
            timeout=1.0,
        )
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    assert client.texts == ["こんにちは"]
    assert speech == TwitchSpeech(
        message_id="message-1",
        user_name="Viewer",
        text="こんにちは",
        wav=b"test-wav",
        speaker_id=3,
    )


def test_default_worker_uses_zundamon_speaker_id() -> None:
    worker = TwitchSpeechWorker()

    assert worker.client.speaker_id == 3
