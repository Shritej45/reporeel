"""Unit tests for gitreel.renderer."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitreel import renderer
from gitreel.renderer import (
    RenderError,
    build_ffmpeg_command,
    resolve_dry_run_output,
    render_video,
)
from gitreel.scanner import CommitSummary, DiffLine, FeatureItem, RepoData


def _sample_repo() -> RepoData:
    return RepoData(
        name="sample",
        tagline="Local video renderer.",
        install_command="pip install sample",
        features=(
            FeatureItem("Fast", "Low memory usage."),
            FeatureItem("Local", "No cloud keys."),
            FeatureItem("Crisp", "30fps H.264 output."),
        ),
        commit=CommitSummary(
            short_hash="deadbeef",
            subject="feat: initial commit",
            author="Dev",
            relative_date="1m ago",
            files_changed=1,
            insertions=5,
            deletions=0,
            diff_file="app.py",
            diff_lines=(DiffLine("add", "+print('hi')"),),
        ),
        github_url="https://github.com/acme/sample",
        cta="Try sample",
        language="Python",
        version="0.1.0",
    )


def test_resolve_dry_run_output() -> None:
    assert resolve_dry_run_output(Path("launch.mp4")) == Path("launch.html")
    assert resolve_dry_run_output(Path("out/preview")) == Path("out/preview.html")
    assert resolve_dry_run_output(Path("custom.html")) == Path("custom.html")


def test_build_ffmpeg_command() -> None:
    cmd = build_ffmpeg_command("ffmpeg", Path("launch.mp4"), fps=30)
    assert cmd[0] == "ffmpeg"
    assert "image2pipe" in cmd
    assert "libx264" in cmd
    assert "yuv420p" in cmd
    assert "+faststart" in cmd
    assert cmd[-1] == "launch.mp4"


def test_dry_run_writes_html_without_ffmpeg(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: None)
    out = render_video(
        _sample_repo(),
        output=tmp_path / "launch.mp4",
        fmt="9:16",
        theme="light",
        dry_run=True,
    )
    assert out == (tmp_path / "launch.html").resolve()
    assert out.is_file()
    content = out.read_text(encoding="utf-8")
    assert 'data-format="9:16"' in content
    assert 'data-theme="light"' in content


def test_render_video_requires_ffmpeg_when_not_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: None)
    with pytest.raises(RenderError, match="FFmpeg was not found"):
        render_video(_sample_repo(), output=tmp_path / "launch.mp4", dry_run=False)


def test_render_video_virtual_time_frame_stepping_and_pipe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: "ffmpeg")

    recorded_times: list[float] = []
    progress_calls: list[tuple[int, int]] = []
    stdin_buf = io.BytesIO()

    class FakeStdin:
        closed = False

        def write(self, data: bytes) -> int:
            return stdin_buf.write(data)

        def flush(self) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    fake_proc = SimpleNamespace(
        stdin=FakeStdin(),
        stderr=io.BytesIO(b""),
        wait=lambda timeout=60: 0,
        poll=lambda: 0,
        kill=lambda: None,
    )
    monkeypatch.setattr(renderer.subprocess, "Popen", lambda *a, **kw: fake_proc)

    class FakePage:
        def add_init_script(self, script: str) -> None:
            assert "__GITREEL_CAPTURE__" in script

        def goto(self, uri: str, wait_until: str = "load") -> None:
            assert uri.startswith("file://")

        def evaluate(self, expr: str, arg: float) -> None:
            recorded_times.append(arg)

        def screenshot(self, **kwargs: object) -> bytes:
            return b"\x89PNG\r\n\x1a\nFRAME"

    class FakeContext:
        def new_page(self) -> FakePage:
            return FakePage()

    class FakeBrowser:
        def new_context(self, **kwargs: object) -> FakeContext:
            assert kwargs["viewport"] == {"width": 1920, "height": 1080}
            return FakeContext()

        def close(self) -> None:
            pass

    class FakeChromium:
        def launch(self, **kwargs: object) -> FakeBrowser:
            return FakeBrowser()

    class FakePlaywrightCM:
        def __enter__(self) -> SimpleNamespace:
            return SimpleNamespace(chromium=FakeChromium())

        def __exit__(self, *args: object) -> None:
            pass

    fake_sync_api = SimpleNamespace(
        sync_playwright=lambda: FakePlaywrightCM(),
        Error=RuntimeError,
    )
    monkeypatch.setitem(sys.modules, "playwright", SimpleNamespace(sync_api=fake_sync_api))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake_sync_api)

    out_mp4 = tmp_path / "out.mp4"
    result = render_video(
        _sample_repo(),
        output=out_mp4,
        fps=5,
        duration_seconds=2,
        on_progress=lambda cur, total: progress_calls.append((cur, total)),
    )

    assert result == out_mp4.resolve()
    assert len(recorded_times) == 10
    assert recorded_times[0] == 0.0
    assert recorded_times[-1] == pytest.approx(1.8)
    assert progress_calls[-1] == (10, 10)
    assert stdin_buf.getvalue().count(b"FRAME") == 10
