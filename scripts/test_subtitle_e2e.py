"""端到端：用豆包解密的 B 站 cookies 调 player/v2 拿字幕。"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Protocol.KDF import PBKDF2
from Crypto.Util.Padding import unpad

DB_PATH = Path(
    "/Users/lizhongxing/Library/Containers/com.bot.neotix.doubao/"
    "Data/Library/Application Support/Doubao/Default/Cookies"
)
KEYCHAIN_SVC = "Doubao MAS Browser Safe Storage"
KEYCHAIN_ACCT = "Doubao BrowserAppStore"


def fetch_key() -> bytes:
    out = subprocess.run(
        ["security", "find-generic-password",
         "-s", KEYCHAIN_SVC, "-a", KEYCHAIN_ACCT, "-w"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return PBKDF2(out.encode(), b"saltysalt", count=1003, dkLen=16)


def decrypt_doubao_cookies(domain: str) -> dict[str, str]:
    """解密豆包 DB 中匹配域名的所有 cookies，返回 {name: value}。"""
    key = fetch_key()
    iv = b" " * 16
    out: dict[str, str] = {}
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        shutil.copy2(DB_PATH, tmp.name)
        tmp_path = Path(tmp.name)
    try:
        conn = sqlite3.connect(tmp_path)
        for host, name, blob in conn.execute(
            "SELECT host_key, name, encrypted_value FROM cookies "
            "WHERE length(encrypted_value) > 0 AND host_key LIKE ?",
            (f"%{domain}%",),
        ):
            plain = AES.new(key, AES.MODE_CBC, iv).decrypt(blob[3:])
            plain = unpad(plain, 16)
            if plain[:32] != hashlib.sha256(host.encode()).digest():
                continue
            out[name] = plain[32:].decode("utf-8")
    finally:
        tmp_path.unlink(missing_ok=True)
    return out


def get_cid(bvid: str) -> int:
    api = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    req = urllib.request.Request(api, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}/",
    })
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode())["data"]["cid"]


def main() -> int:
    # 测试视频：项目文档里出现过的 BV1YR5E6EE9o（之前用来验证下载格式）
    bvid = "BV1YR5E6EE9o"
    print(f"[1] 解密豆包里所有 .bilibili* cookies")
    cookies = decrypt_doubao_cookies("bilibili")
    print(f"    解出 {len(cookies)} 个: {sorted(cookies.keys())[:8]}...")
    cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
    sess = cookies.get("SESSDATA", "(none)")
    print(f"    SESSDATA = {sess[:30]}...{sess[-10:] if len(sess) > 40 else ''}")

    print(f"\n[2] 拿 bvid={bvid} 的 cid")
    cid = get_cid(bvid)
    print(f"    cid = {cid}")

    print(f"\n[3] 调 player/v2 拿字幕列表")
    api = f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}"
    req = urllib.request.Request(api, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}/",
        "Origin": "https://www.bilibili.com",
        "Cookie": cookie_str,
    })
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode())
    print(f"    code={data.get('code')}  message={data.get('message')!r}")
    subs = data.get("data", {}).get("subtitle", {}).get("subtitles", [])
    print(f"    字幕数 = {len(subs)}")
    for s in subs:
        print(f"      lan={s.get('lan'):8s}  type={'AI' if s.get('ai_type') else '人工'}  url={s.get('subtitle_url', '')[:80]}")

    if not subs:
        return 1

    print(f"\n[4] 下第一条字幕 JSON")
    sub_url = subs[0]["subtitle_url"]
    if sub_url.startswith("//"):
        sub_url = "https:" + sub_url
    req = urllib.request.Request(sub_url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}/",
        "Cookie": cookie_str,
    })
    with urllib.request.urlopen(req) as resp:
        sub_data = json.loads(resp.read().decode())
    body = sub_data.get("body", [])
    print(f"    body 条数 = {len(body)}")
    if body:
        print(f"    前 3 条: {body[:3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
