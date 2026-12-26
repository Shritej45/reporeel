"""Smart narration script builder, TTS sanitizer, and Edge TTS synthesizer for reporeel."""

from __future__ import annotations

import asyncio
import concurrent.futures
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from reporeel.scanner import RepoData

DEFAULT_VOICE = "en-US-ChristopherNeural"
DEFAULT_TTS_RATE = "+8%"
MIN_SCRIPT_WORDS = 30
MAX_SCRIPT_WORDS = 36

RepoCategory = Literal["agent-skill", "cli-tool", "web-framework", "library", "app"]

_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\uFE00-\uFE0F"
    "\u200D"
    "]+",
    flags=re.UNICODE,
)

_ACRONYM_EXPANSIONS: dict[str, str] = {
    "CLI": "C L I",
    "API": "A P I",
    "SDK": "S D K",
    "SQL": "S Q L",
    "MCP": "M C P",
    "AI": "A I",
}

_TRAILING_DANGLING_WORDS = {
    "a",
    "an",
    "and",
    "across",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "via",
    "with",
}


@dataclass(frozen=True)
class VoiceoverResult:
    """Result of voiceover synthesis, carrying optional fallback warning."""

    path: Path | None
    script: str
    voice: str
    warning: str | None = None


def sanitize_for_tts(text: str) -> str:
    """Normalize text for natural human TTS speech (slashes, acronyms, hyphens, markdown, emojis)."""
    if not text:
        return ""

    cleaned = text
    # Strip markdown images and unwrap markdown links before handling slashes.
    cleaned = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    # Remove raw URLs and HTML tags.
    cleaned = re.sub(r"https?://\S+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bwww\.\S+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    # Remove markdown formatting markers and emojis.
    cleaned = re.sub(r"[`*_~#>]", "", cleaned)
    cleaned = _EMOJI_RE.sub(" ", cleaned)

    # Replace slashes naturally (special cases first, then general word/word pairs).
    cleaned = re.sub(r"\bCI\s*/\s*CD\b", "C I C D", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bUI\s*/\s*UX\b", "UI and UX", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([A-Za-z0-9]+)\s*/\s*([A-Za-z0-9]+)", r"\1 and \2", cleaned)
    cleaned = cleaned.replace("/", " ")
    cleaned = re.sub(r"\s*&\s*", " and ", cleaned)

    # Replace hyphens/underscores in repo names and identifiers with spaces.
    cleaned = re.sub(r"(?<=[A-Za-z0-9])[-_]+(?=[A-Za-z0-9])", " ", cleaned)
    cleaned = cleaned.replace("_", " ")

    # Space/expand common developer acronyms so neural TTS spells them cleanly.
    cleaned = re.sub(
        r"\b(CLI|API|SDK|SQL|MCP)\b",
        lambda m: _ACRONYM_EXPANSIONS[m.group(1).upper()],
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\bAI\b", _ACRONYM_EXPANSIONS["AI"], cleaned)

    # Collapse whitespace and clean stray spacing before punctuation.
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    return cleaned


def classify_repo_type(repo: RepoData) -> RepoCategory:
    """Infer true repo category from SKILL.md, manifests, topics, and install command."""
    tree_names = {entry.name.lower() for entry in repo.file_tree}
    diff_lower = repo.commit.diff_file.lower()
    topics_lower = {t.strip().lower() for t in repo.topics}
    meta_blob = " ".join(
        [
            repo.name,
            repo.tagline,
            " ".join(repo.topics),
            " ".join(f"{f.title} {f.description}" for f in repo.features),
        ]
    ).lower()
    install_lower = repo.install_command.lower()

    # 1. Agent Skill check (SKILL.md, .claude/.agents folders, skill topics/copy)
    if (
        repo.has_skill_md
        or any(n in tree_names for n in ("skill.md", ".claude", ".claude-plugin", ".agents", ".cursor"))
        or any(k in diff_lower for k in ("skill.md", ".claude/", ".agents/", ".cursor/"))
        or bool(topics_lower & {"agent-skill", "agent-skills", "ai-skill", "ai-skills", "claude-code", "codex", "cursor-skill", "mcp-server"})
        or any(phrase in meta_blob for phrase in ("agent skill", "ai skill", "coding agent skill", "claude code skill"))
    ):
        return "agent-skill"

    # 2. CLI Tool check (install command or CLI/terminal topics/copy)
    if (
        install_lower.startswith(("cargo install ", "brew install ", "pipx ", "uv tool ", "curl ", "irm ", "winget ", "scoop ", "npm install -g "))
        or bool(topics_lower & {"cli", "terminal", "shell", "command-line", "devtools", "package-manager"})
        or any(phrase in meta_blob for phrase in ("command-line", "command line", "cli tool", "package manager", "terminal"))
    ):
        return "cli-tool"

    # 3. Web Framework check
    if (
        bool(topics_lower & {"framework", "web-framework", "nextjs", "react", "svelte", "vue", "astro", "fastapi", "django", "flask"})
        or any(phrase in meta_blob for phrase in ("web framework", "full-stack framework", "fullstack framework", "frontend framework"))
    ):
        return "web-framework"

    # 4. Desktop / Web / Container App check
    if (
        install_lower.startswith(("docker run ", "docker pull "))
        or bool(topics_lower & {"desktop", "electron", "tauri", "gui", "app", "application", "dashboard"})
        or any(phrase in meta_blob for phrase in ("desktop app", "web app", "gui app", "application"))
    ):
        return "app"

    # 5. Library / SDK default
    return "library"


def _format_stars_spoken(stars: int) -> str:
    """Format GitHub star count into concise spoken English."""
    if stars >= 10_000:
        return f"over {stars // 1000:,} thousand stars"
    if stars >= 1_000:
        rounded = (stars // 100) * 100
        return f"over {rounded:,} stars"
    if stars >= 50:
        return f"{stars:,} GitHub stars"
    return ""


def _spoken_install_phrase(install_command: str) -> str:
    """Convert raw shell install commands into concise spoken text for TTS."""
    cmd = re.sub(r"\s+", " ", install_command).strip()
    lower = cmd.lower()
    if "http://" in lower or "https://" in lower or "|" in cmd or len(cmd) > 36:
        return "one terminal command"
    if lower.startswith(("npm install ", "npm i ")):
        return "n p m"
    if lower.startswith(("pnpm add ", "pnpm install ")):
        return "p n p m"
    if lower.startswith(("yarn add ", "bun add ", "bun install ")):
        return lower.split()[0]
    if lower.startswith(("pip install ", "pip3 install ", "uv tool install ", "pipx install ", "brew install ", "cargo install ")):
        sanitized_cmd = sanitize_for_tts(cmd)
        if len(sanitized_cmd.split()) <= 5:
            return sanitized_cmd
        return lower.split()[0]
    return "one quick command"


def _trim_words_clean(text: str, max_words: int) -> str:
    """Trim text to `max_words` without ending on a dangling word or splitting `UI and UX`."""
    words = text.split()
    if len(words) <= max_words:
        return text
    kept = words[:max_words]
    # Avoid breaking inside paired phrases like "UI and UX".
    if len(kept) >= 2 and kept[-1].rstrip(".,!?;:") == "UI" and words[len(kept)] == "and":
        kept.pop()
    while len(kept) > 3 and kept[-1].rstrip(".,!?;:").lower() in _TRAILING_DANGLING_WORDS:
        kept.pop()
    result = " ".join(kept).rstrip(",;:- ")
    if result and result[-1] not in ".!?":
        result += "."
    return result


def _clean_tagline_for_speech(tagline: str, max_words: int = 14) -> str:
    """Sanitize tagline for TTS and fit it cleanly within `max_words`."""
    sanitized = sanitize_for_tts(tagline)
    if not sanitized:
        return "Built for modern developer workflows."
    first_sentence = re.split(r"(?<=[.!?])\s+", sanitized, maxsplit=1)[0]
    trimmed = _trim_words_clean(first_sentence, max_words)
    if trimmed and trimmed[-1] not in ".!?":
        trimmed += "."
    return trimmed


def build_narration_script(repo: RepoData) -> str:
    """Build a crisp 30-36 word narration script tailored to true repo category."""
    category = classify_repo_type(repo)
    spoken_name = sanitize_for_tts(repo.name) or "this project"
    stars_spoken = _format_stars_spoken(repo.stars)
    install_phrase = _spoken_install_phrase(repo.install_command)

    intro = f"Meet {spoken_name}."
    if stars_spoken.startswith("over "):
        stars_clause = f"Over {stars_spoken[5:]}."
    elif stars_spoken:
        stars_clause = f"With {stars_spoken}."
    else:
        stars_clause = "Built for fast local workflows."

    action_tail = {
        "agent-skill": f"Install this agent skill via {install_phrase} and star it.",
        "cli-tool": f"Install this C L I tool with {install_phrase} and star it.",
        "web-framework": f"Install this web framework via {install_phrase} and build faster.",
        "app": f"Launch this app with {install_phrase} and star it.",
        "library": f"Install this library with {install_phrase} and ship faster.",
    }[category]

    # Budget tagline words dynamically so total sanitized script stays within 30-36 words.
    fixed_words = len(sanitize_for_tts(f"{intro} {stars_clause} {action_tail}").split())
    tagline_budget = max(8, MAX_SCRIPT_WORDS - fixed_words)
    tagline = _clean_tagline_for_speech(repo.tagline, max_words=tagline_budget)

    candidate = sanitize_for_tts(f"{intro} {tagline} {stars_clause} {action_tail}")
    words = candidate.split()

    if len(words) < MIN_SCRIPT_WORDS:
        extra = "Designed for speed, clarity, and instant local setup."
        padded = sanitize_for_tts(f"{intro} {tagline} {stars_clause} {action_tail} {extra}")
        words = padded.split()
        if len(words) > MAX_SCRIPT_WORDS:
            candidate = _trim_words_clean(padded, MAX_SCRIPT_WORDS)
        else:
            candidate = padded
    elif len(words) > MAX_SCRIPT_WORDS:
        over = len(words) - MAX_SCRIPT_WORDS
        tighter_budget = max(6, len(tagline.split()) - over)
        tagline = _clean_tagline_for_speech(repo.tagline, max_words=tighter_budget)
        candidate = sanitize_for_tts(f"{intro} {tagline} {stars_clause} {action_tail}")
        if len(candidate.split()) > MAX_SCRIPT_WORDS:
            candidate = _trim_words_clean(candidate, MAX_SCRIPT_WORDS)

    return candidate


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
    rate: str = DEFAULT_TTS_RATE,
) -> VoiceoverResult:
    """Generate a natural speech track via Edge TTS (`+8%` rate), or fall back cleanly."""
    if custom_script and custom_script.strip():
        script = sanitize_for_tts(custom_script)
    else:
        script = build_narration_script(repo)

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
        comm = edge_tts.Communicate(script, voice=voice, rate=rate)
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
