"""豆包 Doubao cookies 解密 — 完整验证。

格式（已验证）:
  blob = b'v10' + AES-128-CBC(key, iv, plain)
  key  = PBKDF2(keychain_b64_password, b'saltysalt', count=1003, dkLen=16)
  iv   = b' ' * 16
  plain = SHA256(host_key)[:16] + cookie_value_utf8 + PKCS7_pad

跑法：python scripts/verify_doubao_decrypt.py
"""

from __future__ import annotations

import base64
import hashlib
import shutil
import sqlite3
import subprocess
import tempfile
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
    # 注意：keychain 返回的字符串作为 PBKDF2 密码（不是 base64 解码）
    return PBKDF2(out.encode(), b"saltysalt", count=1003, dkLen=16)


def decrypt_value(key: bytes, host_key: str, blob: bytes) -> str:
    iv = b" " * 16
    plain = AES.new(key, AES.MODE_CBC, iv).decrypt(blob[3:])
    plain = unpad(plain, 16)
    expected_tag = hashlib.sha256(host_key.encode()).digest()
    if plain[:32] != expected_tag:
        raise ValueError(f"host tag mismatch for {host_key}")
    return plain[32:].decode("utf-8")


def main() -> int:
    key = fetch_key()
    print(f"[key] PBKDF2 derived, hex={key.hex()}")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        shutil.copy2(DB_PATH, tmp.name)
        tmp_path = Path(tmp.name)
    try:
        conn = sqlite3.connect(tmp_path)
        cur = conn.cursor()
        cur.execute(
            "SELECT host_key, name, encrypted_value FROM cookies "
            "WHERE length(encrypted_value) > 0 AND host_key LIKE '%bilibili%' "
            "ORDER BY host_key, name"
        )
        rows = cur.fetchall()

        ok = 0
        fail = 0
        for host, name, blob in rows:
            try:
                value = decrypt_value(key, host, blob)
                display = value if len(value) <= 70 else value[:67] + "..."
                print(f"  [OK ] {host:25s} {name:25s} = {display}")
                ok += 1
            except Exception as e:
                print(f"  [ERR] {host:25s} {name:25s}  {type(e).__name__}: {e}")
                fail += 1
        print(f"\n[sum] ok={ok}  fail={fail}")
        return 0 if fail == 0 else 1
    finally:
        tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
