import json

from microphone_transcriber import TranscriptionEvent


def test_transcription_event_from_final_json() -> None:
    event = TranscriptionEvent.from_json(
        json.dumps(
            {
                "type": "final",
                "text": "こんにちは。",
                "isFinal": True,
            }
        ).encode()
    )

    assert event.type == "final"
    assert event.text == "こんにちは。"
    assert event.is_final is True


def test_transcription_event_from_status_json() -> None:
    event = TranscriptionEvent.from_json(
        b'{"type":"status","value":"listening"}'
    )

    assert event.type == "status"
    assert event.value == "listening"
    assert event.text is None
