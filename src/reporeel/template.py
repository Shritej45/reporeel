"""Self-contained Screen Studio-style HTML/CSS/JS template with adaptive palettes & layout styles."""

from __future__ import annotations

import html
import json
import re
from typing import Literal

from reporeel.scanner import FileEntry, RepoData
from reporeel.timeline import (
    CODE_ZOOM_END,
    CODE_ZOOM_OUT_END,
    CODE_ZOOM_OUT_START,
    CODE_ZOOM_START,
    DURATION_SECONDS,
    FEAT_ENTER_END,
    FEAT_ENTER_START,
    FEAT_EXIT_END,
    FEAT_EXIT_START,
    FILE_CLICK_TIME,
    FILE_MOVE_END,
    FILE_MOVE_START,
    FPS,
    OUTRO_ENTER_END,
    OUTRO_ENTER_START,
    STAR_CLICK_TIME,
    STAR_INCREMENT_TIME,
    STAR_MOVE_END,
    STAR_MOVE_START,
    STAR_ZOOM_END,
    STAR_ZOOM_OUT_END,
    STAR_ZOOM_OUT_START,
    STAR_ZOOM_START,
    TERM_CLOSE_END,
    TERM_CLOSE_START,
    TERM_OPEN_END,
    TERM_OPEN_START,
    TERM_OUTPUT_TIME,
    TERM_ZOOM_END,
    TERM_ZOOM_START,
    TOTAL_FRAMES,
    compute_key_tap_times,
)

VideoFormat = Literal["16:9", "9:16"]
ThemeName = Literal["dark", "light"]
StyleName = Literal["github", "bento", "terminal"]

FORMAT_DIMENSIONS: dict[VideoFormat, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

_BASE_THEMES: dict[ThemeName, dict[str, str]] = {
    "dark": {
        "win_bg": "#0d1117",
        "chrome_bg": "#161b22",
        "surface": "#161b22",
        "surface_hover": "#1f242c",
        "btn_bg": "#21262d",
        "btn_border": "#30363d",
        "border": "#30363d",
        "text": "#e6edf3",
        "text_muted": "#8b949e",
        "star_gold": "#e3b341",
        "star_glow": "rgba(227, 179, 65, 0.36)",
        "add_bg": "rgba(46, 160, 67, 0.18)",
        "add_fg": "#3fb950",
        "del_bg": "rgba(248, 81, 73, 0.18)",
        "del_fg": "#f85149",
        "hunk_bg": "rgba(56, 139, 253, 0.10)",
        "hunk_fg": "#79c0ff",
        "term_bg": "#0b0f17",
        "card_bg": "rgba(22, 27, 34, 0.94)",
        "shadow": "0 36px 110px rgba(0, 0, 0, 0.68)",
    },
    "light": {
        "win_bg": "#ffffff",
        "chrome_bg": "#f6f8fa",
        "surface": "#f6f8fa",
        "surface_hover": "#eef1f4",
        "btn_bg": "#f6f8fa",
        "btn_border": "#d0d7de",
        "border": "#d0d7de",
        "text": "#1f2328",
        "text_muted": "#656d76",
        "star_gold": "#bf8700",
        "star_glow": "rgba(191, 135, 0, 0.25)",
        "add_bg": "rgba(26, 127, 55, 0.12)",
        "add_fg": "#1a7f37",
        "del_bg": "rgba(207, 34, 46, 0.12)",
        "del_fg": "#cf222e",
        "hunk_bg": "rgba(9, 105, 218, 0.08)",
        "hunk_fg": "#0550ae",
        "term_bg": "#0f172a",
        "card_bg": "rgba(255, 255, 255, 0.96)",
        "shadow": "0 30px 90px rgba(15, 23, 42, 0.18)",
    },
}

_ACCENT_PRESETS: dict[str, dict[ThemeName, dict[str, str]]] = {
    "violet": {
        "dark": {
            "studio_bg": "#070913",
            "studio_glow_a": "rgba(168, 85, 247, 0.24)",
            "studio_glow_b": "rgba(56, 189, 248, 0.22)",
            "accent": "#38bdf8",
            "accent_2": "#a855f7",
            "accent_soft": "rgba(168, 85, 247, 0.16)",
            "tab_underline": "#a855f7",
        },
        "light": {
            "studio_bg": "#eef2ff",
            "studio_glow_a": "rgba(124, 58, 237, 0.16)",
            "studio_glow_b": "rgba(2, 132, 199, 0.14)",
            "accent": "#7c3aed",
            "accent_2": "#0284c7",
            "accent_soft": "rgba(124, 58, 237, 0.11)",
            "tab_underline": "#7c3aed",
        },
    },
    "amber": {
        "dark": {
            "studio_bg": "#0c0a09",
            "studio_glow_a": "rgba(245, 158, 11, 0.22)",
            "studio_glow_b": "rgba(249, 115, 22, 0.18)",
            "accent": "#f59e0b",
            "accent_2": "#fb923c",
            "accent_soft": "rgba(245, 158, 11, 0.15)",
            "tab_underline": "#f97316",
        },
        "light": {
            "studio_bg": "#fef7ec",
            "studio_glow_a": "rgba(217, 119, 6, 0.15)",
            "studio_glow_b": "rgba(234, 88, 12, 0.12)",
            "accent": "#d97706",
            "accent_2": "#ea580c",
            "accent_soft": "rgba(217, 119, 6, 0.12)",
            "tab_underline": "#ea580c",
        },
    },
    "emerald": {
        "dark": {
            "studio_bg": "#060b14",
            "studio_glow_a": "rgba(99, 102, 241, 0.24)",
            "studio_glow_b": "rgba(52, 211, 153, 0.20)",
            "accent": "#34d399",
            "accent_2": "#6366f1",
            "accent_soft": "rgba(52, 211, 153, 0.15)",
            "tab_underline": "#34d399",
        },
        "light": {
            "studio_bg": "#ecfdf5",
            "studio_glow_a": "rgba(5, 150, 105, 0.15)",
            "studio_glow_b": "rgba(79, 70, 229, 0.12)",
            "accent": "#059669",
            "accent_2": "#4f46e5",
            "accent_soft": "rgba(5, 150, 105, 0.11)",
            "tab_underline": "#059669",
        },
    },
    "blue": {
        "dark": {
            "studio_bg": "#060811",
            "studio_glow_a": "rgba(47, 129, 247, 0.24)",
            "studio_glow_b": "rgba(20, 184, 166, 0.20)",
            "accent": "#2f81f7",
            "accent_2": "#14b8a6",
            "accent_soft": "rgba(56, 139, 253, 0.15)",
            "tab_underline": "#f78166",
        },
        "light": {
            "studio_bg": "#e8eef7",
            "studio_glow_a": "rgba(9, 105, 218, 0.18)",
            "studio_glow_b": "rgba(13, 148, 136, 0.14)",
            "accent": "#0969da",
            "accent_2": "#0d9488",
            "accent_soft": "rgba(9, 105, 218, 0.12)",
            "tab_underline": "#fd8c73",
        },
    },
}


def get_dimensions(fmt: VideoFormat) -> tuple[int, int]:
    """Return `(width, height)` pixel dimensions for the requested video format."""
    if fmt not in FORMAT_DIMENSIONS:
        raise ValueError(f"Unsupported format {fmt!r}; expected '16:9' or '9:16'.")
    return FORMAT_DIMENSIONS[fmt]


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def resolve_adaptive_palette(
    repo: RepoData,
    *,
    theme: ThemeName = "dark",
    accent: str = "auto",
) -> tuple[str, dict[str, str]]:
    """Resolve `(palette_name, css_tokens)` adaptively from language/topics or `--accent`."""
    if theme not in _BASE_THEMES:
        raise ValueError(f"Unsupported theme {theme!r}; expected 'dark' or 'light'.")

    base = dict(_BASE_THEMES[theme])
    raw_accent = (accent or "auto").strip().lower()

    if raw_accent == "teal":
        raw_accent = "blue"

    if raw_accent in _ACCENT_PRESETS:
        base.update(_ACCENT_PRESETS[raw_accent][theme])
        return raw_accent, base

    if re.fullmatch(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", raw_accent):
        base.update(_ACCENT_PRESETS["blue"][theme])
        base["accent"] = raw_accent
        base["accent_2"] = raw_accent
        base["tab_underline"] = raw_accent
        base["accent_soft"] = _hex_to_rgba(raw_accent, 0.16)
        base["studio_glow_a"] = _hex_to_rgba(raw_accent, 0.24)
        return raw_accent, base

    if raw_accent != "auto":
        raise ValueError(
            f"Unsupported accent {accent!r}; choose 'auto', 'violet', 'amber', 'emerald', 'blue', or a hex color (#RRGGBB)."
        )

    lang = repo.language.strip().lower()
    topics_set = {t.strip().lower() for t in repo.topics}
    text_blob = f"{repo.tagline} {repo.install_command}".lower()

    if lang in {"rust", "go", "c", "c++", "zig", "shell"}:
        preset = "amber"
    elif lang in {"python", "jupyter notebook"}:
        preset = "violet"
    elif lang in {"typescript", "javascript", "html", "css", "svelte", "vue"}:
        preset = "emerald"
    elif topics_set & {"ai", "ml", "llm", "machine-learning", "deep-learning", "pytorch", "agents"}:
        preset = "violet"
    elif topics_set & {"rust", "systems", "compiler", "wasm", "cli", "terminal"}:
        preset = "amber"
    elif topics_set & {"react", "nextjs", "web", "frontend", "typescript", "node", "tailwind"}:
        preset = "emerald"
    elif any(k in text_blob for k in ("cli", "terminal", "command-line")):
        preset = "amber"
    else:
        preset = "blue"

    base.update(_ACCENT_PRESETS[preset][theme])
    return preset, base


def _safe_json_for_script(payload: object) -> str:
    """Serialize JSON safely for inline `<script>` embedding."""
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


def _format_count_exact(value: int) -> str:
    return f"{max(0, value):,}"


def _display_repo_url(repo: RepoData) -> str:
    if repo.github_url:
        return repo.github_url.replace("https://", "").replace("http://", "").rstrip("/")
    if repo.owner and repo.owner != "local":
        return f"github.com/{repo.owner}/{repo.name}"
    return f"local/{repo.name}"


def _render_file_rows(entries: tuple[FileEntry, ...], commit_subject: str, relative_date: str) -> str:
    folder_svg = (
        '<svg class="tree-icon tree-dir" viewBox="0 0 16 16" width="18" height="18" fill="currentColor">'
        '<path d="M1.75 1A1.75 1.75 0 0 0 0 2.75v10.5C0 14.216.784 15 1.75 15h12.5A1.75 1.75 0 0 0 16 13.25v-8.5'
        'A1.75 1.75 0 0 0 14.25 3H7.5a.25.25 0 0 1-.2-.1l-.9-1.2C6.07 1.26 5.55 1 5 1H1.75Z"></path></svg>'
    )
    file_svg = (
        '<svg class="tree-icon tree-file" viewBox="0 0 16 16" width="18" height="18" fill="currentColor">'
        '<path d="M2 1.75C2 .784 2.784 0 3.75 0h6.586c.464 0 .909.184 1.237.513l2.914 2.914c.329.328.513.773.513 '
        '1.237v9.586A1.75 1.75 0 0 1 13.25 16h-9.5A1.75 1.75 0 0 1 2 14.25Zm1.75-.25a.25.25 0 0 0-.25.25v12.5c0 '
        '.138.112.25.25.25h9.5a.25.25 0 0 0 .25-.25V6h-2.75A1.75 1.75 0 0 1 9 4.25V1.5Zm6.75.062V4.25c0 .138.112.25'
        '.25.25h2.688l-.011-.013-2.914-2.914-.013-.011Z"></path></svg>'
    )

    rows_to_render = entries or (
        FileEntry(name="src", kind="dir", highlighted=False),
        FileEntry(name="README.md", kind="file", highlighted=True),
    )

    out: list[str] = []
    for entry in rows_to_render:
        icon = folder_svg if entry.kind == "dir" else file_svg
        row_id = ' id="target-file-row"' if entry.highlighted else ""
        cls = "tree-row is-target-candidate" if entry.highlighted else "tree-row"
        msg = html.escape(commit_subject) if entry.highlighted else "Updated workspace files"
        date_txt = html.escape(relative_date) if entry.highlighted else "recent"
        out.append(
            f'<div class="{cls}"{row_id}>'
            f'  <span class="tree-name">{icon}<span>{html.escape(entry.name)}</span></span>'
            f'  <span class="tree-msg">{msg}</span>'
            f'  <span class="tree-age">{date_txt}</span>'
            f"</div>"
        )
    return "\n                ".join(out)


def render_html(
    repo: RepoData,
    *,
    fmt: VideoFormat = "16:9",
    theme: ThemeName = "dark",
    style: StyleName = "github",
    accent: str = "auto",
) -> str:
    """Generate a self-contained Screen Studio-style HTML showcase with adaptive style & accent."""
    if style not in ("github", "bento", "terminal"):
        raise ValueError(f"Unsupported style {style!r}; expected 'github', 'bento', or 'terminal'.")

    width, height = get_dimensions(fmt)
    is_vertical = fmt == "9:16"
    palette_name, p = resolve_adaptive_palette(repo, theme=theme, accent=accent)

    owner_label = repo.owner or "local"
    display_url = _display_repo_url(repo)
    browser_url = f"https://{display_url}" if display_url.startswith("github.com/") else display_url

    star_before = _format_count_exact(repo.stars)
    star_after = _format_count_exact(repo.stars + 1)
    forks_label = _format_count_exact(repo.forks)

    escaped_owner = html.escape(owner_label)
    escaped_name = html.escape(repo.name)
    escaped_tagline = html.escape(repo.tagline)
    escaped_url = html.escape(display_url)
    escaped_browser_url = html.escape(browser_url)
    escaped_branch = html.escape(repo.default_branch or "main")
    escaped_hash = html.escape(repo.commit.short_hash)
    escaped_subject = html.escape(repo.commit.subject)
    escaped_author = html.escape(repo.commit.author)
    escaped_date = html.escape(repo.commit.relative_date)
    escaped_diff_file = html.escape(repo.commit.diff_file or "README.md")
    escaped_cta = html.escape(repo.cta)
    escaped_lang = html.escape(repo.language or "Git")

    topics_list = repo.topics[:4] if repo.topics else tuple(t for t in (repo.language.lower(), "git", "open-source") if t)
    topics_html = "\n                ".join(
        f'<span class="topic-pill">{html.escape(topic)}</span>' for topic in topics_list[:4]
    )

    tree_html = _render_file_rows(repo.file_tree, repo.commit.subject, repo.commit.relative_date)

    diff_rows_html: list[str] = []
    for idx, line in enumerate(repo.commit.diff_lines):
        diff_rows_html.append(
            f'<div class="code-line diff-{line.kind}" data-diff-idx="{idx}">'
            f'  <span class="code-ln">{idx + 1}</span>'
            f'  <span class="code-txt">{html.escape(line.text)}</span>'
            f"</div>"
        )
    diff_html = "\n                  ".join(diff_rows_html)

    feat_cards_html: list[str] = []
    for idx, feat in enumerate(repo.features[:4]):
        desc_html = (
            f'<p class="feat-desc">{html.escape(feat.description)}</p>'
            if feat.description
            else ""
        )
        feat_cards_html.append(
            f'<article class="feat-card" data-feat-idx="{idx}">'
            f'  <div class="feat-top">'
            f'    <span class="feat-num">{idx + 1:02d}</span>'
            f'    <span class="feat-badge">README Highlight</span>'
            f"  </div>"
            f'  <h3 class="feat-title">{html.escape(feat.title)}</h3>'
            f"  {desc_html}"
            f"</article>"
        )
    features_html = "\n          ".join(feat_cards_html)

    key_tap_times = compute_key_tap_times(repo.install_command)

    runtime_payload = _safe_json_for_script(
        {
            "fps": FPS,
            "duration": DURATION_SECONDS,
            "totalFrames": TOTAL_FRAMES,
            "width": width,
            "height": height,
            "format": fmt,
            "theme": theme,
            "style": style,
            "accent": palette_name,
            "repoName": repo.name,
            "starBefore": star_before,
            "starAfter": star_after,
            "installCommand": repo.install_command,
            "keyTapTimes": key_tap_times,
            "timeline": {
                "starMoveStart": STAR_MOVE_START,
                "starMoveEnd": STAR_MOVE_END,
                "starZoomStart": STAR_ZOOM_START,
                "starZoomEnd": STAR_ZOOM_END,
                "starClick": STAR_CLICK_TIME,
                "starIncrement": STAR_INCREMENT_TIME,
                "starZoomOutStart": STAR_ZOOM_OUT_START,
                "starZoomOutEnd": STAR_ZOOM_OUT_END,
                "fileMoveStart": FILE_MOVE_START,
                "fileMoveEnd": FILE_MOVE_END,
                "fileClick": FILE_CLICK_TIME,
                "codeZoomStart": CODE_ZOOM_START,
                "codeZoomEnd": CODE_ZOOM_END,
                "codeZoomOutStart": CODE_ZOOM_OUT_START,
                "codeZoomOutEnd": CODE_ZOOM_OUT_END,
                "termOpenStart": TERM_OPEN_START,
                "termOpenEnd": TERM_OPEN_END,
                "termZoomStart": TERM_ZOOM_START,
                "termZoomEnd": TERM_ZOOM_END,
                "termOutput": TERM_OUTPUT_TIME,
                "termCloseStart": TERM_CLOSE_START,
                "termCloseEnd": TERM_CLOSE_END,
                "featEnterStart": FEAT_ENTER_START,
                "featEnterEnd": FEAT_ENTER_END,
                "featExitStart": FEAT_EXIT_START,
                "featExitEnd": FEAT_EXIT_END,
                "outroEnterStart": OUTRO_ENTER_START,
                "outroEnterEnd": OUTRO_ENTER_END,
            },
        }
    )

    win_w = 996 if is_vertical else 1660
    win_h = 1660 if is_vertical else 920
    grid_cols = "1fr" if is_vertical else "minmax(0, 1.85fr) minmax(300px, 0.78fr)"
    feat_cols = "1fr" if is_vertical else "repeat(2, minmax(0, 1fr))"
    term_w = 720 if is_vertical else 980
    bento_cols = "1fr" if is_vertical else "repeat(12, minmax(0, 1fr))"

    # Style-specific workspace inner markup while preserving identical interactive IDs.
    if style == "bento":
        workspace_markup = f"""
        <section class="browser-win bento-shell" id="browser-win">
          <div class="macos-bar">
            <div class="traffic-lights">
              <span class="tl tl-r"></span>
              <span class="tl tl-y"></span>
              <span class="tl tl-g"></span>
            </div>
            <div class="omnibox">{escaped_browser_url}</div>
            <div class="chrome-spacer">bento</div>
          </div>

          <div class="bento-grid">
            <div class="bento-tile bento-hero">
              <div class="bento-kicker">{escaped_lang} · {escaped_branch}</div>
              <h1 class="bento-title"><span class="muted-owner">{escaped_owner}/</span>{escaped_name}</h1>
              <p class="bento-desc">{escaped_tagline}</p>
              <div class="topics-wrap">{topics_html}</div>
            </div>

            <div class="bento-tile bento-stats">
              <div class="bento-kicker">REPOSITORY METRICS</div>
              <div class="bento-actions">
                <div class="gh-btn bento-star-btn" id="star-btn">
                  <svg class="star-svg" viewBox="0 0 16 16" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5">
                    <path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"></path>
                  </svg>
                  <span id="star-label">Star</span>
                  <span class="gh-btn-count" id="star-count">{star_before}</span>
                </div>
                <div class="gh-btn">
                  <span>Forks</span>
                  <span class="gh-btn-count">{forks_label}</span>
                </div>
              </div>
              <div class="about-stats">
                <div class="about-stat-row"><span>Stars</span><strong id="sidebar-stars">{star_before}</strong></div>
                <div class="about-stat-row"><span>Latest Commit</span><strong>{escaped_hash}</strong></div>
                <div class="about-stat-row"><span>URL</span><strong>{escaped_url}</strong></div>
              </div>
            </div>

            <div class="bento-tile bento-explorer main-col">
              <div class="explorer-panel" id="explorer-panel">
                <div class="explorer-header">
                  <div class="commit-author-badge">
                    <span class="author-dot"></span>
                    <span>{escaped_author}</span>
                    <span class="commit-subj-inline">{escaped_subject}</span>
                  </div>
                  <span class="latest-meta-pill">{escaped_hash}</span>
                </div>
                {tree_html}
              </div>

              <div class="readme-box" id="readme-box" style="display: none;"></div>

              <div class="code-viewer bento-code-viewer" id="code-viewer">
                <div class="code-header">
                  <div class="code-file-pill">
                    <span>{escaped_diff_file}</span>
                    <span class="latest-meta-pill">· commit {escaped_hash}</span>
                  </div>
                  <div class="code-diff-badges">
                    <span class="badge-add">+{repo.commit.insertions}</span>
                    <span class="badge-del">-{repo.commit.deletions}</span>
                  </div>
                </div>
                <div class="code-body" id="code-body">
                  {diff_html}
                </div>
              </div>
            </div>
          </div>

          <div class="terminal-drawer" id="terminal-drawer">
            <div class="term-bar">
              <div class="traffic-lights">
                <span class="tl tl-r"></span>
                <span class="tl tl-y"></span>
                <span class="tl tl-g"></span>
              </div>
              <span class="term-title">zsh — ~/{escaped_name}</span>
              <span class="term-title">local</span>
            </div>
            <div class="term-body">
              <div class="term-line">
                <span class="term-prompt">$</span>
                <span><span class="term-typed" id="term-typed"></span><span class="term-cursor" id="term-cursor"></span></span>
              </div>
              <div class="term-out" id="term-out">
                <div>✓ Installed {escaped_name} cleanly</div>
                <div>✓ Ready in local shell</div>
              </div>
            </div>
          </div>
        </section>"""
    elif style == "terminal":
        workspace_markup = f"""
        <section class="browser-win term-shell" id="browser-win">
          <div class="macos-bar">
            <div class="traffic-lights">
              <span class="tl tl-r"></span>
              <span class="tl tl-y"></span>
              <span class="tl tl-g"></span>
            </div>
            <div class="omnibox">tmux — {escaped_owner}/{escaped_name} ({escaped_branch})</div>
            <div class="chrome-spacer">CLI</div>
          </div>

          <div class="tui-hud-bar">
            <div class="tui-left">
              <span class="tui-badge">{escaped_lang}</span>
              <span class="tui-repo">{escaped_owner}/{escaped_name}</span>
              <span class="latest-meta-pill">· {escaped_tagline}</span>
            </div>
            <div class="repo-actions">
              <div class="gh-btn"><span>Forks</span><span class="gh-btn-count">{forks_label}</span></div>
              <div class="gh-btn" id="star-btn">
                <svg class="star-svg" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.4">
                  <path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"></path>
                </svg>
                <span id="star-label">Star</span>
                <span class="gh-btn-count" id="star-count">{star_before}</span>
              </div>
            </div>
          </div>

          <div class="tui-panes">
            <div class="main-col tui-main">
              <div class="explorer-panel" id="explorer-panel">
                <div class="explorer-header">
                  <div class="commit-author-badge">
                    <span class="term-prompt">$</span>
                    <span>git ls-tree --name-only {escaped_hash}</span>
                  </div>
                  <span class="latest-meta-pill">{escaped_author} · {escaped_date}</span>
                </div>
                {tree_html}
              </div>

              <div class="readme-box" id="readme-box">
                <div class="readme-bar">README.md — overview</div>
                <div class="readme-body">
                  <div class="term-line"><span class="term-prompt">$</span><span class="term-typed">gh repo view {escaped_owner}/{escaped_name}</span></div>
                  <p class="readme-lead">{escaped_tagline}</p>
                  <div class="topics-wrap">{topics_html}</div>
                </div>
              </div>

              <div class="code-viewer tui-code-viewer" id="code-viewer">
                <div class="code-header">
                  <div class="code-file-pill">
                    <span>$ git show {escaped_hash} -- {escaped_diff_file}</span>
                  </div>
                  <div class="code-diff-badges">
                    <span class="badge-add">+{repo.commit.insertions}</span>
                    <span class="badge-del">-{repo.commit.deletions}</span>
                  </div>
                </div>
                <div class="code-body" id="code-body">
                  {diff_html}
                </div>
              </div>
            </div>
          </div>

          <div style="display:none;"><strong id="sidebar-stars">{star_before}</strong></div>

          <div class="terminal-drawer" id="terminal-drawer">
            <div class="term-bar">
              <div class="traffic-lights">
                <span class="tl tl-r"></span>
                <span class="tl tl-y"></span>
                <span class="tl tl-g"></span>
              </div>
              <span class="term-title">zsh — ~/{escaped_name}</span>
              <span class="term-title">install</span>
            </div>
            <div class="term-body">
              <div class="term-line">
                <span class="term-prompt">$</span>
                <span><span class="term-typed" id="term-typed"></span><span class="term-cursor" id="term-cursor"></span></span>
              </div>
              <div class="term-out" id="term-out">
                <div>✓ Installed {escaped_name} cleanly</div>
                <div>✓ Ready in local shell</div>
              </div>
            </div>
          </div>
        </section>"""
    else:
        workspace_markup = f"""
        <section class="browser-win" id="browser-win">
          <div class="macos-bar">
            <div class="traffic-lights">
              <span class="tl tl-r"></span>
              <span class="tl tl-y"></span>
              <span class="tl tl-g"></span>
            </div>
            <div class="omnibox">
              <svg viewBox="0 0 16 16" width="13" height="13" fill="currentColor"><path d="M4 4a4 4 0 0 1 8 0v2h.25c.966 0 1.75.784 1.75 1.75v5.5A1.75 1.75 0 0 1 12.25 15h-8.5A1.75 1.75 0 0 1 2 13.25v-5.5C2 6.784 2.784 6 3.75 6H4Zm8.25 3.5h-8.5a.25.25 0 0 0-.25.25v5.5c0 .138.112.25.25.25h8.5a.25.25 0 0 0 .25-.25v-5.5a.25.25 0 0 0-.25-.25ZM10.5 6V4a2.5 2.5 0 1 0-5 0v2Z"></path></svg>
              <span>{escaped_browser_url}</span>
            </div>
            <div class="chrome-spacer">reporeel</div>
          </div>

          <header class="gh-topbar">
            <div class="gh-nav-row">
              <div class="gh-brand">
                <svg viewBox="0 0 16 16" width="28" height="28" fill="currentColor" aria-hidden="true">
                  <path d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"></path>
                </svg>
                <div class="gh-crumb">
                  <span>{escaped_owner}</span>
                  <span class="slash">/</span>
                  <span class="repo-strong">{escaped_name}</span>
                </div>
              </div>
              <div class="gh-search-pill">Type / to search</div>
            </div>
            <nav class="gh-tabs">
              <div class="gh-tab active">
                <svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="m11.28 3.22 4.25 4.25a.75.75 0 0 1 0 1.06l-4.25 4.25a.749.749 0 0 1-1.275-.326.749.749 0 0 1 .215-.734L13.94 8l-3.72-3.72a.749.749 0 0 1 .326-1.275.749.749 0 0 1 .734.215Zm-6.56 0a.751.751 0 0 1 1.042.018.751.751 0 0 1 .018 1.042L2.06 8l3.72 3.72a.749.749 0 0 1-.326 1.275.749.749 0 0 1-.734-.215L.47 8.53a.75.75 0 0 1 0-1.06Z"></path></svg>
                <span>Code</span>
              </div>
              <div class="gh-tab"><span>Issues</span><span class="gh-count-chip">12</span></div>
              <div class="gh-tab"><span>Pull requests</span><span class="gh-count-chip">4</span></div>
              <div class="gh-tab"><span>Actions</span></div>
            </nav>
          </header>

          <div class="gh-content">
            <div class="repo-header">
              <div class="repo-title-group">
                <svg viewBox="0 0 16 16" width="18" height="18" fill="currentColor" style="color: var(--text-muted)"><path d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z"></path></svg>
                <div class="repo-heading">{escaped_owner}<span>/</span>{escaped_name}</div>
                <span class="public-pill">Public</span>
              </div>
              <div class="repo-actions">
                <div class="gh-btn">
                  <span>Fork</span>
                  <span class="gh-btn-count">{forks_label}</span>
                </div>
                <div class="gh-btn" id="star-btn">
                  <svg class="star-svg" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.4">
                    <path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"></path>
                  </svg>
                  <span id="star-label">Star</span>
                  <span class="gh-btn-count" id="star-count">{star_before}</span>
                </div>
              </div>
            </div>

            <div class="workspace-grid">
              <div class="main-col">
                <div class="branch-bar">
                  <div class="branch-pill">
                    <svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor"><path d="M9.5 3.25a2.25 2.25 0 1 1 3 2.122V6A2.5 2.5 0 0 1 10 8.5H6a1 1 0 0 0-1 1v1.128a2.251 2.251 0 1 1-1.5 0V5.372a2.25 2.25 0 1 1 1.5 0v1.836A2.493 2.493 0 0 1 6 7h4a1 1 0 0 0 1-1v-.628A2.25 2.25 0 0 1 9.5 3.25Z"></path></svg>
                    <span>{escaped_branch}</span>
                  </div>
                  <div class="latest-meta-pill">{escaped_hash} · {escaped_date}</div>
                </div>

                <div class="explorer-panel" id="explorer-panel">
                  <div class="explorer-header">
                    <div class="commit-author-badge">
                      <span class="author-dot"></span>
                      <span>{escaped_author}</span>
                      <span class="commit-subj-inline">{escaped_subject}</span>
                    </div>
                    <span class="latest-meta-pill">{escaped_hash}</span>
                  </div>
                  {tree_html}
                </div>

                <div class="readme-box" id="readme-box">
                  <div class="readme-bar">README.md</div>
                  <div class="readme-body">
                    <h2 class="readme-h1">{escaped_name}</h2>
                    <p class="readme-lead">{escaped_tagline}</p>
                  </div>
                </div>

                <div class="code-viewer" id="code-viewer">
                  <div class="code-header">
                    <div class="code-file-pill">
                      <span>{escaped_diff_file}</span>
                      <span class="latest-meta-pill">· commit {escaped_hash}</span>
                    </div>
                    <div class="code-diff-badges">
                      <span class="badge-add">+{repo.commit.insertions}</span>
                      <span class="badge-del">-{repo.commit.deletions}</span>
                    </div>
                  </div>
                  <div class="code-body" id="code-body">
                  {diff_html}
                  </div>
                </div>
              </div>

              <aside class="side-col">
                <div class="about-card">
                  <h3 class="about-heading">About</h3>
                  <p class="about-desc">{escaped_tagline}</p>
                  <div class="about-url">{escaped_url}</div>
                  <div class="topics-wrap">
                    {topics_html}
                  </div>
                  <div class="about-stats">
                    <div class="about-stat-row"><span>Stars</span><strong id="sidebar-stars">{star_before}</strong></div>
                    <div class="about-stat-row"><span>Forks</span><strong>{forks_label}</strong></div>
                    <div class="about-stat-row"><span>Language</span><strong>{escaped_lang}</strong></div>
                  </div>
                </div>
              </aside>
            </div>
          </div>

          <div class="terminal-drawer" id="terminal-drawer">
            <div class="term-bar">
              <div class="traffic-lights">
                <span class="tl tl-r"></span>
                <span class="tl tl-y"></span>
                <span class="tl tl-g"></span>
              </div>
              <span class="term-title">zsh — ~/{escaped_name}</span>
              <span class="term-title">local</span>
            </div>
            <div class="term-body">
              <div class="term-line">
                <span class="term-prompt">$</span>
                <span><span class="term-typed" id="term-typed"></span><span class="term-cursor" id="term-cursor"></span></span>
              </div>
              <div class="term-out" id="term-out">
                <div>✓ Installed {escaped_name} cleanly</div>
                <div>✓ Ready in local shell</div>
              </div>
            </div>
          </div>
        </section>"""

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="{theme}" data-format="{fmt}" data-style="{style}" data-accent="{html.escape(palette_name)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escaped_owner}/{escaped_name} — reporeel showcase</title>
  <style>
    :root {{
      --studio-bg: {p["studio_bg"]};
      --studio-glow-a: {p["studio_glow_a"]};
      --studio-glow-b: {p["studio_glow_b"]};
      --win-bg: {p["win_bg"]};
      --chrome-bg: {p["chrome_bg"]};
      --surface: {p["surface"]};
      --surface-hover: {p["surface_hover"]};
      --btn-bg: {p["btn_bg"]};
      --btn-border: {p["btn_border"]};
      --border: {p["border"]};
      --text: {p["text"]};
      --text-muted: {p["text_muted"]};
      --accent: {p["accent"]};
      --accent-2: {p["accent_2"]};
      --accent-soft: {p["accent_soft"]};
      --tab-underline: {p["tab_underline"]};
      --star-gold: {p["star_gold"]};
      --star-glow: {p["star_glow"]};
      --add-bg: {p["add_bg"]};
      --add-fg: {p["add_fg"]};
      --del-bg: {p["del_bg"]};
      --del-fg: {p["del_fg"]};
      --hunk-bg: {p["hunk_bg"]};
      --hunk-fg: {p["hunk_fg"]};
      --term-bg: {p["term_bg"]};
      --card-bg: {p["card_bg"]};
      --shadow: {p["shadow"]};
      --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", system-ui, sans-serif;
      --font-mono: "JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, ui-monospace, monospace;
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    html, body {{
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: #02040a;
      color: var(--text);
      font-family: var(--font-sans);
      -webkit-font-smoothing: antialiased;
    }}

    body.capture-mode {{
      background: var(--studio-bg);
    }}

    .viewport-shell {{
      width: 100vw;
      height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }}

    .stage {{
      width: {width}px;
      height: {height}px;
      position: relative;
      overflow: hidden;
      background: var(--studio-bg);
      transform-origin: center center;
      flex-shrink: 0;
    }}

    .studio-wallpaper {{
      position: absolute;
      inset: 0;
      background:
        radial-gradient(1080px 760px at 14% 16%, var(--studio-glow-a), transparent 66%),
        radial-gradient(1020px 740px at 86% 84%, var(--studio-glow-b), transparent 66%),
        linear-gradient(160deg, var(--studio-bg) 0%, var(--studio-bg) 100%);
      pointer-events: none;
    }}

    .studio-dots {{
      position: absolute;
      inset: 0;
      background-image: radial-gradient(rgba(148, 163, 184, 0.12) 1px, transparent 1px);
      background-size: 32px 32px;
      pointer-events: none;
    }}

    .camera-rig {{
      width: {width}px;
      height: {height}px;
      position: relative;
      transform-origin: 0 0;
      will-change: transform;
      display: flex;
      align-items: center;
      justify-content: center;
    }}

    .browser-win {{
      width: {win_w}px;
      height: {win_h}px;
      background: var(--win-bg);
      border: 1px solid var(--border);
      border-radius: 22px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      position: relative;
    }}

    .term-shell {{
      background: var(--term-bg);
    }}

    .macos-bar {{
      height: 54px;
      background: var(--chrome-bg);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 22px;
      flex-shrink: 0;
    }}

    .traffic-lights {{
      display: flex;
      align-items: center;
      gap: 9px;
      width: 90px;
    }}

    .tl {{ width: 13px; height: 13px; border-radius: 50%; }}
    .tl-r {{ background: #ff5f56; }}
    .tl-y {{ background: #ffbd2e; }}
    .tl-g {{ background: #27c93f; }}

    .omnibox {{
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 7px 22px;
      min-width: {"460px" if is_vertical else "560px"};
      max-width: 72%;
      justify-content: center;
      border-radius: 10px;
      background: var(--win-bg);
      border: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 14px;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .chrome-spacer {{
      width: 90px;
      text-align: right;
      font-size: 12px;
      font-family: var(--font-mono);
      color: var(--text-muted);
      opacity: 0.7;
    }}

    /* GitHub Style Header */
    .gh-topbar {{
      background: var(--chrome-bg);
      border-bottom: 1px solid var(--border);
      padding: {"14px 28px 0" if is_vertical else "14px 36px 0"};
      display: flex;
      flex-direction: column;
      gap: 14px;
      flex-shrink: 0;
    }}

    .gh-nav-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 18px;
    }}

    .gh-brand {{
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 18px;
      color: var(--text);
      min-width: 0;
    }}

    .gh-crumb {{
      display: flex;
      align-items: center;
      gap: 8px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .gh-crumb .slash {{ color: var(--text-muted); }}
    .gh-crumb .repo-strong {{ font-weight: 700; }}

    .gh-search-pill {{
      padding: 6px 14px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--win-bg);
      color: var(--text-muted);
      font-family: var(--font-mono);
      font-size: 13px;
    }}

    .gh-tabs {{
      display: flex;
      align-items: center;
      gap: 24px;
      font-size: 15px;
      font-weight: 500;
      color: var(--text-muted);
    }}

    .gh-tab {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 4px 12px;
      border-bottom: 2px solid transparent;
    }}

    .gh-tab.active {{
      color: var(--text);
      font-weight: 600;
      border-bottom-color: var(--tab-underline);
    }}

    .gh-count-chip {{
      padding: 1px 7px;
      border-radius: 999px;
      background: var(--btn-bg);
      font-size: 12px;
      color: var(--text-muted);
    }}

    .gh-content {{
      padding: {"24px 28px" if is_vertical else "24px 36px"};
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 22px;
      overflow: hidden;
      position: relative;
    }}

    .repo-header {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 18px;
      border-bottom: 1px solid var(--border);
    }}

    .repo-title-group {{
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }}

    .repo-heading {{
      font-size: {"26px" if is_vertical else "28px"};
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--accent);
    }}

    .repo-heading span {{
      color: var(--text-muted);
      font-weight: 400;
      margin: 0 4px;
    }}

    .public-pill {{
      padding: 3px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      font-size: 12px;
      font-weight: 600;
      color: var(--text-muted);
    }}

    .repo-actions {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}

    .gh-btn {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 14px;
      border-radius: 8px;
      background: var(--btn-bg);
      border: 1px solid var(--btn-border);
      color: var(--text);
      font-size: 14px;
      font-weight: 600;
      transform-origin: center center;
    }}

    .gh-btn-count {{
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--win-bg);
      border: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 13px;
      color: var(--text);
    }}

    .gh-btn.is-starred {{
      border-color: var(--star-gold);
      box-shadow: 0 0 22px var(--star-glow);
    }}

    .gh-btn.is-starred .star-svg {{
      color: var(--star-gold);
      fill: var(--star-gold);
    }}

    .gh-btn.is-starred .gh-btn-count {{
      border-color: rgba(227, 179, 65, 0.45);
      color: var(--star-gold);
    }}

    .workspace-grid {{
      display: grid;
      grid-template-columns: {grid_cols};
      gap: 26px;
      flex: 1;
      min-height: 0;
    }}

    .main-col {{
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
      min-height: 0;
      position: relative;
    }}

    .branch-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}

    .branch-pill {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 6px 14px;
      border-radius: 8px;
      background: var(--btn-bg);
      border: 1px solid var(--btn-border);
      font-family: var(--font-mono);
      font-size: 13px;
      font-weight: 600;
    }}

    .latest-meta-pill {{
      font-family: var(--font-mono);
      font-size: 13px;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .explorer-panel {{
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: var(--win-bg);
    }}

    .explorer-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      font-size: 14px;
    }}

    .commit-author-badge {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      font-weight: 600;
      min-width: 0;
    }}

    .author-dot {{
      width: 22px;
      height: 22px;
      border-radius: 50%;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      flex-shrink: 0;
    }}

    .commit-subj-inline {{
      color: var(--text-muted);
      font-weight: 400;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: {"320px" if is_vertical else "560px"};
    }}

    .tree-row {{
      display: grid;
      grid-template-columns: minmax(170px, 1.15fr) minmax(0, 1.4fr) auto;
      align-items: center;
      gap: 16px;
      padding: 10px 18px;
      border-bottom: 1px solid var(--border);
      font-size: 14px;
    }}

    .tree-row:last-child {{ border-bottom: none; }}
    .tree-row.is-active-file {{ background: var(--accent-soft); }}

    .tree-name {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      font-family: var(--font-mono);
      font-size: 13.5px;
      color: var(--text);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .tree-dir {{ color: var(--accent); flex-shrink: 0; }}
    .tree-file {{ color: var(--text-muted); flex-shrink: 0; }}

    .tree-msg {{
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      font-size: 13px;
    }}

    .tree-age {{
      color: var(--text-muted);
      font-size: 12.5px;
      white-space: nowrap;
    }}

    .readme-box {{
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: var(--win-bg);
      flex: 1;
      display: flex;
      flex-direction: column;
    }}

    .readme-bar {{
      padding: 10px 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 13px;
      font-weight: 600;
    }}

    .readme-body {{
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}

    .readme-h1 {{ font-size: 26px; font-weight: 800; letter-spacing: -0.02em; }}
    .readme-lead {{ font-size: 16px; line-height: 1.5; color: var(--text-muted); }}

    .code-viewer {{
      position: absolute;
      inset: 44px 0 0 0;
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--win-bg);
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.35);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      opacity: 0;
      pointer-events: none;
    }}

    .bento-code-viewer,
    .tui-code-viewer {{
      inset: 0;
    }}

    .code-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 14px;
    }}

    .code-file-pill {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      color: var(--text);
    }}

    .code-diff-badges {{ display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 700; }}
    .badge-add {{ padding: 3px 9px; border-radius: 6px; background: var(--add-bg); color: var(--add-fg); }}
    .badge-del {{ padding: 3px 9px; border-radius: 6px; background: var(--del-bg); color: var(--del-fg); }}

    .code-body {{
      padding: 12px 0;
      font-family: var(--font-mono);
      font-size: {"14px" if is_vertical else "15.5px"};
      line-height: 1.62;
      overflow: hidden;
      flex: 1;
    }}

    .code-line {{
      display: flex;
      align-items: baseline;
      gap: 18px;
      padding: 2px 18px;
      border-left: 4px solid transparent;
      white-space: pre;
      overflow: hidden;
      opacity: 0;
    }}

    .code-line.diff-add {{ background: var(--add-bg); color: var(--add-fg); border-left-color: var(--add-fg); }}
    .code-line.diff-del {{ background: var(--del-bg); color: var(--del-fg); border-left-color: var(--del-fg); }}
    .code-line.diff-hunk {{ background: var(--hunk-bg); color: var(--hunk-fg); }}
    .code-line.diff-ctx, .code-line.diff-meta {{ color: var(--text-muted); }}

    .code-ln {{ min-width: 28px; text-align: right; color: var(--text-muted); opacity: 0.55; user-select: none; }}
    .code-txt {{ overflow: hidden; text-overflow: ellipsis; }}

    .side-col {{ display: flex; flex-direction: column; gap: 16px; }}
    .about-card {{
      padding: 18px 20px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}
    .about-heading {{ font-size: 16px; font-weight: 700; }}
    .about-desc {{ font-size: 14.5px; line-height: 1.5; color: var(--text-muted); }}
    .about-url {{ font-family: var(--font-mono); font-size: 13px; color: var(--accent); word-break: break-all; }}
    .topics-wrap {{ display: flex; flex-wrap: wrap; gap: 7px; }}
    .topic-pill {{
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 12px;
      font-weight: 600;
    }}
    .about-stats {{
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding-top: 8px;
      border-top: 1px solid var(--border);
      font-size: 13.5px;
      color: var(--text-muted);
    }}
    .about-stat-row {{ display: flex; align-items: center; justify-content: space-between; }}
    .about-stat-row strong {{ color: var(--text); font-family: var(--font-mono); }}

    /* Bento Grid Layout (--style bento) */
    .bento-grid {{
      flex: 1;
      padding: 28px;
      display: grid;
      grid-template-columns: {bento_cols};
      grid-template-rows: {"auto auto 1fr" if is_vertical else "auto 1fr"};
      gap: 22px;
      min-height: 0;
    }}

    .bento-tile {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 24px 28px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      min-height: 0;
    }}

    .bento-hero {{ grid-column: {"1 / -1" if is_vertical else "span 7"}; }}
    .bento-stats {{ grid-column: {"1 / -1" if is_vertical else "span 5"}; justify-content: space-between; }}
    .bento-explorer {{ grid-column: {"1 / -1" if is_vertical else "span 12"}; padding: 0; border: none; background: transparent; }}
    .bento-kicker {{
      font-family: var(--font-mono);
      font-size: 12.5px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
    }}
    .bento-title {{ font-size: {"38px" if is_vertical else "42px"}; font-weight: 800; letter-spacing: -0.03em; }}
    .bento-desc {{ font-size: 17px; line-height: 1.5; color: var(--text-muted); }}
    .bento-actions {{ display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }}
    .bento-star-btn {{ padding: 10px 18px; font-size: 16px; }}

    /* Terminal-First Layout (--style terminal) */
    .tui-hud-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      padding: 16px 28px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }}
    .tui-left {{ display: flex; align-items: center; gap: 12px; min-width: 0; flex-wrap: wrap; }}
    .tui-badge {{
      padding: 4px 10px;
      border-radius: 6px;
      background: var(--accent-soft);
      color: var(--accent);
      font-family: var(--font-mono);
      font-size: 12.5px;
      font-weight: 700;
    }}
    .tui-repo {{ font-family: var(--font-mono); font-size: 20px; font-weight: 700; color: var(--text); }}
    .tui-panes {{ flex: 1; padding: 22px 28px; display: flex; min-height: 0; }}
    .tui-main {{ flex: 1; }}

    /* Floating macOS Terminal Drawer */
    .terminal-drawer {{
      position: absolute;
      left: 50%;
      top: 56%;
      width: {term_w}px;
      background: var(--term-bg);
      color: #f8fafc;
      border: 1px solid rgba(148, 163, 184, 0.30);
      border-radius: 18px;
      box-shadow: 0 36px 96px rgba(0, 0, 0, 0.72);
      overflow: hidden;
      opacity: 0;
      pointer-events: none;
      z-index: 30;
    }}

    .term-bar {{
      height: 44px;
      background: rgba(30, 41, 59, 0.90);
      border-bottom: 1px solid rgba(148, 163, 184, 0.18);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 18px;
    }}

    .term-title {{ font-family: var(--font-mono); font-size: 13px; color: #94a3b8; }}

    .term-body {{
      padding: 28px 30px 32px;
      font-family: var(--font-mono);
      font-size: {"21px" if is_vertical else "23px"};
      line-height: 1.55;
      min-height: 220px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}

    .term-line {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 12px; word-break: break-all; }}
    .term-prompt {{ color: var(--accent); font-weight: 700; }}
    .term-typed {{ color: #f8fafc; font-weight: 600; }}
    .term-cursor {{
      display: inline-block;
      width: 11px;
      height: 1.05em;
      vertical-align: -0.14em;
      background: var(--accent);
      margin-left: 3px;
      border-radius: 2px;
    }}
    .term-out {{
      font-size: 17.5px;
      color: #34d399;
      display: flex;
      flex-direction: column;
      gap: 6px;
      opacity: 0;
    }}

    /* Act 4 & 5 Overlays */
    .overlay-stage {{
      position: absolute;
      inset: 0;
      padding: {"88px 68px" if is_vertical else "76px 120px"};
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 32px;
      opacity: 0;
      visibility: hidden;
      z-index: 40;
      backdrop-filter: blur(16px);
      background: rgba(6, 8, 17, 0.72);
    }}

    html[data-theme="light"] .overlay-stage {{ background: rgba(241, 245, 249, 0.80); }}

    .overlay-pill {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      padding: 10px 20px;
      border-radius: 999px;
      background: var(--accent-soft);
      border: 1px solid var(--accent);
      color: var(--accent);
      font-family: var(--font-mono);
      font-size: 17px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      width: fit-content;
    }}

    .overlay-heading {{ font-size: {"52px" if is_vertical else "58px"}; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; }}

    .feat-grid {{ display: grid; grid-template-columns: {feat_cols}; gap: 24px; }}
    .feat-card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 28px 30px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      gap: 12px;
      opacity: 0;
    }}
    .feat-card.is-glowing {{ border-color: var(--accent); }}
    .feat-top {{ display: flex; align-items: center; justify-content: space-between; }}
    .feat-num {{ font-family: var(--font-mono); font-size: 18px; font-weight: 700; color: var(--accent); }}
    .feat-badge {{ font-family: var(--font-mono); font-size: 12px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.06em; }}
    .feat-title {{ font-size: {"28px" if is_vertical else "25px"}; font-weight: 700; color: var(--text); line-height: 1.28; }}
    .feat-desc {{ font-size: {"21px" if is_vertical else "19.5px"}; line-height: 1.48; color: var(--text-muted); }}

    .outro-stage {{ align-items: center; text-align: center; gap: 26px; }}
    .outro-title {{ font-size: {"68px" if is_vertical else "84px"}; font-weight: 800; letter-spacing: -0.04em; line-height: 1.08; color: var(--text); }}
    .muted-owner {{ color: var(--text-muted); font-weight: 600; }}
    .outro-tagline {{ font-size: {"28px" if is_vertical else "30px"}; line-height: 1.42; color: var(--text-muted); max-width: {"840px" if is_vertical else "1080px"}; }}
    .outro-stats {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; }}
    .outro-stat-pill {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      padding: 12px 22px;
      border-radius: 999px;
      background: var(--card-bg);
      border: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 20px;
      font-weight: 700;
      color: var(--text);
    }}
    .outro-stat-pill.star-pill {{ border-color: var(--star-gold); color: var(--star-gold); box-shadow: 0 0 28px var(--star-glow); }}
    .outro-url-card {{
      padding: 20px 38px;
      border-radius: 16px;
      background: var(--card-bg);
      border: 2px solid var(--accent);
      box-shadow: var(--shadow);
      font-family: var(--font-mono);
      font-size: {"24px" if is_vertical else "28px"};
      font-weight: 700;
      color: var(--text);
      max-width: 92%;
      word-break: break-all;
    }}
    .outro-foot {{ font-family: var(--font-mono); font-size: 16px; color: var(--text-muted); margin-top: 4px; }}

    .studio-cursor {{
      position: absolute;
      left: 0;
      top: 0;
      width: 34px;
      height: 34px;
      pointer-events: none;
      z-index: 60;
      filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.55));
      will-change: transform, opacity;
    }}

    .click-ripple {{
      position: absolute;
      left: 0;
      top: 0;
      width: 64px;
      height: 64px;
      margin-left: -32px;
      margin-top: -32px;
      border-radius: 50%;
      border: 3px solid var(--accent);
      background: var(--accent-soft);
      pointer-events: none;
      z-index: 55;
      opacity: 0;
    }}

    .timeline-track {{
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 5px;
      background: rgba(148, 163, 184, 0.16);
      z-index: 70;
    }}

    .timeline-fill {{
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--accent), var(--accent-2));
    }}

    .preview-hud {{
      position: fixed;
      bottom: 18px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 120;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 9px 14px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.90);
      border: 1px solid rgba(148, 163, 184, 0.30);
      color: #f8fafc;
      font-family: var(--font-mono);
      font-size: 12.5px;
    }}

    body.capture-mode .preview-hud {{ display: none !important; }}
    .hud-btn {{
      background: var(--accent-soft);
      color: #e6edf3;
      border: 1px solid var(--accent);
      border-radius: 7px;
      padding: 5px 10px;
      font-family: inherit;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
    .hud-scrubber {{ width: 210px; accent-color: var(--accent); cursor: pointer; }}
  </style>
</head>
<body>
  <div class="viewport-shell">
    <main class="stage" id="reporeel-stage">
      <div class="studio-wallpaper"></div>
      <div class="studio-dots"></div>

      <div class="camera-rig" id="camera-rig">
        {workspace_markup}

        <div class="click-ripple" id="click-ripple"></div>
        <svg class="studio-cursor" id="studio-cursor" viewBox="0 0 32 32">
          <path d="M5.5 3.5L25.5 14.8L16.4 17.6L12.6 26.8L5.5 3.5Z" fill="#ffffff" stroke="#0f172a" stroke-width="2.2" stroke-linejoin="round"/>
        </svg>
      </div>

      <section class="overlay-stage" id="features-stage">
        <div>
          <div class="overlay-pill"><span>KEY HIGHLIGHTS</span></div>
          <h2 class="overlay-heading" style="margin-top: 14px;">Built into {escaped_name}</h2>
        </div>
        <div class="feat-grid">
          {features_html}
        </div>
      </section>

      <section class="overlay-stage outro-stage" id="outro-stage">
        <div class="overlay-pill"><span>OPEN SOURCE SHOWCASE</span></div>
        <h2 class="outro-title"><span class="muted-owner">{escaped_owner} / </span>{escaped_name}</h2>
        <p class="outro-tagline">{escaped_tagline}</p>
        <div class="outro-stats">
          <span class="outro-stat-pill star-pill">★ <span id="outro-star-count">{star_after}</span> stars</span>
          <span class="outro-stat-pill">Forks {forks_label}</span>
          <span class="outro-stat-pill">{escaped_lang}</span>
        </div>
        <div class="outro-url-card">{escaped_url}</div>
        <p class="outro-foot">{escaped_cta} · Rendered locally with reporeel</p>
      </section>

      <div class="timeline-track">
        <div class="timeline-fill" id="timeline-fill"></div>
      </div>
    </main>
  </div>

  <div class="preview-hud" id="preview-hud">
    <button class="hud-btn" id="hud-toggle" type="button">Pause</button>
    <input class="hud-scrubber" id="hud-scrubber" type="range" min="0" max="{DURATION_SECONDS}" step="0.05" value="0" />
    <span id="hud-time">00.0s / {DURATION_SECONDS:.1f}s</span>
    <button class="hud-btn" data-jump="1.75" type="button">Star</button>
    <button class="hud-btn" data-jump="6.20" type="button">Code</button>
    <button class="hud-btn" data-jump="11.50" type="button">Term</button>
    <button class="hud-btn" data-jump="15.50" type="button">Features</button>
    <button class="hud-btn" data-jump="19.20" type="button">Outro</button>
  </div>

  <script>
    (() => {{
      const META = {runtime_payload};
      window.__reporeelMeta = META;
      const TL = META.timeline;

      const clamp01 = (v) => Math.max(0, Math.min(1, v));
      const lerp = (a, b, t) => a + (b - a) * t;
      const easeInOutCubic = (v) => {{
        const x = clamp01(v);
        return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
      }};
      const easeOutCubic = (v) => 1 - Math.pow(1 - clamp01(v), 3);

      const cameraRig = document.getElementById("camera-rig");
      const browserWin = document.getElementById("browser-win");
      const starBtn = document.getElementById("star-btn");
      const starLabel = document.getElementById("star-label");
      const starCount = document.getElementById("star-count");
      const sidebarStars = document.getElementById("sidebar-stars");
      const targetFileRow = document.getElementById("target-file-row");
      const explorerPanel = document.getElementById("explorer-panel");
      const readmeBox = document.getElementById("readme-box");
      const codeViewer = document.getElementById("code-viewer");
      const codeLines = Array.from(document.querySelectorAll(".code-line"));
      const termDrawer = document.getElementById("terminal-drawer");
      const termTyped = document.getElementById("term-typed");
      const termCursor = document.getElementById("term-cursor");
      const termOut = document.getElementById("term-out");
      const featuresStage = document.getElementById("features-stage");
      const featCards = Array.from(document.querySelectorAll(".feat-card"));
      const outroStage = document.getElementById("outro-stage");
      const studioCursor = document.getElementById("studio-cursor");
      const clickRipple = document.getElementById("click-ripple");
      const timelineFill = document.getElementById("timeline-fill");

      function getRigCenter(el) {{
        if (!el) return {{ x: META.width * 0.5, y: META.height * 0.5 }};
        let x = 0;
        let y = 0;
        let cur = el;
        while (cur && cur !== cameraRig) {{
          x += cur.offsetLeft;
          y += cur.offsetTop;
          cur = cur.offsetParent;
        }}
        return {{ x: x + el.offsetWidth * 0.5, y: y + el.offsetHeight * 0.5 }};
      }}

      const starPt = getRigCenter(starBtn);
      const filePt = getRigCenter(targetFileRow);
      const codePt = getRigCenter(codeViewer);
      const termPt = {{ x: META.width * 0.5, y: META.height * 0.56 }};
      const restPt = {{ x: META.width * 0.52, y: META.height * 0.62 }};

      function applyCamera(scale, focusX, focusY, screenTargetX = 0.5, screenTargetY = 0.48) {{
        const rawTx = META.width * screenTargetX - scale * focusX;
        const rawTy = META.height * screenTargetY - scale * focusY;
        const tx = Math.min(0, Math.max(META.width * (1 - scale), rawTx));
        const ty = Math.min(0, Math.max(META.height * (1 - scale), rawTy));
        cameraRig.style.transform = `translate3d(${{tx.toFixed(2)}}px, ${{ty.toFixed(2)}}px, 0) scale(${{scale.toFixed(4)}})`;
      }}

      function countTypedChars(t) {{
        const taps = META.keyTapTimes || [];
        let count = 0;
        for (let i = 0; i < taps.length; i++) {{
          if (t >= taps[i]) count = i + 1;
          else break;
        }}
        return count;
      }}

      window.__reporeelRenderAt = function renderAt(rawTime) {{
        const t = Math.max(0, Math.min(META.duration, Number(rawTime) || 0));
        timelineFill.style.width = `${{(t / META.duration) * 100}}%`;

        const winIntro = easeOutCubic(t / 0.45);
        browserWin.style.transform = `scale(${{lerp(0.96, 1.0, winIntro).toFixed(4)}})`;
        browserWin.style.opacity = String(lerp(0.55, 1.0, winIntro));

        const isVertical = META.format === "9:16";
        const starZoom = isVertical ? 1.55 : 1.82;
        const codeZoom = isVertical ? 1.22 : 1.54;
        const termZoom = isVertical ? 1.35 : 1.48;

        let camScale = 1.0;
        let camFx = META.width * 0.5;
        let camFy = META.height * 0.5;
        let camSx = 0.5;
        let camSy = 0.5;

        if (t < TL.starZoomStart) {{
          camScale = 1.0;
        }} else if (t < TL.starZoomEnd) {{
          const u = easeInOutCubic((t - TL.starZoomStart) / (TL.starZoomEnd - TL.starZoomStart));
          camScale = lerp(1.0, starZoom, u);
          camFx = starPt.x;
          camFy = starPt.y;
          camSx = 0.58;
          camSy = 0.44;
        }} else if (t < TL.starZoomOutStart) {{
          camScale = starZoom;
          camFx = starPt.x;
          camFy = starPt.y;
          camSx = 0.58;
          camSy = 0.44;
        }} else if (t < TL.starZoomOutEnd) {{
          const u = easeInOutCubic((t - TL.starZoomOutStart) / (TL.starZoomOutEnd - TL.starZoomOutStart));
          camScale = lerp(starZoom, 1.0, u);
          camFx = starPt.x;
          camFy = starPt.y;
          camSx = 0.58;
          camSy = 0.44;
        }} else if (t < TL.codeZoomStart) {{
          camScale = 1.0;
        }} else if (t < TL.codeZoomEnd) {{
          const u = easeInOutCubic((t - TL.codeZoomStart) / (TL.codeZoomEnd - TL.codeZoomStart));
          camScale = lerp(1.0, codeZoom, u);
          camFx = codePt.x;
          camFy = codePt.y - 30;
          camSx = 0.50;
          camSy = 0.50;
        }} else if (t < TL.codeZoomOutStart) {{
          const panU = (t - TL.codeZoomEnd) / Math.max(0.1, TL.codeZoomOutStart - TL.codeZoomEnd);
          camScale = codeZoom;
          camFx = codePt.x;
          camFy = lerp(codePt.y - 30, codePt.y + 40, easeInOutCubic(panU));
          camSx = 0.50;
          camSy = 0.50;
        }} else if (t < TL.codeZoomOutEnd) {{
          const u = easeInOutCubic((t - TL.codeZoomOutStart) / (TL.codeZoomOutEnd - TL.codeZoomOutStart));
          camScale = lerp(codeZoom, 1.0, u);
          camFx = codePt.x;
          camFy = codePt.y + 40;
          camSx = 0.50;
          camSy = 0.50;
        }} else if (t < TL.termZoomStart) {{
          camScale = 1.0;
        }} else if (t < TL.termZoomEnd) {{
          const u = easeInOutCubic((t - TL.termZoomStart) / (TL.termZoomEnd - TL.termZoomStart));
          camScale = lerp(1.0, termZoom, u);
          camFx = termPt.x;
          camFy = termPt.y;
          camSx = 0.50;
          camSy = 0.52;
        }} else if (t < TL.termCloseStart) {{
          camScale = termZoom;
          camFx = termPt.x;
          camFy = termPt.y;
          camSx = 0.50;
          camSy = 0.52;
        }} else if (t < TL.termCloseEnd) {{
          const u = easeInOutCubic((t - TL.termCloseStart) / (TL.termCloseEnd - TL.termCloseStart));
          camScale = lerp(termZoom, 1.0, u);
          camFx = termPt.x;
          camFy = termPt.y;
          camSx = 0.50;
          camSy = 0.52;
        }}
        applyCamera(camScale, camFx, camFy, camSx, camSy);

        let curX = restPt.x;
        let curY = restPt.y;
        const curOp = t < TL.featEnterStart ? 1.0 : Math.max(0, 1.0 - (t - TL.featEnterStart) / 0.25);

        if (t < TL.starMoveStart) {{
          curX = restPt.x;
          curY = restPt.y;
        }} else if (t < TL.starMoveEnd) {{
          const u = easeInOutCubic((t - TL.starMoveStart) / (TL.starMoveEnd - TL.starMoveStart));
          curX = lerp(restPt.x, starPt.x, u);
          curY = lerp(restPt.y, starPt.y, u) - Math.sin(Math.PI * u) * 36;
        }} else if (t < TL.fileMoveStart) {{
          curX = starPt.x;
          curY = starPt.y;
        }} else if (t < TL.fileMoveEnd) {{
          const u = easeInOutCubic((t - TL.fileMoveStart) / (TL.fileMoveEnd - TL.fileMoveStart));
          curX = lerp(starPt.x, filePt.x, u);
          curY = lerp(starPt.y, filePt.y, u) + Math.sin(Math.PI * u) * 24;
        }} else if (t < TL.termOpenStart) {{
          curX = filePt.x;
          curY = filePt.y;
        }} else {{
          const u = easeInOutCubic((t - TL.termOpenStart) / 0.65);
          curX = lerp(filePt.x, termPt.x + 120, u);
          curY = lerp(filePt.y, termPt.y + 40, u);
        }}

        const starDip = Math.abs(t - TL.starClick) < 0.08 ? 0.84 : 1.0;
        const fileDip = Math.abs(t - TL.fileClick) < 0.08 ? 0.84 : 1.0;
        const curScale = Math.min(starDip, fileDip);
        studioCursor.style.opacity = String(curOp);
        studioCursor.style.transform = `translate3d(${{(curX - 6).toFixed(2)}}px, ${{(curY - 4).toFixed(2)}}px, 0) scale(${{curScale}})`;

        let rippleOp = 0;
        let rippleScale = 0.3;
        let rippleX = starPt.x;
        let rippleY = starPt.y;
        if (t >= TL.starClick && t <= TL.starClick + 0.42) {{
          const u = (t - TL.starClick) / 0.42;
          rippleOp = (1 - u) * 0.9;
          rippleScale = 0.35 + u * 1.15;
          rippleX = starPt.x;
          rippleY = starPt.y;
        }} else if (t >= TL.fileClick && t <= TL.fileClick + 0.42) {{
          const u = (t - TL.fileClick) / 0.42;
          rippleOp = (1 - u) * 0.9;
          rippleScale = 0.35 + u * 1.15;
          rippleX = filePt.x;
          rippleY = filePt.y;
        }}
        clickRipple.style.opacity = String(rippleOp);
        clickRipple.style.transform = `translate3d(${{rippleX.toFixed(1)}}px, ${{rippleY.toFixed(1)}}px, 0) scale(${{rippleScale.toFixed(3)}})`;

        const starred = t >= TL.starIncrement;
        starBtn.classList.toggle("is-starred", starred);
        starBtn.style.transform = Math.abs(t - TL.starClick) < 0.09 ? "scale(0.94)" : "scale(1)";
        starLabel.textContent = starred ? "Starred" : "Star";
        starCount.textContent = starred ? META.starAfter : META.starBefore;
        if (sidebarStars) sidebarStars.textContent = starred ? META.starAfter : META.starBefore;

        if (targetFileRow) {{
          targetFileRow.classList.toggle("is-active-file", t >= TL.fileClick - 0.05 && t < TL.fileClick + 0.45);
        }}
        const codeReveal = easeOutCubic((t - TL.fileClick) / 0.35);
        const codeHide = t >= TL.termCloseStart ? 1 - easeInOutCubic((t - TL.termCloseStart) / 0.35) : 1;
        const codeVis = t >= TL.fileClick ? Math.min(codeReveal, codeHide) : 0;
        codeViewer.style.opacity = String(codeVis);
        codeViewer.style.transform = `translate3d(0, ${{(1 - codeReveal) * 18}}px, 0)`;

        const explorerVis = 1 - codeReveal * 0.85;
        if (explorerPanel) explorerPanel.style.opacity = String(explorerVis);
        if (readmeBox) readmeBox.style.opacity = String(explorerVis);

        codeLines.forEach((row, idx) => {{
          const lineP = easeOutCubic((t - (TL.codeZoomStart + 0.15 + idx * 0.22)) / 0.28);
          row.style.opacity = String(lineP);
          row.style.transform = `translate3d(${{(1 - lineP) * 14}}px, 0, 0)`;
        }});

        let termVis = 0;
        let termYOffset = 40;
        if (t >= TL.termOpenStart && t <= TL.termCloseEnd) {{
          const enterP = easeOutCubic((t - TL.termOpenStart) / (TL.termOpenEnd - TL.termOpenStart));
          const exitP = t >= TL.termCloseStart
            ? 1 - easeInOutCubic((t - TL.termCloseStart) / (TL.termCloseEnd - TL.termCloseStart))
            : 1;
          termVis = Math.min(enterP, exitP);
          termYOffset = (1 - enterP) * 38;
        }}
        termDrawer.style.opacity = String(termVis);
        termDrawer.style.transform = `translate3d(-50%, calc(-50% + ${{termYOffset.toFixed(1)}}px), 0) scale(${{lerp(0.95, 1.0, termVis).toFixed(4)}})`;

        const typedCount = countTypedChars(t);
        termTyped.textContent = (META.installCommand || "").slice(0, typedCount);
        const typingActive = t >= 10.0 && t <= 12.3;
        termCursor.style.opacity = typingActive || Math.floor(t * 2.4) % 2 === 0 ? "1" : "0.18";

        const outP = easeOutCubic((t - TL.termOutput) / 0.35);
        termOut.style.opacity = String(outP);
        termOut.style.transform = `translate3d(0, ${{(1 - outP) * 10}}px, 0)`;

        let featVis = 0;
        if (t >= TL.featEnterStart && t <= TL.featExitEnd) {{
          const inP = easeInOutCubic((t - TL.featEnterStart) / (TL.featEnterEnd - TL.featEnterStart));
          const outPFeat = t >= TL.featExitStart
            ? 1 - easeInOutCubic((t - TL.featExitStart) / (TL.featExitEnd - TL.featExitStart))
            : 1;
          featVis = Math.min(inP, outPFeat);
        }}
        featuresStage.style.opacity = String(featVis);
        featuresStage.style.visibility = featVis > 0.002 ? "visible" : "hidden";

        featCards.forEach((card, idx) => {{
          const cStart = TL.featEnterStart + 0.25 + idx * 0.32;
          const p = easeOutCubic((t - cStart) / 0.40);
          card.style.opacity = String(p);
          card.style.transform = `translate3d(0, ${{(1 - p) * 24}}px, 0) scale(${{(0.96 + 0.04 * p).toFixed(4)}})`;
          card.classList.toggle("is-glowing", t >= cStart + 0.15 && t <= cStart + 1.05);
        }});

        let outroVis = 0;
        if (t >= TL.outroEnterStart) {{
          outroVis = easeInOutCubic((t - TL.outroEnterStart) / (TL.outroEnterEnd - TL.outroEnterStart));
        }}
        outroStage.style.opacity = String(outroVis);
        outroStage.style.visibility = outroVis > 0.002 ? "visible" : "hidden";
        outroStage.style.transform = `scale(${{lerp(0.97, 1.0, outroVis).toFixed(4)}})`;
      }};

      const isCapture = Boolean(window.__REPOREEL_CAPTURE__) || navigator.webdriver;
      if (isCapture) {{
        document.body.classList.add("capture-mode");
        window.__reporeelRenderAt(0);
        return;
      }}

      const stage = document.getElementById("reporeel-stage");
      function fitStage() {{
        const scale = Math.min((window.innerWidth - 28) / META.width, (window.innerHeight - 86) / META.height, 1);
        stage.style.transform = `scale(${{Math.max(0.15, scale)}})`;
      }}
      fitStage();
      window.addEventListener("resize", fitStage);

      const toggleBtn = document.getElementById("hud-toggle");
      const scrubber = document.getElementById("hud-scrubber");
      const timeLabel = document.getElementById("hud-time");
      let playing = true;
      let currentT = 0;
      let lastTs = performance.now();

      function updateHud(t) {{
        scrubber.value = t.toFixed(2);
        timeLabel.textContent = `${{t.toFixed(1).padStart(4, "0")}}s / ${{META.duration.toFixed(1)}}s`;
      }}

      toggleBtn.addEventListener("click", () => {{
        playing = !playing;
        toggleBtn.textContent = playing ? "Pause" : "Play";
        lastTs = performance.now();
      }});

      scrubber.addEventListener("input", () => {{
        playing = false;
        toggleBtn.textContent = "Play";
        currentT = parseFloat(scrubber.value) || 0;
        window.__reporeelRenderAt(currentT);
        updateHud(currentT);
      }});

      document.querySelectorAll("[data-jump]").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          currentT = parseFloat(btn.getAttribute("data-jump")) || 0;
          lastTs = performance.now();
          window.__reporeelRenderAt(currentT);
          updateHud(currentT);
        }});
      }});

      function tick(now) {{
        const dt = (now - lastTs) / 1000;
        lastTs = now;
        if (playing) {{
          currentT = (currentT + dt) % META.duration;
          window.__reporeelRenderAt(currentT);
          updateHud(currentT);
        }}
        requestAnimationFrame(tick);
      }}
      window.__reporeelRenderAt(0);
      updateHud(0);
      requestAnimationFrame(tick);
    }})();
  </script>
</body>
</html>
"""
