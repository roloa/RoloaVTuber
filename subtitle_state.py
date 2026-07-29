from dataclasses import dataclass


@dataclass(frozen=True)
class Subtitle:
    text: str
    revision: int


class SubtitleState:
    def __init__(self) -> None:
        self._current = Subtitle(text="", revision=0)

    def update(self, text: str) -> None:
        self._current = Subtitle(
            text=text,
            revision=self._current.revision + 1,
        )

    def current(self) -> Subtitle:
        return self._current
