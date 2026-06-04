from __future__ import annotations

import re
import subprocess
from pathlib import Path

from podframe.schema import Video

_BROWSER_HEADERS = [
    "--user-agent",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "--referer",
    "https://www.bilibili.com",
]

_YTDLP_PROGRESS_RE = re.compile(
    r"\[download\]\s+([\d.]+)%\s+of\s+~?([\d.]+\w+)"
    r"(?:\s+at\s+([\d.]+\S+/s))?"
    r"(?:\s+ETA\s+([\d:]+))?",
)


def download_video(
    video: Video,
    videos_dir: Path,
    cookies: str | None = None,
    quality: str = "best",
    *,
    progress: "rich.progress.Progress | None" = None,
    task_id: "int | None" = None,
) -> Path:
    """Download the Bilibili video file used for frame extraction and return its local path.

    Args:
        video: Resolved Bilibili video metadata.
        videos_dir: Directory to save the downloaded video.
        cookies: Optional cookie string. Required for high-quality streams
            (>=720p) on Bilibili; without it, yt-dlp only sees 360p/480p.
        quality: Format selector. "best" picks the highest available video
            stream; "low" picks the lowest to minimize bandwidth.
    """
    videos_dir.mkdir(parents=True, exist_ok=True)
    output_path = videos_dir / f"{video.bvid}.mp4"

    if quality == "low":
        format_selector = "worstvideo[ext=mp4]+bestaudio[ext=m4a]/mp4"
    else:
        format_selector = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/mp4"

    command = [
        "yt-dlp",
        "-f",
        format_selector,
        "-o",
        str(output_path),
        *_BROWSER_HEADERS,
    ]
    if cookies:
        command.extend(["--add-header", f"Cookie:{cookies}"])
    command.append(f"https://www.bilibili.com/video/{video.bvid}")

    proc = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if progress is not None and task_id is not None and proc.stderr is not None:
        for line in proc.stderr:
            m = _YTDLP_PROGRESS_RE.search(line)
            if m:
                pct = float(m.group(1))
                size = m.group(2)
                speed = m.group(3) or ""
                eta = m.group(4) or ""
                desc = f"[download] {size}  {speed}  ETA {eta}".strip()
                progress.update(task_id, completed=pct, description=desc)

    proc.wait()
    if proc.returncode != 0:
        stdout = (proc.stdout or "").read() if proc.stdout else ""
        stderr = (proc.stderr or "").read() if proc.stderr else ""
        raise subprocess.CalledProcessError(
            proc.returncode, command, stdout, stderr
        )
    return output_path

