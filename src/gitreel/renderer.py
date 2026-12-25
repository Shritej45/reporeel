"""Memory-safe virtual-time Playwright + FFmpeg MP4 renderer for gitreel."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from gitreel.scanner import RepoData
from gitreel.template import (
    DURATION_SECONDS,
    FPS,
    ThemeName,
    VideoFormat,
    get_dimensions,
    render_html,
)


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
) -> list[str]:
    """Build the FFmpeg command for streaming PNG frames via stdin into H.264 MP4."""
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


def render_video(
    repo: RepoData,
    output: str | Path = "launch.mp4",
    *,
    fmt: VideoFormat = "16:9",
    theme: ThemeName = "dark",
    dry_run: bool = False,
    fps: int = FPS,
    duration_seconds: int = DURATION_SECONDS,
    on_progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Render a 30fps MP4 via Playwright virtual-time stepping or output HTML on `--dry-run`."""
    if fps <= 0:
        raise ValueError("fps must be positive.")
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive.")

    html_content = render_html(repo, fmt=fmt, theme=theme)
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

        ffmpeg_cmd = build_ffmpeg_command(ffmpeg_bin, output_path, fps=fps)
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
        if temp_html_path is not None and temp_html_path.exists():
            try:
                temp_html_path.unlink()
            except OSError:
                pass
