## Context

PodFrame v0.1 is a local CLI demo that validates a single data pipeline: Bilibili URL to video metadata, official subtitles, fixed-time segments, key frames, generated segment content, `result.json`, and local `index.html`. The repository already contains the product spec in `docs/PodFrame_v0.1_产品Spec.md`; this change turns that spec into implementation-ready contracts and tasks.

The implementation should remain small and direct. v0.1 is not a web application, does not support ASR, does not generate images, and does not persist user history. The primary validation target is a long Bilibili interview video with official subtitles.

## Goals / Non-Goals

**Goals:**
- Provide a runnable CLI command: `python app.py <bilibili_url>`.
- Produce stable v0.1 JSON structures for video metadata, transcript, segments, image prompts, and final result.
- Use official Bilibili subtitles only and fail clearly when they are unavailable.
- Split content by fixed time windows rather than semantic segmentation.
- Download the video only for frame extraction and write one frame per segment.
- Generate LLM-backed titles, summaries, keywords, and image prompts for each segment.
- Render a local HTML board that can be opened directly from the filesystem.

**Non-Goals:**
- No ASR, Whisper, faster-whisper, or audio fallback.
- No real AI image generation.
- No Chrome extension, hosted web service, database, login, task queue, or multi-user history.
- No complex semantic segmentation, best-frame scoring, black-screen detection, or multi-frame candidate selection.
- No support for non-standard Bilibili content types such as bangumi, courses, livestream replays, or complex multi-part selection.

## Decisions

1. **Use a thin orchestration pipeline.**
   - Decision: `podframe/pipeline.py` coordinates modules in the product-spec order and delegates implementation details to focused modules.
   - Rationale: This keeps the local demo understandable and makes each milestone testable.
   - Alternative considered: a larger service object with retry/state handling. Rejected because v0.1 explicitly excludes async orchestration, task state, and retry frameworks.

2. **Use stable Pydantic models for output contracts.**
   - Decision: define `Video`, `TranscriptItem`, `ImagePrompt`, `Segment`, and `Result` in `podframe/schema.py` and serialize from these models.
   - Rationale: The product spec treats `result.json` as the core protocol for future versions, so field stability matters.
   - Alternative considered: plain dictionaries throughout. Rejected because it makes field drift more likely.

3. **Use Bilibili official subtitle APIs and fail before ASR paths.**
   - Decision: subtitle fetching returns normalized `TranscriptItem` values or raises the documented no-official-subtitles error.
   - Rationale: v0.1's scope is validating videos that already have official subtitles.
   - Alternative considered: downloading audio and falling back to ASR. Rejected as a stated non-goal.

4. **Use fixed-window segmentation.**
   - Decision: split transcript items into default 90-second windows and aggregate text into segment transcripts.
   - Rationale: The goal is pipeline validation, not semantic quality optimization.
   - Alternative considered: LLM or topic-boundary segmentation. Rejected for v0.1 complexity.

5. **Use `yt-dlp` for video download and `ffmpeg` for frame extraction.**
   - Decision: download one local MP4 per BVID and extract frames at `segment.start + min(5, segment.duration * 0.2)`.
   - Rationale: These tools are standard, direct, and align with the product spec.
   - Alternative considered: direct Bilibili media API handling. Rejected because it adds unnecessary protocol complexity for the demo.

6. **Render static HTML via Jinja2.**
   - Decision: write `templates/board.html.j2` and render it to `index.html` with relative frame paths.
   - Rationale: The board must open locally without a server or frontend framework.
   - Alternative considered: a frontend framework build. Rejected as out of scope.

## Risks / Trade-offs

- Bilibili request behavior or anti-bot requirements may change → keep Bilibili access isolated in `bilibili.py` and `subtitle.py` so failures are localized.
- Long videos may be slow to download and process → v0.1 accepts slow local execution; do not add queues or concurrency unless explicitly requested later.
- LLM JSON may be malformed → constrain prompts to JSON and parse strictly, with clear errors rather than speculative repair loops.
- Segment counts depend on duration and segment length → default settings target the product spec's 8 to 20 segments for the validation video, while CLI flags can adjust the fixed window.
- Local frame extraction depends on installed `ffmpeg` → fail with a clear subprocess error if the binary is missing.

## Migration Plan

This is a new local demo implementation with no existing production data or users. Implementation can proceed module-by-module following the tasks, then be verified against the target Bilibili video. Rollback is simply removing or reverting the new files and dependencies.

## Open Questions

- Which LLM provider should be the default in implementation: OpenAI or Anthropic?
- Should tests use mocked Bilibili/LLM subprocess boundaries, or should validation primarily rely on a real target-video smoke run?
