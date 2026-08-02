from dataclasses import dataclass


@dataclass(frozen=True)
class Subtitle:
    confirmed: str
    live: str
    revision: int


class SubtitleState:
    def __init__(self) -> None:
        self._current = Subtitle(confirmed="", live="", revision=0)

    def update_live(self, text: str) -> None:
        self._current = Subtitle(
            confirmed=self._current.confirmed,
            live=text,
            revision=self._current.revision + 1,
        )

    def confirm(self, text: str) -> None:
        self._current = Subtitle(
            confirmed=text,
            live="",
            revision=self._current.revision + 1,
        )

    def current(self) -> Subtitle:
        return self._current
