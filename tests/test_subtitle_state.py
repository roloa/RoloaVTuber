from subtitle_state import Subtitle, SubtitleState


def test_subtitle_starts_empty() -> None:
    state = SubtitleState()

    assert state.current() == Subtitle(confirmed="", live="", revision=0)


def test_live_updates_keep_confirmed_text_and_increment_revision() -> None:
    state = SubtitleState()

    state.confirm("確定した字幕")
    state.update_live("途中の字幕")
    state.update_live("最新の途中字幕")

    assert state.current() == Subtitle(
        confirmed="確定した字幕",
        live="最新の途中字幕",
        revision=3,
    )


def test_confirm_updates_confirmed_text_and_clears_live_text() -> None:
    state = SubtitleState()

    state.update_live("途中の字幕")
    state.confirm("確定した字幕")

    assert state.current() == Subtitle(
        confirmed="確定した字幕",
        live="",
        revision=2,
    )
