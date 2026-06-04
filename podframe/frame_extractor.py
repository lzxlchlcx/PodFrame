from __future__ import annotations

import subprocess
from pathlib import Path

from podframe.schema import Segment


def extract_frames(
    video_path: Path,
    segments: list[Segment],
    frames_dir: Path,
    *,
    progress: "rich.progress.Progress | None" = None,
    task_id: "int | None" = None,
) -> list[Segment]:
    """Extract one frame for each segment and return segments with frame paths filled."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    updated_segments: list[Segment] = []

    for i, segment in enumerate(segments):
        frame_time = frame_time_for_segment(segment)
        frame_name = f"{segment.id}_{int(segment.start)}s.jpg"
        frame_path = frames_dir / frame_name

        command = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{frame_time:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(frame_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

        updated_segments.append(segment.model_copy(update={"frame": f"frames/{frame_name}"}))
        if progress is not None and task_id is not None:
            progress.update(task_id, completed=i + 1)

    return updated_segments


def frame_time_for_segment(segment: Segment) -> float:
    """Choose the timestamp used to extract a representative frame for one segment."""
    duration = segment.end - segment.start
    return segment.start + min(5.0, duration * 0.2)
