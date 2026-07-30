import httpx

from voicevox_client import VoicevoxClient


async def test_synthesize_wav_calls_audio_query_then_synthesis() -> None:
    requests: list[httpx.Request] = []
    audio_query = {
        "accent_phrases": [],
        "outputSamplingRate": 48000,
        "outputStereo": True,
    }

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/audio_query":
            return httpx.Response(200, json=audio_query)
        if request.url.path == "/synthesis":
            return httpx.Response(
                200,
                content=b"test-wav",
                headers={"Content-Type": "audio/wav"},
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    client = VoicevoxClient(
        transport=httpx.MockTransport(handle_request),
    )

    wav = await client.synthesize_wav("こんにちは")

    assert wav == b"test-wav"
    assert [request.url.path for request in requests] == [
        "/audio_query",
        "/synthesis",
    ]
    assert requests[0].url.params["text"] == "こんにちは"
    assert requests[0].url.params["speaker"] == "60"
    assert requests[1].url.params["speaker"] == "60"
    assert requests[1].read() == (
        b'{"accent_phrases":[],"outputSamplingRate":24000,'
        b'"outputStereo":false}'
    )
