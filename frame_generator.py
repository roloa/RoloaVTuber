from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PIL import Image


class AnimationMode(Enum):
    IDLE = "idle"
    SPEAKING = "speaking"


class CharacterState(Enum):
    NORMAL = "normal"
    HALF_CLOSED = "half_closed"
    EYES_CLOSED = "eyes_closed"
    MOUTH_OPEN = "mouth_open"


@dataclass(frozen=True)
class AnimationFrame:
    index: int
    timestamp: float
    mode: AnimationMode
    state: CharacterState
    rgba: bytes


class FrameGenerator:
    def __init__(
        self,
        image_directory: Path,
        frame_size: tuple[int, int],
        fps: int,
    ) -> None:
        if fps <= 0:
            raise ValueError("fps must be greater than zero")

        self.image_directory = image_directory
        self.frame_size = frame_size
        self.fps = fps
        self._frames = self._load_frames()

    def get_frame(
        self,
        frame_index: int,
        mode: AnimationMode = AnimationMode.IDLE,
    ) -> AnimationFrame:
        if frame_index < 0:
            raise ValueError("frame_index must not be negative")

        state = self.state_at(frame_index, mode)
        return AnimationFrame(
            index=frame_index,
            timestamp=frame_index / self.fps,
            mode=mode,
            state=state,
            rgba=self._frames[state],
        )

    def state_at(
        self,
        frame_index: int,
        mode: AnimationMode = AnimationMode.IDLE,
    ) -> CharacterState:
        if frame_index < 0:
            raise ValueError("frame_index must not be negative")

        if mode is AnimationMode.SPEAKING:
            if (frame_index // 5) % 2 == 0:
                return CharacterState.NORMAL
            return CharacterState.MOUTH_OPEN

        cycle_frame = frame_index % (self.fps * 2)

        if cycle_frame < 45:
            return CharacterState.NORMAL
        if cycle_frame < 48:
            return CharacterState.HALF_CLOSED
        if cycle_frame < 53:
            return CharacterState.EYES_CLOSED
        if cycle_frame < 56:
            return CharacterState.HALF_CLOSED
        return CharacterState.NORMAL

    def _load_frames(self) -> dict[CharacterState, bytes]:
        frames: dict[CharacterState, bytes] = {}
        expected_bytes = self.frame_size[0] * self.frame_size[1] * 4

        for state in CharacterState:
            image_path = self.image_directory / f"{state.value}.png"
            with Image.open(image_path) as image:
                if image.size != self.frame_size:
                    raise ValueError(
                        f"{image_path} must be {self.frame_size}, got {image.size}"
                    )

                rgba = image.convert("RGBA").tobytes()

            if len(rgba) != expected_bytes:
                raise ValueError(
                    f"{image_path} produced {len(rgba)} bytes; "
                    f"expected {expected_bytes}"
                )

            frames[state] = rgba

        return frames
