import asyncio

import httpx

from voicevox_bridge import SynthesizedSpeech, VoicevoxBridge


async def test_final_text_is_synthesized_and_added_to_speech_queue() -> None:
    requests: list[httpx.Request] = []
    audio_query = {
        "accent_phrases": [],
        "speedScale": 1.0,
        "pitchScale": 0.0,
        "intonationScale": 1.0,
        "volumeScale": 1.0,
        "prePhonemeLength": 0.1,
        "postPhonemeLength": 0.1,
        "pauseLength": None,
        "pauseLengthScale": 1.0,
        "outputSamplingRate": 24000,
        "outputStereo": False,
        "kana": "",
    }

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/audio_query":
            return httpx.Response(200, json=audio_query)
        if request.url.path == "/synthesis":
            return httpx.Response(
                200,
                content=b"RIFF-test-wave",
                headers={"Content-Type": "audio/wav"},
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    bridge = VoicevoxBridge(transport=httpx.MockTransport(handle_request))
    worker = asyncio.create_task(bridge.run())

    try:
        await bridge.submit("こんにちは")
        speech = await asyncio.wait_for(
            bridge.speech_queue.get(),
            timeout=1.0,
        )
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)

    assert speech == SynthesizedSpeech(
        text="こんにちは",
        wav=b"RIFF-test-wave",
        speaker_id=60,
    )
    assert [request.url.path for request in requests] == [
        "/audio_query",
        "/synthesis",
    ]
    assert requests[0].url.params["text"] == "こんにちは"
    assert requests[0].url.params["speaker"] == "60"
    assert requests[1].url.params["speaker"] == "60"
    assert requests[1].read() == httpx.Request(
        "POST",
        "http://test",
        json=audio_query,
    ).read()
