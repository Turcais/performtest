"""Veritabanında saklanan sırlar (ör. SMTP parolası): AES-256-GCM, anahtar PERFORMETRE_SECRET_KEY'den amaca özel türetilir."""
from __future__ import annotations

import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def _key(secret_key: str, purpose: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=f"performetre:{purpose}:v1".encode()).derive(secret_key.encode())


def seal(value: str, purpose: str, secret_key: str) -> str:
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(_key(secret_key, purpose)).encrypt(nonce, value.encode(), None)).decode("ascii")


def unseal(blob: str, purpose: str, secret_key: str) -> str | None:
    """None: anahtar değişmiş ya da veri bozuk."""
    try:
        raw = base64.b64decode(blob, validate=True)
        return AESGCM(_key(secret_key, purpose)).decrypt(raw[:12], raw[12:], None).decode()
    except (InvalidTag, ValueError):
        return None
