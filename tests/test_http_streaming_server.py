import json
import asyncio
import base64
from pathlib import Path

from aiohttp import web

from http_streaming_server import HTTPStreamingServer
from subtitle_state import SubtitleState
from twitch_speech_worker import TwitchSpeech


class FakeFrameGenerator:
    frame_size = (512, 512)
    fps = 30


class FakeMacAudioPlayer:
    def __init__(self) -> None:
        self.wavs: list[bytes] = []

    async def submit(self, wav: bytes) -> None:
        self.wavs.append(wav)


async def test_subtitle_api_returns_latest_text_without_cache() -> None:
    subtitle_state = SubtitleState()
    subtitle_state.confirm("確定した字幕です。")
    subtitle_state.update_live("途中の字幕")
    server = HTTPStreamingServer(
        frame_generator=FakeFrameGenerator(),
        subtitle_state=subtitle_state,
    )

    response = await server._subtitle(None)

    assert response.status == 200
    assert response.content_type == "application/json"
    assert response.headers["Cache-Control"] == (
        "no-store, no-cache, must-revalidate"
    )
    assert json.loads(response.text) == {
        "confirmed": "確定した字幕です。",
        "live": "途中の字幕",
        "revision": 2,
    }


async def test_subtitle_overlay_returns_static_html_without_cache() -> None:
    server = HTTPStreamingServer(frame_generator=FakeFrameGenerator())

    response = await server._subtitle_overlay(None)

    assert isinstance(response, web.FileResponse)
    assert response.status == 200
    assert response.headers["Cache-Control"] == (
        "no-store, no-cache, must-revalidate"
    )
    assert server.subtitle_overlay_path == Path(
        "subtitle-overlay.html"
    ).resolve()


async def test_twitch_speech_api_returns_204_when_queue_is_empty() -> None:
    server = HTTPStreamingServer(frame_generator=FakeFrameGenerator())

    response = await server._next_twitch_speech(None)

    assert response.status == 204
    assert response.headers["Cache-Control"] == (
        "no-store, no-cache, must-revalidate"
    )


async def test_twitch_speech_api_dequeues_metadata_and_base64_wav() -> None:
    audio_queue: asyncio.Queue[TwitchSpeech] = asyncio.Queue()
    await audio_queue.put(
        TwitchSpeech(
            message_id="message-1",
            user_name="Viewer",
            text="こんにちは",
            wav=b"RIFF-test-wav",
            speaker_id=3,
        )
    )
    mac_audio_player = FakeMacAudioPlayer()
    server = HTTPStreamingServer(
        frame_generator=FakeFrameGenerator(),
        twitch_audio_queue=audio_queue,
        mac_audio_player=mac_audio_player,  # type: ignore[arg-type]
    )

    response = await server._next_twitch_speech(None)

    assert response.status == 200
    assert response.content_type == "application/json"
    assert response.headers["Cache-Control"] == (
        "no-store, no-cache, must-revalidate"
    )
    assert json.loads(response.text) == {
        "messageId": "message-1",
        "userName": "Viewer",
        "text": "こんにちは",
        "speakerId": 3,
        "audio": {
            "contentType": "audio/wav",
            "base64": base64.b64encode(b"RIFF-test-wav").decode("ascii"),
        },
    }
    assert mac_audio_player.wavs == [b"RIFF-test-wav"]
    assert audio_queue.empty()
    await asyncio.wait_for(audio_queue.join(), timeout=0.1)


async def test_twitch_speech_player_and_zundamon_image_are_served() -> None:
    server = HTTPStreamingServer(frame_generator=FakeFrameGenerator())

    player_response = await server._twitch_speech_player(None)
    image_response = await server._zundamon_image(None)

    assert isinstance(player_response, web.FileResponse)
    assert player_response.headers["Cache-Control"] == (
        "no-store, no-cache, must-revalidate"
    )
    assert server.twitch_speech_player_path == Path(
        "twitch-speech-player.html"
    ).resolve()
    assert isinstance(image_response, web.FileResponse)
    assert server.zundamon_image_path == Path("image/zundamon.png").resolve()


def test_subtitle_overlay_polls_safely_every_200_milliseconds() -> None:
    html = Path("subtitle-overlay.html").read_text()

    assert 'fetch("/api/subtitle"' in html
    assert "confirmedElement.textContent" in html
    assert "liveElement.textContent" in html
    assert ".innerHTML" not in html
    assert "window.setTimeout(refreshSubtitle, 200)" in html
    assert "background: transparent" in html
    assert "justify-content: flex-start" in html
    assert "width: 90vw" in html
    assert "text-align: left" in html
    assert 'id="confirmed-subtitle"' in html
    assert 'id="live-subtitle"' in html


def test_twitch_speech_player_polls_only_when_audio_is_not_playing() -> None:
    html = Path("twitch-speech-player.html").read_text()

    assert 'fetch("/api/twitch-speech/next"' in html
    assert 'method: "POST"' in html
    assert "POLLING_INTERVAL_MS = 1000" in html
    assert "if (currentAudio !== null)" in html
    assert 'currentAudio.addEventListener("ended", finishPlayback' in html
    assert 'src="/image/zundamon.png"' in html
    assert "background: transparent" in html
    assert "width: min(71.4286vmin, 365.714px)" in html
    assert "animation: spin 350ms linear infinite" in html
    assert 'zundamon.classList.add("is-speaking")' in html
    assert 'zundamon.classList.remove("is-speaking")' in html
