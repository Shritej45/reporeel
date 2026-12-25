"""Unit tests for gitreel.template."""

from __future__ import annotations

import pytest

from gitreel.scanner import CommitSummary, DiffLine, FeatureItem, RepoData
from gitreel.template import get_dimensions, render_html


def _sample_repo(*, subject: str = "feat: add deterministic renderer") -> RepoData:
    return RepoData(
        name="demo-reel",
        tagline="Turn any local Git repository into a 30-second video.",
        install_command="pip install demo-reel",
        features=(
            FeatureItem("Zero Cloud Keys", "Runs locally using Playwright and FFmpeg."),
            FeatureItem("Deterministic Timeline", "Exact 30fps virtual-time stepping."),
            FeatureItem("Dual Aspect Ratios", "Supports 16:9 and 9:16 exports."),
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
        cta="Try demo-reel locally today",
        language="Python",
        version="0.1.0",
    )


@pytest.mark.parametrize(
    ("fmt", "expected_dims"),
    [
        ("16:9", (1920, 1080)),
        ("9:16", (1080, 1920)),
    ],
)
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_render_html_supports_formats_and_themes(
    fmt: str,
    expected_dims: tuple[int, int],
    theme: str,
) -> None:
    html_out = render_html(_sample_repo(), fmt=fmt, theme=theme)  # type: ignore[arg-type]
    width, height = expected_dims

    assert f'data-theme="{theme}"' in html_out
    assert f'data-format="{fmt}"' in html_out
    assert f"width: {width}px;" in html_out
    assert f"height: {height}px;" in html_out
    assert "pxpx" not in html_out

    # Self-contained offline guarantees: no external stylesheets or scripts.
    assert "<link " not in html_out
    assert "<script src=" not in html_out

    # All 5 deterministic scenes + virtual-time entrypoint are present.
    for scene_num in range(1, 6):
        assert f'id="scene-{scene_num}"' in html_out
    assert "window.__gitreelRenderAt" in html_out
    assert "window.__gitreelMeta" in html_out
    assert "demo-reel" in html_out
    assert "pip install demo-reel" in html_out
    assert "github.com/acme/demo-reel" in html_out


def test_render_html_escapes_html_and_script_closing_tags() -> None:
    malicious = _sample_repo(subject="fix: escape </script><img src=x onerror=alert(1)>")
    html_out = render_html(malicious)

    assert "</script><img" not in html_out
    assert "&lt;/script&gt;&lt;img" in html_out
    assert "<\\/script>" not in html_out or "\\u003c" not in html_out
    assert get_dimensions("16:9") == (1920, 1080)
    assert get_dimensions("9:16") == (1080, 1920)


def test_invalid_format_or_theme_raises() -> None:
    repo = _sample_repo()
    with pytest.raises(ValueError):
        render_html(repo, fmt="4:3")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        render_html(repo, theme="neon")  # type: ignore[arg-type]
