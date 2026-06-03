## Why

PodFrame v0.1 needs a concrete implementation plan to turn the existing product spec into a runnable local CLI demo. This change validates the core pipeline for converting one Bilibili video with official subtitles into structured JSON and a local HTML content board.

## What Changes

- Add a local CLI entrypoint that accepts a Bilibili video URL and optional output, segment, and LLM provider flags.
- Add stable v0.1 data schemas for video metadata, transcript items, segments, image prompts, and final results.
- Add Bilibili metadata and official subtitle retrieval, including a clear failure path when official subtitles are missing.
- Add fixed-window transcript segmentation with Bilibili timestamp jump links.
- Add video download and frame extraction for one representative frame per segment.
- Add LLM-based segment content generation for titles, summaries, keywords, and structured image prompts.
- Add result JSON writing and Jinja2 HTML board rendering for local file viewing.
- Keep v0.1 scoped to local demo usage only: no ASR, no image generation, no web service, no database, no login, no task queue, and no browser extension.

## Capabilities

### New Capabilities
- `cli-pipeline`: Run the full PodFrame v0.1 local CLI pipeline from a Bilibili URL to generated artifacts.
- `bilibili-source`: Resolve standard Bilibili video metadata and official subtitles for supported videos.
- `transcript-segmentation`: Normalize official subtitles and split them into fixed-time content segments.
- `video-frame-extraction`: Download the source video and extract one frame per segment into the output directory.
- `segment-content-generation`: Generate segment titles, summaries, keywords, and structured image prompts from transcripts.
- `local-board-rendering`: Write stable result JSON and render a local HTML board showing all generated segments.

### Modified Capabilities

## Impact

- Affected code: `app.py`, `podframe/*.py`, `templates/board.html.j2`, and `requirements.txt`.
- Affected outputs: `data/outputs/{bvid}/result.json`, `data/outputs/{bvid}/index.html`, `data/outputs/{bvid}/frames/`, and raw debug files under `data/outputs/{bvid}/raw/`.
- External tools and dependencies: `yt-dlp`, `ffmpeg`, `pydantic`, `jinja2`, `python-dotenv`, and one configured LLM provider.
- Scope constraints: local CLI demo only; videos without official subtitles fail immediately with the documented v0.1 error message.
