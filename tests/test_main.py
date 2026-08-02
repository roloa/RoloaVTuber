from main import parse_args


def test_default_locale_is_japanese() -> None:
    assert parse_args([]).locale == "ja-JP"


def test_locale_can_be_changed_to_english() -> None:
    assert parse_args(["--locale", "en-US"]).locale == "en-US"
