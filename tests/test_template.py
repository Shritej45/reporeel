"""Unit tests for reporeel.template."""

from __future__ import annotations

import pytest

from reporeel.scanner import CommitSummary, DiffLine, FeatureItem, FileEntry, RepoData
from reporeel.template import get_dimensions, render_html, resolve_adaptive_palette


def _sample_repo(
    *,
    subject: str = "feat: add Screen Studio zoom",
    language: str = "Python",
    topics: tuple[str, ...] = ("python", "cli", "video"),
) -> RepoData:
    return RepoData(
        name="demo-reel",
        tagline="Turn any Git repo into a Screen Studio showcase.",
        install_command="pip install demo-reel",
        features=(
            FeatureItem("Zero Cloud Keys", "Runs locally using Playwright and FFmpeg."),
            FeatureItem("Cursor & Zoom", "Smooth virtual camera choreography synced to clicks."),
            FeatureItem("Procedural SFX", "Built-in mouse click, star chime, and typing audio."),
            FeatureItem("Agent Skill Ready", "Works with Codex, Claude Code, and Cursor."),
        ),
        commit=CommitSummary(
            short_hash="a1b2c3d",
            subject=subject,
            author="Ada Lovelace",
            relative_date="2 hours ago",
            files_changed=3,
            insertions=42,
            deletions=7,
            diff_file="src/demo/core.py",
            diff_lines=(
                DiffLine("hunk", "@@ -1,3 +1,4 @@"),
                DiffLine("ctx", " def render():"),
                DiffLine("del", "-    return old_value"),
                DiffLine("add", "+    return new_value <T>"),
            ),
        ),
        github_url="https://github.com/acme/demo-reel",
        cta="Star acme/demo-reel on GitHub",
        owner="acme",
        stars=1234,
        forks=89,
        language=language,
        version="0.1.0",
        topics=topics,
        default_branch="main",
        file_tree=(
            FileEntry("src", "dir", False),
            FileEntry("src/demo/core.py", "file", True),
            FileEntry("README.md", "file", False),
        ),
    )


def test_adaptive_palettes_by_language_and_override() -> None:
    py_name, py_tokens = resolve_adaptive_palette(_sample_repo(language="Python"), theme="dark")
    assert py_name == "violet"
    assert py_tokens["accent"] == "#38bdf8"

    rs_name, rs_tokens = resolve_adaptive_palette(_sample_repo(language="Rust", topics=("rust",)), theme="dark")
    assert rs_name == "amber"
    assert rs_tokens["accent"] == "#f59e0b"

    ts_name, ts_tokens = resolve_adaptive_palette(_sample_repo(language="TypeScript", topics=("web",)), theme="dark")
    assert ts_name == "emerald"
    assert ts_tokens["accent"] == "#34d399"

    other_name, _ = resolve_adaptive_palette(_sample_repo(language="Haskell", topics=()), theme="dark")
    assert other_name == "blue"

    hex_name, hex_tokens = resolve_adaptive_palette(_sample_repo(), theme="dark", accent="#ff5500")
    assert hex_name == "#ff5500"
    assert hex_tokens["accent"] == "#ff5500"


@pytest.mark.parametrize(
    ("fmt", "expected_dims"),
    [
        ("16:9", (1920, 1080)),
        ("9:16", (1080, 1920)),
    ],
)
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("style", ["github", "bento", "terminal"])
def test_render_html_all_styles_formats_and_themes(
    fmt: str,
    expected_dims: tuple[int, int],
    theme: str,
    style: str,
) -> None:
    html_out = render_html(
        _sample_repo(),
        fmt=fmt,  # type: ignore[arg-type]
        theme=theme,  # type: ignore[arg-type]
        style=style,  # type: ignore[arg-type]
    )
    width, height = expected_dims

    assert f'data-theme="{theme}"' in html_out
    assert f'data-format="{fmt}"' in html_out
    assert f'data-style="{style}"' in html_out
    assert f"width: {width}px;" in html_out
    assert f"height: {height}px;" in html_out
    assert "pxpx" not in html_out

    assert "<link " not in html_out
    assert "<script src=" not in html_out

    for elem_id in (
        'id="camera-rig"',
        'id="star-btn"',
        'id="target-file-row"',
        'id="code-viewer"',
        'id="terminal-drawer"',
        'id="features-stage"',
        'id="outro-stage"',
        'id="studio-cursor"',
    ):
        assert elem_id in html_out

    assert "window.__reporeelRenderAt" in html_out
    assert "Rendered locally with reporeel" in html_out
    assert "1,234" in html_out
    assert "1,235" in html_out
    assert "github.com/acme/demo-reel" in html_out


def test_render_html_escapes_html_and_script_closing_tags() -> None:
    malicious = _sample_repo(subject="fix: escape </script><img src=x onerror=alert(1)>")
    html_out = render_html(malicious)

    assert "</script><img" not in html_out
    assert "&lt;/script&gt;&lt;img" in html_out
    assert get_dimensions("16:9") == (1920, 1080)
    assert get_dimensions("9:16") == (1080, 1920)


def test_invalid_format_theme_style_or_accent_raises() -> None:
    repo = _sample_repo()
    with pytest.raises(ValueError):
        render_html(repo, fmt="4:3")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        render_html(repo, theme="neon")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        render_html(repo, style="slides")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        render_html(repo, accent="invalid-color")
