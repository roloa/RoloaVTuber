import json
from pathlib import Path

from aiohttp import web

from http_streaming_server import HTTPStreamingServer
from subtitle_state import SubtitleState


class FakeFrameGenerator:
    frame_size = (512, 512)
    fps = 30


async def test_subtitle_api_returns_latest_text_without_cache() -> None:
    subtitle_state = SubtitleState()
    subtitle_state.update("最新の字幕です。")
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
        "text": "最新の字幕です。",
        "revision": 1,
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


def test_subtitle_overlay_polls_safely_once_per_second() -> None:
    html = Path("subtitle-overlay.html").read_text()

    assert 'fetch("/api/subtitle"' in html
    assert "subtitleElement.textContent" in html
    assert "subtitleElement.innerHTML" not in html
    assert "window.setTimeout(refreshSubtitle, 1000)" in html
    assert "background: transparent" in html
