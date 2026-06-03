from __future__ import annotations

import json
import re
from pathlib import Path

from podframe.schema import Video

_BVID_RE = re.compile(r"BV[A-Za-z0-9]+")
_BROWSER_HEADERS = [
    "--user-agent",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "--referer",
    "https://www.bilibili.com",
]


def extract_bvid(url: str) -> str:
    """Extract the BVID from a standard Bilibili video URL."""
    match = _BVID_RE.search(url)
    if not match:
        raise ValueError(f"Cannot extract BVID from URL: {url}")
    return match.group(0)


def resolve_video(url: str, raw_output_path: Path | None = None) -> Video:
    """Fetch Bilibili video metadata and return a normalized Video object."""
    import subprocess

    bvid = extract_bvid(url)
    command = ["yt-dlp", "--no-download", "--dump-json", *_BROWSER_HEADERS, f"https://www.bilibili.com/video/{bvid}"]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    payload = json.loads(result.stdout)

    # yt-dlp may not extract cid; fetch it from Bilibili API if missing
    aid = payload.get("aid")
    cid = payload.get("cid")
    if not aid or not cid:
        import urllib.request

        api_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com"})
        with urllib.request.urlopen(req) as resp:
            view_data = json.loads(resp.read().decode())["data"]
        aid = aid or view_data.get("aid")
        cid = cid or view_data.get("cid")

    if raw_output_path is not None:
        raw_output_path.parent.mkdir(parents=True, exist_ok=True)
        raw_output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return Video(
        url=url,
        bvid=bvid,
        aid=aid,
        cid=cid,
        title=payload.get("title", ""),
        duration=float(payload.get("duration") or payload.get("duration_string") or 0),
        cover=payload.get("thumbnail") or payload.get("cover"),
        source="bilibili",
    )
