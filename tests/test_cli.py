"""CLI tests for gitreel."""

from __future__ import annotations

import subprocess
from pathlib import Path

from typer.testing import CliRunner

from gitreel import __version__
from gitreel.cli import app

runner = CliRunner()


def test_cli_version_and_help() -> None:
    res = runner.invoke(app, ["--version"])
    assert res.exit_code == 0
    assert __version__ in res.stdout

    help_res = runner.invoke(app, ["render", "--help"])
    assert help_res.exit_code == 0
    assert "--format" in help_res.stdout
    assert "--theme" in help_res.stdout
    assert "--output" in help_res.stdout
    assert "--dry-run" in help_res.stdout


def test_cli_render_dry_run(tmp_path: Path) -> None:
    repo = tmp_path / "my-app"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "CLI Tester"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "cli@example.com"], check=True)

    (repo / "README.md").write_text(
        "# my-app\n\nCrisp local CLI app.\n\n## Features\n\n- Fast\n- Local\n- Open\n\n```bash\npip install my-app\n```\n",
        encoding="utf-8",
    )
    (repo / "main.py").write_text("print('ok')\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat: add app"], check=True)

    out_target = tmp_path / "artifacts" / "preview.mp4"
    res = runner.invoke(
        app,
        [
            "render",
            str(repo),
            "--format",
            "9:16",
            "--theme",
            "light",
            "--output",
            str(out_target),
            "--dry-run",
        ],
    )

    assert res.exit_code == 0
    html_file = tmp_path / "artifacts" / "preview.html"
    assert html_file.is_file()
    html_text = html_file.read_text(encoding="utf-8")
    assert "my-app" in html_text
    assert 'data-format="9:16"' in html_text
    assert 'data-theme="light"' in html_text
    assert "pip install my-app" in html_text


def test_cli_render_fails_on_non_git_dir(tmp_path: Path) -> None:
    res = runner.invoke(app, ["render", str(tmp_path), "--dry-run"])
    assert res.exit_code == 1
    assert "Not a Git repository" in res.output
