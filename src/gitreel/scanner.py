"""Repository metadata, README, and Git history scanner for gitreel."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


class RepoScanError(RuntimeError):
    """Raised when a target path is missing or is not a valid Git repository."""


DiffLineKind = Literal["add", "del", "ctx", "hunk", "meta"]


@dataclass(frozen=True)
class DiffLine:
    """Single formatted line from a Git diff preview."""

    kind: DiffLineKind
    text: str


@dataclass(frozen=True)
class FeatureItem:
    """Concise feature card extracted from README or repository metadata."""

    title: str
    description: str


@dataclass(frozen=True)
class CommitSummary:
    """Latest commit metadata and a bounded unified diff snippet."""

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
    """Normalized repository snapshot consumed by the HTML/video template."""

    name: str
    tagline: str
    install_command: str
    features: tuple[FeatureItem, ...]
    commit: CommitSummary
    github_url: str
    cta: str
    language: str = ""
    version: str = ""


_LOCKFILE_NAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lockb",
    "uv.lock",
    "poetry.lock",
    "cargo.lock",
    "pipfile.lock",
    "composer.lock",
}

_SOURCE_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".rb",
    ".cs",
    ".cpp",
    ".c",
    ".h",
    ".sh",
    ".sql",
}

_INSTALL_PREFIXES = (
    "pip install ",
    "pip3 install ",
    "pipx install ",
    "uv tool install ",
    "uv pip install ",
    "uv add ",
    "poetry add ",
    "npm install ",
    "npm i ",
    "pnpm add ",
    "pnpm install ",
    "yarn add ",
    "bun add ",
    "bun install ",
    "cargo install ",
    "brew install ",
    "go install ",
    "npx ",
    "docker pull ",
    "docker run ",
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

_MAX_DIFF_LINES = 10
_MAX_DIFF_LINE_CHARS = 68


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
        # Case-insensitive fallback when filesystem is case-sensitive.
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
    # Strip markdown image links [![alt](img)](href) and standalone ![alt](img).
    cleaned = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    # Replace standard markdown links [label](url) -> label.
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    # Strip HTML tags such as <img>, <a ...>, <code>, <br>.
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    # Unwrap bold / inline code / italic markers while preserving inner underscores.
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


def _read_pyproject(dirs: list[Path]) -> dict[str, str]:
    """Extract name, description, version, url, and script from pyproject.toml."""
    path = _find_first_file(dirs, ("pyproject.toml",))
    if path is None:
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, tomllib.TOMLDecodeError):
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

    scripts = project.get("scripts") if isinstance(project.get("scripts"), dict) else {}
    script_name = next((str(k) for k in scripts.keys() if k), "")

    name = str(project.get("name") or poetry.get("name") or "").strip()
    description = str(project.get("description") or poetry.get("description") or "").strip()
    version = str(project.get("version") or poetry.get("version") or "").strip()

    return {
        "name": name,
        "description": description,
        "version": version,
        "url": repo_url,
        "script": script_name,
        "language": "Python",
    }


def _read_package_json(dirs: list[Path]) -> dict[str, str]:
    """Extract name, description, version, url, and package manager from package.json."""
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

    return {
        "name": str(data.get("name") or "").strip(),
        "description": str(data.get("description") or "").strip(),
        "version": str(data.get("version") or "").strip(),
        "url": repo_url,
        "pkg_manager": pkg_manager,
        "language": "TypeScript" if has_ts else "JavaScript",
    }


def _parse_readme_sections(markdown: str) -> tuple[str, list[tuple[str, list[str]]], list[tuple[str, str, list[str]]]]:
    """Parse README markdown into (h1_title, sections, code_blocks) ignoring fenced `#` comments."""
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
    # Line made entirely of markdown image/badge links
    without_badges = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", s)
    without_badges = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", without_badges).strip()
    if not without_badges:
        return True
    return False


def _extract_tagline(
    sections: list[tuple[str, list[str]]],
    h1_title: str,
    manifest_desc: str,
) -> str:
    """Extract a crisp 1-line tagline from README lead copy or package manifest."""
    for heading, body_lines in sections[:3]:
        # Prefer the lead section right below the H1 (or preamble before any heading).
        if heading and h1_title and heading != h1_title:
            # Stop if we crossed into a secondary section like Features / Install.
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
            first_sentence = re.split(r"(?<=[.!?])\s+", full_para, maxsplit=1)[0]
            candidate = first_sentence if len(full_para) > 130 else full_para
            return _truncate_clean(candidate, 130)

    if manifest_desc:
        return _truncate_clean(_clean_markdown_inline(manifest_desc), 130)
    return "Local-first developer project tracked with Git."


def _score_install_line(command: str, heading: str, lang: str) -> int:
    """Score how likely a fenced code line is the project's primary install command."""
    cmd_lower = command.lower()
    score = 0

    for idx, prefix in enumerate(_INSTALL_PREFIXES):
        if cmd_lower.startswith(prefix):
            # Prefer package-manager installs over generic git clone.
            score += 90 if "git clone" not in prefix else 50
            score += max(0, 15 - idx // 2)
            break

    if score == 0:
        return 0

    h_lower = heading.lower()
    if any(k in h_lower for k in ("install", "quickstart", "getting started", "setup")):
        score += 40
    elif any(k in h_lower for k in ("usage", "cli", "run")):
        score += 15
    if any(k in h_lower for k in ("develop", "contribut", "local dev", "test", "source")):
        score -= 45

    if lang in {"", "bash", "sh", "shell", "zsh", "console", "powershell", "ps1"}:
        score += 10
    else:
        score -= 25

    if len(command) > 90:
        score -= 15
    return score


def _extract_install_command(
    code_blocks: list[tuple[str, str, list[str]]],
    pyproject_meta: dict[str, str],
    package_meta: dict[str, str],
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
        return _truncate_clean(best_cmd, 78)

    if pyproject_meta.get("name"):
        return f"pip install {pyproject_meta['name']}"
    if package_meta.get("name"):
        mgr = package_meta.get("pkg_manager", "npm")
        verb = "install" if mgr == "npm" else "add"
        return f"{mgr} {verb} {package_meta['name']}"
    if github_url:
        return f"git clone {github_url}.git"
    return f"git clone {repo_name}"


def _split_feature_bullet(text: str) -> FeatureItem:
    """Convert a cleaned markdown bullet into a `FeatureItem(title, description)`."""
    for sep in (" — ", " – ", " - ", ": "):
        if sep in text:
            left, right = text.split(sep, 1)
            left = left.strip(" .:-")
            right = right.strip()
            if 2 <= len(left) <= 46 and right:
                return FeatureItem(
                    title=_truncate_clean(left, 44),
                    description=_truncate_clean(right, 92),
                )
    return FeatureItem(
        title=_truncate_clean(text, 46),
        description="",
    )


def _collect_bullets(body_lines: list[str]) -> list[str]:
    """Extract top-level bullet items from markdown section lines."""
    bullets: list[str] = []
    in_fence = False
    for line in body_lines:
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        # Only top-level bullets (0-1 leading spaces) to keep cards crisp.
        if re.match(r"^\s{0,1}(?:[-*+]|\d+\.)\s+", line):
            raw_item = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", line).strip()
            # Skip table-of-contents style link bullets like "- [Install](#install)".
            if re.fullmatch(r"\[[^\]]+\]\(#[^)]+\)", raw_item):
                continue
            cleaned = _clean_markdown_inline(raw_item)
            if len(cleaned) >= 4:
                bullets.append(cleaned)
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
    skip_headings = {"table of contents", "toc", "license", "changelog", "contributing", "contributors"}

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
        # Prefer sections with at least 3 bullets over isolated 1-bullet lists.
        if len(bullets) >= 3:
            rank += 20

        if rank > best_rank:
            best_rank = rank
            best_bullets = bullets

    if best_bullets:
        return tuple(_split_feature_bullet(b) for b in best_bullets[:4])

    # Fallback cards when README has no bulleted features.
    lang_label = language or "Git-tracked"
    return (
        FeatureItem(
            title=f"{lang_label} Architecture",
            description=f"Clean, modular codebase inside {repo_name}.",
        ),
        FeatureItem(
            title="Fast Local Setup",
            description=f"Get started quickly with `{install_command}`.",
        ),
        FeatureItem(
            title="Versioned Workflow",
            description="Every commit and diff tracked deterministically in Git.",
        ),
    )


def _format_diff_text(text: str) -> str:
    """Trim overlong diff lines cleanly for video legibility."""
    clean = text.rstrip("\r\n")
    if len(clean) <= _MAX_DIFF_LINE_CHARS:
        return clean
    return f"{clean[: _MAX_DIFF_LINE_CHARS - 1]}…"


def _parse_shortstat(stat_output: str) -> tuple[int, int, int]:
    """Parse `git diff --shortstat` output into (files, insertions, deletions)."""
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


def _diff_file_priority(file_path: str) -> int:
    """Rank changed files so code diffs win over lockfiles or binary metadata."""
    name = Path(file_path).name.lower()
    if name in _LOCKFILE_NAMES:
        return -100
    ext = Path(file_path).suffix.lower()
    if ext in _SOURCE_EXTENSIONS:
        return 100
    if ext in {".md", ".toml", ".yaml", ".yml", ".json"}:
        return 40
    return 10


def _extract_diff_snippet(raw_diff: str) -> tuple[str, tuple[DiffLine, ...]]:
    """Select the most informative file diff chunk and extract up to 10 lines."""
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

        parsed: list[DiffLine] = []
        in_hunk = False
        has_changes = False
        for line in lines[1:]:
            if line.startswith("@@"):
                in_hunk = True
                parsed.append(DiffLine(kind="hunk", text=_format_diff_text(line)))
                continue
            if not in_hunk:
                continue
            if line.startswith("+") and not line.startswith("+++"):
                has_changes = True
                parsed.append(DiffLine(kind="add", text=_format_diff_text(line)))
            elif line.startswith("-") and not line.startswith("---"):
                has_changes = True
                parsed.append(DiffLine(kind="del", text=_format_diff_text(line)))
            elif line.startswith(" "):
                parsed.append(DiffLine(kind="ctx", text=_format_diff_text(line)))

            if len(parsed) >= _MAX_DIFF_LINES:
                break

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
        if path.name == "__init__.py":
            prio -= 20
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
        diff_lines.append(DiffLine(kind="hunk", text=f"@@ -0,0 +1,{min(len(content_lines), 8)} @@"))
        for line in content_lines[:8]:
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


def _extract_commit_summary(repo_root: Path) -> CommitSummary:
    """Read latest commit metadata and diff summary via `git log` and `git diff`."""
    head_check = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    if head_check.returncode != 0:
        return _preview_uncommitted_repo(repo_root)

    log_proc = _run_git(repo_root, ["log", "-1", "--format=%h%x1f%s%x1f%an%x1f%cr"])
    parts = log_proc.stdout.strip("\r\n").split("\x1f")
    short_hash = parts[0] if len(parts) > 0 and parts[0] else "HEAD"
    subject = _truncate_clean(parts[1], 72) if len(parts) > 1 and parts[1] else "Latest commit"
    author = parts[2] if len(parts) > 2 and parts[2] else "Developer"
    relative_date = parts[3] if len(parts) > 3 and parts[3] else "recently"

    parent_check = _run_git(repo_root, ["rev-parse", "--verify", "HEAD~1"])
    if parent_check.returncode == 0:
        stat_proc = _run_git(repo_root, ["diff", "--shortstat", "HEAD~1", "HEAD"])
        diff_proc = _run_git(repo_root, ["diff", "--unified=2", "--no-color", "HEAD~1", "HEAD"])
    else:
        stat_proc = _run_git(repo_root, ["show", "--shortstat", "--format=", "HEAD"])
        diff_proc = _run_git(repo_root, ["show", "--unified=2", "--no-color", "--format=", "HEAD"])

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


def scan_repository(path: str | Path = ".") -> RepoData:
    """Scan a local Git repository and return normalized `RepoData` for rendering."""
    target_path = Path(path).resolve()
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
    github_url = remote_url or pyproject_meta.get("url") or package_meta.get("url") or ""

    remote_slug = github_url.rstrip("/").rsplit("/", 1)[-1] if github_url else ""
    repo_name = (
        pyproject_meta.get("name")
        or package_meta.get("name")
        or h1_title
        or remote_slug
        or repo_root.name
    )

    manifest_desc = pyproject_meta.get("description") or package_meta.get("description") or ""
    tagline = _extract_tagline(sections, h1_title, manifest_desc)
    install_command = _extract_install_command(
        code_blocks=code_blocks,
        pyproject_meta=pyproject_meta,
        package_meta=package_meta,
        repo_name=repo_name,
        github_url=github_url,
    )

    language = pyproject_meta.get("language") or package_meta.get("language") or ""
    version = pyproject_meta.get("version") or package_meta.get("version") or ""
    features = _extract_features(sections, repo_name, language, install_command)
    commit = _extract_commit_summary(repo_root)

    cta = f"Try {repo_name} locally today"

    return RepoData(
        name=repo_name,
        tagline=tagline,
        install_command=install_command,
        features=features,
        commit=commit,
        github_url=github_url,
        cta=cta,
        language=language,
        version=version,
    )
