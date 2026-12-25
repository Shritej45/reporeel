"""Shared deterministic choreography timeline and audio-visual sync constants."""

from __future__ import annotations

FPS = 30
DURATION_SECONDS = 21
TOTAL_FRAMES = FPS * DURATION_SECONDS

# Act 1: Overview & Star Zoom (0.0s - 4.0s)
STAR_MOVE_START = 0.45
STAR_MOVE_END = 1.25
STAR_ZOOM_START = 0.90
STAR_ZOOM_END = 1.60
STAR_CLICK_TIME = 1.65
STAR_INCREMENT_TIME = 1.72
STAR_ZOOM_OUT_START = 3.50
STAR_ZOOM_OUT_END = 4.05

# Act 2: File Tree & Code Zoom (4.0s - 9.0s)
FILE_MOVE_START = 4.05
FILE_MOVE_END = 4.75
FILE_CLICK_TIME = 4.80
CODE_ZOOM_START = 5.05
CODE_ZOOM_END = 5.80
CODE_ZOOM_OUT_START = 8.40
CODE_ZOOM_OUT_END = 9.00

# Act 3: Terminal Install Zoom (9.0s - 14.0s)
TERM_OPEN_START = 9.00
TERM_OPEN_END = 9.55
TERM_ZOOM_START = 9.25
TERM_ZOOM_END = 9.95
TERM_TYPE_START = 10.05
TERM_TYPE_END = 12.25
TERM_OUTPUT_TIME = 12.40
TERM_CLOSE_START = 13.50
TERM_CLOSE_END = 14.00

# Act 4: Feature Highlights (14.0s - 18.0s)
FEAT_ENTER_START = 14.00
FEAT_ENTER_END = 14.45
FEAT_EXIT_START = 17.55
FEAT_EXIT_END = 18.00

# Act 5: Outro (18.0s - 21.0s)
OUTRO_ENTER_START = 18.00
OUTRO_ENTER_END = 18.60


def compute_key_tap_times(command: str) -> list[float]:
    """Return deterministic timestamps (seconds) for each character typed in Act 3."""
    text = command.strip()
    if not text:
        return []
    span = TERM_TYPE_END - TERM_TYPE_START
    count = len(text)
    if count == 1:
        return [round(TERM_TYPE_START, 4)]

    # Weight spaces slightly longer than alphanumeric keys for realistic cadence.
    weights: list[float] = []
    for idx, ch in enumerate(text):
        w = 1.45 if ch == " " else (1.2 if ch in "-_/|." else 1.0)
        # Subtle deterministic cadence modulation without randomness.
        w += 0.12 * ((idx * 7) % 3 - 1)
        weights.append(max(0.5, w))

    total_w = sum(weights[:-1]) or 1.0
    times: list[float] = []
    acc = 0.0
    for idx in range(count):
        times.append(round(TERM_TYPE_START + (acc / total_w) * span, 4))
        acc += weights[idx]
    return times
