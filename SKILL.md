---
name: gitreel
description: Generate a local-first Screen Studio-style 21-second animated launch MP4 video (with voiceover narration, cursor zoom choreography, adaptive themes, and studio SFX) from any local Git repository or public GitHub URL using gitreel. Use when the user asks to create, render, or generate a release video, launch video, changelog clip, or demo reel for a repository.
---

# gitreel Agent Skill

Use `gitreel` to scan a local Git repository or public GitHub repo (`owner/repo` or `https://github.com/owner/repo`) and render a 21-second 30fps Screen Studio–style showcase MP4 via headless Playwright, Edge TTS narration, procedural/custom SFX, and FFmpeg.

## Agent Workflow (Recommended)

When a user asks you to *"generate a release video for this repo"* (or for any GitHub URL):

1. **Inspect the repository first** (if local, read `README.md`, `pyproject.toml`/`package.json`, and `git log -n 3`):
   - Identify the project's concrete value proposition, recent changes, and primary install command.
2. **Choose the best `--style` and `--theme`**:
   - `--style github`: Best default for open-source repos, GitHub launches, and showcasing stars + file diffs.
   - `--style bento`: Best for UI libraries, web frameworks, SaaS tools, and product-style feature grids.
   - `--style terminal`: Best for developer CLIs, Rust/Go tools, shells, and dev-infra packages.
   - Leave `--accent auto` unless the user requests a specific color (`violet`, `amber`, `emerald`, `blue`, or `#RRGGBB`).
3. **Write a punchy custom narration script (`--script "..."`)**:
   - Aim for **38–48 words (~17–19 seconds spoken)** so it finishes cleanly inside the 21-second timeline.
   - Use natural spoken phrasing (avoid raw `https://` URLs, backticks, or punctuation that sounds robotic in TTS).
   - Match the visual beats: Hook/intro (0–4s) -> Code/diff highlight (4–9s) -> Terminal install (9–14s) -> Key benefit & CTA (14–21s).
4. **Check environment & render**:
   - Verify `gitreel --version` and `ffmpeg -version` (only required for MP4, not `--dry-run`).
   - Run `gitreel render` with your chosen style and `--script "..."`.
5. **Verify the output**:
   - Confirm the output `.mp4` exists, is non-empty, and verify streams via `ffprobe` when available.

## Core Commands

### 1. Render with Custom Agent-Written Narration Script
```bash
gitreel render . --style github --theme dark --script "Meet gitreel. Turn any local or GitHub repository into a Screen Studio launch video complete with cursor zoom, synced sound effects, and voiceover. Install with pip install gitreel and ship your next release reel in seconds." --output launch.mp4
```

### 2. Render Any Public GitHub Repository
```bash
gitreel render https://github.com/astral-sh/uv --format 16:9 --style github --theme dark --output uv_showcase.mp4
```

### 3. Bento Showcase or CLI-First Terminal Style (with Custom Voice)
```bash
gitreel render . --style bento --voice en-US-JennyNeural --output bento_launch.mp4
gitreel render . --style terminal --format 9:16 --output cli_vertical.mp4
```

### 4. Custom SFX Pack & Offline/Preview Modes
```bash
gitreel sfx-init
gitreel render . --no-voice --output launch-sfx-only.mp4
gitreel render . --dry-run --output launch.html
```

## CLI Options (`gitreel render`)

| Flag | Default | Values | Description |
| --- | --- | --- | --- |
| `TARGET` | `.` | Local path or `owner/repo` / GitHub URL | Local Git repository or public GitHub repo |
| `--format`, `-f` | `16:9` | `16:9`, `9:16` | Output aspect ratio (`1920x1080` or `1080x1920`) |
| `--style`, `-s` | `github` | `github`, `bento`, `terminal` | Showcase layout style |
| `--theme`, `-t` | `dark` | `dark`, `light` | Visual color palette |
| `--accent`, `-a` | `auto` | `auto`, `violet`, `amber`, `emerald`, `blue`, `#RRGGBB` | Adaptive accent color override |
| `--output`, `-o` | `launch.mp4` | File path | Destination MP4 (or HTML when `--dry-run` is set) |
| `--voice` | `en-US-ChristopherNeural` | Edge TTS neural voice | Narration voice name |
| `--script` | `None` | String | Custom narration script text |
| `--no-voice` | `false` | Flag | Disable voiceover narration |
| `--audio` / `--no-audio` | `--audio` | Flag | Include or skip studio SFX |
| `--sfx-dir` | `~/.gitreel/sfx` | Directory path | Custom folder with `click.wav`, `star_pop.wav`, etc. |
| `--dry-run` | `false` | Flag | Output only the self-contained HTML preview without FFmpeg |
