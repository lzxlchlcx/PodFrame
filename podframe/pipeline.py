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
        cookie_file: Path | None = Path("SESSDATA="),
        browser: str | None = None,
        quality: str = "best",
        use_semantic: bool = True,
        min_segments: int = 3,
        refresh_cookies: bool = True,
    ) -> None:
        self.output_dir = output_dir
        self.videos_dir = videos_dir
        self.segment_seconds = segment_seconds
        self.llm_provider = llm_provider
        self.cookies = cookies
        self.cookie_file = cookie_file
        self.browser = browser
        self.quality = quality
        self.use_semantic = use_semantic
        self.min_segments = min_segments
        self.refresh_cookies = refresh_cookies


def run(url: str, config: PipelineConfig | None = None) -> Result:
    """Run the PodFrame v0.1 pipeline for one Bilibili URL and return the final result."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    video = bilibili.resolve_video(url)
    paths = storage.prepare_output_paths(config.output_dir, video.bvid)

    if config.refresh_cookies and config.cookie_file is not None:
        if not subtitle._dump_cookies_to_file(config.cookie_file, config.browser):
            print(
                f"[podframe] cookie refresh failed; falling back to existing "
                f"{config.cookie_file} (if any) and browser auto-detect",
                file=sys.stderr,
            )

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
        video,
        raw_output_path=paths.raw_dir / "subtitle.json",
        cookies=config.cookies,
        cookie_file=config.cookie_file,
        browser=config.browser,
    )
    (paths.raw_dir / "transcript.json").write_text(
        json.dumps(
            [item.model_dump() for item in transcript],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    segments, seg_source = split_with_fallback(video, transcript, config)
    _write_segments_plan(paths.segments_plan_json, segments, seg_source)

    video_path = downloader.download_video(video, config.videos_dir, cookies=config.cookies, quality=config.quality)
    segments = frame_extractor.extract_frames(video_path, segments, paths.frames_dir)
    segments = prompt_generator.generate_segment_content(video, segments, provider=config.llm_provider)
    global_summary, global_keywords = prompt_generator.generate_global_summary(
        video, segments, config.llm_provider
    )
    _write_segments_content(
        paths.segments_content_json,
        segments,
        global_summary=global_summary,
        global_keywords=global_keywords,
    )

    result = Result(
        video=video,
        segments=segments,
        global_summary=global_summary,
        global_keywords=global_keywords,
    )
    storage.write_result_json(result, paths.result_json)

    template_path = Path("templates/board.html.j2")
    renderer.render_html(result, template_path, paths.index_html, video_output_dir=paths.video_output_dir)

    return result


def run_from_cache(bvid: str, config: PipelineConfig | None = None) -> Result:
    """Re-run segmenter + LLM + render from cached raw files. Skips network stages."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    paths = storage.prepare_output_paths(config.output_dir, bvid)
    video = _load_video_from_cache(paths.raw_dir / "metadata.json")
    transcript = _load_transcript_from_cache(paths.raw_dir / "subtitle.json")

    (paths.raw_dir / "transcript.json").write_text(
        json.dumps(
            [item.model_dump() for item in transcript],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    segments, seg_source = split_with_fallback(video, transcript, config)
    _write_segments_plan(paths.segments_plan_json, segments, seg_source)
    segments = _attach_or_extract_frames(
        segments, paths.frames_dir, config.videos_dir / f"{bvid}.mp4"
    )
    segments = prompt_generator.generate_segment_content(video, segments, provider=config.llm_provider)
    cached = _load_cached_global_summary(paths.segments_content_json)
    if cached is None:
        print(
            "[podframe] no cached global summary found; calling LLM once to populate it.",
            file=sys.stderr,
        )
        global_summary, global_keywords = prompt_generator.generate_global_summary(
            video, segments, config.llm_provider
        )
    else:
        global_summary, global_keywords = cached
    _write_segments_content(
        paths.segments_content_json,
        segments,
        global_summary=global_summary,
        global_keywords=global_keywords,
    )

    result = Result(
        video=video,
        segments=segments,
        global_summary=global_summary,
        global_keywords=global_keywords,
    )
    storage.write_result_json(result, paths.result_json)

    template_path = Path("templates/board.html.j2")
    renderer.render_html(result, template_path, paths.index_html, video_output_dir=paths.video_output_dir)

    return result


def split_with_fallback(
    video: Video,
    transcript: list[TranscriptItem],
    config: PipelineConfig,
) -> tuple[list[Segment], str]:
    """Try LLM semantic segmentation; fall back to fixed-window split_transcript.

    Returns (segments, source) where source is "semantic" or "fixed". Logs the
    fallback to stderr.
    """
    if not config.use_semantic:
        return segmenter.split_transcript(
            video, transcript, config.segment_seconds
        ), "fixed"

    try:
        return prompt_generator.generate_semantic_segments(
            video,
            transcript,
            provider=config.llm_provider,
            min_segments=config.min_segments,
        ), "semantic"
    except prompt_generator.LLMGenerationError as exc:
        print(
            f"[podframe] LLM semantic segmentation failed ({exc}); "
            f"falling back to fixed {config.segment_seconds}s windows.",
            file=sys.stderr,
        )
        return segmenter.split_transcript(
            video, transcript, config.segment_seconds
        ), "fixed"


def _write_segments_plan(path: Path, segments: list[Segment], source: str) -> None:
    """Write stage 1's pure output: segmentation plan (id/start/end/chapter)."""
    path.write_text(
        json.dumps(
            {
                "source": source,
                "segments": [
                    {
                        "id": seg.id,
                        "start": seg.start,
                        "end": seg.end,
                        "chapter": seg.chapter,
                    }
                    for seg in segments
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _write_segments_content(
    path: Path,
    segments: list[Segment],
    *,
    global_summary: str = "",
    global_keywords: list[str] | None = None,
) -> None:
    """Write stage 2's pure output: global summary + per-segment LLM-generated content."""
    path.write_text(
        json.dumps(
            {
                "summary": global_summary,
                "keywords": list(global_keywords or []),
                "segments": [
                    {
                        "id": seg.id,
                        "title": seg.title,
                        "summary": seg.summary,
                        "insights": (
                            seg.insights.model_dump() if seg.insights is not None else None
                        ),
                    }
                    for seg in segments
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _load_cached_global_summary(path: Path) -> tuple[str, list[str]] | None:
    """Carry forward the top-level summary/keywords from a cached segments_content.json.

    Returns None when the cache is missing, unparseable, or has no real
    summary+keywords to copy — signaling the caller to call the LLM. Returns
    (summary, keywords) when the cache has usable top-level content, even if
    one of the two fields is empty (file from an earlier, partial run).
    """
    if not path.exists():
        return None
    try:
        prior = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(prior, dict):
        return None
    summary = str(prior.get("summary", "")).strip()
    raw_keywords = prior.get("keywords", [])
    if not isinstance(raw_keywords, list):
        raw_keywords = []
    keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
    if not summary and not keywords:
        return None
    return summary, keywords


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
