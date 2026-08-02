import asyncio
import base64
from pathlib import Path

from aiohttp import web

from audio_data import SynthesizedSpeech
from ffmpeg_stream import FFmpegStream
from frame_generator import FrameGenerator
from mac_audio_player import MacAudioPlayer
from streaming_session import StreamingSession
from subtitle_state import SubtitleState
from twitch_speech_worker import TwitchSpeech


class HTTPStreamingServer:
    def __init__(
        self,
        frame_generator: FrameGenerator,
        host: str = "0.0.0.0",
        port: int = 8200,
        output_directory: Path | None = None,
        speech_queue: asyncio.Queue[SynthesizedSpeech] | None = None,
        subtitle_state: SubtitleState | None = None,
        twitch_audio_queue: asyncio.Queue[TwitchSpeech] | None = None,
        mac_audio_player: MacAudioPlayer | None = None,
    ) -> None:
        project_directory = Path(__file__).resolve().parent
        self.frame_generator = frame_generator
        self.host = host
        self.port = port
        self.output_directory = output_directory or (
            project_directory / "output"
        )
        self.subtitle_overlay_path = (
            project_directory / "subtitle-overlay.html"
        )
        self.twitch_speech_player_path = (
            project_directory / "twitch-speech-player.html"
        )
        self.zundamon_image_path = project_directory / "image" / "zundamon.png"
        self.speech_queue = speech_queue or asyncio.Queue()
        self.subtitle_state = subtitle_state or SubtitleState()
        self.twitch_audio_queue = twitch_audio_queue or asyncio.Queue()
        self.mac_audio_player = mac_audio_player
        self._stream_lock = asyncio.Lock()
        self.app = web.Application()
        self.app.add_routes(
            [
                web.get("/", self._redirect_to_preview),
                web.get("/preview.html", self._preview),
                web.get("/obs.html", self._obs),
                web.get("/stream.webm", self._stream),
                web.get("/api/subtitle", self._subtitle),
                web.post(
                    "/api/twitch-speech/next",
                    self._next_twitch_speech,
                ),
                web.get(
                    "/twitch-speech-player.html",
                    self._twitch_speech_player,
                ),
                web.get(
                    "/image/zundamon.png",
                    self._zundamon_image,
                ),
                web.get(
                    "/subtitle-overlay.html",
                    self._subtitle_overlay,
                ),
            ]
        )

    async def run(self) -> None:
        runner = web.AppRunner(self.app, handler_cancellation=True)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()

        print(f"RoloaVTuber server: http://{self.host}:{self.port}")
        print(f"Preview: http://127.0.0.1:{self.port}/preview.html")
        print(f"OBS: http://<MacのIPアドレス>:{self.port}/obs.html")
        print(
            "Subtitle: "
            f"http://<MacのIPアドレス>:{self.port}/subtitle-overlay.html"
        )
        print(
            "Twitch speech: "
            f"http://<MacのIPアドレス>:{self.port}/twitch-speech-player.html"
        )

        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    async def _redirect_to_preview(
        self,
        request: web.Request,
    ) -> web.StreamResponse:
        raise web.HTTPFound("/preview.html")

    async def _preview(self, request: web.Request) -> web.Response:
        return web.Response(
            text=self._viewer_html(checkerboard=True),
            content_type="text/html",
        )

    async def _obs(self, request: web.Request) -> web.Response:
        return web.Response(
            text=self._viewer_html(checkerboard=False),
            content_type="text/html",
        )

    async def _subtitle(self, request: web.Request) -> web.Response:
        subtitle = self.subtitle_state.current()
        return web.json_response(
            {
                "confirmed": subtitle.confirmed,
                "live": subtitle.live,
                "revision": subtitle.revision,
            },
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    async def _subtitle_overlay(
        self,
        request: web.Request,
    ) -> web.FileResponse:
        return web.FileResponse(
            self.subtitle_overlay_path,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    async def _next_twitch_speech(
        self,
        request: web.Request,
    ) -> web.Response:
        headers = {
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        }
        try:
            speech = self.twitch_audio_queue.get_nowait()
        except asyncio.QueueEmpty:
            return web.Response(status=204, headers=headers)

        try:
            if self.mac_audio_player is not None:
                await self.mac_audio_player.submit(speech.wav)
            return web.json_response(
                {
                    "messageId": speech.message_id,
                    "userName": speech.user_name,
                    "text": speech.text,
                    "speakerId": speech.speaker_id,
                    "audio": {
                        "contentType": "audio/wav",
                        "base64": base64.b64encode(speech.wav).decode("ascii"),
                    },
                },
                headers=headers,
            )
        finally:
            self.twitch_audio_queue.task_done()

    async def _twitch_speech_player(
        self,
        request: web.Request,
    ) -> web.FileResponse:
        return web.FileResponse(
            self.twitch_speech_player_path,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    async def _zundamon_image(
        self,
        request: web.Request,
    ) -> web.FileResponse:
        return web.FileResponse(self.zundamon_image_path)

    async def _stream(self, request: web.Request) -> web.StreamResponse:
        if self._stream_lock.locked():
            raise web.HTTPServiceUnavailable(
                text="A stream is already connected. Try again after it disconnects."
            )

        async with self._stream_lock:
            response = web.StreamResponse(
                status=200,
                headers={
                    "Content-Type": "video/webm",
                    "Cache-Control": "no-store, no-cache, must-revalidate",
                    "Pragma": "no-cache",
                },
            )
            response.enable_chunked_encoding()
            await response.prepare(request)

            ffmpeg_stream = FFmpegStream(
                self.frame_generator.frame_size,
                self.frame_generator.fps,
                self.output_directory / "ffmpeg-stream.log",
            )
            session = StreamingSession(
                self.frame_generator,
                ffmpeg_stream,
                self.speech_queue,
            )

            try:
                await session.run(response)
            except (BrokenPipeError, ConnectionResetError):
                pass

            return response

    def _viewer_html(self, checkerboard: bool) -> str:
        background = """
      background-color: #aaa;
      background-image:
        linear-gradient(45deg, #777 25%, transparent 25%),
        linear-gradient(-45deg, #777 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, #777 75%),
        linear-gradient(-45deg, transparent 75%, #777 75%);
      background-position: 0 0, 0 16px, 16px -16px, -16px 0;
      background-size: 32px 32px;
""" if checkerboard else "      background: transparent;\n"

        width, height = self.frame_generator.frame_size
        return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>RoloaVTuber Live</title>
  <style>
    html, body {{
      width: 100%;
      height: 100%;
      margin: 0;
      overflow: hidden;
    }}
    body {{
      display: grid;
      place-items: center;
{background}    }}
    video {{
      width: {width}px;
      height: {height}px;
    }}
  </style>
</head>
<body>
  <video id="stream" autoplay playsinline></video>
  <script>
    const video = document.getElementById("stream");
    let reconnectTimer;

    function connect() {{
      clearTimeout(reconnectTimer);
      video.src = `/stream.webm?connection=${{Date.now()}}`;
      video.play().catch(() => {{}});
    }}

    function reconnect() {{
      clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(connect, 1000);
    }}

    video.addEventListener("error", reconnect);
    video.addEventListener("ended", reconnect);
    connect();
  </script>
</body>
</html>
"""
