from subtitle_state import Subtitle, SubtitleState


def test_subtitle_starts_empty() -> None:
    state = SubtitleState()

    assert state.current() == Subtitle(text="", revision=0)


def test_update_keeps_latest_text_and_increments_revision() -> None:
    state = SubtitleState()

    state.update("最初の字幕")
    state.update("最新の字幕")

    assert state.current() == Subtitle(text="最新の字幕", revision=2)
