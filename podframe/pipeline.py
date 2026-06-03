from __future__ import annotations

import json
import sys
from pathlib import Path

from podframe import bilibili, downloader, frame_extractor, prompt_generator, renderer, segmenter, storage, subtitle
from podframe.schema import Result, Segment, TranscriptItem, Video


class NoOfficialSubtitleError(RuntimeError):
    pass


class PipelineConfig:
    def __init__(
        self,
        output_dir: Path = Path("data/outputs"),
        videos_dir: Path = Path("data/videos"),
        segment_seconds: int = 90,
        llm_provider: str = "openai",
        cookies: str | None = None,
        browser: str | None = None,
        quality: str = "best",
        use_semantic: bool = True,
        min_segments: int = 3,
    ) -> None:
        self.output_dir = output_dir
        self.videos_dir = videos_dir
        self.segment_seconds = segment_seconds
        self.llm_provider = llm_provider
        self.cookies = cookies
        self.browser = browser
        self.quality = quality
        self.use_semantic = use_semantic
        self.min_segments = min_segments


def run(url: str, config: PipelineConfig | None = None) -> Result:
    """Run the PodFrame v0.1 pipeline for one Bilibili URL and return the final result."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    video = bilibili.resolve_video(url)
    paths = storage.prepare_output_paths(config.output_dir, video.bvid)

    storage.write_raw_json(
        {
            "url": video.url,
            "bvid": video.bvid,
            "aid": video.aid,
            "cid": video.cid,
            "title": video.title,
            "duration": video.duration,
            "cover": video.cover,
            "source": video.source,
        },
        paths.raw_dir / "metadata.json",
    )

    transcript = subtitle.fetch_official_subtitle(
        video, raw_output_path=paths.raw_dir / "subtitle.json", cookies=config.cookies, browser=config.browser
    )
    segments = split_with_fallback(video, transcript, config)

    video_path = downloader.download_video(video, config.videos_dir, cookies=config.cookies, quality=config.quality)
    segments = frame_extractor.extract_frames(video_path, segments, paths.frames_dir)
    segments = prompt_generator.generate_segment_content(video, segments, provider=config.llm_provider)

    result = Result(video=video, transcript=transcript, segments=segments)
    storage.write_result_json(result, paths.result_json)

    template_path = Path("templates/board.html.j2")
    renderer.render_html(result, template_path, paths.index_html)

    return result


def run_from_cache(bvid: str, config: PipelineConfig | None = None) -> Result:
    """Re-run segmenter + LLM + render from cached raw files. Skips network stages."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    paths = storage.prepare_output_paths(config.output_dir, bvid)
    video = _load_video_from_cache(paths.raw_dir / "metadata.json")
    transcript = _load_transcript_from_cache(paths.raw_dir / "subtitle.json")

    segments = split_with_fallback(video, transcript, config)
    segments = _attach_or_extract_frames(
        segments, paths.frames_dir, config.videos_dir / f"{bvid}.mp4"
    )
    segments = prompt_generator.generate_segment_content(video, segments, provider=config.llm_provider)

    result = Result(video=video, transcript=transcript, segments=segments)
    storage.write_result_json(result, paths.result_json)

    template_path = Path("templates/board.html.j2")
    renderer.render_html(result, template_path, paths.index_html)

    return result


def split_with_fallback(
    video: Video,
    transcript: list[TranscriptItem],
    config: PipelineConfig,
) -> list[Segment]:
    """Try LLM semantic segmentation; fall back to fixed-window split_transcript.

    Returns a list of Segment with `chapter` populated for the semantic path and
    `chapter=""` for the fallback path. Logs the fallback to stderr.
    """
    if not config.use_semantic:
        return segmenter.split_transcript(
            video, transcript, config.segment_seconds
        )

    try:
        return prompt_generator.generate_semantic_segments(
            video,
            transcript,
            provider=config.llm_provider,
            min_segments=config.min_segments,
        )
    except prompt_generator.LLMGenerationError as exc:
        print(
            f"[podframe] LLM semantic segmentation failed ({exc}); "
            f"falling back to fixed {config.segment_seconds}s windows.",
            file=sys.stderr,
        )
        return segmenter.split_transcript(
            video, transcript, config.segment_seconds
        )


def _load_video_from_cache(metadata_path: Path) -> Video:
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    return Video(**payload)


def _load_transcript_from_cache(subtitle_path: Path) -> list[TranscriptItem]:
    raw = json.loads(subtitle_path.read_text(encoding="utf-8"))
    return subtitle.normalize_subtitle(raw)


def _attach_or_extract_frames(
    segments: list[Segment], frames_dir: Path, video_path: Path
) -> list[Segment]:
    """Attach cached frame paths when all match; otherwise re-extract from local video."""
    expected = {f"{seg.id}_{int(seg.start)}s.jpg" for seg in segments}
    cached = {path.name for path in frames_dir.glob("*.jpg")}

    if expected.issubset(cached):
        return [
            segment.model_copy(update={"frame": f"frames/{segment.id}_{int(segment.start)}s.jpg"})
            for segment in segments
        ]
    return frame_extractor.extract_frames(video_path, segments, frames_dir)
