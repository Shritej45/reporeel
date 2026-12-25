---
name: gitreel
description: Generate a crisp, 30-second animated launch or changelog MP4 video (or interactive HTML preview) from any local Git repository using gitreel — 100% locally with zero cloud API keys. Use when the user asks to create, render, or generate a release video, launch video, changelog clip, or demo reel for a repository.
---

# gitreel Agent Skill

Use `gitreel` to scan a local Git repository (`README.md`, `pyproject.toml`, `package.json`, `git log`, and `git diff`) and render a deterministic 5-scene, 30-second 30fps video locally via headless Playwright and FFmpeg.

## When to Use

Activate this skill when the user asks things like:
- "Generate a release video for this repo"
- "Make a 30-second launch video for my project"
- "Render a 9:16 vertical changelog reel for X/LinkedIn/Reels"
- "Preview a launch animation for this repository"

## Prerequisites Check

Before running a full MP4 render, verify the local environment:

1. Check `gitreel` is installed:
   ```bash
   gitreel --version
   ```
   If missing, install it:
   ```bash
   pip install gitreel
   playwright install chromium
   ```
2. For MP4 output (not required for `--dry-run`), verify `ffmpeg` is available on `PATH`:
   ```bash
   ffmpeg -version
   ```

## Core Commands

### 1. Render a 16:9 Widescreen Launch Video (1920x1080)
```bash
gitreel render . --format 16:9 --theme dark --output launch.mp4
```

### 2. Render a 9:16 Vertical Social Clip (1080x1920)
```bash
gitreel render . --format 9:16 --theme dark --output launch-vertical.mp4
```

### 3. Light Theme Variant
```bash
gitreel render . --format 16:9 --theme light --output launch-light.mp4
```

### 4. Fast Interactive HTML Preview (`--dry-run`, no FFmpeg required)
```bash
gitreel render . --dry-run --output launch.html
```

## CLI Options

| Flag | Default | Values | Description |
| --- | --- | --- | --- |
| `PATH` | `.` | Local directory path | Path to the target Git repository |
| `--format`, `-f` | `16:9` | `16:9`, `9:16` | Output aspect ratio (`1920x1080` or `1080x1920`) |
| `--theme`, `-t` | `dark` | `dark`, `light` | Visual color palette |
| `--output`, `-o` | `launch.mp4` | File path | Destination MP4 (or HTML when `--dry-run` is set) |
| `--dry-run` | `false` | Flag | Output only the self-contained HTML preview without FFmpeg |

## Verification Checklist for Agents

1. Ensure the target path is a valid Git repository with a clear `README.md` (title, tagline, install command, and bulleted features improve output quality).
2. If FFmpeg or Chromium is unavailable, run `--dry-run` first to generate and verify the HTML preview, and inform the user what to install for MP4 encoding.
3. After rendering an MP4, verify the output file exists and has a non-zero size before reporting completion.
4. Report the exact output path, aspect ratio, theme, and whether the file is an MP4 or an HTML preview.
