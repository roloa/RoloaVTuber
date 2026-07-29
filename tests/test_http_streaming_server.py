import json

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
