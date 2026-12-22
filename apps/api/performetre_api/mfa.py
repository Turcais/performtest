"""İki adımlı doğrulamanın veritabanı tarafı: kod doğrulama (tek kullanım), kurtarma kodları, kapatma."""
from __future__ import annotations

from typing import Literal

from sqlalchemy import delete, or_, update
from sqlalchemy.orm import Session

from .config import get_settings
from .models import RecoveryCode, User
from .security import totp


def verify_second_factor(db: Session, user: User, code: str) -> Literal["totp", "recovery"] | None:
    """
    Kodu doğrular ve TÜKETİR (çağıran commit eder). Aynı kodla eşzamanlı iki istekten yalnız biri geçer:
    zaman adımı koşullu UPDATE ile, kurtarma kodu DELETE ile alınır.
    """
    normalized = totp.normalize_code(code)
    if len(normalized) == totp.DIGITS and normalized.isascii() and normalized.isdigit():
        secret = totp.decrypt_secret(user.totp_secret, user.id, get_settings().secret_key) if user.totp_secret else None
        step = totp.matching_step(secret, normalized, after=user.totp_last_step) if secret else None
        if step is None:
            return None
        taken = db.execute(
            update(User).where(User.id == user.id, or_(User.totp_last_step.is_(None), User.totp_last_step < step))
            .values(totp_last_step=step)
        )
        return "totp" if taken.rowcount == 1 else None  # type: ignore[attr-defined]
    if user.totp_enabled_at is None:
        return None
    used = db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id,
                                                 RecoveryCode.code_hash == totp.hash_recovery_code(code)))
    return "recovery" if used.rowcount == 1 else None  # type: ignore[attr-defined]


def issue_recovery_codes(db: Session, user: User) -> list[str]:
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = totp.new_recovery_codes()
    db.add_all(RecoveryCode(user_id=user.id, code_hash=totp.hash_recovery_code(c)) for c in codes)
    return codes


def disable_mfa(db: Session, user: User) -> None:
    user.totp_enabled_at = None
    user.totp_secret = None
    user.totp_last_step = None
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
