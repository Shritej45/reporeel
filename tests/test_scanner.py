"""Unit tests for gitreel.scanner."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from gitreel.scanner import RepoScanError, scan_repository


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


def test_scan_python_repo_with_history_and_readme(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _git(tmp_path, "remote", "add", "origin", "git@github.com:alice/cool_tool.git")

    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "cool_tool"
version = "0.2.1"
description = "Fallback description"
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
- **Deterministic Frames** — Reproducible output across every run.
- **Extra Fifth Feature** — Should be trimmed to top four.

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

    # Second commit modifies both a lockfile and a Python source file.
    (tmp_path / "uv.lock").write_text("version = 1\n" * 20, encoding="utf-8")
    (tmp_path / "app.py").write_text(
        "def greet(name: str = 'world') -> str:\n    return f'hello {name}'\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: add personalized greeting")

    data = scan_repository(tmp_path)

    assert data.name == "cool_tool"
    assert data.version == "0.2.1"
    assert data.language == "Python"
    assert "git_diff_v2" in data.tagline
    assert data.install_command == "pip install cool_tool"
    assert data.github_url == "https://github.com/alice/cool_tool"
    assert len(data.features) == 4
    assert data.features[0].title == "Zero API Keys"
    assert "my_snake_pkg" in data.features[1].description
    assert data.commit.subject == "feat: add personalized greeting"
    assert data.commit.author == "Test Author"
    assert data.commit.files_changed == 2
    assert data.commit.diff_file == "app.py"
    assert any(line.kind == "add" for line in data.commit.diff_lines)
    assert any(line.kind == "del" for line in data.commit.diff_lines)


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
    assert data.version == "1.4.0"
    assert data.tagline == "Lightweight TypeScript UI primitives."
    assert data.install_command == "pnpm add spark-ui"
    assert data.github_url == "https://github.com/acme/spark-ui"
    assert len(data.features) == 3
    assert data.commit.subject == "feat: bootstrap spark-ui"
    assert data.commit.insertions >= 1
    assert any(line.kind == "add" for line in data.commit.diff_lines)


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
    assert any(line.kind == "add" for line in data.commit.diff_lines)


def test_scan_raises_on_missing_or_non_git_dir(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    with pytest.raises(RepoScanError):
        scan_repository(missing)

    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    with pytest.raises(RepoScanError):
        scan_repository(plain_dir)
