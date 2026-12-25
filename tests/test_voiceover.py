"""Unit tests for gitreel.voiceover."""

from __future__ import annotations

import builtins
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitreel.scanner import CommitSummary, DiffLine, FeatureItem, RepoData
from gitreel.voiceover import (
    DEFAULT_VOICE,
    build_narration_script,
    classify_repo_type,
    synthesize_voiceover,
)


def _make_repo(
    *,
    name: str = "demo",
    stars: int = 0,
    language: str = "Python",
    tagline: str = "Fast developer tool.",
    install_command: str = "pip install demo",
    topics: tuple[str, ...] = (),
) -> RepoData:
    return RepoData(
        name=name,
        tagline=tagline,
        install_command=install_command,
        features=(FeatureItem("Clean", "Modular design."),),
        commit=CommitSummary(
            short_hash="abc1234",
            subject="feat: core",
            author="Dev",
            relative_date="1d ago",
            files_changed=1,
            insertions=10,
            deletions=2,
            diff_file="main.py",
            diff_lines=(DiffLine("add", "+ok"),),
        ),
        github_url=f"https://github.com/acme/{name}",
        cta=f"Star acme/{name}",
        owner="acme",
        stars=stars,
        forks=10,
        language=language,
        topics=topics,
    )


def test_classify_repo_type_and_scripts() -> None:
    mega = _make_repo(
        name="uv",
        stars=93_809,
        language="Rust",
        tagline="An extremely fast Python package manager.",
        install_command="curl -LsSf https://astral.sh/uv/install.sh | sh",
    )
    assert classify_repo_type(mega) == "mega_repo"
    mega_script = build_narration_script(mega)
    assert "over 93 thousand GitHub stars" in mega_script
    assert "https://" not in mega_script
    assert len(mega_script.split()) < 60

    cli_repo = _make_repo(name="ripgrep", stars=200, language="Rust", topics=("cli",), install_command="cargo install ripgrep")
    assert classify_repo_type(cli_repo) == "cli_tool"
    assert "cargo install ripgrep" in build_narration_script(cli_repo)

    fw_repo = _make_repo(name="spark", stars=500, language="TypeScript", tagline="Full-stack web framework.")
    assert classify_repo_type(fw_repo) == "framework"

    lib_repo = _make_repo(name="httpx-helper", stars=120, language="Python", tagline="Tiny retry helper.")
    assert classify_repo_type(lib_repo) == "library"


def test_synthesize_voiceover_disabled_and_custom_script(tmp_path: Path) -> None:
    repo = _make_repo()
    res = synthesize_voiceover(
        repo,
        tmp_path / "vo.mp3",
        custom_script="Custom narration text.",
        enabled=False,
    )
    assert res.path is None
    assert res.script == "Custom narration text."
    assert res.warning is None
    assert res.voice == DEFAULT_VOICE


def test_synthesize_voiceover_missing_dependency_falls_back_gracefully(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "edge_tts":
            raise ImportError("No module named 'edge_tts'")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "edge_tts", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)

    res = synthesize_voiceover(_make_repo(), tmp_path / "vo.mp3", enabled=True)
    assert res.path is None
    assert res.warning is not None
    assert "edge-tts" in res.warning


def test_synthesize_voiceover_mocked_edge_tts_writes_audio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeCommunicate:
        def __init__(self, text: str, voice: str) -> None:
            self.text = text
            self.voice = voice

        async def save(self, out_file: str) -> None:
            Path(out_file).write_bytes(b"ID3FAKEAUDIO")

    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=FakeCommunicate))

    out = tmp_path / "vo.mp3"
    res = synthesize_voiceover(_make_repo(), out, voice="en-US-JennyNeural", enabled=True)
    assert res.warning is None
    assert res.path == out.resolve()
    assert out.read_bytes() == b"ID3FAKEAUDIO"
