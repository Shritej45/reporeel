"""Memory-safe virtual-time Playwright + FFmpeg MP4 renderer with SFX & voiceover ducking."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from gitreel.audio import generate_soundtrack
from gitreel.scanner import RepoData
from gitreel.template import StyleName, ThemeName, VideoFormat, get_dimensions, render_html
from gitreel.timeline import DURATION_SECONDS, FPS, compute_key_tap_times
from gitreel.voiceover import DEFAULT_VOICE, synthesize_voiceover


class RenderError(RuntimeError):
    """Raised when FFmpeg, Playwright, or video encoding fails."""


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


def build_ffmpeg_command(
    ffmpeg_bin: str,
    output_path: Path,
    *,
    fps: int = FPS,
    duration_seconds: int = DURATION_SECONDS,
    audio_path: Path | None = None,
    voice_path: Path | None = None,
) -> list[str]:
    """Build the FFmpeg command for piping PNG frames and muxing ducked SFX + voiceover."""
    cmd = [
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
    ]

    if audio_path is not None and voice_path is not None:
        filter_graph = (
            "[1:a]aresample=44100,aformat=channel_layouts=stereo[sfx_in];"
            f"[2:a]aresample=44100,aformat=channel_layouts=stereo,adelay=450:all=1,"
            f"apad=whole_dur={duration_seconds},volume=1.08[vo_raw];"
            "[vo_raw]asplit=2[vo_mix][vo_sc];"
            "[sfx_in][vo_sc]sidechaincompress=threshold=0.025:ratio=4:attack=35:release=320:makeup=1[sfx_ducked];"
            "[sfx_ducked][vo_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )
        cmd.extend(
            [
                "-i",
                str(audio_path),
                "-i",
                str(voice_path),
                "-filter_complex",
                filter_graph,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
            ]
        )
    elif audio_path is not None:
        cmd.extend(["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"])
    elif voice_path is not None:
        filter_graph = (
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,adelay=450:all=1,"
            f"apad=whole_dur={duration_seconds},alimiter=limit=0.95[aout]"
        )
        cmd.extend(
            [
                "-i",
                str(voice_path),
                "-filter_complex",
                filter_graph,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
            ]
        )

    cmd.extend(
        [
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

    if audio_path is not None or voice_path is not None:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])

    cmd.extend(
        [
            "-movflags",
            "+faststart",
            "-threads",
            "2",
            str(output_path),
        ]
    )
    return cmd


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
    """Render a 30fps MP4 via Playwright virtual-time stepping or output HTML on `--dry-run`."""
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
    temp_wav_path: Path | None = None
    temp_voice_path: Path | None = None
    ffmpeg_proc: subprocess.Popen[bytes] | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".html",
            prefix="gitreel_",
            delete=False,
        ) as handle:
            handle.write(html_content)
            temp_html_path = Path(handle.name)

        if include_voice:
            with tempfile.NamedTemporaryFile(
                suffix=".mp3",
                prefix="gitreel_vo_",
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

        if include_audio:
            with tempfile.NamedTemporaryFile(
                suffix=".wav",
                prefix="gitreel_sfx_",
                delete=False,
            ) as wav_handle:
                temp_wav_path = Path(wav_handle.name)
            generate_soundtrack(
                temp_wav_path,
                duration_seconds=float(duration_seconds),
                key_tap_times=compute_key_tap_times(repo.install_command),
                sfx_dir=sfx_dir,
            )

        ffmpeg_cmd = build_ffmpeg_command(
            ffmpeg_bin,
            output_path,
            fps=fps,
            duration_seconds=duration_seconds,
            audio_path=temp_wav_path,
            voice_path=temp_voice_path,
        )
        ffmpeg_proc = subprocess.Popen(
            ffmpeg_cmd,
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
                page.add_init_script("window.__GITREEL_CAPTURE__ = true;")
                page.goto(temp_html_path.as_uri(), wait_until="load")

                assert ffmpeg_proc.stdin is not None
                for frame_idx in range(total_frames):
                    t_sec = frame_idx / fps
                    page.evaluate("t => window.__gitreelRenderAt(t)", t_sec)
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
            raise RenderError(f"FFmpeg exited with status {return_code}: {err_text}")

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
        for tmp in (temp_html_path, temp_wav_path, temp_voice_path):
            if tmp is not None and tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
