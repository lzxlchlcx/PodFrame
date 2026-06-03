## 1. Project Skeleton and Data Contracts

- [x] 1.1 Add or verify runtime dependencies in `requirements.txt` for `yt-dlp`, `pydantic`, `jinja2`, `python-dotenv`, and the chosen LLM provider.
- [ ] 1.2 Implement `podframe/schema.py` models for `Video`, `TranscriptItem`, `ImagePrompt`, `Segment`, and `Result` with stable JSON field names.
- [x] 1.3 Implement `podframe/storage.py` helpers to create output, `frames/`, and `raw/` directories and write JSON files.
- [x] 1.4 Implement the initial `podframe/pipeline.py` configuration and orchestration skeleton.
- [x] 1.5 Implement `app.py` argument parsing for URL, `--output-dir`, `--segment-seconds`, and `--llm-provider`.

## 2. Bilibili Metadata and Official Subtitles

- [x] 2.1 Implement BVID extraction for standard Bilibili video URLs, including URLs with query parameters.
- [x] 2.2 Implement metadata resolution for title, duration, cover, aid, cid, bvid, original URL, and source.
- [x] 2.3 Persist raw metadata to `data/outputs/{bvid}/raw/metadata.json`.
- [x] 2.4 Implement official subtitle discovery and download for resolved Bilibili videos.
- [x] 2.5 Normalize official subtitle data into `TranscriptItem` objects and persist raw subtitle data to `raw/subtitle.json`.
- [x] 2.6 Raise the documented no-official-subtitles error when no official subtitles are available.

## 3. Segmentation

- [x] 3.1 Implement fixed-window transcript segmentation with default 90-second windows and configurable segment length.
- [x] 3.2 Generate segment IDs in `seg_001` format with populated `start`, `end`, and merged `transcript` fields.
- [x] 3.3 Generate `bilibili_jump_url` values using the video BVID and segment start seconds.
- [ ] 3.4 Verify the target long video can produce the expected browsing-scale segment count when configured appropriately.

## 4. Video Download and Frame Extraction

- [x] 4.1 Implement `podframe/downloader.py` to download a local MP4 using `yt-dlp` at `data/videos/{bvid}.mp4`.
- [x] 4.2 Implement `podframe/frame_extractor.py` to compute frame time as `segment.start + min(5, segment.duration * 0.2)`.
- [x] 4.3 Extract one JPG per segment with `ffmpeg` into `data/outputs/{bvid}/frames/`.
- [x] 4.4 Set each segment's relative frame path, such as `frames/seg_001_120s.jpg`.

## 5. LLM Segment Content

- [x] 5.1 Implement LLM provider configuration loading for the selected provider.
- [x] 5.2 Implement prompts that request parseable JSON for segment title, summary, keywords, and image prompt.
- [x] 5.3 Parse and validate LLM JSON responses and apply generated content to segments.
- [x] 5.4 Fail with a clear content-generation error when LLM output is not parseable as expected.
- [x] 5.5 Ensure v0.1 only generates image prompts and does not call image generation APIs.

## 6. Result JSON and HTML Board

- [x] 6.1 Wire the full pipeline to write `result.json` containing `video`, `transcript`, and `segments`.
- [x] 6.2 Implement `podframe/renderer.py` to render `index.html` from a Jinja2 template.
- [x] 6.3 Implement `templates/board.html.j2` with video metadata and segment cards.
- [x] 6.4 Display each segment's timestamp, frame, title, summary, keywords, image prompt, and Bilibili jump link.
- [x] 6.5 Ensure the generated HTML opens from the local filesystem using relative frame image paths.

## 7. Verification

- [x] 7.1 Add focused tests or smoke checks for schema serialization, URL parsing, subtitle normalization, segmentation, and storage output paths.
- [ ] 7.2 Run the CLI against the target Bilibili video with official subtitles.
- [ ] 7.3 Verify no-official-subtitles behavior fails with the documented v0.1 message.
- [ ] 7.4 Verify generated `result.json` conforms to the product spec fields.
- [ ] 7.5 Open the generated `index.html` locally and confirm all segment cards, images, and timestamp links render correctly.
