# gitreel

Turn any local Git repository into a crisp 30-second animated launch or changelog MP4 — 100% locally with zero cloud API keys.

## Features

- **Zero Cloud Keys & Zero SaaS** — Scans your local Git repo and renders entirely on your machine.
- **5 Deterministic Animated Scenes** — Hook, terminal install typing, Git diff highlight, key feature cards, and GitHub CTA outro.
- **Widescreen & Vertical Presets** — Export crisp 30fps `1920x1080` (`16:9`) or `1080x1920` (`9:16`) MP4s in `dark` or `light` themes.
- **Memory-Safe Virtual-Time Renderer** — Steps frame-by-frame in headless Playwright and streams PNGs directly into FFmpeg, keeping RAM usage lean on 8 GB laptops.
- **Instant HTML Preview (`--dry-run`)** — Inspect the self-contained interactive timeline in any browser without needing FFmpeg.
- **Agent-Ready (`SKILL.md`)** — Drop-in skill for Codex, Claude Code, and Cursor so your coding agent can generate release videos on demand.

## Quickstart

### Prerequisites

- Python `3.10+`
- [FFmpeg](https://ffmpeg.org/download.html) on your `PATH` (only required for MP4 export, not `--dry-run`)

### Install

```bash
pip install gitreel
playwright install chromium
```

### Usage

```bash
# Render a 16:9 dark-mode launch video from the current repository
gitreel render . --format 16:9 --theme dark --output launch.mp4

# Render a 9:16 vertical clip in light mode
gitreel render /path/to/repo --format 9:16 --theme light --output reel.mp4

# Generate a self-contained interactive HTML preview (no FFmpeg required)
gitreel render . --dry-run
```

## CLI Options

| Option | Default | Choices | Description |
| --- | --- | --- | --- |
| `path` | `.` | Any local path | Path inside a local Git repository |
| `--format`, `-f` | `16:9` | `16:9`, `9:16` | Video dimensions (`1920x1080` or `1080x1920`) |
| `--theme`, `-t` | `dark` | `dark`, `light` | Color theme for all five scenes |
| `--output`, `-o` | `launch.mp4` | File path | Output `.mp4` path (or `.html` in `--dry-run`) |
| `--dry-run` | `false` | Flag | Output only the interactive HTML preview |

## Agent Skill (`SKILL.md`)

`gitreel` ships with a root [`SKILL.md`](SKILL.md) compatible with **Codex**, **Claude Code**, and **Cursor**.

Install the skill into your agent's skills directory (for example `.agents/skills/gitreel/SKILL.md` or `~/.claude/skills/gitreel/SKILL.md`), then ask your agent:

> *"Generate a release video for this repo."*

## Development

```bash
git clone https://github.com/shritej45/gitreel.git
cd gitreel
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## License

MIT — see [LICENSE](LICENSE).
