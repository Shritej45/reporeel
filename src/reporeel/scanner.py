"""Local Git and remote GitHub repository scanner for reporeel."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


class RepoScanError(RuntimeError):
    """Raised when a target path or GitHub repository cannot be scanned."""


DiffLineKind = Literal["add", "del", "ctx", "hunk", "meta"]
FileEntryKind = Literal["dir", "file"]


@dataclass(frozen=True)
class DiffLine:
    """Single formatted line from a Git diff preview."""

    kind: DiffLineKind
    text: str


@dataclass(frozen=True)
class FeatureItem:
    """Concise, non-truncated feature card extracted from README or metadata."""

    title: str
    description: str


@dataclass(frozen=True)
class FileEntry:
    """File or directory row shown in the GitHub file explorer."""

    name: str
    kind: FileEntryKind
    highlighted: bool = False


@dataclass(frozen=True)
class CommitSummary:
    """Latest meaningful commit metadata and a bounded unified diff snippet."""

    short_hash: str
    subject: str
    author: str
    relative_date: str
    files_changed: int
    insertions: int
    deletions: int
    diff_file: str
    diff_lines: tuple[DiffLine, ...]


@dataclass(frozen=True)
class RepoData:
    """Normalized repository snapshot consumed by the Screen Studio template."""

    name: str
    tagline: str
    install_command: str
    features: tuple[FeatureItem, ...]
    commit: CommitSummary
    github_url: str
    cta: str
    owner: str = ""
    stars: int = 0
    forks: int = 0
    language: str = ""
    version: str = ""
    topics: tuple[str, ...] = ()
    default_branch: str = "main"
    file_tree: tuple[FileEntry, ...] = ()
    has_skill_md: bool = False
    has_pyproject: bool = False
    has_package_json: bool = False


_LOCKFILE_NAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lockb",
    "bun.lock",
    "uv.lock",
    "poetry.lock",
    "cargo.lock",
    "pipfile.lock",
    "composer.lock",
}

_BOILERPLATE_NAMES = {
    "__init__.py",
    ".gitignore",
    ".gitattributes",
    ".editorconfig",
    ".pre-commit-config.yaml",
    "license",
    "license.md",
    "license.txt",
    "changelog.md",
    "contributing.md",
    "code_of_conduct.md",
}

_IGNORED_TREE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
}

_SOURCE_EXTENSIONS = {
    ".py",
    ".rs",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".go",
    ".java",
    ".kt",
    ".rb",
    ".cs",
    ".cpp",
    ".c",
    ".h",
    ".swift",
    ".sh",
    ".sql",
}

_INSTALL_PREFIXES = (
    "curl ",
    "irm ",
    "iwr ",
    "uv tool install ",
    "uv pip install ",
    "uv add ",
    "pipx install ",
    "pip install ",
    "pip3 install ",
    "brew install ",
    "cargo install ",
    "npm install ",
    "npm i ",
    "npx ",
    "pnpm add ",
    "pnpm install ",
    "yarn add ",
    "bun add ",
    "bun install ",
    "go install ",
    "poetry add ",
    "winget install ",
    "scoop install ",
    "docker pull ",
    "docker run ",
    "wget ",
    "git clone ",
)

_README_CANDIDATES = (
    "README.md",
    "readme.md",
    "Readme.md",
    "README.MD",
    "README.rst",
    "README.txt",
    "README",
)

_MAX_DIFF_LINES = 12
_MAX_DIFF_LINE_CHARS = 74
_GITHUB_API_BASE = "https://api.github.com"
_USER_AGENT = "reporeel/0.1.0 (+https://github.com/shritej45/reporeel)"


def _strip_git_suffix(repo: str) -> str:
    """Strip any trailing `.git` suffix (case-insensitive) from a repository slug."""
    return repo[:-4] if repo.lower().endswith(".git") else repo


def parse_github_target(target: str | Path) -> tuple[str, str] | None:
    """Parse a GitHub URL or `owner/repo` shorthand into `(owner, repo)`, or return None for local paths."""
    raw = str(target).strip()
    if not raw:
        return None

    url_match = re.match(
        r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:[/?#].*)?$",
        raw,
        flags=re.IGNORECASE,
    )
    if url_match:
        owner, repo = url_match.group(1), _strip_git_suffix(url_match.group(2))
        return owner, repo

    scp_match = re.match(
        r"^git@github\.com:([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)/?$",
        raw,
        flags=re.IGNORECASE,
    )
    if scp_match:
        owner, repo = scp_match.group(1), _strip_git_suffix(scp_match.group(2))
        return owner, repo

    # Treat `owner/repo` as remote only if it is not an existing local path.
    if "/" in raw and "\\" not in raw and not raw.startswith((".", "~")):
        shorthand = re.fullmatch(r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", raw)
        if shorthand and not Path(raw).exists():
            owner, repo = shorthand.group(1), _strip_git_suffix(shorthand.group(2))
            return owner, repo

    return None


def _run_git(repo_path: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a non-interactive git command against `repo_path`."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        env=env,
        check=False,
    )


def _find_first_file(dirs: list[Path], candidates: tuple[str, ...]) -> Path | None:
    """Locate the first existing file matching any candidate name across `dirs`."""
    for base in dirs:
        for name in candidates:
            candidate = base / name
            if candidate.is_file():
                return candidate
        try:
            entries = {p.name.lower(): p for p in base.iterdir() if p.is_file()}
        except OSError:
            continue
        for name in candidates:
            matched = entries.get(name.lower())
            if matched is not None:
                return matched
    return None


def _clean_markdown_inline(text: str) -> str:
    """Convert inline markdown formatting into clean display text."""
    cleaned = text.strip()
    cleaned = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"__(.+?)__", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\w)\*([^*]+?)\*(?!\w)", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _truncate_clean(text: str, limit: int) -> str:
    """Truncate text cleanly on a word boundary when exceeding `limit`."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:- ")
    if not cut:
        cut = text[: limit - 1]
    return f"{cut}…"


def _fit_complete_sentences(text: str, soft_limit: int = 165, hard_limit: int = 210) -> str:
    """Keep complete sentences so feature descriptions never end mid-sentence."""
    cleaned = text.strip()
    if len(cleaned) <= soft_limit:
        return cleaned

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    if not sentences:
        return cleaned

    acc = sentences[0]
    for sentence in sentences[1:]:
        candidate = f"{acc} {sentence}"
        if len(candidate) <= soft_limit:
            acc = candidate
        else:
            break

    if len(acc) <= hard_limit:
        return acc
    return _truncate_clean(acc, hard_limit)


def _normalize_repo_url(raw_url: str) -> str:
    """Normalize SSH/HTTPS Git remote URLs into clean HTTPS URLs."""
    url = raw_url.strip()
    if not url:
        return ""
    scp_match = re.match(r"^git@([^:]+):(.+?)(?:\.git)?/?$", url)
    if scp_match:
        host, path = scp_match.groups()
        return f"https://{host}/{path}"
    ssh_match = re.match(r"^ssh://(?:[^@]+@)?([^/]+)/(.+?)(?:\.git)?/?$", url)
    if ssh_match:
        host, path = ssh_match.groups()
        return f"https://{host}/{path}"
    if url.startswith(("http://", "https://")):
        return re.sub(r"\.git/?$", "", url.rstrip("/"))
    return ""


def _owner_from_github_url(url: str) -> str:
    """Extract `owner` from `https://github.com/owner/repo` if present."""
    match = re.match(r"^https?://(?:www\.)?github\.com/([^/]+)/[^/]+", url, flags=re.IGNORECASE)
    return match.group(1) if match else ""


def _parse_pyproject_text(raw: str) -> dict[str, Any]:
    """Parse `pyproject.toml` text into normalized metadata."""
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError:
        return {}

    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    poetry = (
        data.get("tool", {}).get("poetry")
        if isinstance(data.get("tool"), dict)
        and isinstance(data.get("tool", {}).get("poetry"), dict)
        else {}
    )
    urls = project.get("urls") if isinstance(project.get("urls"), dict) else {}

    repo_url = ""
    for key in ("Repository", "Source", "GitHub", "Homepage", "repository", "homepage"):
        candidate = urls.get(key) or poetry.get(key)
        if isinstance(candidate, str) and candidate.strip():
            normalized = _normalize_repo_url(candidate)
            if normalized:
                repo_url = normalized
                break

    raw_keywords = project.get("keywords") or poetry.get("keywords") or []
    topics = tuple(str(k).strip() for k in raw_keywords if isinstance(k, str) and k.strip())[:4]

    return {
        "name": str(project.get("name") or poetry.get("name") or "").strip(),
        "description": str(project.get("description") or poetry.get("description") or "").strip(),
        "version": str(project.get("version") or poetry.get("version") or "").strip(),
        "url": repo_url,
        "topics": topics,
        "language": "Python",
    }


def _read_pyproject(dirs: list[Path]) -> dict[str, Any]:
    """Read `pyproject.toml` from candidate local directories."""
    path = _find_first_file(dirs, ("pyproject.toml",))
    if path is None:
        return {}
    try:
        return _parse_pyproject_text(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def _read_package_json(dirs: list[Path]) -> dict[str, Any]:
    """Extract name, description, version, url, keywords, and pkg manager from `package.json`."""
    path = _find_first_file(dirs, ("package.json",))
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}

    repo_url = ""
    repo_field = data.get("repository")
    if isinstance(repo_field, str):
        repo_url = _normalize_repo_url(repo_field)
    elif isinstance(repo_field, dict) and isinstance(repo_field.get("url"), str):
        repo_url = _normalize_repo_url(repo_field["url"])
    if not repo_url and isinstance(data.get("homepage"), str):
        repo_url = _normalize_repo_url(data["homepage"])

    base_dir = path.parent
    pkg_manager = "npm"
    if (base_dir / "pnpm-lock.yaml").exists():
        pkg_manager = "pnpm"
    elif (base_dir / "yarn.lock").exists():
        pkg_manager = "yarn"
    elif (base_dir / "bun.lockb").exists() or (base_dir / "bun.lock").exists():
        pkg_manager = "bun"

    deps = {
        **(data.get("dependencies") if isinstance(data.get("dependencies"), dict) else {}),
        **(data.get("devDependencies") if isinstance(data.get("devDependencies"), dict) else {}),
    }
    has_ts = "typescript" in deps or (base_dir / "tsconfig.json").exists()
    raw_keywords = data.get("keywords") if isinstance(data.get("keywords"), list) else []
    topics = tuple(str(k).strip() for k in raw_keywords if isinstance(k, str) and k.strip())[:4]

    return {
        "name": str(data.get("name") or "").strip(),
        "description": str(data.get("description") or "").strip(),
        "version": str(data.get("version") or "").strip(),
        "url": repo_url,
        "pkg_manager": pkg_manager,
        "topics": topics,
        "language": "TypeScript" if has_ts else "JavaScript",
    }


def _parse_readme_sections(
    markdown: str,
) -> tuple[str, list[tuple[str, list[str]]], list[tuple[str, str, list[str]]]]:
    """Parse README markdown into `(h1_title, sections, code_blocks)` ignoring fenced `#` lines."""
    lines = markdown.splitlines()
    h1_title = ""
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []

    code_blocks: list[tuple[str, str, list[str]]] = []
    in_fence = False
    fence_marker = ""
    fence_lang = ""
    fence_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if fence_match:
            marker, info = fence_match.groups()
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
                fence_lang = info.strip().lower()
                fence_lines = []
                continue
            if marker[0] == fence_marker:
                in_fence = False
                code_blocks.append((current_heading, fence_lang, fence_lines))
                fence_lines = []
                continue

        if in_fence:
            fence_lines.append(line)
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
        if heading_match:
            hashes, raw_heading = heading_match.groups()
            cleaned_heading = _clean_markdown_inline(raw_heading)
            if len(hashes) == 1 and not h1_title:
                h1_title = cleaned_heading
            sections.append((current_heading, current_lines))
            current_heading = cleaned_heading
            current_lines = []
            continue

        current_lines.append(line)

    sections.append((current_heading, current_lines))
    return h1_title, sections, code_blocks


def _is_badge_or_html_line(line: str) -> bool:
    """Return True if a markdown line is only badges, HTML layout markup, or separators."""
    s = line.strip()
    if not s:
        return True
    if re.fullmatch(r"[-*_]{3,}", s):
        return True
    if s.startswith("<") and s.endswith(">"):
        return True
    without_badges = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", s)
    without_badges = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", without_badges).strip()
    return not without_badges


def _extract_tagline(
    sections: list[tuple[str, list[str]]],
    h1_title: str,
    manifest_desc: str,
) -> str:
    """Extract a crisp tagline preferring README lead copy or manifest description."""
    for heading, body_lines in sections[:3]:
        if heading and h1_title and heading != h1_title:
            if len(sections) > 1 and heading.lower() not in {"overview", "about", "introduction"}:
                break

        paragraph_parts: list[str] = []
        for raw_line in body_lines:
            stripped = raw_line.strip()
            if _is_badge_or_html_line(stripped):
                if paragraph_parts:
                    break
                continue
            if stripped.startswith(("```", "~~~", "- ", "* ", "+ ", "|")):
                if paragraph_parts:
                    break
                continue
            if re.match(r"^\d+\.\s+", stripped):
                if paragraph_parts:
                    break
                continue
            if stripped.startswith(">"):
                stripped = stripped.lstrip(">").strip()
                if not stripped:
                    continue
            cleaned = _clean_markdown_inline(stripped)
            if cleaned:
                paragraph_parts.append(cleaned)

        if paragraph_parts:
            full_para = " ".join(paragraph_parts)
            return _fit_complete_sentences(full_para, soft_limit=140, hard_limit=175)

    if manifest_desc:
        return _fit_complete_sentences(_clean_markdown_inline(manifest_desc), soft_limit=140, hard_limit=175)
    return "Local-first developer project tracked with Git."


def _score_install_line(command: str, heading: str, lang: str) -> int:
    """Score how likely a fenced code line is the project's primary install command."""
    cmd_lower = command.lower()
    score = 0

    for idx, prefix in enumerate(_INSTALL_PREFIXES):
        if cmd_lower.startswith(prefix):
            score += 90 if "git clone" not in prefix else 45
            score += max(0, 18 - idx // 2)
            break

    if score == 0:
        return 0

    h_lower = heading.lower()
    if any(k in h_lower for k in ("install", "quickstart", "getting started", "setup")):
        score += 40
    elif any(k in h_lower for k in ("usage", "cli", "run")):
        score += 15
    if any(k in h_lower for k in ("develop", "contribut", "local dev", "test", "source", "uninstall")):
        score -= 55

    # Prefer Unix/cross-platform shell commands when both PowerShell and curl/pip exist.
    if lang in {"", "bash", "sh", "shell", "zsh", "console"}:
        score += 14
    elif lang in {"powershell", "ps1"}:
        score -= 5
    else:
        score -= 25

    if len(command) > 95:
        score -= 15
    return score


def _extract_install_command(
    code_blocks: list[tuple[str, str, list[str]]],
    pyproject_meta: dict[str, Any],
    package_meta: dict[str, Any],
    repo_name: str,
    github_url: str,
) -> str:
    """Find the best install command from README code blocks or package metadata."""
    best_score = 0
    best_cmd = ""

    for heading, lang, block_lines in code_blocks:
        for raw_line in block_lines:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            line = re.sub(r"^(?:\$|PS>|>)\s+", "", line).strip()
            if not line:
                continue
            score = _score_install_line(line, heading, lang)
            if score > best_score:
                best_score = score
                best_cmd = line

    if best_cmd:
        return best_cmd if len(best_cmd) <= 84 else _truncate_clean(best_cmd, 84)

    if pyproject_meta.get("name"):
        return f"pip install {pyproject_meta['name']}"
    if package_meta.get("name"):
        mgr = str(package_meta.get("pkg_manager", "npm"))
        verb = "install" if mgr == "npm" else "add"
        return f"{mgr} {verb} {package_meta['name']}"
    if github_url:
        return f"git clone {github_url}.git"
    return f"git clone {repo_name}"


def _split_feature_bullet(text: str) -> FeatureItem:
    """Convert a cleaned markdown bullet into a non-truncated `FeatureItem`."""
    for sep in (" — ", " – ", " - ", ": "):
        if sep in text:
            left, right = text.split(sep, 1)
            left = left.strip(" .:-")
            right = right.strip()
            if 2 <= len(left) <= 52 and right:
                return FeatureItem(
                    title=left,
                    description=_fit_complete_sentences(right, soft_limit=175, hard_limit=230),
                )
    return FeatureItem(
        title=_fit_complete_sentences(text, soft_limit=175, hard_limit=230),
        description="",
    )


def _collect_bullets(body_lines: list[str]) -> list[str]:
    """Extract top-level bullet items (including wrapped continuation lines) from markdown."""
    bullets: list[str] = []
    current_parts: list[str] = []
    in_fence = False

    def _flush() -> None:
        if not current_parts:
            return
        raw_item = " ".join(current_parts).strip()
        current_parts.clear()
        if re.fullmatch(r"\[[^\]]+\]\(#[^)]+\)", raw_item):
            return
        cleaned = _clean_markdown_inline(raw_item)
        if len(cleaned) >= 4:
            bullets.append(cleaned)

    for line in body_lines:
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            _flush()
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if re.match(r"^\s{0,1}(?:[-*+]|\d+\.)\s+", line):
            _flush()
            raw_item = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", line).strip()
            if raw_item:
                current_parts.append(raw_item)
            continue

        if current_parts:
            if not stripped:
                _flush()
            elif re.match(r"^\s{2,}(?:[-*+]|\d+\.)\s+", line):
                # Nested sub-bullet ends the parent line without polluting the summary card.
                _flush()
            elif re.match(r"^\s{2,}\S", line):
                current_parts.append(stripped)
            else:
                _flush()

    _flush()
    return bullets


def _extract_features(
    sections: list[tuple[str, list[str]]],
    repo_name: str,
    language: str,
    install_command: str,
) -> tuple[FeatureItem, ...]:
    """Extract the top 3-4 features from README or synthesize clean fallbacks."""
    priority_patterns = (
        ("feature", 100),
        ("highlight", 90),
        ("why ", 80),
        ("capabilit", 75),
        ("what it does", 70),
    )
    skip_headings = {
        "table of contents",
        "toc",
        "license",
        "changelog",
        "contributing",
        "contributors",
        "acknowledgements",
        "acknowledgments",
    }

    best_bullets: list[str] = []
    best_rank = -1

    for heading, body_lines in sections:
        h_lower = heading.lower()
        if any(skip in h_lower for skip in skip_headings):
            continue
        bullets = _collect_bullets(body_lines)
        if not bullets:
            continue

        rank = 10
        for pattern, weight in priority_patterns:
            if pattern in h_lower:
                rank = weight
                break
        if len(bullets) >= 3:
            rank += 20

        if rank > best_rank:
            best_rank = rank
            best_bullets = bullets

    if best_bullets:
        return tuple(_split_feature_bullet(b) for b in best_bullets[:4])

    lang_label = language or "Git-tracked"
    return (
        FeatureItem(
            title=f"{lang_label} Architecture",
            description=f"Clean, modular codebase inside {repo_name}.",
        ),
        FeatureItem(
            title="Fast Local Setup",
            description=f"Install and run quickly with {install_command}.",
        ),
        FeatureItem(
            title="Versioned Workflow",
            description="Every commit and diff stays cleanly tracked in Git.",
        ),
    )


def _format_diff_text(text: str) -> str:
    """Trim overlong diff lines cleanly for video legibility."""
    clean = text.rstrip("\r\n")
    if len(clean) <= _MAX_DIFF_LINE_CHARS:
        return clean
    return f"{clean[: _MAX_DIFF_LINE_CHARS - 1]}…"


def _parse_shortstat(stat_output: str) -> tuple[int, int, int]:
    """Parse `git diff --shortstat` output into `(files, insertions, deletions)`."""
    files = insertions = deletions = 0
    m_files = re.search(r"(\d+)\s+files?\s+changed", stat_output)
    m_ins = re.search(r"(\d+)\s+insertions?\(\+\)", stat_output)
    m_del = re.search(r"(\d+)\s+deletions?\(-\)", stat_output)
    if m_files:
        files = int(m_files.group(1))
    if m_ins:
        insertions = int(m_ins.group(1))
    if m_del:
        deletions = int(m_del.group(1))
    return files, insertions, deletions


def _is_boilerplate_file(file_path: str) -> bool:
    """Return True for boilerplate, lockfiles, and CI metadata files."""
    normalized = file_path.replace("\\", "/").lower()
    name = Path(normalized).name
    if name in _LOCKFILE_NAMES or name in _BOILERPLATE_NAMES:
        return True
    if normalized.startswith(".github/"):
        return True
    return False


def _diff_file_priority(file_path: str) -> int:
    """Rank changed files so meaningful source code wins over boilerplate or lockfiles."""
    name = Path(file_path).name.lower()
    if name in _LOCKFILE_NAMES:
        return -150
    if _is_boilerplate_file(file_path):
        return -60
    ext = Path(file_path).suffix.lower()
    if ext in _SOURCE_EXTENSIONS:
        return 120
    if ext in {".md", ".toml", ".yaml", ".yml", ".json"}:
        return 35
    return 10


def _parse_patch_lines(patch_lines: list[str]) -> tuple[bool, list[DiffLine]]:
    """Parse unified hunk lines into bounded `DiffLine` items."""
    parsed: list[DiffLine] = []
    has_changes = False
    in_hunk = False

    for line in patch_lines:
        if line.startswith("@@"):
            in_hunk = True
            parsed.append(DiffLine(kind="hunk", text=_format_diff_text(line)))
        elif not in_hunk:
            continue
        elif line.startswith("+") and not line.startswith("+++"):
            has_changes = True
            parsed.append(DiffLine(kind="add", text=_format_diff_text(line)))
        elif line.startswith("-") and not line.startswith("---"):
            has_changes = True
            parsed.append(DiffLine(kind="del", text=_format_diff_text(line)))
        elif line.startswith(" "):
            parsed.append(DiffLine(kind="ctx", text=_format_diff_text(line)))

        if len(parsed) >= _MAX_DIFF_LINES:
            break

    return has_changes, parsed


def _extract_diff_snippet(raw_diff: str) -> tuple[str, tuple[DiffLine, ...]]:
    """Select the most informative file diff chunk and extract up to 12 lines."""
    chunks = re.split(r"(?m)^diff --git ", raw_diff)
    candidates: list[tuple[int, str, list[DiffLine]]] = []

    for chunk in chunks:
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        header = lines[0]
        file_match = re.match(r"a/(.+?)\s+b/(.+)", header)
        file_name = file_match.group(2) if file_match else header.strip()

        if any("Binary files " in line for line in lines[:6]):
            continue

        has_changes, parsed = _parse_patch_lines(lines[1:])
        if has_changes and parsed:
            candidates.append((_diff_file_priority(file_name), file_name, parsed))

    if not candidates:
        return "", ()

    candidates.sort(key=lambda item: item[0], reverse=True)
    _, best_file, best_lines = candidates[0]
    return best_file, tuple(best_lines)


def _preview_uncommitted_repo(repo_root: Path) -> CommitSummary:
    """Build a commit/diff summary when a repository has `git init` but zero commits yet."""
    status_proc = _run_git(repo_root, ["status", "--porcelain", "-uall"])
    status_lines = [line for line in status_proc.stdout.splitlines() if line.strip()]

    user_proc = _run_git(repo_root, ["config", "user.name"])
    author = user_proc.stdout.strip() or "Developer"

    candidate_files: list[Path] = []
    for raw in status_lines:
        rel = raw[3:].strip().strip('"')
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        full = repo_root / rel
        if full.is_file():
            candidate_files.append(full)

    def _preview_rank(path: Path) -> tuple[int, int]:
        prio = _diff_file_priority(str(path))
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        return (prio, size)

    candidate_files.sort(key=_preview_rank, reverse=True)
    diff_file = ""
    diff_lines: list[DiffLine] = []

    if candidate_files:
        chosen = candidate_files[0]
        diff_file = chosen.relative_to(repo_root).as_posix()
        try:
            content_lines = chosen.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            content_lines = []
        diff_lines.append(DiffLine(kind="hunk", text=f"@@ -0,0 +1,{min(len(content_lines), 10)} @@"))
        for line in content_lines[:10]:
            diff_lines.append(DiffLine(kind="add", text=_format_diff_text(f"+{line}")))
        insertions = len(content_lines)
    else:
        insertions = 0
        diff_file = "workspace"
        diff_lines = [DiffLine(kind="meta", text="Initialized empty Git repository")]

    return CommitSummary(
        short_hash="HEAD",
        subject="Initial workspace ready to commit",
        author=author,
        relative_date="just now",
        files_changed=len(status_lines),
        insertions=insertions,
        deletions=0,
        diff_file=diff_file,
        diff_lines=tuple(diff_lines),
    )


def _read_local_commit(repo_root: Path, rev: str) -> CommitSummary | None:
    """Read commit metadata and diff snippet for a specific Git revision."""
    log_proc = _run_git(repo_root, ["log", "-1", "--format=%h%x1f%s%x1f%an%x1f%cr", rev])
    if log_proc.returncode != 0:
        return None
    parts = log_proc.stdout.strip("\r\n").split("\x1f")
    short_hash = parts[0] if len(parts) > 0 and parts[0] else "HEAD"
    subject = _truncate_clean(parts[1], 72) if len(parts) > 1 and parts[1] else "Latest commit"
    author = parts[2] if len(parts) > 2 and parts[2] else "Developer"
    relative_date = parts[3] if len(parts) > 3 and parts[3] else "recently"

    parent_check = _run_git(repo_root, ["rev-parse", "--verify", f"{rev}~1"])
    if parent_check.returncode == 0:
        stat_proc = _run_git(repo_root, ["diff", "--shortstat", f"{rev}~1", rev])
        diff_proc = _run_git(repo_root, ["diff", "--unified=2", "--no-color", f"{rev}~1", rev])
    else:
        stat_proc = _run_git(repo_root, ["show", "--shortstat", "--format=", rev])
        diff_proc = _run_git(repo_root, ["show", "--unified=2", "--no-color", "--format=", rev])

    files_changed, insertions, deletions = _parse_shortstat(stat_proc.stdout)
    diff_file, diff_lines = _extract_diff_snippet(diff_proc.stdout)

    if not diff_lines:
        diff_file = diff_file or "HEAD"
        diff_lines = (
            DiffLine(
                kind="meta",
                text=f"{files_changed} file(s) changed, +{insertions} / -{deletions}",
            ),
        )

    return CommitSummary(
        short_hash=short_hash,
        subject=subject,
        author=author,
        relative_date=relative_date,
        files_changed=files_changed,
        insertions=insertions,
        deletions=deletions,
        diff_file=diff_file,
        diff_lines=diff_lines,
    )


def _extract_commit_summary(repo_root: Path) -> CommitSummary:
    """Pick the latest meaningful commit and non-boilerplate file diff via Git CLI."""
    head_check = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    if head_check.returncode != 0:
        return _preview_uncommitted_repo(repo_root)

    revs_proc = _run_git(repo_root, ["log", "-n", "5", "--format=%H"])
    revs = [line.strip() for line in revs_proc.stdout.splitlines() if line.strip()] or ["HEAD"]

    fallback: CommitSummary | None = None
    for rev in revs:
        summary = _read_local_commit(repo_root, rev)
        if summary is None:
            continue
        if fallback is None:
            fallback = summary
        if summary.diff_file and not _is_boilerplate_file(summary.diff_file):
            return summary

    return fallback or _preview_uncommitted_repo(repo_root)


def _extract_remote_url(repo_root: Path) -> str:
    """Resolve `origin` (or first configured remote) into a clean HTTPS URL."""
    origin_proc = _run_git(repo_root, ["remote", "get-url", "origin"])
    if origin_proc.returncode == 0 and origin_proc.stdout.strip():
        return _normalize_repo_url(origin_proc.stdout.strip())

    remotes_proc = _run_git(repo_root, ["remote", "-v"])
    for line in remotes_proc.stdout.splitlines():
        tokens = line.split()
        if len(tokens) >= 2:
            normalized = _normalize_repo_url(tokens[1])
            if normalized:
                return normalized
    return ""


def _build_file_tree(raw_entries: list[tuple[str, FileEntryKind]], diff_file: str) -> tuple[FileEntry, ...]:
    """Assemble sorted GitHub file explorer rows, ensuring `diff_file` is clickable."""
    dirs = sorted((e for e in raw_entries if e[1] == "dir"), key=lambda x: x[0].lower())
    files = sorted((e for e in raw_entries if e[1] == "file"), key=lambda x: x[0].lower())
    combined = [*dirs[:4], *files[:5]]

    names_present = {name for name, _ in combined}
    if diff_file and diff_file != "workspace" and diff_file not in names_present:
        combined.insert(min(len(dirs[:4]), len(combined)), (diff_file, "file"))

    rows: list[FileEntry] = []
    highlighted_set = False
    for name, kind in combined[:8]:
        is_hl = bool(diff_file and name == diff_file)
        if is_hl:
            highlighted_set = True
        rows.append(FileEntry(name=name, kind=kind, highlighted=is_hl))

    if not highlighted_set and rows:
        # Highlight the first file entry if no exact match existed.
        for idx, entry in enumerate(rows):
            if entry.kind == "file":
                rows[idx] = FileEntry(name=entry.name, kind=entry.kind, highlighted=True)
                highlighted_set = True
                break
        if not highlighted_set:
            first = rows[0]
            rows[0] = FileEntry(name=first.name, kind=first.kind, highlighted=True)

    return tuple(rows)


def _scan_local_repository(path: Path) -> RepoData:
    """Scan a local Git repository and return normalized `RepoData`."""
    target_path = path.resolve()
    if not target_path.exists() or not target_path.is_dir():
        raise RepoScanError(f"Repository path does not exist or is not a directory: {target_path}")

    top_proc = _run_git(target_path, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        raise RepoScanError(f"Not a Git repository: {target_path}")

    repo_root = Path(top_proc.stdout.strip()).resolve()
    search_dirs = [target_path] if target_path == repo_root else [target_path, repo_root]

    pyproject_meta = _read_pyproject(search_dirs)
    package_meta = _read_package_json(search_dirs)

    readme_path = _find_first_file(search_dirs, _README_CANDIDATES)
    readme_text = readme_path.read_text(encoding="utf-8", errors="replace") if readme_path else ""
    h1_title, sections, code_blocks = _parse_readme_sections(readme_text)

    remote_url = _extract_remote_url(repo_root)
    github_url = remote_url or str(pyproject_meta.get("url") or "") or str(package_meta.get("url") or "")

    remote_slug = github_url.rstrip("/").rsplit("/", 1)[-1] if github_url else ""
    repo_name = (
        str(pyproject_meta.get("name") or "")
        or str(package_meta.get("name") or "")
        or h1_title
        or remote_slug
        or repo_root.name
    )

    user_proc = _run_git(repo_root, ["config", "user.name"])
    owner = _owner_from_github_url(github_url) or user_proc.stdout.strip() or "local"

    branch_proc = _run_git(repo_root, ["symbolic-ref", "--short", "HEAD"])
    default_branch = branch_proc.stdout.strip() or "main"

    manifest_desc = str(pyproject_meta.get("description") or package_meta.get("description") or "")
    tagline = _extract_tagline(sections, h1_title, manifest_desc)
    install_command = _extract_install_command(
        code_blocks=code_blocks,
        pyproject_meta=pyproject_meta,
        package_meta=package_meta,
        repo_name=repo_name,
        github_url=github_url,
    )

    language = str(pyproject_meta.get("language") or package_meta.get("language") or "")
    version = str(pyproject_meta.get("version") or package_meta.get("version") or "")
    topics = tuple(pyproject_meta.get("topics") or package_meta.get("topics") or ())
    features = _extract_features(sections, repo_name, language, install_command)
    commit = _extract_commit_summary(repo_root)

    raw_tree: list[tuple[str, FileEntryKind]] = []
    has_skill_md = False
    try:
        for child in repo_root.iterdir():
            if child.name in _IGNORED_TREE_DIRS:
                continue
            lower_name = child.name.lower()
            if lower_name == "skill.md" or lower_name in {".claude", ".claude-plugin", ".agents"}:
                has_skill_md = True
            if child.is_dir():
                raw_tree.append((child.name, "dir"))
            elif child.is_file():
                raw_tree.append((child.name, "file"))
    except OSError:
        pass
    if not has_skill_md and (repo_root / "SKILL.md").is_file():
        has_skill_md = True
    file_tree = _build_file_tree(raw_tree, commit.diff_file)

    return RepoData(
        name=repo_name,
        tagline=tagline,
        install_command=install_command,
        features=features,
        commit=commit,
        github_url=github_url,
        cta=f"Try {repo_name} locally today",
        owner=owner,
        stars=0,
        forks=0,
        language=language,
        version=version,
        topics=topics,
        default_branch=default_branch,
        file_tree=file_tree,
        has_skill_md=has_skill_md,
        has_pyproject=bool(pyproject_meta) or (repo_root / "pyproject.toml").is_file(),
        has_package_json=bool(package_meta) or (repo_root / "package.json").is_file(),
    )


def _http_get(url: str, *, accept: str = "application/vnd.github+json") -> tuple[bytes, dict[str, str]]:
    """Perform a public GitHub REST/raw GET request using stdlib `urllib`."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": accept,
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.read(), headers
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RepoScanError(f"GitHub resource not found (404): {url}") from exc
        if exc.code in (403, 429):
            raise RepoScanError(
                f"GitHub API rate limit or access restriction ({exc.code}) for {url}."
            ) from exc
        raise RepoScanError(f"GitHub API request failed ({exc.code}): {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RepoScanError(f"Network error contacting GitHub ({url}): {exc}") from exc


def _http_get_json(url: str) -> Any:
    """Fetch JSON from GitHub REST API."""
    body, _ = _http_get(url, accept="application/vnd.github+json")
    try:
        return json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise RepoScanError(f"Invalid JSON returned from GitHub API ({url}): {exc}") from exc


def _fetch_remote_readme(owner: str, repo: str) -> str:
    """Fetch raw README markdown from GitHub REST API."""
    url = f"{_GITHUB_API_BASE}/repos/{owner}/{repo}/readme"
    try:
        body, headers = _http_get(url, accept="application/vnd.github.raw+json")
    except RepoScanError:
        return ""

    content_type = headers.get("content-type", "")
    text = body.decode("utf-8", errors="replace")
    if "application/json" in content_type:
        try:
            payload = json.loads(text)
            if isinstance(payload, dict) and payload.get("encoding") == "base64":
                return base64.b64decode(payload.get("content", "")).decode("utf-8", errors="replace")
        except (json.JSONDecodeError, ValueError):
            pass
    return text


def _pick_remote_commit_diff(owner: str, repo: str) -> CommitSummary:
    """Select the latest meaningful commit and non-boilerplate file diff via GitHub API."""
    commits_list = _http_get_json(f"{_GITHUB_API_BASE}/repos/{owner}/{repo}/commits?per_page=8")
    if not isinstance(commits_list, list) or not commits_list:
        return CommitSummary(
            short_hash="HEAD",
            subject="Repository snapshot",
            author=owner,
            relative_date="recently",
            files_changed=0,
            insertions=0,
            deletions=0,
            diff_file="README.md",
            diff_lines=(DiffLine("meta", "No commits found"),),
        )

    fallback_summary: CommitSummary | None = None
    inspected = 0

    for item in commits_list:
        if not isinstance(item, dict):
            continue
        parents = item.get("parents")
        # Prefer regular commits over merge commits unless no regular commit exists.
        if isinstance(parents, list) and len(parents) > 1 and inspected == 0 and len(commits_list) > 1:
            continue
        sha = str(item.get("sha") or "")
        if not sha:
            continue

        inspected += 1
        detail = _http_get_json(f"{_GITHUB_API_BASE}/repos/{owner}/{repo}/commits/{sha}")
        commit_obj = detail.get("commit") if isinstance(detail.get("commit"), dict) else {}
        message = str(commit_obj.get("message") or "Latest commit").splitlines()[0].strip()
        author_obj = commit_obj.get("author") if isinstance(commit_obj.get("author"), dict) else {}
        author = str(author_obj.get("name") or owner)
        date_str = str(author_obj.get("date") or "")[:10] or "recently"

        stats = detail.get("stats") if isinstance(detail.get("stats"), dict) else {}
        insertions = int(stats.get("additions") or 0)
        deletions = int(stats.get("deletions") or 0)
        files = detail.get("files") if isinstance(detail.get("files"), list) else []

        ranked_files: list[tuple[int, str, list[DiffLine]]] = []
        for fobj in files:
            if not isinstance(fobj, dict):
                continue
            fname = str(fobj.get("filename") or "")
            patch = str(fobj.get("patch") or "")
            if not fname or not patch:
                continue
            has_changes, parsed = _parse_patch_lines(patch.splitlines())
            if has_changes and parsed:
                ranked_files.append((_diff_file_priority(fname), fname, parsed))

        ranked_files.sort(key=lambda entry: entry[0], reverse=True)
        if ranked_files:
            _, best_file, best_lines = ranked_files[0]
            summary = CommitSummary(
                short_hash=sha[:7],
                subject=_truncate_clean(message, 72),
                author=author,
                relative_date=date_str,
                files_changed=len(files),
                insertions=insertions,
                deletions=deletions,
                diff_file=best_file,
                diff_lines=tuple(best_lines),
            )
            if fallback_summary is None:
                fallback_summary = summary
            if not _is_boilerplate_file(best_file):
                return summary
        elif fallback_summary is None:
            fallback_summary = CommitSummary(
                short_hash=sha[:7],
                subject=_truncate_clean(message, 72),
                author=author,
                relative_date=date_str,
                files_changed=len(files),
                insertions=insertions,
                deletions=deletions,
                diff_file=str(files[0].get("filename") if files and isinstance(files[0], dict) else "HEAD"),
                diff_lines=(
                    DiffLine("meta", f"{len(files)} file(s) changed, +{insertions} / -{deletions}"),
                ),
            )

        if inspected >= 4:
            break

    assert fallback_summary is not None
    return fallback_summary


def scan_github_repository(owner: str, repo: str) -> RepoData:
    """Fetch live metadata, tree, README, and latest meaningful diff from public GitHub API."""
    repo_meta = _http_get_json(f"{_GITHUB_API_BASE}/repos/{owner}/{repo}")
    if not isinstance(repo_meta, dict):
        raise RepoScanError(f"Unexpected response for GitHub repository {owner}/{repo}")

    name = str(repo_meta.get("name") or repo)
    owner_login = str(
        (repo_meta.get("owner") or {}).get("login")
        if isinstance(repo_meta.get("owner"), dict)
        else owner
    )
    description = str(repo_meta.get("description") or "").strip()
    stars = int(repo_meta.get("stargazers_count") or 0)
    forks = int(repo_meta.get("forks_count") or 0)
    language = str(repo_meta.get("language") or "").strip()
    default_branch = str(repo_meta.get("default_branch") or "main")
    raw_topics = repo_meta.get("topics") if isinstance(repo_meta.get("topics"), list) else []
    topics = tuple(str(t).strip() for t in raw_topics if isinstance(t, str) and t.strip())[:4]
    github_url = str(repo_meta.get("html_url") or f"https://github.com/{owner_login}/{name}").rstrip("/")

    contents = _http_get_json(
        f"{_GITHUB_API_BASE}/repos/{owner_login}/{name}/contents?ref={default_branch}"
    )
    raw_tree: list[tuple[str, FileEntryKind]] = []
    has_pyproject = False
    has_package_json = False
    has_skill_md = False
    if isinstance(contents, list):
        for entry in contents:
            if not isinstance(entry, dict):
                continue
            ename = str(entry.get("name") or "")
            etype: FileEntryKind = "dir" if entry.get("type") == "dir" else "file"
            if ename:
                raw_tree.append((ename, etype))
                lower_e = ename.lower()
                if lower_e == "pyproject.toml":
                    has_pyproject = True
                elif lower_e == "package.json":
                    has_package_json = True
                elif lower_e == "skill.md" or lower_e in {".claude", ".claude-plugin", ".agents"}:
                    has_skill_md = True

    readme_text = _fetch_remote_readme(owner_login, name)
    h1_title, sections, code_blocks = _parse_readme_sections(readme_text)

    pyproject_meta: dict[str, Any] = {}
    if has_pyproject:
        try:
            raw_toml, _ = _http_get(
                f"https://raw.githubusercontent.com/{owner_login}/{name}/{default_branch}/pyproject.toml",
                accept="text/plain",
            )
            pyproject_meta = _parse_pyproject_text(raw_toml.decode("utf-8", errors="replace"))
        except RepoScanError:
            pyproject_meta = {}

    package_meta: dict[str, Any] = {}
    if has_package_json and not pyproject_meta:
        package_meta = {"name": name, "pkg_manager": "npm"}

    tagline = description or _extract_tagline(sections, h1_title, "")
    tagline = _fit_complete_sentences(_clean_markdown_inline(tagline), soft_limit=140, hard_limit=175)

    install_command = _extract_install_command(
        code_blocks=code_blocks,
        pyproject_meta=pyproject_meta,
        package_meta=package_meta,
        repo_name=name,
        github_url=github_url,
    )
    features = _extract_features(sections, name, language, install_command)
    commit = _pick_remote_commit_diff(owner_login, name)
    file_tree = _build_file_tree(raw_tree, commit.diff_file)
    version = str(pyproject_meta.get("version") or "")

    return RepoData(
        name=name,
        tagline=tagline,
        install_command=install_command,
        features=features,
        commit=commit,
        github_url=github_url,
        cta=f"Star {owner_login}/{name} on GitHub",
        owner=owner_login,
        stars=stars,
        forks=forks,
        language=language,
        version=version,
        topics=topics,
        default_branch=default_branch,
        file_tree=file_tree,
        has_skill_md=has_skill_md or ("skill" in commit.diff_file.lower()),
        has_pyproject=has_pyproject,
        has_package_json=has_package_json,
    )


def scan_repository(target: str | Path = ".") -> RepoData:
    """Scan either a remote GitHub repo (`owner/repo` or URL) or a local Git repository."""
    github_ref = parse_github_target(target)
    if github_ref is not None:
        owner, repo = github_ref
        return scan_github_repository(owner, repo)
    return _scan_local_repository(Path(target))
