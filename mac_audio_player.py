import asyncio
import logging
import subprocess


logger = logging.getLogger(__name__)


class MacAudioPlayer:
    def __init__(self, executable: str = "ffplay") -> None:
        self.executable = executable
        self.audio_queue: asyncio.Queue[bytes] = asyncio.Queue()

    async def submit(self, wav: bytes) -> None:
        await self.audio_queue.put(wav)

    async def run(self) -> None:
        while True:
            wav = await self.audio_queue.get()
            try:
                await self._play(wav)
            except (OSError, subprocess.SubprocessError) as error:
                logger.error("Mac audio playback failed: %s", error)
            finally:
                self.audio_queue.task_done()

    async def _play(self, wav: bytes) -> None:
        process = await asyncio.create_subprocess_exec(
            self.executable,
            "-nodisp",
            "-autoexit",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate(wav)
        if process.returncode != 0:
            message = stderr.decode("utf-8", errors="replace").strip()
            logger.error(
                "ffplay exited with status %s: %s",
                process.returncode,
                message or "no error output",
            )
