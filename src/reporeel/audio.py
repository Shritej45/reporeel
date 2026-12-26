"""Extensible SFX pack loader and procedural studio sound-effects engine for reporeel."""

from __future__ import annotations

import array
import math
import random
import shutil
import struct
import subprocess
import wave
from collections.abc import Sequence
from pathlib import Path

from reporeel.timeline import (
    CODE_ZOOM_OUT_START,
    CODE_ZOOM_START,
    DURATION_SECONDS,
    FEAT_ENTER_START,
    FILE_CLICK_TIME,
    OUTRO_ENTER_START,
    STAR_CLICK_TIME,
    STAR_INCREMENT_TIME,
    STAR_ZOOM_OUT_START,
    STAR_ZOOM_START,
    TERM_CLOSE_START,
    TERM_OPEN_START,
    TERM_OUTPUT_TIME,
)

SAMPLE_RATE = 44100
_MAX_CLIP_SAMPLES = SAMPLE_RATE * 2

SFX_FILENAMES: dict[str, str] = {
    "click": "click.wav",
    "star_pop": "star_pop.wav",
    "whoosh_in": "whoosh_in.wav",
    "whoosh_out": "whoosh_out.wav",
    "key_tap": "key_tap.wav",
    "card_reveal": "card_reveal.wav",
    "outro_chime": "outro_chime.wav",
}


def default_sfx_dir() -> Path:
    """Return the default user SFX override directory (`~/.reporeel/sfx`)."""
    return Path.home() / ".reporeel" / "sfx"


def init_sfx_dir(target_dir: str | Path | None = None) -> Path:
    """Create the SFX pack directory and write `README.txt` with filenames & CC0 sources."""
    sfx_path = Path(target_dir).expanduser().resolve() if target_dir else default_sfx_dir()
    sfx_path.mkdir(parents=True, exist_ok=True)

    readme_text = """reporeel Custom SFX Pack Directory
===================================

Place any of the sound files below inside this folder to replace reporeel's
built-in procedural sound effects. Any missing file automatically falls back
to reporeel's built-in synthesizer, so you can customize as many or as few
cues as you like.

Supported filenames (.wav preferred, .mp3 also supported when FFmpeg is installed):

  - click.wav       UI mouse clicks & file explorer selection
  - star_pop.wav    GitHub Star button count increment
  - whoosh_in.wav   Camera zoom-in & overlay reveal transitions
  - whoosh_out.wav  Camera zoom-out transitions
  - key_tap.wav     Terminal typing mechanical keystrokes
  - card_reveal.wav Feature highlight cards entrance
  - outro_chime.wav Final GitHub CTA outro screen

Recommended free CC0 / royalty-free sound sources:
  - Kenney UI Audio (CC0): https://kenney.nl/assets/ui-audio
  - Mixkit Free Sound Effects: https://mixkit.co/free-sound-effects/
  - Pixabay Sound Effects: https://pixabay.com/sound-effects/
  - Freesound (filter by Creative Commons 0): https://freesound.org/
"""
    (sfx_path / "README.txt").write_text(readme_text, encoding="utf-8")
    return sfx_path


def _mix_sample(buf: array.array, idx: int, val: float) -> None:
    if 0 <= idx < len(buf):
        buf[idx] += val


def _mix_clip(buf: array.array, t_sec: float, clip: list[float], gain: float = 0.85) -> None:
    start = int(t_sec * SAMPLE_RATE)
    for i, val in enumerate(clip):
        idx = start + i
        if idx >= len(buf):
            break
        if idx >= 0:
            buf[idx] += val * gain


def _resample_linear(samples: list[float], src_rate: int, dst_rate: int) -> list[float]:
    if src_rate == dst_rate or len(samples) <= 1:
        return samples
    out_len = max(1, int(round(len(samples) * dst_rate / src_rate)))
    ratio = (len(samples) - 1) / max(1, out_len - 1)
    out: list[float] = []
    for i in range(out_len):
        pos = i * ratio
        idx0 = int(pos)
        idx1 = min(idx0 + 1, len(samples) - 1)
        frac = pos - idx0
        out.append(samples[idx0] * (1.0 - frac) + samples[idx1] * frac)
    return out


def _decode_pcm_wav(path: Path) -> list[float] | None:
    """Decode uncompressed 8/16-bit PCM WAV via stdlib `wave` into normalized mono floats."""
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = min(wf.getnframes(), framerate * 3)
            if channels <= 0 or sampwidth not in (1, 2) or framerate <= 0 or nframes <= 0:
                return None
            raw = wf.readframes(nframes)
    except (wave.Error, OSError):
        return None

    mono: list[float] = []
    if sampwidth == 2:
        total_ints = len(raw) // 2
        ints = struct.unpack(f"<{total_ints}h", raw[: total_ints * 2])
        for i in range(0, len(ints) - channels + 1, channels):
            acc = sum(ints[i + c] for c in range(channels)) / (channels * 32768.0)
            mono.append(acc)
    else:
        for i in range(0, len(raw) - channels + 1, channels):
            acc = sum((raw[i + c] - 128) / 128.0 for c in range(channels)) / channels
            mono.append(acc)

    resampled = _resample_linear(mono, framerate, SAMPLE_RATE)
    return resampled[:_MAX_CLIP_SAMPLES]


def _decode_via_ffmpeg(path: Path) -> list[float] | None:
    """Decode `.mp3` or non-16bit `.wav` via FFmpeg into mono 44.1 kHz floats."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(path),
            "-t",
            "2",
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-",
        ],
        capture_output=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    total_ints = len(proc.stdout) // 2
    if total_ints == 0:
        return None
    ints = struct.unpack(f"<{total_ints}h", proc.stdout[: total_ints * 2])
    return [v / 32768.0 for v in ints[:_MAX_CLIP_SAMPLES]]


def load_sfx_clip(sfx_dir: Path, cue: str) -> list[float] | None:
    """Load an external `.wav` or `.mp3` SFX clip for `cue` if present, else None."""
    if not sfx_dir.is_dir():
        return None
    wav_candidate = sfx_dir / f"{cue}.wav"
    if wav_candidate.is_file():
        decoded = _decode_pcm_wav(wav_candidate)
        if decoded:
            return decoded
        return _decode_via_ffmpeg(wav_candidate)

    mp3_candidate = sfx_dir / f"{cue}.mp3"
    if mp3_candidate.is_file():
        return _decode_via_ffmpeg(mp3_candidate)
    return None


def _add_mouse_click(buf: array.array, t_sec: float, volume: float = 0.34) -> None:
    """Synthesize a crisp, non-harsh UI mouse click transient."""
    start = int(t_sec * SAMPLE_RATE)
    dur_samples = int(0.032 * SAMPLE_RATE)
    rng = random.Random(101 + start)
    lp_state = 0.0
    alpha = 0.42

    for i in range(dur_samples):
        dt = i / SAMPLE_RATE
        attack = min(1.0, dt / 0.0006)
        noise = rng.uniform(-1.0, 1.0)
        lp_state += alpha * (noise - lp_state)
        click_body = math.sin(2.0 * math.pi * 240.0 * dt) * math.exp(-dt / 0.0065)
        click_snap = math.sin(2.0 * math.pi * 1750.0 * dt) * math.exp(-dt / 0.0020)
        transient = lp_state * math.exp(-dt / 0.0022)
        sample = attack * (0.48 * click_body + 0.32 * click_snap + 0.40 * transient) * volume
        _mix_sample(buf, start + i, sample)


def _add_star_chime(buf: array.array, t_sec: float, volume: float = 0.28) -> None:
    """Synthesize a warm two-note pop/chime when the GitHub Star count increments."""
    notes = (
        (0.0, 987.77, 0.24, 0.85),
        (0.06, 1318.51, 0.34, 1.0),
    )
    for offset, freq, dur, gain in notes:
        start = int((t_sec + offset) * SAMPLE_RATE)
        n = int(dur * SAMPLE_RATE)
        for i in range(n):
            dt = i / SAMPLE_RATE
            attack = min(1.0, dt / 0.008)
            env = attack * math.exp(-dt / 0.095)
            tone = (
                0.82 * math.sin(2.0 * math.pi * freq * dt)
                + 0.18 * math.sin(2.0 * math.pi * (freq * 2.0) * dt) * math.exp(-dt / 0.04)
            )
            _mix_sample(buf, start + i, tone * env * gain * volume)


def _add_whoosh(
    buf: array.array,
    t_sec: float,
    *,
    duration: float = 0.46,
    zoom_in: bool = True,
    volume: float = 0.13,
    seed: int = 7,
) -> None:
    """Synthesize a subtle low-pass filtered air whoosh (~30% softer behind clicks/voice)."""
    start = int(t_sec * SAMPLE_RATE)
    n = int(duration * SAMPLE_RATE)
    rng = random.Random(seed + start)
    lp1 = 0.0
    lp2 = 0.0

    for i in range(n):
        u = i / max(1, n - 1)
        env = math.sin(math.pi * u) ** 1.45
        if zoom_in:
            cutoff_hz = 190.0 + 1080.0 * math.sin(math.pi * u * 0.82)
        else:
            cutoff_hz = 980.0 * (1.0 - 0.78 * u) + 180.0

        rc = 1.0 / (2.0 * math.pi * cutoff_hz)
        dt = 1.0 / SAMPLE_RATE
        alpha = dt / (rc + dt)

        white = rng.uniform(-1.0, 1.0)
        lp1 += alpha * (white - lp1)
        lp2 += alpha * (lp1 - lp2)

        sub = 0.16 * math.sin(2.0 * math.pi * (95.0 + 40.0 * (u if zoom_in else 1.0 - u)) * (i / SAMPLE_RATE))
        _mix_sample(buf, start + i, (lp2 * 2.1 + sub) * env * volume)


def _add_key_tap(buf: array.array, t_sec: float, key_index: int, volume: float = 0.22) -> None:
    """Synthesize a soft, slightly varied mechanical keyboard tap."""
    start = int(t_sec * SAMPLE_RATE)
    n = int(0.024 * SAMPLE_RATE)
    rng = random.Random(500 + key_index * 31)

    pitch_shift = 0.92 + 0.16 * ((key_index * 13) % 7) / 6.0
    thock_freq = 185.0 * pitch_shift
    tick_freq = 2450.0 * (1.05 - 0.1 * ((key_index * 5) % 4) / 3.0)
    lp = 0.0

    for i in range(n):
        dt = i / SAMPLE_RATE
        attack = min(1.0, dt / 0.0008)
        noise = rng.uniform(-1.0, 1.0)
        lp += 0.35 * (noise - lp)
        thock = math.sin(2.0 * math.pi * thock_freq * dt) * math.exp(-dt / 0.0055)
        tick = math.sin(2.0 * math.pi * tick_freq * dt) * math.exp(-dt / 0.0016)
        sample = attack * (0.55 * thock + 0.25 * tick + 0.28 * lp * math.exp(-dt / 0.0022)) * volume
        _mix_sample(buf, start + i, sample)


def _add_card_reveal(buf: array.array, t_sec: float, card_idx: int, volume: float = 0.16) -> None:
    """Synthesize a gentle marimba/glass tick for feature card reveal."""
    freqs = (659.25, 783.99, 880.00, 1046.50)
    freq = freqs[card_idx % len(freqs)]
    start = int(t_sec * SAMPLE_RATE)
    n = int(0.11 * SAMPLE_RATE)
    for i in range(n):
        dt = i / SAMPLE_RATE
        attack = min(1.0, dt / 0.004)
        env = attack * math.exp(-dt / 0.032)
        tone = math.sin(2.0 * math.pi * freq * dt)
        _mix_sample(buf, start + i, tone * env * volume)


def _add_outro_chime(buf: array.array, t_sec: float, volume: float = 0.20) -> None:
    """Synthesize a warm resolving chord shimmer for the final outro screen."""
    chord = (523.25, 659.25, 783.99)
    start = int(t_sec * SAMPLE_RATE)
    n = int(0.62 * SAMPLE_RATE)
    for i in range(n):
        dt = i / SAMPLE_RATE
        attack = min(1.0, dt / 0.018)
        env = attack * math.exp(-dt / 0.22)
        val = sum(math.sin(2.0 * math.pi * f * dt) for f in chord) / len(chord)
        _mix_sample(buf, start + i, val * env * volume)


def generate_soundtrack(
    output_wav: str | Path,
    *,
    duration_seconds: float = float(DURATION_SECONDS),
    key_tap_times: Sequence[float] = (),
    sfx_dir: str | Path | None = None,
) -> Path:
    """Synthesize `soundtrack.wav`, preferring external SFX files from `sfx_dir` when present."""
    total_samples = max(1, int(round(duration_seconds * SAMPLE_RATE)))
    buf = array.array("d", [0.0]) * total_samples

    pack_dir = Path(sfx_dir).expanduser() if sfx_dir is not None else default_sfx_dir()
    clips = {cue: load_sfx_clip(pack_dir, cue) for cue in SFX_FILENAMES}

    def _play_click(t: float, vol: float = 0.34) -> None:
        if clips["click"] is not None:
            _mix_clip(buf, t, clips["click"], gain=vol * 2.2)
        else:
            _add_mouse_click(buf, t, volume=vol)

    def _play_whoosh(t: float, *, zoom_in: bool, duration: float, vol: float, seed: int) -> None:
        key = "whoosh_in" if zoom_in else "whoosh_out"
        if clips[key] is not None:
            _mix_clip(buf, t, clips[key], gain=vol * 3.5)
        else:
            _add_whoosh(buf, t, duration=duration, zoom_in=zoom_in, volume=vol, seed=seed)

    # Act 1: Overview -> Star zoom -> click -> star pop -> zoom out
    _play_whoosh(STAR_ZOOM_START, zoom_in=True, duration=0.48, vol=0.14, seed=11)
    _play_click(STAR_CLICK_TIME, vol=0.35)
    if clips["star_pop"] is not None:
        _mix_clip(buf, STAR_INCREMENT_TIME, clips["star_pop"], gain=0.75)
    else:
        _add_star_chime(buf, STAR_INCREMENT_TIME, volume=0.28)
    _play_whoosh(STAR_ZOOM_OUT_START, zoom_in=False, duration=0.44, vol=0.12, seed=12)

    # Act 2: File click -> code zoom -> zoom out
    _play_click(FILE_CLICK_TIME, vol=0.35)
    _play_whoosh(CODE_ZOOM_START, zoom_in=True, duration=0.50, vol=0.14, seed=21)
    _play_whoosh(CODE_ZOOM_OUT_START, zoom_in=False, duration=0.45, vol=0.12, seed=22)

    # Act 3: Terminal pop/zoom -> mechanical key taps -> Enter confirm -> zoom out
    _play_whoosh(TERM_OPEN_START, zoom_in=True, duration=0.45, vol=0.13, seed=31)
    for idx, t_tap in enumerate(key_tap_times):
        if clips["key_tap"] is not None:
            _mix_clip(buf, t_tap, clips["key_tap"], gain=0.55)
        else:
            _add_key_tap(buf, t_tap, idx, volume=0.22)
    _play_click(TERM_OUTPUT_TIME - 0.04, vol=0.28)
    _play_whoosh(TERM_CLOSE_START, zoom_in=False, duration=0.42, vol=0.12, seed=32)

    # Act 4: Feature cards reveal
    _play_whoosh(FEAT_ENTER_START, zoom_in=True, duration=0.42, vol=0.11, seed=41)
    for idx in range(4):
        t_card = FEAT_ENTER_START + 0.25 + idx * 0.32
        if clips["card_reveal"] is not None:
            _mix_clip(buf, t_card, clips["card_reveal"], gain=0.55)
        else:
            _add_card_reveal(buf, t_card, idx, volume=0.16)

    # Act 5: Outro chime
    _play_whoosh(OUTRO_ENTER_START, zoom_in=False, duration=0.46, vol=0.12, seed=51)
    if clips["outro_chime"] is not None:
        _mix_clip(buf, OUTRO_ENTER_START + 0.14, clips["outro_chime"], gain=0.65)
    else:
        _add_outro_chime(buf, OUTRO_ENTER_START + 0.14, volume=0.20)

    wav_path = Path(output_wav)
    wav_path.parent.mkdir(parents=True, exist_ok=True)

    pcm_bytes = bytearray(total_samples * 2)
    pack_into = struct.pack_into
    tanh = math.tanh
    for i, val in enumerate(buf):
        sample_int = int(round(32767.0 * tanh(val * 0.92)))
        if sample_int > 32767:
            sample_int = 32767
        elif sample_int < -32768:
            sample_int = -32768
        pack_into("<h", pcm_bytes, i * 2, sample_int)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)

    return wav_path.resolve()
