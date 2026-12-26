"""Command-line interface for reporeel."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional, cast

import typer

from reporeel import __version__
from reporeel.audio import init_sfx_dir
from reporeel.renderer import RenderError, render_video
from reporeel.scanner import RepoScanError, scan_repository
from reporeel.template import StyleName, ThemeName, VideoFormat
from reporeel.voiceover import DEFAULT_VOICE

app = typer.Typer(
    name="reporeel",
    add_completion=False,
    no_args_is_help=True,
    help="Turn any local Git repository or public GitHub repo into a Screen Studio-style launch MP4.",
)


class FormatOption(str, Enum):
    """Supported video aspect ratios."""

    LANDSCAPE = "16:9"
    VERTICAL = "9:16"


class ThemeOption(str, Enum):
    """Supported visual themes."""

    DARK = "dark"
    LIGHT = "light"


class StyleOption(str, Enum):
    """Supported layout styles."""

    GITHUB = "github"
    BENTO = "bento"
    TERMINAL = "terminal"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"reporeel {__version__}")
        raise typer.Exit()


@app.callback()
def root(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show the reporeel version and exit.",
    ),
) -> None:
    """reporeel CLI root command."""


@app.command("render")
def render_command(
    target: str = typer.Argument(
        ".",
        help="Local repository path or public GitHub repo (owner/repo or https://github.com/owner/repo).",
    ),
    fmt: FormatOption = typer.Option(
        FormatOption.LANDSCAPE,
        "--format",
        "-f",
        case_sensitive=False,
        help="Output aspect ratio: 16:9 (1920x1080) or 9:16 (1080x1920).",
    ),
    style: StyleOption = typer.Option(
        StyleOption.GITHUB,
        "--style",
        "-s",
        case_sensitive=False,
        help="Showcase layout style: github, bento, or terminal.",
    ),
    theme: ThemeOption = typer.Option(
        ThemeOption.DARK,
        "--theme",
        "-t",
        case_sensitive=False,
        help="Color theme: dark or light.",
    ),
    accent: str = typer.Option(
        "auto",
        "--accent",
        "-a",
        help="Accent palette: auto (adaptive), violet, amber, emerald, blue, or #RRGGBB.",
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
    audio: bool = typer.Option(
        True,
        "--audio/--no-audio",
        help="Include studio sound effects (enabled by default).",
    ),
    no_voice: bool = typer.Option(
        False,
        "--no-voice",
        help="Disable human voiceover narration.",
    ),
    voice: str = typer.Option(
        DEFAULT_VOICE,
        "--voice",
        help="Edge TTS neural voice name for narration.",
    ),
    script: Optional[str] = typer.Option(
        None,
        "--script",
        help="Custom narration script text to speak instead of the auto-generated summary.",
    ),
    sfx_dir: Optional[Path] = typer.Option(
        None,
        "--sfx-dir",
        help="Custom SFX folder containing click.wav, star_pop.wav, whoosh_in.wav, etc. (defaults to ~/.reporeel/sfx).",
    ),
) -> None:
    """Scan a local or GitHub repository and render a Screen Studio-style launch video."""
    try:
        repo = scan_repository(target)
    except RepoScanError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    include_voice = not no_voice
    star_info = f", ★ {repo.stars:,}" if repo.stars else ""
    audio_info = "off" if (dry_run or not audio) else "on"
    voice_info = "off" if (dry_run or not include_voice) else voice
    typer.echo(
        f"Scanned {repo.owner}/{repo.name} ({repo.commit.short_hash}, "
        f"{len(repo.features)} features{star_info}, style={style.value}, fmt={fmt.value}, "
        f"theme={theme.value}, accent={accent}, audio={audio_info}, voice={voice_info})"
    )

    def _report_progress(frame: int, total: int) -> None:
        if frame == 1 or frame % 63 == 0 or frame == total:
            pct = int((frame / total) * 100)
            typer.echo(f"Rendering frames: {frame}/{total} ({pct}%)")

    def _report_warning(msg: str) -> None:
        typer.secho(f"Warning: {msg}", fg=typer.colors.YELLOW, err=True)

    try:
        out_path = render_video(
            repo,
            output=output,
            fmt=cast(VideoFormat, fmt.value),
            theme=cast(ThemeName, theme.value),
            style=cast(StyleName, style.value),
            accent=accent,
            dry_run=dry_run,
            include_audio=audio,
            include_voice=include_voice,
            voice=voice,
            custom_script=script,
            sfx_dir=sfx_dir,
            on_progress=None if dry_run else _report_progress,
            on_warning=_report_warning,
        )
    except (RenderError, ValueError) as exc:
        typer.secho(f"Render error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    kind = "HTML preview" if dry_run else "MP4 video"
    typer.secho(f"Done! {kind} written to {out_path}", fg=typer.colors.GREEN)


@app.command("sfx-init")
def sfx_init_command(
    directory: Optional[Path] = typer.Option(
        None,
        "--dir",
        "-d",
        help="Target directory for custom SFX clips (defaults to ~/.reporeel/sfx).",
    ),
) -> None:
    """Create the custom SFX pack folder (~/.reporeel/sfx) with filenames and CC0 sources."""
    sfx_path = init_sfx_dir(directory)
    typer.secho(f"Initialized custom SFX directory at {sfx_path}", fg=typer.colors.GREEN)
    typer.echo(f"See {sfx_path / 'README.txt'} for required filenames and free CC0 sources.")


def main() -> None:
    """Console script entry point."""
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
