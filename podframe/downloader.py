from __future__ import annotations

import subprocess
from pathlib import Path

from podframe.schema import Video

_BROWSER_HEADERS = [
    "--user-agent",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "--referer",
    "https://www.bilibili.com",
]


def download_video(
    video: Video,
    videos_dir: Path,
    cookies: str | None = None,
    quality: str = "best",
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
        # yt-dlp accepts cookies as a header via --add-header; we set Cookie header
        command.extend(["--add-header", f"Cookie:{cookies}"])
    command.append(f"https://www.bilibili.com/video/{video.bvid}")

    subprocess.run(command, check=True, capture_output=True, text=True)
    return output_path

