"""Opak oturum token'ları ve CSRF token'ları."""
from __future__ import annotations

import hashlib
import hmac
import secrets

TOKEN_BYTES = 32  # 256 bit


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def csrf_token_for(session_token: str, secret_key: str) -> str:
    """
    CSRF token'ı oturuma bağlı ve durumsuzdur: HMAC(secret, oturum token'ı).
    Saldırgan oturum çerezini okuyamadığı için CSRF token'ını üretemez.
    """
    mac = hmac.new(secret_key.encode("utf-8"), b"csrf:" + session_token.encode("utf-8"), hashlib.sha256)
    return mac.hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
