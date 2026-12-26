"""Memory-safe virtual-time Playwright + FFmpeg MP4 renderer with duration-guarded audio muxing."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from reporeel.audio import generate_soundtrack
from reporeel.scanner import RepoData
from reporeel.template import StyleName, ThemeName, VideoFormat, get_dimensions, render_html
from reporeel.timeline import DURATION_SECONDS, FPS, compute_key_tap_times
from reporeel.voiceover import DEFAULT_VOICE, synthesize_voiceover

DEFAULT_VOICE_MARGIN_SECONDS = 1.5
DEFAULT_MAX_ATEMPO = 1.18
DEFAULT_VOICE_DELAY_MS = 350


class RenderError(RuntimeError):
    """Raised when FFmpeg, Playwright, or video encoding fails."""


@dataclass(frozen=True)
class AudioDurationPlan:
    """Computed tempo scaling and outro video padding to prevent voiceover clipping."""

    atempo: float
    pad_seconds: float
    target_duration: float


def compute_duration_guard(
    video_duration: float,
    voice_duration: float,
    *,
    margin: float = DEFAULT_VOICE_MARGIN_SECONDS,
    max_atempo: float = DEFAULT_MAX_ATEMPO,
    voice_delay_ms: int = DEFAULT_VOICE_DELAY_MS,
) -> AudioDurationPlan:
    """Compute safe `atempo` (<= 1.18x) and outro `tpad` duration so speech finishes before end."""
    base_video = max(1.0, float(video_duration))
    if voice_duration <= 0:
        return AudioDurationPlan(atempo=1.0, pad_seconds=0.0, target_duration=round(base_video, 3))

    delay_sec = max(0, int(voice_delay_ms)) / 1000.0
    limit = max(0.5, base_video - margin)

    if voice_duration <= limit and (voice_duration + delay_sec) <= limit:
        return AudioDurationPlan(atempo=1.0, pad_seconds=0.0, target_duration=round(base_video, 3))

    available_window = max(0.5, limit - delay_sec)
    raw_tempo = voice_duration / available_window
    ceiled_tempo = math.ceil(raw_tempo * 10000.0) / 10000.0
    atempo = min(max_atempo, max(1.0, ceiled_tempo))

    sped_end = delay_sec + (voice_duration / atempo)
    raw_pad = max(0.0, (sped_end + margin) - base_video)
    pad_seconds = 0.0 if raw_pad < 0.015 else round(raw_pad, 3)
    target_duration = round(base_video + pad_seconds, 3)

    return AudioDurationPlan(
        atempo=atempo,
        pad_seconds=pad_seconds,
        target_duration=target_duration,
    )


def resolve_dry_run_output(output_path: Path) -> Path:
    """Resolve the HTML preview destination path when `--dry-run` is enabled."""
    if not output_path.suffix:
        return output_path.with_suffix(".html")
    if output_path.suffix.lower() == ".mp4":
        return output_path.with_suffix(".html")
    return output_path


def find_ffmpeg() -> str:
    """Locate the `ffmpeg` binary on PATH or raise a helpful `RenderError`."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RenderError(
            "FFmpeg was not found on PATH. Install FFmpeg (e.g. `winget install Gyan.FFmpeg`, "
            "`brew install ffmpeg`, or `apt install ffmpeg`) or run with `--dry-run` for an HTML preview."
        )
    return ffmpeg_bin


def find_ffprobe(ffmpeg_bin: str | None = None) -> str | None:
    """Locate `ffprobe` on PATH or alongside `ffmpeg_bin`."""
    found = shutil.which("ffprobe")
    if found:
        return found
    if ffmpeg_bin:
        ffmpeg_dir = Path(ffmpeg_bin).parent
        for name in ("ffprobe.exe", "ffprobe"):
            candidate = ffmpeg_dir / name
            if candidate.is_file():
                return str(candidate)
    return None


def probe_media_duration(ffprobe_bin: str | None, media_path: Path) -> float | None:
    """Probe exact media file duration in seconds using `ffprobe`, or return None."""
    if not ffprobe_bin or not media_path.is_file():
        return None
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        return None
    try:
        val = float(proc.stdout.strip())
    except ValueError:
        return None
    return val if val > 0 else None


def build_video_pipe_command(
    ffmpeg_bin: str,
    output_path: Path,
    *,
    fps: int = FPS,
) -> list[str]:
    """Build the Stage-1 FFmpeg command that reads PNG frames via stdin into H.264 MP4."""
    return [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        "-threads",
        "2",
        str(output_path),
    ]


def build_mux_command(
    ffmpeg_bin: str,
    video_path: Path,
    output_path: Path,
    *,
    duration_plan: AudioDurationPlan,
    audio_path: Path | None = None,
    voice_path: Path | None = None,
    voice_delay_ms: int = DEFAULT_VOICE_DELAY_MS,
) -> list[str]:
    """Build Stage-2 FFmpeg command to mux video + ducked SFX + duration-guarded voiceover."""
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
    ]

    filter_parts: list[str] = []
    needs_video_pad = duration_plan.pad_seconds > 0.001

    if needs_video_pad:
        filter_parts.append(
            f"[0:v]tpad=stop_mode=clone:stop_duration={duration_plan.pad_seconds:.3f}[vout]"
        )

    sfx_idx: int | None = None
    vo_idx: int | None = None
    next_idx = 1

    if audio_path is not None:
        cmd.extend(["-i", str(audio_path)])
        sfx_idx = next_idx
        next_idx += 1

    if voice_path is not None:
        cmd.extend(["-i", str(voice_path)])
        vo_idx = next_idx
        next_idx += 1

    if vo_idx is not None:
        atempo_filter = (
            f"atempo={duration_plan.atempo:.4f},"
            if duration_plan.atempo > 1.0001
            else ""
        )
        filter_parts.append(
            f"[{vo_idx}:a]aresample=44100,aformat=channel_layouts=stereo,{atempo_filter}"
            f"adelay={voice_delay_ms}:all=1,apad=whole_dur={duration_plan.target_duration:.3f},"
            "volume=1.08[vo_raw]"
        )

    if sfx_idx is not None and vo_idx is not None:
        filter_parts.append(
            f"[{sfx_idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"apad=whole_dur={duration_plan.target_duration:.3f}[sfx_in]"
        )
        filter_parts.append("[vo_raw]asplit=2[vo_mix][vo_sc]")
        filter_parts.append(
            "[sfx_in][vo_sc]sidechaincompress=threshold=0.025:ratio=4:attack=35:release=320:makeup=1[sfx_ducked]"
        )
        filter_parts.append(
            "[sfx_ducked][vo_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )
    elif vo_idx is not None:
        filter_parts.append("[vo_raw]alimiter=limit=0.95[aout]")
    elif sfx_idx is not None:
        filter_parts.append(
            f"[{sfx_idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"apad=whole_dur={duration_plan.target_duration:.3f}[aout]"
        )

    if filter_parts:
        cmd.extend(["-filter_complex", ";".join(filter_parts)])

    if needs_video_pad:
        cmd.extend(
            [
                "-map",
                "[vout]",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "medium",
                "-crf",
                "18",
            ]
        )
    else:
        cmd.extend(["-map", "0:v:0", "-c:v", "copy"])

    if sfx_idx is not None or vo_idx is not None:
        cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-shortest"])

    cmd.extend(["-movflags", "+faststart", "-threads", "2", str(output_path)])
    return cmd


def build_ffmpeg_command(
    ffmpeg_bin: str,
    output_path: Path,
    *,
    fps: int = FPS,
    duration_seconds: int = DURATION_SECONDS,
    audio_path: Path | None = None,
    voice_path: Path | None = None,
) -> list[str]:
    """Compatibility helper returning either video-pipe or mux command flags."""
    if audio_path is None and voice_path is None:
        return build_video_pipe_command(ffmpeg_bin, output_path, fps=fps)
    return build_mux_command(
        ffmpeg_bin,
        Path("temp_video.mp4"),
        output_path,
        duration_plan=AudioDurationPlan(1.0, 0.0, float(duration_seconds)),
        audio_path=audio_path,
        voice_path=voice_path,
    )


def render_video(
    repo: RepoData,
    output: str | Path = "launch.mp4",
    *,
    fmt: VideoFormat = "16:9",
    theme: ThemeName = "dark",
    style: StyleName = "github",
    accent: str = "auto",
    dry_run: bool = False,
    include_audio: bool = True,
    include_voice: bool = True,
    voice: str = DEFAULT_VOICE,
    custom_script: str | None = None,
    sfx_dir: str | Path | None = None,
    fps: int = FPS,
    duration_seconds: int = DURATION_SECONDS,
    on_progress: Callable[[int, int], None] | None = None,
    on_warning: Callable[[str], None] | None = None,
) -> Path:
    """Render a 30fps MP4 via Playwright virtual-time stepping with audio-duration guard."""
    if fps <= 0:
        raise ValueError("fps must be positive.")
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive.")

    html_content = render_html(repo, fmt=fmt, theme=theme, style=style, accent=accent)
    output_path = Path(output)

    if dry_run:
        preview_path = resolve_dry_run_output(output_path)
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_path.write_text(html_content, encoding="utf-8")
        return preview_path.resolve()

    ffmpeg_bin = find_ffmpeg()
    ffprobe_bin = find_ffprobe(ffmpeg_bin)

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise RenderError(
            "Playwright is not installed. Run `pip install playwright` and `playwright install chromium`."
        ) from exc

    width, height = get_dimensions(fmt)
    total_frames = fps * duration_seconds
    output_path.parent.mkdir(parents=True, exist_ok=True)

    temp_html_path: Path | None = None
    temp_video_path: Path | None = None
    temp_wav_path: Path | None = None
    temp_voice_path: Path | None = None
    ffmpeg_proc: subprocess.Popen[bytes] | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".html",
            prefix="reporeel_",
            delete=False,
        ) as handle:
            handle.write(html_content)
            temp_html_path = Path(handle.name)

        if include_voice:
            with tempfile.NamedTemporaryFile(
                suffix=".mp3",
                prefix="reporeel_vo_",
                delete=False,
            ) as vo_handle:
                candidate_voice_path = Path(vo_handle.name)

            vo_result = synthesize_voiceover(
                repo,
                candidate_voice_path,
                voice=voice,
                custom_script=custom_script,
                enabled=True,
            )
            if vo_result.warning and on_warning is not None:
                on_warning(vo_result.warning)
            temp_voice_path = vo_result.path
            if temp_voice_path is None and candidate_voice_path.exists():
                try:
                    candidate_voice_path.unlink()
                except OSError:
                    pass

        needs_mux = include_audio or temp_voice_path is not None
        if needs_mux:
            with tempfile.NamedTemporaryFile(
                suffix=".mp4",
                prefix="reporeel_vid_",
                delete=False,
            ) as vid_handle:
                temp_video_path = Path(vid_handle.name)
            stage1_target = temp_video_path
        else:
            stage1_target = output_path

        stage1_cmd = build_video_pipe_command(ffmpeg_bin, stage1_target, fps=fps)
        ffmpeg_proc = subprocess.Popen(
            stage1_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-dev-shm-usage",
                        "--disable-gpu-sandbox",
                        "--no-sandbox",
                        "--disable-background-timer-throttling",
                        "--disable-renderer-backgrounding",
                        "--disable-extensions",
                        "--mute-audio",
                    ],
                )
            except PlaywrightError as exc:
                msg = str(exc)
                if "Executable doesn't exist" in msg or "playwright install" in msg:
                    raise RenderError(
                        "Playwright Chromium browser is not installed. Run `playwright install chromium`."
                    ) from exc
                raise RenderError(f"Failed to launch headless Chromium: {msg}") from exc

            try:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=1,
                    reduced_motion="reduce",
                )
                page = context.new_page()
                page.add_init_script("window.__REPOREEL_CAPTURE__ = true;")
                page.goto(temp_html_path.as_uri(), wait_until="load")

                assert ffmpeg_proc.stdin is not None
                for frame_idx in range(total_frames):
                    t_sec = frame_idx / fps
                    page.evaluate("t => window.__reporeelRenderAt(t)", t_sec)
                    png_bytes = page.screenshot(type="png", animations="disabled")
                    try:
                        ffmpeg_proc.stdin.write(png_bytes)
                    except BrokenPipeError as exc:
                        stderr_msg = ""
                        if ffmpeg_proc.stderr is not None:
                            stderr_msg = ffmpeg_proc.stderr.read().decode("utf-8", errors="replace").strip()
                        raise RenderError(
                            f"FFmpeg terminated early while receiving frames: {stderr_msg or exc}"
                        ) from exc

                    if on_progress is not None:
                        on_progress(frame_idx + 1, total_frames)

                ffmpeg_proc.stdin.flush()
                ffmpeg_proc.stdin.close()
                ffmpeg_proc.stdin = None
            finally:
                browser.close()

        stderr_bytes = ffmpeg_proc.stderr.read() if ffmpeg_proc.stderr is not None else b""
        return_code = ffmpeg_proc.wait(timeout=60)
        if return_code != 0:
            err_text = stderr_bytes.decode("utf-8", errors="replace").strip()
            raise RenderError(f"FFmpeg video encode exited with status {return_code}: {err_text}")

        if not needs_mux:
            return output_path.resolve()

        # Probe exact rendered video and voice durations before final muxing.
        assert temp_video_path is not None
        probed_video_dur = probe_media_duration(ffprobe_bin, temp_video_path) or float(duration_seconds)
        probed_voice_dur = (
            probe_media_duration(ffprobe_bin, temp_voice_path)
            if temp_voice_path is not None
            else None
        )

        if probed_voice_dur is not None:
            duration_plan = compute_duration_guard(probed_video_dur, probed_voice_dur)
        else:
            duration_plan = AudioDurationPlan(
                atempo=1.0,
                pad_seconds=0.0,
                target_duration=round(probed_video_dur, 3),
            )

        if include_audio:
            with tempfile.NamedTemporaryFile(
                suffix=".wav",
                prefix="reporeel_sfx_",
                delete=False,
            ) as wav_handle:
                temp_wav_path = Path(wav_handle.name)
            generate_soundtrack(
                temp_wav_path,
                duration_seconds=duration_plan.target_duration,
                key_tap_times=compute_key_tap_times(repo.install_command),
                sfx_dir=sfx_dir,
            )

        mux_cmd = build_mux_command(
            ffmpeg_bin,
            temp_video_path,
            output_path,
            duration_plan=duration_plan,
            audio_path=temp_wav_path,
            voice_path=temp_voice_path,
        )
        mux_proc = subprocess.run(
            mux_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if mux_proc.returncode != 0:
            raise RenderError(
                f"FFmpeg audio/video mux exited with status {mux_proc.returncode}: {mux_proc.stderr.strip()}"
            )

        return output_path.resolve()
    finally:
        if ffmpeg_proc is not None:
            if ffmpeg_proc.stdin is not None and not ffmpeg_proc.stdin.closed:
                try:
                    ffmpeg_proc.stdin.close()
                except OSError:
                    pass
            if ffmpeg_proc.poll() is None:
                ffmpeg_proc.kill()
                ffmpeg_proc.wait(timeout=10)
        for tmp in (temp_html_path, temp_video_path, temp_wav_path, temp_voice_path):
            if tmp is not None and tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
