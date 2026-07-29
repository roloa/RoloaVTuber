import asyncio
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PIL import Image


class CharacterState(Enum):
    NORMAL = "normal"
    HALF_CLOSED = "half_closed"
    EYES_CLOSED = "eyes_closed"


@dataclass(frozen=True)
class AnimationFrame:
    index: int
    timestamp: float
    state: CharacterState
    rgba: bytes


class RoloaVT:
    def __init__(self) -> None:
        self.fps = 30
        self.duration = 10.0
        self.total_frames = int(self.fps * self.duration)
        self.frame_size = (512, 512)
        self.frames = self._load_frames()

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        previous_state: CharacterState | None = None

        print(
            f"Animation started: {self.duration:.0f}s, "
            f"{self.fps}fps, {self.total_frames} frames"
        )

        for index in range(self.total_frames):
            scheduled_at = started_at + index / self.fps
            delay = scheduled_at - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)

            state = self.state_at(index)
            if state is not previous_state:
                print(f"{index:03d} {index / self.fps:5.2f}s {state.value}")
                previous_state = state

            frame = AnimationFrame(
                index=index,
                timestamp=index / self.fps,
                state=state,
                rgba=self.frames[state],
            )
            await self.write_frame(frame.rgba, frame.timestamp)

        remaining = started_at + self.duration - loop.time()
        if remaining > 0:
            await asyncio.sleep(remaining)

        print(f"Animation completed: {self.total_frames} frames")

    async def write_frame(self, rgba: bytes, timestamp: float) -> None:
        pass

    def state_at(self, frame_index: int) -> CharacterState:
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
        image_directory = Path(__file__).resolve().parent / "image"
        frames: dict[CharacterState, bytes] = {}
        expected_bytes = self.frame_size[0] * self.frame_size[1] * 4

        for state in CharacterState:
            image_path = image_directory / f"{state.value}.png"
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
