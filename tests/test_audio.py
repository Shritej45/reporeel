"""Unit tests for reporeel.audio."""

from __future__ import annotations

import struct
import wave
from pathlib import Path

from reporeel.audio import (
    SAMPLE_RATE,
    SFX_FILENAMES,
    generate_soundtrack,
    init_sfx_dir,
    load_sfx_clip,
)
from reporeel.timeline import DURATION_SECONDS, compute_key_tap_times


def _write_test_wav(path: Path, amplitude: int = 12000, frames: int = 441) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(struct.pack(f"<{frames}h", *([amplitude] * frames)))


def test_compute_key_tap_times_deterministic_and_bounded() -> None:
    cmd = "pip install reporeel"
    taps = compute_key_tap_times(cmd)
    assert len(taps) == len(cmd)
    assert taps == sorted(taps)
    assert taps[0] >= 10.0
    assert taps[-1] <= 12.5


def test_init_sfx_dir_writes_readme_with_all_filenames(tmp_path: Path) -> None:
    sfx_dir = init_sfx_dir(tmp_path / "sfx")
    readme = sfx_dir / "README.txt"
    assert readme.is_file()
    text = readme.read_text(encoding="utf-8")
    for fname in SFX_FILENAMES.values():
        assert fname in text
    assert "Kenney" in text
    assert "Mixkit" in text


def test_generate_soundtrack_external_pack_and_fallback(tmp_path: Path) -> None:
    sfx_dir = tmp_path / "custom_sfx"
    sfx_dir.mkdir()
    _write_test_wav(sfx_dir / "click.wav")

    loaded = load_sfx_clip(sfx_dir, "click")
    assert loaded is not None
    assert len(loaded) == 441
    assert load_sfx_clip(sfx_dir, "star_pop") is None

    wav_out = tmp_path / "audio" / "soundtrack.wav"
    taps = compute_key_tap_times("uv tool install ruff")
    result = generate_soundtrack(
        wav_out,
        duration_seconds=float(DURATION_SECONDS),
        key_tap_times=taps,
        sfx_dir=sfx_dir,
    )

    assert result == wav_out.resolve()
    assert wav_out.is_file()

    with wave.open(str(wav_out), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == SAMPLE_RATE
        assert wf.getnframes() == DURATION_SECONDS * SAMPLE_RATE
        frames = wf.readframes(wf.getnframes())
        assert any(b != 0 for b in frames)
