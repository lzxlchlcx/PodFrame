from __future__ import annotations

import json
import urllib.request
from http.cookiejar import MozillaCookieJar
from pathlib import Path

from podframe.schema import TranscriptItem, Video


class SubtitleNotFoundError(RuntimeError):
    pass


def fetch_official_subtitle(
    video: Video,
    raw_output_path: Path | None = None,
    cookies: str | None = None,
    cookie_file: Path | None = None,
    browser: str | None = None,
) -> list[TranscriptItem]:
    """Fetch official Bilibili subtitles and normalize them into TranscriptItem objects.

    Cookie resolution order (first non-None wins):
      1. `cookies` (raw "name=value; ..." string)
      2. `cookie_file` (Netscape-format cookie file)
      3. `_get_browser_cookies(browser)` (Keychain / browser_cookie3 fallback)
    """
    if not video.cid:
        raise SubtitleNotFoundError(
            "This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles."
        )

    if cookies:
        cookie_str: str | None = cookies
    elif cookie_file is not None:
        cookie_str = _read_cookie_file(cookie_file)
    else:
        cookie_str = _get_browser_cookies(browser)

    headers = _build_headers(video.bvid, cookie_str)
    subtitle_url = _get_subtitle_url(video.bvid, video.cid, headers)
    raw_subtitle = _download_subtitle_json(subtitle_url, headers)

    if raw_output_path is not None:
        raw_output_path.parent.mkdir(parents=True, exist_ok=True)
        raw_output_path.write_text(json.dumps(raw_subtitle, ensure_ascii=False, indent=2), encoding="utf-8")

    return normalize_subtitle(raw_subtitle)


def _read_cookie_file(path: Path) -> str | None:
    """Read Bilibili cookies from a cookie file.

    Accepts two formats:
      - Netscape cookie file (MozillaCookieJar) — for backward compatibility
        with files produced by yt-dlp or manual export.
      - Simple "name=value; name2=value2" string written by PodFrame's own
        _dump_cookies_to_file, optionally with `#` comment lines.

    Returns a "name=value; name2=value2" string, or None if the file is missing,
    unreadable, or contains no bilibili cookies.
    """
    if not path.exists():
        return None
    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return None

    # Try Netscape first.
    try:
        jar = MozillaCookieJar(str(path))
        jar.load(ignore_discard=True, ignore_expires=True)
        parts = [f"{c.name}={c.value}" for c in jar if "bilibili" in (c.domain or "")]
        if parts:
            return "; ".join(parts)
    except Exception:
        pass

    # Fall back to PodFrame's simple string format.
    cookie_str = " ".join(
        line.strip() for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ).strip().rstrip(";")
    return cookie_str or None


def _dump_cookies_to_file(cookie_file: Path, browser: str | None) -> bool:
    """Refresh cookie_file by re-reading from the browser cookie store.

    Returns True if cookies were written, False if the browser source yielded
    nothing. Existing file content is left untouched on failure.
    """
    cookie_str = _get_browser_cookies(browser)
    if not cookie_str:
        return False
    try:
        cookie_file.parent.mkdir(parents=True, exist_ok=True)
        cookie_file.write_text(
            f"# PodFrame cookie dump\n# source: {browser or 'auto-detect'}\n{cookie_str}\n",
            encoding="utf-8",
        )
    except Exception:
        return False
    return True


def normalize_subtitle(raw_subtitle: object) -> list[TranscriptItem]:
    """Convert a raw Bilibili subtitle payload into start/end/text transcript items."""
    if not isinstance(raw_subtitle, dict) or "body" not in raw_subtitle:
        raise SubtitleNotFoundError("Subtitle payload is missing the expected 'body' field")

    body = raw_subtitle["body"]
    if not isinstance(body, list) or not body:
        raise SubtitleNotFoundError("No official subtitle content found in subtitle payload")

    transcript: list[TranscriptItem] = []
    for item in body:
        transcript.append(
            TranscriptItem(
                start=float(item["from"]),
                end=float(item["to"]),
                text=str(item["content"]).strip(),
            )
        )
    return transcript


def _get_browser_cookies(browser: str | None = None) -> str | None:
    """Read Bilibili cookies from a local browser.

    Tries the Doubao browser's database first (macOS sandboxed Chromium build),
    then standard browser_cookie3 loaders.
    """

    def try_browser_cookie3(browser_name: str | None) -> str | None:
        try:
            import browser_cookie3
        except ImportError:
            return None

        loaders = {
            "brave": browser_cookie3.brave,
            "chrome": browser_cookie3.chrome,
            "edge": browser_cookie3.edge,
            "chromium": browser_cookie3.chromium,
            "opera": browser_cookie3.opera,
            "vivaldi": browser_cookie3.vivaldi,
            "firefox": browser_cookie3.firefox,
            "safari": browser_cookie3.safari,
        }

        def extract(load_fn) -> str | None:
            try:
                cj = load_fn(domain_name=".bilibili.com")
                parts = [f"{c.name}={c.value}" for c in cj if "bilibili" in (c.domain or "")]
                return "; ".join(parts) if parts else None
            except Exception:
                return None

        if browser_name:
            fn = loaders.get(browser_name.lower())
            return extract(fn) if fn else None

        for fn in loaders.values():
            result = extract(fn)
            if result:
                return result
        return None

    def try_doubao() -> str | None:
        """Decrypt Bilibili cookies from the Doubao browser's encrypted cookie store.

        Doubao (macOS sandboxed Chromium build) encrypts cookie values with a
        per-profile AES-128-CBC key derived from a Keychain password. Each
        plaintext value is prefixed with SHA256(host_key) for tamper detection.

        Format (verified against Doubao 1.x):
          key  = PBKDF2(keychain_password, b'saltysalt', count=1003, dkLen=16)
          iv   = b' ' * 16
          blob = b'v10' + AES-128-CBC(key, iv, SHA256(host_key) + value + PKCS7_pad)
        """
        import hashlib
        import shutil
        import sqlite3
        import subprocess
        import tempfile
        from pathlib import Path

        from Crypto.Cipher import AES
        from Crypto.Protocol.KDF import PBKDF2
        from Crypto.Util.Padding import unpad

        cookie_path = (
            Path.home()
            / "Library/Containers/com.bot.neotix.doubao"
            / "Data/Library/Application Support/Doubao/Default/Cookies"
        )
        if not cookie_path.exists():
            return None

        try:
            key_pw = subprocess.run(
                [
                    "security", "find-generic-password",
                    "-s", "Doubao MAS Browser Safe Storage",
                    "-a", "Doubao BrowserAppStore", "-w",
                ],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            key = PBKDF2(key_pw.encode(), b"saltysalt", count=1003, dkLen=16)
            iv = b" " * 16
        except Exception:
            return None

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            shutil.copy2(cookie_path, tmp.name)
            tmp_path = Path(tmp.name)
        try:
            conn = sqlite3.connect(tmp_path)
            cur = conn.cursor()
            cur.execute(
                "SELECT host_key, name, encrypted_value FROM cookies "
                "WHERE length(encrypted_value) > 0 "
                "AND (host_key LIKE '%bilibili.com' OR host_key LIKE '%bilibili.cn')"
            )
            parts = []
            for host_key, name, blob in cur.fetchall():
                try:
                    plain = unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(blob[3:]), 16)
                    if plain[:32] != hashlib.sha256(host_key.encode()).digest():
                        continue
                    parts.append(f"{name}={plain[32:].decode('utf-8')}")
                except Exception:
                    continue
            return "; ".join(parts) if parts else None
        finally:
            tmp_path.unlink(missing_ok=True)

    def try_zspace() -> str | None:
        import sqlite3
        from pathlib import Path

        cookie_path = Path.home() / "Library/Application Support/zspace/Cookies"
        if not cookie_path.exists():
            return None
        try:
            conn = sqlite3.connect(str(cookie_path))
            cursor = conn.cursor()
            cursor.execute(
                "SELECT name, value FROM cookies WHERE host_key LIKE '%bilibili.com%' OR host_key LIKE '%bilibili.cn%'"
            )
            parts = [f"{name}={value}" for name, value in cursor.fetchall()]
            conn.close()
            return "; ".join(parts) if parts else None
        except Exception:
            return None

    if browser:
        b = browser.lower()
        if b in ("doubao", "豆包"):
            return try_doubao() or try_zspace()
        return try_browser_cookie3(b)

    for attempt in (try_doubao, try_zspace):
        result = attempt()
        if result:
            return result

    return try_browser_cookie3(None)


def _get_subtitle_url(bvid: str, cid: int, headers: dict[str, str]) -> str:
    """Get a subtitle URL from the Bilibili player API.

    Prefers human-uploaded subtitles; falls back to AI subtitles (ai-zh) when
    no human track is available. The returned URL keeps its `auth_key` query
    parameter, which is required for downloading the JSON body.
    """
    api_url = f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}"
    req = urllib.request.Request(api_url, headers=headers)
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode())

    subtitles = data.get("data", {}).get("subtitle", {}).get("subtitles", [])
    if not subtitles:
        raise SubtitleNotFoundError(
            "This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles."
        )

    human_subtitle = None
    ai_subtitle = None
    for sub in subtitles:
        subtitle_url = sub.get("subtitle_url", "")
        if subtitle_url.startswith("//"):
            subtitle_url = "https:" + subtitle_url
        if not subtitle_url:
            continue
        lang = sub.get("lan", "")
        if lang.startswith("ai-"):
            ai_subtitle = ai_subtitle or subtitle_url
        else:
            human_subtitle = human_subtitle or subtitle_url

    chosen = human_subtitle or ai_subtitle
    if not chosen:
        raise SubtitleNotFoundError(
            "This video has no official subtitles. PodFrame v0.1 only supports Bilibili videos with official subtitles."
        )
    return chosen


def _build_headers(bvid: str, cookies: str | None = None) -> dict[str, str]:
    """Build request headers with optional cookies."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}/",
        "Origin": "https://www.bilibili.com",
        "Accept": "application/json, text/plain, */*",
    }
    if cookies:
        headers["Cookie"] = cookies.rstrip()
    return headers


def _download_subtitle_json(url: str, headers: dict[str, str]) -> object:
    """Download subtitle JSON from a Bilibili subtitle URL."""
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())
