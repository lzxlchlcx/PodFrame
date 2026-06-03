from __future__ import annotations

from podframe.schema import Segment, TranscriptItem, Video


def split_transcript(
    video: Video,
    transcript: list[TranscriptItem],
    segment_seconds: int = 90,
) -> list[Segment]:
    """Split transcript items into fixed-time segments for board display."""
    if not transcript:
        return []

    total_duration = max(video.duration, transcript[-1].end)
    segments: list[Segment] = []
    segment_index = 1
    start = 0.0

    while start < total_duration:
        end = min(start + segment_seconds, total_duration)
        window_texts = [
            item.text
            for item in transcript
            if item.end > start and item.start < end
        ]

        segments.append(
            Segment(
                id=f"seg_{segment_index:03d}",
                start=round(start, 3),
                end=round(end, 3),
                transcript="".join(window_texts),
                bilibili_jump_url=build_bilibili_jump_url(video, start),
            )
        )

        segment_index += 1
        start = end

    return segments


def build_bilibili_jump_url(video: Video, start: float) -> str:
    """Build a Bilibili URL that jumps to the segment start time."""
    return f"https://www.bilibili.com/video/{video.bvid}?t={int(start)}"
