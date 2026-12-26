"""Regression tests for reporeel.voiceover and audio-duration guard math."""

from __future__ import annotations

import builtins
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from reporeel.renderer import compute_duration_guard
from reporeel.scanner import CommitSummary, DiffLine, FeatureItem, FileEntry, RepoData
from reporeel.voiceover import (
    DEFAULT_TTS_RATE,
    DEFAULT_VOICE,
    MAX_SCRIPT_WORDS,
    build_narration_script,
    classify_repo_type,
    sanitize_for_tts,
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
    file_tree: tuple[FileEntry, ...] = (),
    has_skill_md: bool = False,
    has_pyproject: bool = False,
    has_package_json: bool = False,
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
        file_tree=file_tree,
        has_skill_md=has_skill_md,
        has_pyproject=has_pyproject,
        has_package_json=has_package_json,
    )


def test_sanitize_for_tts_handles_slugs_slashes_acronyms_emojis_and_markdown() -> None:
    raw = "🚀 **ui-ux-pro-max-skill** — `UI/UX` & CI/CD `CLI` API SDK SQL MCP AI tool [docs](https://example.com)!"
    cleaned = sanitize_for_tts(raw)

    assert "ui ux pro max skill" in cleaned
    assert "UI and UX" in cleaned
    assert "C I C D" in cleaned
    assert "C L I" in cleaned
    assert "A P I" in cleaned
    assert "S D K" in cleaned
    assert "S Q L" in cleaned
    assert "M C P" in cleaned
    assert "A I" in cleaned
    assert "🚀" not in cleaned
    assert "`" not in cleaned
    assert "**" not in cleaned
    assert "https://" not in cleaned


def test_classify_repo_type_ignores_misleading_github_language() -> None:
    skill_repo = _make_repo(
        name="ui-ux-pro-max-skill",
        stars=171_542,
        language="Python",
        tagline="An AI skill that provides design intelligence for building professional UI/UX across multiple platforms.",
        install_command="npm install -g ui-ux-pro-max-cli",
        topics=("ai-skills", "claude-code"),
        file_tree=(FileEntry(".claude", "dir", False), FileEntry("SKILL.md", "file", False)),
        has_skill_md=True,
    )
    assert classify_repo_type(skill_repo) == "agent-skill"
    script = build_narration_script(skill_repo)
    assert len(script.split()) <= MAX_SCRIPT_WORDS
    assert "Python" not in script
    assert "agent skill" in script
    assert "ui ux pro max skill" in script
    assert "UI and UX" in script

    cli_repo = _make_repo(
        name="uv",
        stars=93_809,
        language="Rust",
        tagline="An extremely fast Python package and project manager, written in Rust.",
        install_command="curl -LsSf https://astral.sh/uv/install.sh | sh",
    )
    assert classify_repo_type(cli_repo) == "cli-tool"
    cli_script = build_narration_script(cli_repo)
    assert len(cli_script.split()) <= MAX_SCRIPT_WORDS
    assert "C L I tool" in cli_script

    fw_repo = _make_repo(name="spark", stars=500, language="TypeScript", tagline="Full-stack web framework.")
    assert classify_repo_type(fw_repo) == "web-framework"
    assert len(build_narration_script(fw_repo).split()) <= MAX_SCRIPT_WORDS

    app_repo = _make_repo(name="studio", stars=300, language="Rust", tagline="Fast desktop app for developers.")
    assert classify_repo_type(app_repo) == "app"
    assert len(build_narration_script(app_repo).split()) <= MAX_SCRIPT_WORDS

    lib_repo = _make_repo(name="httpx-helper", stars=120, language="Python", tagline="Tiny retry helper.", has_pyproject=True)
    assert classify_repo_type(lib_repo) == "library"
    assert len(build_narration_script(lib_repo).split()) <= MAX_SCRIPT_WORDS


def test_duration_guard_computes_atempo_and_outro_padding() -> None:
    # Fits comfortably -> no speedup, no padding
    ok = compute_duration_guard(video_duration=21.0, voice_duration=15.0)
    assert ok.atempo == 1.0
    assert ok.pad_seconds == 0.0
    assert ok.target_duration == 21.0

    # Slightly over limit -> uses atempo <= 1.18 without padding video
    sped = compute_duration_guard(video_duration=21.0, voice_duration=20.2)
    assert 1.0 < sped.atempo <= 1.18
    assert sped.pad_seconds == 0.0
    assert sped.target_duration == 21.0

    # Much longer than video -> caps atempo at 1.18 and adds tpad outro freeze
    padded = compute_duration_guard(video_duration=21.0, voice_duration=26.0)
    assert padded.atempo == 1.18
    assert padded.pad_seconds > 0.0
    assert padded.target_duration == pytest.approx(21.0 + padded.pad_seconds, abs=0.001)
    assert (0.35 + 26.0 / padded.atempo) <= (padded.target_duration - 1.5 + 0.01)


def test_synthesize_voiceover_disabled_and_custom_script(tmp_path: Path) -> None:
    repo = _make_repo()
    res = synthesize_voiceover(
        repo,
        tmp_path / "vo.mp3",
        custom_script="**UI/UX** CLI tool!",
        enabled=False,
    )
    assert res.path is None
    assert res.script == "UI and UX C L I tool!"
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


def test_synthesize_voiceover_passes_plus_8_rate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, str, str]] = []

    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str = "+0%") -> None:
            seen.append((text, voice, rate))

        async def save(self, out_file: str) -> None:
            Path(out_file).write_bytes(b"ID3FAKEAUDIO")

    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=FakeCommunicate))

    out = tmp_path / "vo.mp3"
    res = synthesize_voiceover(_make_repo(), out, voice="en-US-JennyNeural", enabled=True)
    assert res.warning is None
    assert res.path == out.resolve()
    assert seen and seen[0][2] == DEFAULT_TTS_RATE
    assert seen[0][1] == "en-US-JennyNeural"
