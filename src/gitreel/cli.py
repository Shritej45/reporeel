"""Command-line interface for gitreel."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import cast

import typer

from gitreel import __version__
from gitreel.renderer import RenderError, render_video
from gitreel.scanner import RepoScanError, scan_repository
from gitreel.template import ThemeName, VideoFormat

app = typer.Typer(
    name="gitreel",
    add_completion=False,
    no_args_is_help=True,
    help="Turn any local Git repository into a crisp 30-second animated launch or changelog MP4.",
)


class FormatOption(str, Enum):
    """Supported video aspect ratios."""

    LANDSCAPE = "16:9"
    VERTICAL = "9:16"


class ThemeOption(str, Enum):
    """Supported visual themes."""

    DARK = "dark"
    LIGHT = "light"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"gitreel {__version__}")
        raise typer.Exit()


@app.callback()
def root(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show the gitreel version and exit.",
    ),
) -> None:
    """gitreel CLI root command."""


@app.command("render")
def render_command(
    path: Path = typer.Argument(
        Path("."),
        help="Path to the local Git repository to scan.",
    ),
    fmt: FormatOption = typer.Option(
        FormatOption.LANDSCAPE,
        "--format",
        "-f",
        case_sensitive=False,
        help="Output aspect ratio: 16:9 (1920x1080) or 9:16 (1080x1920).",
    ),
    theme: ThemeOption = typer.Option(
        ThemeOption.DARK,
        "--theme",
        "-t",
        case_sensitive=False,
        help="Color theme: dark or light.",
    ),
    output: Path = typer.Option(
        Path("launch.mp4"),
        "--output",
        "-o",
        help="Output MP4 file path (automatically writes .html when --dry-run is set).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Output only the self-contained HTML preview without needing FFmpeg.",
    ),
) -> None:
    """Scan a local Git repository and render a 30-second launch video or HTML preview."""
    try:
        repo = scan_repository(path)
    except RepoScanError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Scanned {repo.name} ({repo.commit.short_hash}, "
        f"{len(repo.features)} features, fmt={fmt.value}, theme={theme.value})"
    )

    def _report_progress(frame: int, total: int) -> None:
        if frame == 1 or frame % 90 == 0 or frame == total:
            pct = int((frame / total) * 100)
            typer.echo(f"Rendering frames: {frame}/{total} ({pct}%)")

    try:
        out_path = render_video(
            repo,
            output=output,
            fmt=cast(VideoFormat, fmt.value),
            theme=cast(ThemeName, theme.value),
            dry_run=dry_run,
            on_progress=None if dry_run else _report_progress,
        )
    except RenderError as exc:
        typer.secho(f"Render error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    kind = "HTML preview" if dry_run else "MP4 video"
    typer.secho(f"Done! {kind} written to {out_path}", fg=typer.colors.GREEN)


def main() -> None:
    """Console script entry point."""
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
