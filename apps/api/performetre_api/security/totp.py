"""
İki adımlı doğrulama (TOTP, RFC 6238: SHA-1, 30 sn, 6 hane) ve kurtarma kodları.

- Anahtar veritabanında AES-256-GCM ile şifrelidir; şifreleme anahtarı `PERFORMETRE_SECRET_KEY`'den HKDF ile
  türetilir (kullanıcı kimliği ek doğrulama verisidir: şifreli değer başka hesaba taşınamaz). SECRET_KEY
  değişirse kayıtlı anahtarlar çözülemez; hesaplar `cli reset-mfa` ile sıfırlanır.
- Kurtarma kodları 80 bit rastgeledir; yalnız SHA-256 özetleri saklanır, her biri bir kez kullanılır.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from urllib.parse import quote

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1  # saat kayması: bir önceki ve bir sonraki adım da kabul edilir
RECOVERY_CODE_COUNT = 10


def new_secret() -> bytes:
    return secrets.token_bytes(20)


def secret_b32(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def otpauth_uri(secret: bytes, email: str, issuer: str) -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret_b32(secret)}"
            f"&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}")


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP_SECONDS)


def code_at(secret: bytes, step: int) -> str:
    mac = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def matching_step(secret: bytes, code: str, *, after: int | None = None, now: float | None = None) -> int | None:
    """Kodun ait olduğu zaman adımı; geçersizse ya da daha önce kullanılmış bir adımsa (`after`) None."""
    step = current_step(now)
    found = None
    for s in range(step - WINDOW, step + WINDOW + 1):
        if hmac.compare_digest(code_at(secret, s), code) and (after is None or s > after):
            found = s
    return found


# ── Anahtarın saklanması ───────────────────────────────────────────────────


def _key(secret_key: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"performetre:totp:v1").derive(secret_key.encode())


def encrypt_secret(secret: bytes, user_id: uuid.UUID, secret_key: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_key(secret_key)).encrypt(nonce, secret, user_id.bytes)


def decrypt_secret(blob: bytes, user_id: uuid.UUID, secret_key: str) -> bytes | None:
    try:
        return AESGCM(_key(secret_key)).decrypt(blob[:12], blob[12:], user_id.bytes)
    except (InvalidTag, ValueError):
        return None


# ── Kurtarma kodları ───────────────────────────────────────────────────────


def new_recovery_codes() -> list[str]:
    """XXXX-XXXX-XXXX-XXXX (base32: 0/O ve 1/I karışmaz)."""
    out = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
        out.append("-".join(raw[i:i + 4] for i in range(0, 16, 4)))
    return out


def normalize_code(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


def hash_recovery_code(code: str) -> bytes:
    return hashlib.sha256(normalize_code(code).encode("ascii", "ignore")).digest()
