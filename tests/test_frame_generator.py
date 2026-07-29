from pathlib import Path

import pytest

from frame_generator import AnimationMode, CharacterState, FrameGenerator


PROJECT_DIRECTORY = Path(__file__).resolve().parents[1]


@pytest.fixture
def generator() -> FrameGenerator:
    return FrameGenerator(
        PROJECT_DIRECTORY / "image",
        frame_size=(512, 512),
        fps=30,
    )


@pytest.mark.parametrize(
    ("frame_index", "expected"),
    [
        (0, CharacterState.NORMAL),
        (44, CharacterState.NORMAL),
        (45, CharacterState.HALF_CLOSED),
        (47, CharacterState.HALF_CLOSED),
        (48, CharacterState.EYES_CLOSED),
        (52, CharacterState.EYES_CLOSED),
        (53, CharacterState.HALF_CLOSED),
        (55, CharacterState.HALF_CLOSED),
        (56, CharacterState.NORMAL),
        (59, CharacterState.NORMAL),
        (60, CharacterState.NORMAL),
    ],
)
def test_state_transitions(
    generator: FrameGenerator,
    frame_index: int,
    expected: CharacterState,
) -> None:
    assert generator.state_at(frame_index) is expected


def test_ten_second_animation_keeps_existing_state_counts(
    generator: FrameGenerator,
) -> None:
    states = [generator.state_at(index) for index in range(300)]

    assert states.count(CharacterState.NORMAL) == 245
    assert states.count(CharacterState.HALF_CLOSED) == 30
    assert states.count(CharacterState.EYES_CLOSED) == 25


def test_generated_frame_contains_rgba_bytes(generator: FrameGenerator) -> None:
    frame = generator.get_frame(48)

    assert frame.index == 48
    assert frame.timestamp == pytest.approx(1.6)
    assert frame.mode is AnimationMode.IDLE
    assert frame.state is CharacterState.EYES_CLOSED
    assert len(frame.rgba) == 512 * 512 * 4


def test_negative_frame_index_is_rejected(generator: FrameGenerator) -> None:
    with pytest.raises(ValueError, match="must not be negative"):
        generator.get_frame(-1)


@pytest.mark.parametrize(
    ("frame_index", "expected"),
    [
        (0, CharacterState.NORMAL),
        (4, CharacterState.NORMAL),
        (5, CharacterState.MOUTH_OPEN),
        (9, CharacterState.MOUTH_OPEN),
        (10, CharacterState.NORMAL),
        (14, CharacterState.NORMAL),
        (15, CharacterState.MOUTH_OPEN),
    ],
)
def test_speaking_mode_switches_mouth_every_five_frames(
    generator: FrameGenerator,
    frame_index: int,
    expected: CharacterState,
) -> None:
    assert (
        generator.state_at(frame_index, AnimationMode.SPEAKING)
        is expected
    )


def test_speaking_frame_uses_mouth_open_rgba(
    generator: FrameGenerator,
) -> None:
    frame = generator.get_frame(5, AnimationMode.SPEAKING)

    assert frame.mode is AnimationMode.SPEAKING
    assert frame.state is CharacterState.MOUTH_OPEN
    assert len(frame.rgba) == 512 * 512 * 4
