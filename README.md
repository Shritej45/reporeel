

https://github.com/user-attachments/assets/04c07c32-aafe-4905-a935-66524a032d31

<!-- DEMO VIDEO HERE -->

# reporeel

Turn any local Git repository or public GitHub repo into a Screen Studio–style launch MP4 — complete with cursor zoom choreography, human-sounding voiceover narration, adaptive palettes, and extensible studio SFX.

## Features

- **Local & Public GitHub Repos** — Render any local Git repository or pass `owner/repo` / `https://github.com/owner/repo` with zero auth tokens.
- **Screen Studio Cursor & Zoom Choreography** — Animated pointer, Star button click-and-increment, file tree drill-down, code/diff viewer, floating terminal typing, and feature highlights over 21 crisp seconds.
- **Three Layout Styles & Adaptive Palettes** — Switch between `--style github` (GitHub workspace), `--style bento` (bento dashboard), and `--style terminal` (CLI-first TUI), with auto-adaptive accents for Python/AI, Rust/Go/CLI, TypeScript/Web, or custom `--accent`.
- **Human-Sounding Voiceover (`edge-tts`)** — Auto-tailored narration script per repo category (`en-US-ChristopherNeural` by default), custom `--script "..."`, configurable `--voice`, or `--no-voice` with graceful offline fallback and automatic duration guard.
- **Extensible Studio SFX + Ducking** — Built-in stdlib SFX (`click`, `star_pop`, `whoosh_in`, `whoosh_out`, `key_tap`, `card_reveal`, `outro_chime`) automatically ducked under narration, or drop real `.wav`/`.mp3` packs into `~/.reporeel/sfx/` via `reporeel sfx-init`.
- **Memory-Safe Virtual-Time Renderer** — Steps frame-by-frame in headless Playwright and streams PNGs + mixed audio into FFmpeg (`H.264` + `AAC`), staying lean on 8 GB laptops.

## Quickstart

### Prerequisites

- Python `3.10+`
- [FFmpeg](https://ffmpeg.org/download.html) on your `PATH` (only required for MP4 export, not `--dry-run`)

### Install

```bash
pip install reporeel
playwright install chromium
```

### Usage

```bash
# Render a Screen Studio GitHub showcase for any public repo (auto voiceover + SFX)
reporeel render https://github.com/astral-sh/uv --format 16:9 --style github --theme dark --output uv_showcase.mp4

# Render a local repo using the bento layout with a custom script and voice
reporeel render . --style bento --voice en-US-JennyNeural --script "Meet reporeel. Turn any repo into a launch video in one command." --output launch.mp4

# Render a developer CLI-first vertical clip with no voiceover
reporeel render owner/repo --format 9:16 --style terminal --no-voice --output reel.mp4

# Initialize ~/.reporeel/sfx/ for custom .wav/.mp3 sound packs
reporeel sfx-init

# Generate a self-contained interactive HTML preview (no FFmpeg required)
reporeel render . --dry-run
```

## CLI Options (`reporeel render`)

| Option | Default | Values | Description |
| --- | --- | --- | --- |
| `target` | `.` | Local path or GitHub repo | Local Git repo path, `owner/repo`, or `https://github.com/owner/repo` |
| `--format`, `-f` | `16:9` | `16:9`, `9:16` | Video dimensions (`1920x1080` or `1080x1920`) |
| `--style`, `-s` | `github` | `github`, `bento`, `terminal` | Showcase layout style |
| `--theme`, `-t` | `dark` | `dark`, `light` | Color theme for the workspace and overlays |
| `--accent`, `-a` | `auto` | `auto`, `violet`, `amber`, `emerald`, `blue`, `#RRGGBB` | Accent palette (auto-adapts to language/topics by default) |
| `--output`, `-o` | `launch.mp4` | File path | Output `.mp4` path (or `.html` in `--dry-run`) |
| `--voice` | `en-US-ChristopherNeural` | Any Edge TTS voice | Neural voice used for narration |
| `--script` | `None` | String | Custom narration script text (`~30-36` words recommended) |
| `--no-voice` | `false` | Flag | Disable voiceover narration |
| `--audio` / `--no-audio` | `--audio` | Flag | Enable or disable synthesized/custom SFX |
| `--sfx-dir` | `~/.reporeel/sfx` | Directory path | Custom folder containing `.wav`/`.mp3` SFX overrides |
| `--dry-run` | `false` | Flag | Output only the interactive HTML preview |

## Agent Skill (`SKILL.md`)

`reporeel` ships with a root [`SKILL.md`](SKILL.md) compatible with **Codex**, **Claude Code**, and **Cursor**.

Install the skill into your agent's skills directory (for example `.agents/skills/reporeel/SKILL.md` or `~/.claude/skills/reporeel/SKILL.md`), then ask your agent:

> *"Generate a release video for this repo."*

## Development

```bash
git clone https://github.com/shritej45/reporeel.git
cd reporeel
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## License

MIT — see [LICENSE](LICENSE).
