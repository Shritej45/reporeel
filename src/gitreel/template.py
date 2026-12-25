"""Self-contained deterministic 5-scene HTML/CSS/JS video template generator."""

from __future__ import annotations

import html
import json
from typing import Literal

from gitreel.scanner import RepoData

VideoFormat = Literal["16:9", "9:16"]
ThemeName = Literal["dark", "light"]

FPS = 30
DURATION_SECONDS = 30
TOTAL_FRAMES = FPS * DURATION_SECONDS

FORMAT_DIMENSIONS: dict[VideoFormat, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

_THEME_TOKENS: dict[ThemeName, dict[str, str]] = {
    "dark": {
        "bg": "#07090f",
        "bg_grad_a": "rgba(56, 189, 248, 0.16)",
        "bg_grad_b": "rgba(129, 140, 248, 0.18)",
        "grid_dot": "rgba(148, 163, 184, 0.14)",
        "surface": "#0f1523",
        "surface_elevated": "#141d30",
        "surface_muted": "#0b101b",
        "border": "rgba(148, 163, 184, 0.20)",
        "border_strong": "rgba(56, 189, 248, 0.45)",
        "text": "#f8fafc",
        "text_muted": "#94a3b8",
        "accent": "#38bdf8",
        "accent_2": "#818cf8",
        "accent_soft": "rgba(56, 189, 248, 0.14)",
        "add_bg": "rgba(52, 211, 153, 0.14)",
        "add_fg": "#34d399",
        "del_bg": "rgba(251, 113, 133, 0.14)",
        "del_fg": "#fb7185",
        "hunk_fg": "#a5b4fc",
        "shadow": "0 30px 90px rgba(0, 0, 0, 0.55)",
    },
    "light": {
        "bg": "#f8fafc",
        "bg_grad_a": "rgba(14, 165, 233, 0.14)",
        "bg_grad_b": "rgba(99, 102, 241, 0.12)",
        "grid_dot": "rgba(15, 23, 42, 0.10)",
        "surface": "#ffffff",
        "surface_elevated": "#ffffff",
        "surface_muted": "#f1f5f9",
        "border": "rgba(15, 23, 42, 0.12)",
        "border_strong": "rgba(2, 132, 199, 0.42)",
        "text": "#0f172a",
        "text_muted": "#475569",
        "accent": "#0284c7",
        "accent_2": "#4f46e5",
        "accent_soft": "rgba(2, 132, 199, 0.10)",
        "add_bg": "rgba(22, 163, 74, 0.11)",
        "add_fg": "#15803d",
        "del_bg": "rgba(225, 29, 72, 0.10)",
        "del_fg": "#be123c",
        "hunk_fg": "#4338ca",
        "shadow": "0 24px 70px rgba(15, 23, 42, 0.10)",
    },
}


def get_dimensions(fmt: VideoFormat) -> tuple[int, int]:
    """Return `(width, height)` pixel dimensions for the requested video format."""
    if fmt not in FORMAT_DIMENSIONS:
        raise ValueError(f"Unsupported format {fmt!r}; expected '16:9' or '9:16'.")
    return FORMAT_DIMENSIONS[fmt]


def _safe_json_for_script(payload: object) -> str:
    """Serialize JSON safely for inline `<script>` embedding."""
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


def _title_size_px(name: str, is_vertical: bool) -> int:
    """Scale the Scene 1 hero repository title to avoid horizontal overflow."""
    length = len(name)
    if is_vertical:
        if length <= 10:
            return 132
        if length <= 16:
            return 104
        if length <= 24:
            return 80
        return 64
    if length <= 12:
        return 148
    if length <= 20:
        return 118
    if length <= 28:
        return 92
    return 72


def render_html(
    repo: RepoData,
    *,
    fmt: VideoFormat = "16:9",
    theme: ThemeName = "dark",
) -> str:
    """Generate a self-contained HTML/CSS/JS string with 5 deterministic animated scenes."""
    if theme not in _THEME_TOKENS:
        raise ValueError(f"Unsupported theme {theme!r}; expected 'dark' or 'light'.")

    width, height = get_dimensions(fmt)
    is_vertical = fmt == "9:16"
    palette = _THEME_TOKENS[theme]
    hero_size = _title_size_px(repo.name, is_vertical)

    meta_parts = [p for p in (repo.language.upper() if repo.language else "", f"v{repo.version}" if repo.version else "") if p]
    hero_badge = " · ".join(meta_parts) if meta_parts else "OPEN SOURCE REPOSITORY"

    display_url = repo.github_url.replace("https://", "").replace("http://", "") if repo.github_url else f"git clone {repo.name}"
    if not display_url:
        display_url = repo.name

    escaped_name = html.escape(repo.name)
    escaped_tagline = html.escape(repo.tagline)
    escaped_badge = html.escape(hero_badge)
    escaped_hash = html.escape(repo.commit.short_hash)
    escaped_subject = html.escape(repo.commit.subject)
    escaped_author = html.escape(repo.commit.author)
    escaped_date = html.escape(repo.commit.relative_date)
    escaped_diff_file = html.escape(repo.commit.diff_file or "HEAD")
    escaped_cta = html.escape(repo.cta)
    escaped_url = html.escape(display_url)

    diff_rows_html = []
    for idx, line in enumerate(repo.commit.diff_lines):
        row_cls = f"diff-row diff-{line.kind}"
        diff_rows_html.append(
            f'<div class="{row_cls}" data-diff-idx="{idx}">'
            f'<span class="diff-ln">{idx + 1:02d}</span>'
            f'<span class="diff-code">{html.escape(line.text)}</span>'
            f"</div>"
        )
    diff_block_html = "\n          ".join(diff_rows_html)

    feature_cards_html = []
    for idx, feat in enumerate(repo.features[:4]):
        desc_html = (
            f'<p class="feat-desc">{html.escape(feat.description)}</p>'
            if feat.description
            else ""
        )
        feature_cards_html.append(
            f'<article class="feat-card" data-feat-idx="{idx}">'
            f'  <div class="feat-num">{idx + 1:02d}</div>'
            f'  <h3 class="feat-title">{html.escape(feat.title)}</h3>'
            f"  {desc_html}"
            f"</article>"
        )
    features_grid_html = "\n        ".join(feature_cards_html)

    runtime_payload = _safe_json_for_script(
        {
            "fps": FPS,
            "duration": DURATION_SECONDS,
            "totalFrames": TOTAL_FRAMES,
            "width": width,
            "height": height,
            "format": fmt,
            "theme": theme,
            "repoName": repo.name,
            "installCommand": repo.install_command,
            "diffCount": len(repo.commit.diff_lines),
            "featureCount": len(repo.features[:4]),
        }
    )

    stage_pad = "96px 76px" if is_vertical else "84px 128px"
    feat_cols = "1fr" if is_vertical else "repeat(2, minmax(0, 1fr))"
    feat_gap = "24px" if is_vertical else "28px"
    terminal_font = "28px" if is_vertical else "32px"
    diff_font = "21px" if is_vertical else "23px"
    tagline_size = 38 if is_vertical else 36
    section_title_size = 64 if is_vertical else 68
    outro_name_size = 92 if is_vertical else 112

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="{theme}" data-format="{fmt}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escaped_name} — Launch Reel</title>
  <style>
    :root {{
      --bg: {palette["bg"]};
      --bg-grad-a: {palette["bg_grad_a"]};
      --bg-grad-b: {palette["bg_grad_b"]};
      --grid-dot: {palette["grid_dot"]};
      --surface: {palette["surface"]};
      --surface-elevated: {palette["surface_elevated"]};
      --surface-muted: {palette["surface_muted"]};
      --border: {palette["border"]};
      --border-strong: {palette["border_strong"]};
      --text: {palette["text"]};
      --text-muted: {palette["text_muted"]};
      --accent: {palette["accent"]};
      --accent-2: {palette["accent_2"]};
      --accent-soft: {palette["accent_soft"]};
      --add-bg: {palette["add_bg"]};
      --add-fg: {palette["add_fg"]};
      --del-bg: {palette["del_bg"]};
      --del-fg: {palette["del_fg"]};
      --hunk-fg: {palette["hunk_fg"]};
      --shadow: {palette["shadow"]};
      --font-sans: "Inter", "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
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
      background: #030509;
      font-family: var(--font-sans);
      color: var(--text);
      -webkit-font-smoothing: antialiased;
      text-rendering: geometricPrecision;
    }}

    body.capture-mode {{
      background: var(--bg);
    }}

    .viewport-shell {{
      width: 100vw;
      height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
      overflow: hidden;
    }}

    .stage {{
      width: {width}px;
      height: {height}px;
      position: relative;
      overflow: hidden;
      background: var(--bg);
      transform-origin: center center;
      flex-shrink: 0;
    }}

    /* Ambient deterministic background */
    .bg-mesh {{
      position: absolute;
      inset: 0;
      background:
        radial-gradient(960px 680px at 18% 18%, var(--bg-grad-a), transparent 68%),
        radial-gradient(920px 680px at 84% 82%, var(--bg-grad-b), transparent 68%);
      pointer-events: none;
    }}

    .bg-dots {{
      position: absolute;
      inset: 0;
      background-image: radial-gradient(var(--grid-dot) 1.5px, transparent 1.5px);
      background-size: 38px 38px;
      opacity: 0.65;
      pointer-events: none;
    }}

    .scene {{
      position: absolute;
      inset: 0;
      padding: {stage_pad};
      display: flex;
      flex-direction: column;
      justify-content: center;
      opacity: 0;
      visibility: hidden;
      will-change: transform, opacity;
    }}

    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 12px;
      padding: 12px 24px;
      border-radius: 999px;
      background: var(--accent-soft);
      border: 1px solid var(--border-strong);
      color: var(--accent);
      font-family: var(--font-mono);
      font-size: 20px;
      font-weight: 600;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      width: fit-content;
    }}

    .pill-dot {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--accent);
      box-shadow: 0 0 14px var(--accent);
    }}

    /* Scene 1: Hook */
    .hook-wrap {{
      display: flex;
      flex-direction: column;
      gap: 36px;
      max-width: {"920px" if is_vertical else "1480px"};
    }}

    .hook-title {{
      font-size: {hero_size}px;
      font-weight: 800;
      line-height: 1.02;
      letter-spacing: -0.04em;
      background: linear-gradient(125deg, var(--text) 35%, var(--accent) 82%, var(--accent-2) 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      word-break: break-word;
    }}

    .hook-rule {{
      width: 160px;
      height: 6px;
      border-radius: 999px;
      background: linear-gradient(90deg, var(--accent), var(--accent-2));
      transform-origin: left center;
    }}

    .hook-tagline {{
      font-size: {tagline_size}px;
      line-height: 1.38;
      color: var(--text-muted);
      font-weight: 500;
      max-width: {"880px" if is_vertical else "1220px"};
    }}

    .hook-meta {{
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      margin-top: 10px;
    }}

    .meta-chip {{
      padding: 12px 22px;
      border-radius: 14px;
      background: var(--surface);
      border: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 21px;
      color: var(--text-muted);
    }}

    .meta-chip strong {{
      color: var(--text);
      font-weight: 600;
    }}

    /* Scene 2: Terminal Typing */
    .scene-header {{
      display: flex;
      flex-direction: column;
      gap: 18px;
      margin-bottom: 36px;
    }}

    .scene-heading {{
      font-size: {section_title_size}px;
      font-weight: 800;
      letter-spacing: -0.03em;
      line-height: 1.1;
    }}

    .terminal-card {{
      width: 100%;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 26px;
      box-shadow: var(--shadow);
      overflow: hidden;
    }}

    .terminal-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 20px 28px;
      background: var(--surface-muted);
      border-bottom: 1px solid var(--border);
    }}

    .traffic-dots {{
      display: flex;
      gap: 12px;
    }}

    .dot {{
      width: 16px;
      height: 16px;
      border-radius: 50%;
    }}
    .dot-r {{ background: #fb7185; }}
    .dot-y {{ background: #fbbf24; }}
    .dot-g {{ background: #34d399; }}

    .terminal-title {{
      font-family: var(--font-mono);
      font-size: 20px;
      color: var(--text-muted);
    }}

    .terminal-body {{
      padding: {"48px 38px" if is_vertical else "56px 52px"};
      font-family: var(--font-mono);
      font-size: {terminal_font};
      line-height: 1.6;
      min-height: {"360px" if is_vertical else "310px"};
      display: flex;
      flex-direction: column;
      gap: 24px;
    }}

    .term-cmd-line {{
      display: flex;
      align-items: baseline;
      flex-wrap: wrap;
      gap: 16px;
      word-break: break-all;
    }}

    .term-prompt {{
      color: var(--accent);
      font-weight: 700;
      user-select: none;
    }}

    .term-typed {{
      color: var(--text);
      font-weight: 600;
    }}

    .term-cursor {{
      display: inline-block;
      width: 16px;
      height: 1.05em;
      vertical-align: -0.14em;
      background: var(--accent);
      margin-left: 4px;
      border-radius: 3px;
    }}

    .term-output {{
      display: flex;
      flex-direction: column;
      gap: 12px;
      font-size: {"24px" if is_vertical else "25px"};
      color: var(--add-fg);
      opacity: 0;
    }}

    /* Scene 3: Git Diff Highlight */
    .commit-strip {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 18px;
      padding: 22px 28px;
      border-radius: 20px;
      background: var(--surface);
      border: 1px solid var(--border);
      margin-bottom: 24px;
    }}

    .commit-left {{
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 16px;
      min-width: 0;
    }}

    .hash-badge {{
      padding: 8px 16px;
      border-radius: 10px;
      background: var(--accent-soft);
      color: var(--accent);
      font-family: var(--font-mono);
      font-size: 21px;
      font-weight: 700;
    }}

    .commit-subj {{
      font-size: {"26px" if is_vertical else "28px"};
      font-weight: 700;
      color: var(--text);
    }}

    .commit-stats {{
      display: flex;
      align-items: center;
      gap: 12px;
      font-family: var(--font-mono);
      font-size: 20px;
      font-weight: 600;
    }}

    .stat-add {{
      padding: 7px 14px;
      border-radius: 10px;
      background: var(--add-bg);
      color: var(--add-fg);
    }}

    .stat-del {{
      padding: 7px 14px;
      border-radius: 10px;
      background: var(--del-bg);
      color: var(--del-fg);
    }}

    .diff-panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 24px;
      box-shadow: var(--shadow);
      overflow: hidden;
    }}

    .diff-filebar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 18px 28px;
      background: var(--surface-muted);
      border-bottom: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 20px;
      color: var(--text-muted);
    }}

    .diff-lines {{
      padding: 18px 0;
      font-family: var(--font-mono);
      font-size: {diff_font};
      line-height: 1.52;
    }}

    .diff-row {{
      display: flex;
      align-items: baseline;
      gap: 20px;
      padding: 6px 28px;
      border-left: 5px solid transparent;
      opacity: 0;
      white-space: pre;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .diff-add {{
      background: var(--add-bg);
      color: var(--add-fg);
      border-left-color: var(--add-fg);
    }}

    .diff-del {{
      background: var(--del-bg);
      color: var(--del-fg);
      border-left-color: var(--del-fg);
    }}

    .diff-hunk {{
      color: var(--hunk-fg);
    }}

    .diff-ctx, .diff-meta {{
      color: var(--text-muted);
    }}

    .diff-ln {{
      color: var(--text-muted);
      opacity: 0.55;
      min-width: 34px;
      user-select: none;
    }}

    .diff-code {{
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    /* Scene 4: Features Bento Grid */
    .feat-grid {{
      display: grid;
      grid-template-columns: {feat_cols};
      gap: {feat_gap};
      width: 100%;
    }}

    .feat-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 24px;
      padding: {"32px 34px" if is_vertical else "36px 38px"};
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      gap: 14px;
      opacity: 0;
    }}

    .feat-card.is-highlighted {{
      border-color: var(--border-strong);
      background: var(--surface-elevated);
    }}

    .feat-num {{
      font-family: var(--font-mono);
      font-size: 20px;
      font-weight: 700;
      color: var(--accent);
      letter-spacing: 0.08em;
    }}

    .feat-title {{
      font-size: {"34px" if is_vertical else "32px"};
      font-weight: 700;
      line-height: 1.22;
      color: var(--text);
    }}

    .feat-desc {{
      font-size: {"25px" if is_vertical else "24px"};
      line-height: 1.44;
      color: var(--text-muted);
    }}

    /* Scene 5: Outro */
    .outro-wrap {{
      align-items: center;
      text-align: center;
      gap: 34px;
    }}

    .outro-halo {{
      position: absolute;
      width: 680px;
      height: 680px;
      border-radius: 50%;
      background: radial-gradient(circle, var(--bg-grad-a) 0%, var(--bg-grad-b) 45%, transparent 72%);
      filter: blur(28px);
      pointer-events: none;
    }}

    .outro-title {{
      font-size: {outro_name_size}px;
      font-weight: 800;
      letter-spacing: -0.04em;
      line-height: 1.05;
      background: linear-gradient(125deg, var(--text) 30%, var(--accent) 85%, var(--accent-2) 100%);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
      position: relative;
    }}

    .outro-cta {{
      font-size: {"40px" if is_vertical else "42px"};
      font-weight: 600;
      color: var(--text-muted);
      position: relative;
      max-width: {"840px" if is_vertical else "1120px"};
    }}

    .outro-url-pill {{
      position: relative;
      display: inline-flex;
      align-items: center;
      gap: 18px;
      padding: 24px 40px;
      border-radius: 20px;
      background: var(--surface);
      border: 2px solid var(--border-strong);
      box-shadow: var(--shadow);
      font-family: var(--font-mono);
      font-size: {"28px" if is_vertical else "32px"};
      font-weight: 700;
      color: var(--text);
      max-width: 92%;
      word-break: break-all;
    }}

    .outro-foot {{
      position: relative;
      margin-top: 12px;
      font-family: var(--font-mono);
      font-size: 20px;
      color: var(--text-muted);
      letter-spacing: 0.04em;
    }}

    /* Bottom deterministic progress bar */
    .timeline-track {{
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 6px;
      background: rgba(148, 163, 184, 0.14);
      z-index: 20;
    }}

    .timeline-fill {{
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--accent), var(--accent-2));
    }}

    /* Interactive preview controls (hidden during Playwright capture) */
    .preview-hud {{
      position: fixed;
      bottom: 20px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 100;
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 10px 16px;
      border-radius: 14px;
      background: rgba(15, 23, 42, 0.88);
      border: 1px solid rgba(148, 163, 184, 0.28);
      color: #f8fafc;
      font-family: var(--font-mono);
      font-size: 13px;
      backdrop-filter: blur(10px);
    }}

    body.capture-mode .preview-hud {{
      display: none !important;
    }}

    .hud-btn {{
      background: rgba(56, 189, 248, 0.18);
      color: #e0f2fe;
      border: 1px solid rgba(56, 189, 248, 0.4);
      border-radius: 8px;
      padding: 6px 12px;
      font-family: inherit;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}

    .hud-btn:hover {{
      background: rgba(56, 189, 248, 0.32);
    }}

    .hud-scrubber {{
      width: 220px;
      accent-color: #38bdf8;
      cursor: pointer;
    }}
  </style>
</head>
<body>
  <div class="viewport-shell">
    <main class="stage" id="gitreel-stage">
      <div class="bg-mesh"></div>
      <div class="bg-dots"></div>

      <!-- Scene 1: Hook -->
      <section class="scene" id="scene-1" data-scene="1">
        <div class="hook-wrap">
          <div class="pill" id="hook-pill"><span class="pill-dot"></span><span>{escaped_badge}</span></div>
          <h1 class="hook-title" id="hook-title">{escaped_name}</h1>
          <div class="hook-rule" id="hook-rule"></div>
          <p class="hook-tagline" id="hook-tagline">{escaped_tagline}</p>
          <div class="hook-meta" id="hook-meta">
            <span class="meta-chip">commit <strong>{escaped_hash}</strong></span>
            <span class="meta-chip">author <strong>{escaped_author}</strong></span>
            <span class="meta-chip">updated <strong>{escaped_date}</strong></span>
          </div>
        </div>
      </section>

      <!-- Scene 2: Terminal Typing Animation -->
      <section class="scene" id="scene-2" data-scene="2">
        <div class="scene-header" id="s2-header">
          <div class="pill"><span class="pill-dot"></span><span>02 / QUICKSTART</span></div>
          <h2 class="scene-heading">Install in seconds</h2>
        </div>
        <div class="terminal-card" id="terminal-card">
          <div class="terminal-bar">
            <div class="traffic-dots">
              <span class="dot dot-r"></span>
              <span class="dot dot-y"></span>
              <span class="dot dot-g"></span>
            </div>
            <span class="terminal-title">zsh — {escaped_name}</span>
            <span class="terminal-title">local</span>
          </div>
          <div class="terminal-body">
            <div class="term-cmd-line">
              <span class="term-prompt">$</span>
              <span><span class="term-typed" id="term-typed"></span><span class="term-cursor" id="term-cursor"></span></span>
            </div>
            <div class="term-output" id="term-output">
              <div>✓ Resolved local project dependencies</div>
              <div>✓ {escaped_name} ready — zero cloud API keys required</div>
            </div>
          </div>
        </div>
      </section>

      <!-- Scene 3: Code / Git Diff Highlight -->
      <section class="scene" id="scene-3" data-scene="3">
        <div class="scene-header" id="s3-header">
          <div class="pill"><span class="pill-dot"></span><span>03 / LATEST DIFF</span></div>
          <h2 class="scene-heading">Shipped in {escaped_hash}</h2>
        </div>
        <div class="commit-strip" id="commit-strip">
          <div class="commit-left">
            <span class="hash-badge">{escaped_hash}</span>
            <span class="commit-subj">{escaped_subject}</span>
          </div>
          <div class="commit-stats">
            <span class="stat-add">+{repo.commit.insertions}</span>
            <span class="stat-del">-{repo.commit.deletions}</span>
          </div>
        </div>
        <div class="diff-panel" id="diff-panel">
          <div class="diff-filebar">
            <span>{escaped_diff_file}</span>
            <span>{repo.commit.files_changed} file(s) changed</span>
          </div>
          <div class="diff-lines">
          {diff_block_html}
          </div>
        </div>
      </section>

      <!-- Scene 4: Key Features Card Reveal -->
      <section class="scene" id="scene-4" data-scene="4">
        <div class="scene-header" id="s4-header">
          <div class="pill"><span class="pill-dot"></span><span>04 / KEY FEATURES</span></div>
          <h2 class="scene-heading">Why {escaped_name}</h2>
        </div>
        <div class="feat-grid">
        {features_grid_html}
        </div>
      </section>

      <!-- Scene 5: Outro -->
      <section class="scene outro-wrap" id="scene-5" data-scene="5">
        <div class="outro-halo" id="outro-halo"></div>
        <div class="pill" id="outro-pill"><span class="pill-dot"></span><span>05 / GET STARTED</span></div>
        <h2 class="outro-title" id="outro-title">{escaped_name}</h2>
        <p class="outro-cta" id="outro-cta">{escaped_cta}</p>
        <div class="outro-url-pill" id="outro-url">{escaped_url}</div>
        <p class="outro-foot" id="outro-foot">Rendered 100% locally with gitreel</p>
      </section>

      <div class="timeline-track">
        <div class="timeline-fill" id="timeline-fill"></div>
      </div>
    </main>
  </div>

  <div class="preview-hud" id="preview-hud">
    <button class="hud-btn" id="hud-toggle" type="button">Pause</button>
    <input class="hud-scrubber" id="hud-scrubber" type="range" min="0" max="30" step="0.05" value="0" />
    <span id="hud-time">00.0s / 30.0s</span>
    <button class="hud-btn" data-jump="0.8" type="button">1</button>
    <button class="hud-btn" data-jump="6.5" type="button">2</button>
    <button class="hud-btn" data-jump="12.5" type="button">3</button>
    <button class="hud-btn" data-jump="19.2" type="button">4</button>
    <button class="hud-btn" data-jump="25.5" type="button">5</button>
  </div>

  <script>
    (() => {{
      const META = {runtime_payload};
      window.__gitreelMeta = META;

      const clamp01 = (v) => Math.max(0, Math.min(1, v));
      const easeOutCubic = (v) => 1 - Math.pow(1 - clamp01(v), 3);
      const easeInOut = (v) => {{
        const x = clamp01(v);
        return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
      }};

      const scenes = [
        {{ el: document.getElementById("scene-1"), start: 0.0, end: 5.6, fadeOut: true }},
        {{ el: document.getElementById("scene-2"), start: 5.3, end: 11.4, fadeOut: true }},
        {{ el: document.getElementById("scene-3"), start: 11.1, end: 18.2, fadeOut: true }},
        {{ el: document.getElementById("scene-4"), start: 17.9, end: 24.6, fadeOut: true }},
        {{ el: document.getElementById("scene-5"), start: 24.3, end: 30.0, fadeOut: false }},
      ];

      const hookPill = document.getElementById("hook-pill");
      const hookTitle = document.getElementById("hook-title");
      const hookRule = document.getElementById("hook-rule");
      const hookTagline = document.getElementById("hook-tagline");
      const hookMeta = document.getElementById("hook-meta");

      const s2Header = document.getElementById("s2-header");
      const termCard = document.getElementById("terminal-card");
      const termTyped = document.getElementById("term-typed");
      const termCursor = document.getElementById("term-cursor");
      const termOutput = document.getElementById("term-output");

      const s3Header = document.getElementById("s3-header");
      const commitStrip = document.getElementById("commit-strip");
      const diffPanel = document.getElementById("diff-panel");
      const diffRows = Array.from(document.querySelectorAll(".diff-row"));

      const s4Header = document.getElementById("s4-header");
      const featCards = Array.from(document.querySelectorAll(".feat-card"));

      const outroHalo = document.getElementById("outro-halo");
      const outroPill = document.getElementById("outro-pill");
      const outroTitle = document.getElementById("outro-title");
      const outroCta = document.getElementById("outro-cta");
      const outroUrl = document.getElementById("outro-url");
      const outroFoot = document.getElementById("outro-foot");

      const timelineFill = document.getElementById("timeline-fill");

      function sceneOpacity(cfg, t) {{
        if (t < cfg.start || t > cfg.end) return 0;
        const enter = cfg.start === 0 ? 1 : easeInOut((t - cfg.start) / 0.45);
        const exit = cfg.fadeOut ? easeInOut((cfg.end - t) / 0.40) : 1;
        return Math.min(enter, exit);
      }}

      function revealBlock(el, localT, delay, duration = 0.48, yOffset = 28) {{
        if (!el) return;
        const p = easeOutCubic((localT - delay) / duration);
        el.style.opacity = String(p);
        el.style.transform = `translate3d(0, ${{(1 - p) * yOffset}}px, 0)`;
      }}

      window.__gitreelRenderAt = function renderAt(rawTime) {{
        const t = Math.max(0, Math.min(META.duration, Number(rawTime) || 0));
        timelineFill.style.width = `${{(t / META.duration) * 100}}%`;

        for (const cfg of scenes) {{
          const op = sceneOpacity(cfg, t);
          cfg.el.style.opacity = String(op);
          cfg.el.style.visibility = op > 0.002 ? "visible" : "hidden";
        }}

        // Scene 1: Hook (0.0 - 5.6s)
        if (t <= 5.65) {{
          const lt = t;
          revealBlock(hookPill, lt, 0.05, 0.42, 18);
          revealBlock(hookTitle, lt, 0.16, 0.55, 34);
          const ruleP = easeOutCubic((lt - 0.35) / 0.5);
          hookRule.style.transform = `scaleX(${{ruleP}})`;
          hookRule.style.opacity = String(ruleP);
          revealBlock(hookTagline, lt, 0.48, 0.55, 24);
          revealBlock(hookMeta, lt, 0.78, 0.5, 18);
        }}

        // Scene 2: Terminal typing (5.3 - 11.4s)
        if (t >= 5.25 && t <= 11.45) {{
          const lt = t - 5.3;
          revealBlock(s2Header, lt, 0.05, 0.45, 22);
          revealBlock(termCard, lt, 0.18, 0.52, 30);

          const typeStart = 0.72;
          const typeDur = 2.6;
          const typeProg = clamp01((lt - typeStart) / typeDur);
          const cmd = META.installCommand || "";
          const count = Math.round(typeProg * cmd.length);
          termTyped.textContent = cmd.slice(0, count);

          const isTyping = lt >= typeStart && lt <= typeStart + typeDur;
          const blinkOn = isTyping || Math.floor(lt * 2.4) % 2 === 0;
          termCursor.style.opacity = blinkOn ? "1" : "0.15";

          const outP = easeOutCubic((lt - 3.65) / 0.45);
          termOutput.style.opacity = String(outP);
          termOutput.style.transform = `translate3d(0, ${{(1 - outP) * 14}}px, 0)`;
        }}

        // Scene 3: Code / Git diff highlight (11.1 - 18.2s)
        if (t >= 11.05 && t <= 18.25) {{
          const lt = t - 11.1;
          revealBlock(s3Header, lt, 0.05, 0.42, 22);
          revealBlock(commitStrip, lt, 0.18, 0.45, 22);
          revealBlock(diffPanel, lt, 0.30, 0.48, 26);

          diffRows.forEach((row, idx) => {{
            const p = easeOutCubic((lt - (0.58 + idx * 0.25)) / 0.34);
            row.style.opacity = String(p);
            row.style.transform = `translate3d(${{(1 - p) * 18}}px, 0, 0)`;
          }});
        }}

        // Scene 4: Key features card reveal (17.9 - 24.6s)
        if (t >= 17.85 && t <= 24.65) {{
          const lt = t - 17.9;
          revealBlock(s4Header, lt, 0.05, 0.42, 22);
          featCards.forEach((card, idx) => {{
            const start = 0.40 + idx * 0.42;
            const p = easeOutCubic((lt - start) / 0.48);
            card.style.opacity = String(p);
            card.style.transform = `translate3d(0, ${{(1 - p) * 28}}px, 0) scale(${{0.96 + 0.04 * p}})`;
            const activeWindow = lt >= start + 0.2 && lt <= start + 1.3;
            card.classList.toggle("is-highlighted", activeWindow);
          }});
        }}

        // Scene 5: Outro (24.3 - 30.0s)
        if (t >= 24.25) {{
          const lt = t - 24.3;
          const pulse = 0.94 + 0.08 * Math.sin(lt * 1.8);
          outroHalo.style.transform = `scale(${{pulse}})`;
          revealBlock(outroPill, lt, 0.08, 0.42, 18);
          revealBlock(outroTitle, lt, 0.20, 0.52, 28);
          revealBlock(outroCta, lt, 0.42, 0.48, 22);
          revealBlock(outroUrl, lt, 0.62, 0.52, 22);
          revealBlock(outroFoot, lt, 0.85, 0.45, 16);
        }}
      }};

      const isCapture = Boolean(window.__GITREEL_CAPTURE__) || navigator.webdriver;
      if (isCapture) {{
        document.body.classList.add("capture-mode");
        window.__gitreelRenderAt(0);
        return;
      }}

      // Interactive browser preview mode (when user opens --dry-run HTML directly)
      const stage = document.getElementById("gitreel-stage");
      function fitStage() {{
        const padX = 32;
        const padY = 92;
        const scale = Math.min(
          (window.innerWidth - padX) / META.width,
          (window.innerHeight - padY) / META.height,
          1
        );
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
        window.__gitreelRenderAt(currentT);
        updateHud(currentT);
      }});

      document.querySelectorAll("[data-jump]").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          currentT = parseFloat(btn.getAttribute("data-jump")) || 0;
          lastTs = performance.now();
          window.__gitreelRenderAt(currentT);
          updateHud(currentT);
        }});
      }});

      function tick(now) {{
        const dt = (now - lastTs) / 1000;
        lastTs = now;
        if (playing) {{
          currentT = (currentT + dt) % META.duration;
          window.__gitreelRenderAt(currentT);
          updateHud(currentT);
        }}
        requestAnimationFrame(tick);
      }}
      window.__gitreelRenderAt(0);
      updateHud(0);
      requestAnimationFrame(tick);
    }})();
  </script>
</body>
</html>
"""
