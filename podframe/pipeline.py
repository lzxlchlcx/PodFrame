from __future__ import annotations

import json
import sys
from pathlib import Path

from rich.console import Group
from rich.live import Live
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)

from podframe import (
    bilibili,
    downloader,
    frame_extractor,
    prompt_generator,
    renderer,
    segmenter,
    storage,
    subtitle,
)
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
        quality: str = "low",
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


_FULL_STEPS = [
    "解析视频元数据",
    "刷新 Cookie",
    "获取字幕",
    "分段",
    "下载视频",
    "抽取关键帧",
    "段级 LLM 生成",
    "全局摘要",
    "写入结果文件",
    "渲染 HTML",
]

_CACHE_STEPS = [
    "分段",
    "抽取关键帧",
    "段级 LLM 生成",
    "全局摘要",
    "写入结果文件",
    "渲染 HTML",
]


class PipelineProgress:
    """Two-layer progress: main shows steps + elapsed, sub shows bar + ETA."""

    def __init__(self, total_steps: int, label: str = "Pipeline") -> None:
        self.total_steps = total_steps
        self._step = 0
        self.main = Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            TimeElapsedColumn(),
            transient=True,
        )
        self.sub = Progress(
            TextColumn("  {task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeRemainingColumn(),
            transient=True,
        )
        self._group = Group(self.main, self.sub)
        self._live = Live(self._group, transient=True, refresh_per_second=4)
        self._main_task = self.main.add_task(label, total=total_steps)

    def start(self) -> None:
        self._live.start()

    def stop(self) -> None:
        self._live.stop()

    def step(self, label: str) -> None:
        self._step += 1
        self.main.update(self._main_task, description=f"[{self._step}/{self.total_steps}] {label}")
        self.main.advance(self._main_task)

    def add_sub(self, description: str, total: float) -> int:
        return self.sub.add_task(description, total=total)

    def update_sub(self, task_id: int, **kwargs) -> None:
        self.sub.update(task_id, **kwargs)

    def remove_sub(self, task_id: int) -> None:
        self.sub.remove_task(task_id)


def _fmt_elapsed(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}" if m else f"{s}s"


def _sanitize(title: str, max_len: int = 40) -> str:
    """Sanitize a video title for use as a directory name component."""
    import re
    out = re.sub(r'[/\\:*?"<>|\n\r\t]', '', title).strip()
    return out[:max_len].rstrip('_-. ')


def _output_dir_name(bvid: str, title: str) -> str:
    """Format: '{bvid}_{sanitized_title}'."""
    safe = _sanitize(title)
    return f"{bvid}_{safe}" if safe else bvid


def _find_output_dir(output_root: Path, bvid: str) -> str | None:
    """Find an existing output directory by bvid prefix (supports '{bvid}_title' format)."""
    direct = output_root / bvid
    if direct.exists():
        return bvid
    for d in output_root.iterdir():
        if d.is_dir() and d.name.startswith(f"{bvid}_"):
            return d.name
    return None


def _resolve_cookies(config: PipelineConfig) -> str | None:
    """Resolve cookies once from the full chain: --cookies → --cookie-file → --browser."""
    if config.cookies:
        return config.cookies
    if config.cookie_file is not None:
        cookie_str = subtitle._read_cookie_file(config.cookie_file)
        if cookie_str:
            return cookie_str
    return subtitle._get_browser_cookies(config.browser)


def run(url: str, config: PipelineConfig | None = None) -> Result:
    """Run the PodFrame v0.1 pipeline for one Bilibili URL and return the final result."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    p = PipelineProgress(len(_FULL_STEPS))
    p.start()
    try:
        # Step 1
        p.step(_FULL_STEPS[0])
        video = bilibili.resolve_video(url)
        dir_name = _output_dir_name(video.bvid, video.title)
        paths = storage.prepare_output_paths(config.output_dir, dir_name)

        # Step 2: resolve cookies once for both subtitle and download
        p.step(_FULL_STEPS[1])
        if config.refresh_cookies and config.cookie_file is not None:
            if not subtitle._dump_cookies_to_file(config.cookie_file, config.browser):
                print(
                    f"[podframe] cookie refresh failed; falling back to existing "
                    f"{config.cookie_file} (if any) and browser auto-detect",
                    file=sys.stderr,
                )
        resolved_cookies = _resolve_cookies(config)

        # Step 3
        p.step(_FULL_STEPS[2])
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
            cookies=resolved_cookies,
        )
        (paths.raw_dir / "transcript.json").write_text(
            json.dumps(
                [item.model_dump() for item in transcript],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        # Step 4
        p.step(_FULL_STEPS[3])
        segments, seg_source = split_with_fallback(video, transcript, config)
        _write_segments_plan(paths.segments_plan_json, segments, seg_source)

        # Step 5: download (sub-task with ETA)
        dl_task = p.add_sub("[download] 准备下载...", total=100)
        p.step(_FULL_STEPS[4])
        video_path = downloader.download_video(
            video, config.videos_dir, cookies=resolved_cookies, quality=config.quality,
            progress=p.sub, task_id=dl_task,
        )
        p.remove_sub(dl_task)

        # Step 6: extract frames
        n = len(segments)
        frames_task = p.add_sub("帧", total=n)
        p.step(_FULL_STEPS[5])
        segments = frame_extractor.extract_frames(
            video_path, segments, paths.frames_dir,
            progress=p.sub, task_id=frames_task,
        )
        p.remove_sub(frames_task)

        # Step 7: segment LLM
        llm_task = p.add_sub("LLM", total=n)
        p.step(_FULL_STEPS[6])
        segments = prompt_generator.generate_segment_content(
            video, segments, provider=config.llm_provider,
            progress=p.sub, task_id=llm_task,
        )
        p.remove_sub(llm_task)

        # Step 8: global summary
        p.step(_FULL_STEPS[7])
        global_summary, global_keywords = prompt_generator.generate_global_summary(
            video, segments, config.llm_provider
        )
        _write_segments_content(
            paths.segments_content_json,
            segments,
            global_summary=global_summary,
            global_keywords=global_keywords,
        )

        # Step 9
        p.step(_FULL_STEPS[8])
        result = Result(
            video=video,
            segments=segments,
            global_summary=global_summary,
            global_keywords=global_keywords,
        )
        storage.write_result_json(result, paths.result_json)

        # Step 10
        p.step(_FULL_STEPS[9])
        template_path = Path("templates/board.html.j2")
        renderer.render_html(result, template_path, paths.index_html, video_output_dir=paths.video_output_dir)

    finally:
        p.stop()

    return result


def run_from_cache(bvid: str, config: PipelineConfig | None = None) -> Result:
    """Re-run segmenter + LLM + render from cached raw files. Skips network stages."""
    config = config or PipelineConfig()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)

    steps = _CACHE_STEPS
    p = PipelineProgress(len(steps), label="Pipeline (cache)")
    p.start()
    try:
        # Step 1: load cache + segment
        p.step(steps[0])
        existing = _find_output_dir(config.output_dir, bvid)
        dir_name = existing or bvid
        paths = storage.prepare_output_paths(config.output_dir, dir_name)
        video = _load_video_from_cache(paths.raw_dir / "metadata.json")
        # Rebuild dir name with title if using fallback
        if not existing:
            dir_name = _output_dir_name(video.bvid, video.title)
            paths = storage.prepare_output_paths(config.output_dir, dir_name)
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

        # Step 2: frames
        n = len(segments)
        frames_task = p.add_sub("帧", total=n)
        p.step(steps[1])
        segments = _attach_or_extract_frames(
            segments, paths.frames_dir, config.videos_dir / f"{bvid}.mp4",
            progress=p.sub, frames_task_id=frames_task,
        )
        p.remove_sub(frames_task)

        # Step 3: segment LLM
        llm_task = p.add_sub("LLM", total=n)
        p.step(steps[2])
        segments = prompt_generator.generate_segment_content(
            video, segments, provider=config.llm_provider,
            progress=p.sub, task_id=llm_task,
        )
        p.remove_sub(llm_task)

        # Step 4: global summary
        p.step(steps[3])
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

        # Step 5: write result
        p.step(steps[4])
        result = Result(
            video=video,
            segments=segments,
            global_summary=global_summary,
            global_keywords=global_keywords,
        )
        storage.write_result_json(result, paths.result_json)

        # Step 6: render HTML
        p.step(steps[5])
        template_path = Path("templates/board.html.j2")
        renderer.render_html(result, template_path, paths.index_html, video_output_dir=paths.video_output_dir)

    finally:
        p.stop()

    return result


def split_with_fallback(
    video: Video,
    transcript: list[TranscriptItem],
    config: PipelineConfig,
) -> tuple[list[Segment], str]:
    """Try LLM semantic segmentation; fall back to fixed-window split_transcript."""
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
    segments: list[Segment], frames_dir: Path, video_path: Path,
    *,
    progress: Progress | None = None,
    frames_task_id: int | None = None,
) -> list[Segment]:
    """Attach cached frame paths when all match; otherwise re-extract from local video."""
    expected = {f"{seg.id}_{int(seg.start)}s.jpg" for seg in segments}
    cached = {path.name for path in frames_dir.glob("*.jpg")}

    if expected.issubset(cached):
        return [
            segment.model_copy(update={"frame": f"frames/{segment.id}_{int(segment.start)}s.jpg"})
            for segment in segments
        ]
    return frame_extractor.extract_frames(
        video_path, segments, frames_dir,
        progress=progress, task_id=frames_task_id,
    )
