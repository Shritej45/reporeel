"""Unit tests for reporeel.scanner."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from reporeel import scanner
from reporeel.scanner import RepoScanError, parse_github_target, scan_repository


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout.strip()


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    _git(repo, "config", "user.name", "Test Author")
    _git(repo, "config", "user.email", "test@example.com")


def test_parse_github_target_variants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert parse_github_target("https://github.com/astral-sh/uv") == ("astral-sh", "uv")
    assert parse_github_target("https://github.com/astral-sh/uv.git") == ("astral-sh", "uv")
    assert parse_github_target("https://github.com/astral-sh/uv.git/") == ("astral-sh", "uv")
    assert parse_github_target("https://github.com/astral-sh/uv/tree/main") == ("astral-sh", "uv")
    assert parse_github_target("git@github.com:astral-sh/uv.git") == ("astral-sh", "uv")

    monkeypatch.chdir(tmp_path)
    assert parse_github_target("astral-sh/uv") == ("astral-sh", "uv")
    assert parse_github_target("astral-sh/uv.git") == ("astral-sh", "uv")

    local_sub = tmp_path / "org" / "repo"
    local_sub.mkdir(parents=True)
    assert parse_github_target("org/repo") is None
    assert parse_github_target(".") is None


def test_scan_python_repo_with_history_and_non_truncated_features(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _git(tmp_path, "remote", "add", "origin", "git@github.com:alice/cool_tool.git")

    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "cool_tool"
version = "0.2.1"
description = "Fallback description"
keywords = ["cli", "video"]
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        """
# cool_tool

[![CI](https://example.com/badge.svg)](https://example.com)

> Ship crisp terminal summaries from `git_diff_v2` locally.

## Features

- **Zero API Keys** — Runs completely offline with local tooling.
- **Fast Diffs** — Highlights recent `my_snake_pkg` changes cleanly.
- **Multi-Format**: Supports 16:9 widescreen and 9:16 vertical layouts.
- **Memory-Safe Virtual-Time Renderer** — Steps frame-by-frame in headless Playwright and streams PNGs directly into FFmpeg, keeping RAM usage lean on 8 GB laptops.

## Quickstart

```bash
pip install cool_tool
```

## Development

```bash
git clone https://github.com/alice/cool_tool.git
```
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_text("def greet():\n    return 'hello'\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: initial commit")

    # Second commit touches a lockfile, __init__.py, and a real source file.
    (tmp_path / "uv.lock").write_text("version = 1\n" * 20, encoding="utf-8")
    (tmp_path / "__init__.py").write_text("__version__ = '0.2.1'\n", encoding="utf-8")
    (tmp_path / "app.py").write_text(
        "def greet(name: str = 'world') -> str:\n    return f'hello {name}'\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: add personalized greeting")

    data = scan_repository(tmp_path)

    assert data.name == "cool_tool"
    assert data.owner == "alice"
    assert data.version == "0.2.1"
    assert data.language == "Python"
    assert data.topics == ("cli", "video")
    assert "git_diff_v2" in data.tagline
    assert data.install_command == "pip install cool_tool"
    assert data.github_url == "https://github.com/alice/cool_tool"
    assert len(data.features) == 4
    assert not data.features[3].description.endswith("…")
    assert "8 GB laptops." in data.features[3].description
    assert data.commit.diff_file == "app.py"
    assert any(entry.highlighted and entry.name == "app.py" for entry in data.file_tree)


def test_scan_remote_github_repo_skips_boilerplate_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_http_get_json(url: str) -> object:
        if url.endswith("/repos/astral-sh/uv"):
            return {
                "name": "uv",
                "owner": {"login": "astral-sh"},
                "description": "An extremely fast Python package and project manager, written in Rust.",
                "stargazers_count": 48123,
                "forks_count": 1400,
                "language": "Rust",
                "topics": ["python", "packaging", "rust"],
                "default_branch": "main",
                "html_url": "https://github.com/astral-sh/uv",
            }
        if "/contents" in url:
            return [
                {"name": "crates", "type": "dir"},
                {"name": "README.md", "type": "file"},
                {"name": "Cargo.toml", "type": "file"},
            ]
        if url.endswith("/commits?per_page=8"):
            return [
                {"sha": "1111111111", "parents": [{"sha": "000"}]},
                {"sha": "2222222222", "parents": [{"sha": "111"}]},
            ]
        if url.endswith("/commits/1111111111"):
            return {
                "commit": {"message": "chore: update gitignore", "author": {"name": "Bot", "date": "2026-12-20T00:00:00Z"}},
                "stats": {"additions": 1, "deletions": 0},
                "files": [{"filename": ".gitignore", "patch": "@@ -1,1 +1,2 @@\n+.cache/"}],
            }
        if url.endswith("/commits/2222222222"):
            return {
                "commit": {"message": "perf: speed up resolver", "author": {"name": "Charlie", "date": "2026-12-19T00:00:00Z"}},
                "stats": {"additions": 12, "deletions": 3},
                "files": [
                    {"filename": "Cargo.lock", "patch": "@@ -1,1 +1,2 @@\n+lock"},
                    {"filename": "crates/uv-resolver/src/solve.rs", "patch": "@@ -10,2 +10,3 @@\n+fn fast_solve() {}"},
                ],
            }
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_fetch_readme(owner: str, repo: str) -> str:
        return (
            "# uv\n\n## Highlights\n\n"
            "- A single tool to replace `pip`, `pipx`, and\n"
            "  more.\n"
            "- **10-100x faster** than pip.\n"
            "- Provides comprehensive project management, with a\n"
            "  [universal lockfile](https://docs.astral.sh/uv/).\n\n"
            "## Installation\n\n```bash\ncurl -LsSf https://astral.sh/uv/install.sh | sh\n```\n"
        )

    monkeypatch.setattr(scanner, "_http_get_json", fake_http_get_json)
    monkeypatch.setattr(scanner, "_fetch_remote_readme", fake_fetch_readme)

    data = scan_repository("https://github.com/astral-sh/uv")

    assert data.owner == "astral-sh"
    assert data.name == "uv"
    assert data.stars == 48123
    assert data.forks == 1400
    assert data.language == "Rust"
    assert data.github_url == "https://github.com/astral-sh/uv"
    assert data.install_command == "curl -LsSf https://astral.sh/uv/install.sh | sh"
    assert data.features[0].title == "A single tool to replace pip, pipx, and more."
    assert data.features[2].title == "Provides comprehensive project management, with a universal lockfile."
    assert data.commit.short_hash == "2222222"
    assert data.commit.diff_file == "crates/uv-resolver/src/solve.rs"
    assert any(entry.highlighted and entry.name == "crates/uv-resolver/src/solve.rs" for entry in data.file_tree)


def test_scan_node_repo_and_single_commit_fallback(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "spark-ui",
                "version": "1.4.0",
                "description": "Lightweight TypeScript UI primitives.",
                "repository": {"type": "git", "url": "https://github.com/acme/spark-ui.git"},
                "devDependencies": {"typescript": "^5.0.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    (tmp_path / "index.ts").write_text("export const ready = true;\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: bootstrap spark-ui")

    data = scan_repository(tmp_path)

    assert data.name == "spark-ui"
    assert data.language == "TypeScript"
    assert data.install_command == "pnpm add spark-ui"
    assert data.github_url == "https://github.com/acme/spark-ui"
    assert len(data.features) == 3


def test_scan_repo_with_zero_commits_and_subdir(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    sub = tmp_path / "src"
    sub.mkdir()
    (sub / "main.py").write_text("print('booting')\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# fresh-repo\n\nJust initialized.\n", encoding="utf-8")

    data = scan_repository(sub)

    assert data.name == "fresh-repo"
    assert data.tagline == "Just initialized."
    assert data.commit.short_hash == "HEAD"
    assert data.commit.diff_file == "src/main.py"


def test_scan_raises_on_missing_or_non_git_dir(tmp_path: Path) -> None:
    with pytest.raises(RepoScanError):
        scan_repository(tmp_path / "does-not-exist")

    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    with pytest.raises(RepoScanError):
        scan_repository(plain_dir)
