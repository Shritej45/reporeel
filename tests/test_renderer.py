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
    render_video,
    resolve_dry_run_output,
)
from gitreel.scanner import CommitSummary, DiffLine, FeatureItem, FileEntry, RepoData
from gitreel.voiceover import VoiceoverResult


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
        cta="Star acme/sample on GitHub",
        owner="acme",
        stars=42,
        forks=5,
        language="Python",
        version="0.1.0",
        file_tree=(FileEntry("app.py", "file", True),),
    )


def test_resolve_dry_run_output() -> None:
    assert resolve_dry_run_output(Path("launch.mp4")) == Path("launch.html")
    assert resolve_dry_run_output(Path("out/preview")) == Path("out/preview.html")
    assert resolve_dry_run_output(Path("custom.html")) == Path("custom.html")


def test_build_ffmpeg_command_audio_and_voice_combinations(tmp_path: Path) -> None:
    cmd_silent = build_ffmpeg_command("ffmpeg", Path("launch.mp4"), fps=30)
    assert "-c:a" not in cmd_silent
    assert "libx264" in cmd_silent

    wav = tmp_path / "sfx.wav"
    cmd_sfx_only = build_ffmpeg_command("ffmpeg", Path("launch.mp4"), fps=30, audio_path=wav)
    assert str(wav) in cmd_sfx_only
    assert "aac" in cmd_sfx_only
    assert "sidechaincompress" not in " ".join(cmd_sfx_only)

    vo = tmp_path / "vo.mp3"
    cmd_mixed = build_ffmpeg_command(
        "ffmpeg",
        Path("launch.mp4"),
        fps=30,
        duration_seconds=21,
        audio_path=wav,
        voice_path=vo,
    )
    joined = " ".join(cmd_mixed)
    assert str(wav) in joined
    assert str(vo) in joined
    assert "sidechaincompress" in joined
    assert "apad=whole_dur=21" in joined
    assert "-c:a aac -b:a 192k" in joined

    cmd_vo_only = build_ffmpeg_command("ffmpeg", Path("launch.mp4"), fps=30, voice_path=vo)
    assert str(vo) in cmd_vo_only
    assert "adelay=450:all=1" in " ".join(cmd_vo_only)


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
        style="bento",
        dry_run=True,
    )
    assert out == (tmp_path / "launch.html").resolve()
    assert out.is_file()
    content = out.read_text(encoding="utf-8")
    assert 'data-format="9:16"' in content
    assert 'data-theme="light"' in content
    assert 'data-style="bento"' in content


def test_render_video_requires_ffmpeg_when_not_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: None)
    with pytest.raises(RenderError, match="FFmpeg was not found"):
        render_video(_sample_repo(), output=tmp_path / "launch.mp4", dry_run=False)


def test_render_video_frame_stepping_voice_fallback_and_audio_mux(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: "ffmpeg")

    recorded_times: list[float] = []
    progress_calls: list[tuple[int, int]] = []
    warnings: list[str] = []
    captured_cmds: list[list[str]] = []
    stdin_buf = io.BytesIO()

    def fake_synthesize(repo: RepoData, out_path: str | Path, **kwargs: object) -> VoiceoverResult:
        return VoiceoverResult(
            path=None,
            script="fallback test",
            voice="en-US-ChristopherNeural",
            warning="offline fallback",
        )

    monkeypatch.setattr(renderer, "synthesize_voiceover", fake_synthesize)

    class FakeStdin:
        closed = False

        def write(self, data: bytes) -> int:
            return stdin_buf.write(data)

        def flush(self) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    def fake_popen(cmd: list[str], **kwargs: object) -> SimpleNamespace:
        captured_cmds.append(cmd)
        return SimpleNamespace(
            stdin=FakeStdin(),
            stderr=io.BytesIO(b""),
            wait=lambda timeout=60: 0,
            poll=lambda: 0,
            kill=lambda: None,
        )

    monkeypatch.setattr(renderer.subprocess, "Popen", fake_popen)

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
        include_audio=True,
        include_voice=True,
        fps=5,
        duration_seconds=2,
        on_progress=lambda cur, total: progress_calls.append((cur, total)),
        on_warning=warnings.append,
    )

    assert result == out_mp4.resolve()
    assert warnings == ["offline fallback"]
    assert len(recorded_times) == 10
    assert "aac" in captured_cmds[0]
    assert progress_calls[-1] == (10, 10)
    assert stdin_buf.getvalue().count(b"FRAME") == 10
