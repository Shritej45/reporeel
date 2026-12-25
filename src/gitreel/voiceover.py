"""Smart narration script builder and Edge TTS voiceover synthesizer for gitreel."""

from __future__ import annotations

import asyncio
import concurrent.futures
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gitreel.scanner import RepoData

DEFAULT_VOICE = "en-US-ChristopherNeural"
RepoCategory = Literal["mega_repo", "cli_tool", "framework", "library"]


@dataclass(frozen=True)
class VoiceoverResult:
    """Result of voiceover synthesis, carrying optional fallback warning."""

    path: Path | None
    script: str
    voice: str
    warning: str | None = None


def classify_repo_type(repo: RepoData) -> RepoCategory:
    """Classify a repository as mega_repo, cli_tool, framework, or library."""
    if repo.stars >= 10_000:
        return "mega_repo"

    haystack = " ".join(
        [
            repo.name,
            repo.tagline,
            repo.install_command,
            " ".join(repo.topics),
            " ".join(f"{f.title} {f.description}" for f in repo.features),
        ]
    ).lower()

    cli_cues = ("cli", "command-line", "command line", "terminal", "shell", "brew install", "pipx ", "uv tool", "cargo install", "curl ")
    if any(cue in haystack for cue in cli_cues):
        return "cli_tool"

    framework_cues = ("framework", "full-stack", "fullstack", "web app", "frontend", "react", "nextjs", "svelte", "fastapi", "django")
    if any(cue in haystack for cue in framework_cues):
        return "framework"

    return "library"


def _format_stars_spoken(stars: int) -> str:
    """Format GitHub star count into natural spoken English."""
    if stars >= 10_000:
        return f"over {stars // 1000:,} thousand GitHub stars"
    if stars >= 1_000:
        rounded = (stars // 100) * 100
        return f"over {rounded:,} GitHub stars"
    if stars >= 50:
        return f"{stars:,} GitHub stars"
    return ""


def _spoken_install_phrase(install_command: str) -> str:
    """Convert raw shell install commands into clean spoken text for TTS."""
    cmd = re.sub(r"\s+", " ", install_command).strip()
    lower = cmd.lower()
    if "http://" in lower or "https://" in lower or "|" in cmd or len(cmd) > 36:
        return "a single terminal command"
    if lower.startswith(("pip install ", "uv tool install ", "pipx install ", "brew install ", "cargo install ", "npm install ", "npm i ", "pnpm add ")):
        return cmd
    return "one quick command"


def _clean_spoken_sentence(text: str) -> str:
    """Strip markdown/code artifacts from tagline and ensure clean sentence punctuation."""
    cleaned = re.sub(r"[`*_~#<>]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "Built for modern developer workflows."
    if cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def build_narration_script(repo: RepoData) -> str:
    """Build a punchy ~18-20s narration script tailored to the repository metadata."""
    category = classify_repo_type(repo)
    tagline = _clean_spoken_sentence(repo.tagline)
    stars_spoken = _format_stars_spoken(repo.stars)
    install_phrase = _spoken_install_phrase(repo.install_command)
    lang = repo.language.strip() if repo.language else "modern software"
    owner_part = f" by {repo.owner}" if repo.owner and repo.owner != "local" else ""

    if category == "mega_repo":
        stars_clause = f"Trusted with {stars_spoken}, it powers modern {lang} workflows. " if stars_spoken else ""
        return (
            f"Meet {repo.name}{owner_part}. {tagline} "
            f"{stars_clause}"
            f"Inspect the latest commit diff, install in seconds with {install_phrase}, "
            f"and star {repo.name} on GitHub."
        )

    if category == "cli_tool":
        stars_clause = f"Backed by {stars_spoken}. " if stars_spoken else ""
        return (
            f"Introducing {repo.name}. {tagline} "
            f"{stars_clause}"
            f"Review recent changes, install right from your terminal with {install_phrase}, "
            f"and ship faster every day."
        )

    if category == "framework":
        stars_clause = f"Already earning {stars_spoken}. " if stars_spoken else ""
        return (
            f"This is {repo.name}. {tagline} "
            f"{stars_clause}"
            f"Built with {lang}, you can inspect live diffs, set up with {install_phrase}, "
            f"and start building right away."
        )

    stars_clause = f"With {stars_spoken}, it streamlines {lang} development. " if stars_spoken else f"Built for clean {lang} development. "
    return (
        f"Meet {repo.name}. {tagline} "
        f"{stars_clause}"
        f"Explore the latest code diff, install cleanly with {install_phrase}, "
        f"and try {repo.name} today."
    )


def _run_coro(coro: object) -> None:
    """Execute an async coroutine safely even if an event loop is already active."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(coro)  # type: ignore[arg-type]
        return

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, coro).result()  # type: ignore[arg-type]


def synthesize_voiceover(
    repo: RepoData,
    output_path: str | Path,
    *,
    voice: str = DEFAULT_VOICE,
    custom_script: str | None = None,
    enabled: bool = True,
) -> VoiceoverResult:
    """Generate a natural speech track via Edge TTS, or fall back cleanly on errors."""
    script = custom_script.strip() if (custom_script and custom_script.strip()) else build_narration_script(repo)
    if not enabled:
        return VoiceoverResult(path=None, script=script, voice=voice, warning=None)

    try:
        import edge_tts
    except ImportError:
        return VoiceoverResult(
            path=None,
            script=script,
            voice=voice,
            warning="edge-tts is not installed; continuing with SFX only.",
        )

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    async def _save() -> None:
        comm = edge_tts.Communicate(script, voice=voice)
        await comm.save(str(target))

    try:
        _run_coro(_save())
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError("Empty voiceover audio returned.")
        return VoiceoverResult(path=target.resolve(), script=script, voice=voice, warning=None)
    except Exception as exc:  # pragma: no cover - network/service variance
        if target.exists():
            try:
                target.unlink()
            except OSError:
                pass
        return VoiceoverResult(
            path=None,
            script=script,
            voice=voice,
            warning=f"Voiceover unavailable ({exc}); continuing with SFX only.",
        )
