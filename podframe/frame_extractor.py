from __future__ import annotations

import subprocess
from pathlib import Path

from podframe.schema import Segment


def extract_frames(video_path: Path, segments: list[Segment], frames_dir: Path) -> list[Segment]:
    """Extract one frame for each segment and return segments with frame paths filled."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    updated_segments: list[Segment] = []

    for segment in segments:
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

    return updated_segments


def frame_time_for_segment(segment: Segment) -> float:
    """Choose the timestamp used to extract a representative frame for one segment."""
    duration = segment.end - segment.start
    return segment.start + min(5.0, duration * 0.2)
