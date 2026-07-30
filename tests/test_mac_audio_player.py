import asyncio

from mac_audio_player import MacAudioPlayer


class RecordingMacAudioPlayer(MacAudioPlayer):
    def __init__(self) -> None:
        super().__init__()
        self.played: list[bytes] = []

    async def _play(self, wav: bytes) -> None:
        self.played.append(wav)


async def test_submitted_audio_is_played_in_queue_order() -> None:
    player = RecordingMacAudioPlayer()
    task = asyncio.create_task(player.run())

    try:
        await player.submit(b"first-wav")
        await player.submit(b"second-wav")
        await asyncio.wait_for(player.audio_queue.join(), timeout=1.0)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    assert player.played == [b"first-wav", b"second-wav"]
