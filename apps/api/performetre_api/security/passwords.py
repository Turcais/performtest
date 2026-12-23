"""Parola özetleme (argon2id) ve parola politikası."""
from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# OWASP 2025 önerisi (argon2id, m=19 MiB, t=2, p=1) üzerinde biraz daha güçlü.
_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=1)

# Her özet 64 MiB bellek ister: aynı anda en çok bu kadar hesap (giriş yağmuru sunucunun belleğini tüketemez).
_slots = threading.BoundedSemaphore(4)

MIN_LENGTH = 10
MAX_LENGTH = 256

# Zamanlama yoluyla hesap varlığını sızdırmamak için: kullanıcı yoksa da bir doğrulama yapılır.
_DUMMY_HASH = _hasher.hash("performetre-dummy-password-for-timing")


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        with _slots:
            return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@lru_cache
def _common() -> frozenset[str]:
    lines = Path(__file__).with_name("common_passwords.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(x for x in lines if x and not x.startswith("#"))


def password_problems(password: str, *, email: str = "", full_name: str = "") -> list[str]:
    """Politika ihlallerini hata KODU olarak döndürür (ön yüz çevirir)."""
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append("password.too_short")
    if len(password) > MAX_LENGTH:
        problems.append("password.too_long")
    lowered = password.lower()
    local = email.split("@", 1)[0].lower()
    if local and len(local) >= 4 and local in lowered:
        problems.append("password.contains_email")
    for part in full_name.lower().split():
        if len(part) >= 4 and part in lowered:
            problems.append("password.contains_name")
            break
    if len(set(password)) < 5:
        problems.append("password.too_simple")
    if password.strip().lower() in _common():
        problems.append("password.too_common")
    return problems
