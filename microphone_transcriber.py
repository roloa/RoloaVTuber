import asyncio
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TranscriptionEvent:
    type: str
    text: str | None = None
    is_final: bool | None = None
    value: str | None = None
    message: str | None = None

    @classmethod
    def from_json(cls, line: bytes) -> "TranscriptionEvent":
        payload = json.loads(line)
        return cls(
            type=payload["type"],
            text=payload.get("text"),
            is_final=payload.get("isFinal"),
            value=payload.get("value"),
            message=payload.get("message"),
        )


class MicrophoneTranscriber:
    def __init__(
        self,
        locale: str = "ja-JP",
        app_path: Path | None = None,
    ) -> None:
        project_directory = Path(__file__).resolve().parent
        self.locale = locale
        self.app_path = app_path or (
            project_directory
            / "swift"
            / "SpeechBridge"
            / "build"
            / "SpeechBridge.app"
        )

        self.temporary_directory: Path | None = None
        self.input_path: Path | None = None
        self.output_path: Path | None = None
        self.error_path: Path | None = None

        self._input_fd: int | None = None
        self._output_file = None
        self._output_transport: asyncio.ReadTransport | None = None
        self._output_reader: asyncio.StreamReader | None = None
        self._launcher: asyncio.subprocess.Process | None = None
        self._locale_lock = asyncio.Lock()

    async def start(self) -> None:
        if self._launcher is not None:
            raise RuntimeError("SpeechBridge is already running")
        if not self.app_path.exists():
            raise FileNotFoundError(
                f"SpeechBridge.app was not found at {self.app_path}. "
                "Run swift/SpeechBridge/scripts/build_app.sh first."
            )

        self.temporary_directory = Path(
            tempfile.mkdtemp(prefix="roloavt-transcriber-")
        )
        self.input_path = self.temporary_directory / "input.fifo"
        self.output_path = self.temporary_directory / "output.fifo"
        self.error_path = self.temporary_directory / "error.log"

        os.mkfifo(self.input_path)
        os.mkfifo(self.output_path)
        self.error_path.touch()

        self._input_fd = os.open(
            self.input_path,
            os.O_RDWR | os.O_NONBLOCK,
        )
        output_fd = os.open(
            self.output_path,
            os.O_RDWR | os.O_NONBLOCK,
        )
        self._output_file = os.fdopen(output_fd, "rb", buffering=0)

        loop = asyncio.get_running_loop()
        self._output_reader = asyncio.StreamReader()
        protocol = asyncio.StreamReaderProtocol(self._output_reader)
        self._output_transport, _ = await loop.connect_read_pipe(
            lambda: protocol,
            self._output_file,
        )

        self._launcher = await asyncio.create_subprocess_exec(
            "open",
            "-W",
            "-n",
            "-g",
            "-i",
            str(self.input_path),
            "-o",
            str(self.output_path),
            "--stderr",
            str(self.error_path),
            str(self.app_path),
        )
        self.send_command({"command": "start", "locale": self.locale})

    async def next_event(self) -> TranscriptionEvent:
        if self._output_reader is None:
            raise RuntimeError("SpeechBridge is not running")

        line = await self._output_reader.readline()
        if not line:
            raise EOFError("SpeechBridge closed its output stream")
        return TranscriptionEvent.from_json(line)

    async def switch_locale(self, locale: str) -> bool:
        async with self._locale_lock:
            if locale == self.locale:
                return False
            if self._launcher is None:
                raise RuntimeError("SpeechBridge is not running")

            self.send_command({"command": "stop"})
            self.send_command({"command": "start", "locale": locale})
            self.locale = locale
            return True

    def send_command(self, command: dict[str, str]) -> None:
        if self._input_fd is None:
            raise RuntimeError("SpeechBridge is not running")

        data = json.dumps(command, ensure_ascii=False).encode("utf-8") + b"\n"
        os.write(self._input_fd, data)

    async def stop(self) -> None:
        if self._launcher is None:
            return

        self.send_command({"command": "quit"})
        await self._launcher.wait()
        self._launcher = None

        if self._output_transport is not None:
            self._output_transport.close()
            self._output_transport = None
        self._output_file = None
        self._output_reader = None

        if self._input_fd is not None:
            os.close(self._input_fd)
            self._input_fd = None

        if self.temporary_directory is not None:
            shutil.rmtree(self.temporary_directory)
            self.temporary_directory = None
