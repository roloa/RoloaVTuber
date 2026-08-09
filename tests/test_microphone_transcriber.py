import json

from microphone_transcriber import MicrophoneTranscriber, TranscriptionEvent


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


async def test_switch_locale_sends_stop_then_start(monkeypatch) -> None:
    transcriber = MicrophoneTranscriber(locale="ja-JP")
    transcriber._launcher = object()  # type: ignore[assignment]
    commands: list[dict[str, str]] = []
    monkeypatch.setattr(transcriber, "send_command", commands.append)

    changed = await transcriber.switch_locale("en-US")

    assert changed is True
    assert transcriber.locale == "en-US"
    assert commands == [
        {"command": "stop"},
        {"command": "start", "locale": "en-US"},
    ]


async def test_switch_locale_ignores_current_locale(monkeypatch) -> None:
    transcriber = MicrophoneTranscriber(locale="ja-JP")
    commands: list[dict[str, str]] = []
    monkeypatch.setattr(transcriber, "send_command", commands.append)

    changed = await transcriber.switch_locale("ja-JP")

    assert changed is False
    assert commands == []
