"""
Sistem ayarları (Faz 4e): marka, e-posta (SMTP), özellik bayrakları, yedek düzeni.

Her ayar `system_settings` tablosunda bir satırdır; satır yoksa varsayılan geçerlidir. Okurken de aynı modelle
denetlenir: bozuk ya da eski biçimli satır uygulamayı düşürmez, varsayılana dönülür.
"""
from __future__ import annotations

import base64
import logging
import struct
import uuid
from typing import Any, Literal, TypeVar

from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .accents import Accent
from .auth import DB, CurrentPrincipal, utcnow
from .errors import ApiError
from .models import BrandLogo, SystemSetting

log = logging.getLogger("performetre.settings")


class _Setting(BaseModel):
    model_config = ConfigDict(extra="ignore")


class BrandSettings(_Setting):
    org_name: str = Field("", max_length=60)
    accent: Accent = "petrol"


class SmtpSettings(_Setting):
    enabled: bool = False
    host: str = ""
    port: int = 587
    security: Literal["starttls", "tls"] = "starttls"
    username: str = ""
    password_sealed: str = ""
    from_email: str = ""
    from_name: str = ""


class FeatureSettings(_Setting):
    """Kapatılabilen özellikler. Yeni özellik: buraya alan + ucuna `require_feature` + web'de `features.<ad>`."""

    club_comparison: bool = True
    parent_reports: bool = True
    server_pdf: bool = True
    athlete_import: bool = True
    camera_measurement: bool = True


class BackupSettings(_Setting):
    # Yedek hizmeti (deploy/backup/worker.sh) bu alanları doğrudan SQL ile okur: ad ve varsayılan orada da aynı.
    enabled: bool = True
    hour: int = Field(3, ge=0, le=23)
    keep_days: int = Field(14, ge=1, le=365)


KEYS: dict[type[_Setting], str] = {BrandSettings: "brand", SmtpSettings: "smtp", FeatureSettings: "features",
                                   BackupSettings: "backup"}
T = TypeVar("T", bound=_Setting)


def load(db: Session, model: type[T]) -> T:
    value = db.scalar(select(SystemSetting.value).where(SystemSetting.key == KEYS[model]))
    try:
        return model.model_validate(value or {})
    except ValidationError:
        log.exception("bozuk sistem ayarı: %s", KEYS[model])
        return model()


def store(db: Session, value: _Setting, user_id: uuid.UUID) -> None:
    """Yazar; çağıran denetim kaydını ekler ve commit eder."""
    row: dict[str, Any] = {"value": value.model_dump(mode="json"), "updated_by": user_id, "updated_at": utcnow()}
    stmt = insert(SystemSetting).values(key=KEYS[type(value)], **row)
    db.execute(stmt.on_conflict_do_update(index_elements=["key"], set_=row))


def require_feature(name: str):
    """Kapatılmış özelliğin ucu 403 verir (ekranda gizlemek yetmez)."""
    assert name in FeatureSettings.model_fields

    def dependency(_: CurrentPrincipal, db: DB) -> None:  # önce kimlik: girişsiz istek 401 alır
        ensure_feature(db, name)

    return Depends(dependency)


def ensure_feature(db: Session, name: str) -> None:
    if not getattr(load(db, FeatureSettings), name):
        raise ApiError(403, "features.disabled", "This feature is turned off", {"feature": name})


# ── Logo ───────────────────────────────────────────────────────────────────

MAX_LOGO_BYTES = 512 * 1024
MAX_LOGO_SIDE = 2000


def _png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or len(data) < 33 or b"IEND" not in data[-16:]:
        return None
    return struct.unpack(">II", data[16:24])


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if data[:3] != b"\xff\xd8\xff" or data[-2:] != b"\xff\xd9":
        return None
    i = 2
    while i + 9 < len(data) and data[i] == 0xFF:
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    return None


def checked_logo(content_base64: str) -> tuple[str, bytes]:
    """
    (içerik türü, bayt). Tür dosya adından değil içerikten anlaşılır; SVG alınmaz (betik taşıyabilir).
    """
    try:
        data = base64.b64decode(content_base64, validate=True)
    except ValueError:
        raise ApiError(422, "system.logo_invalid", "Not a valid image") from None
    if len(data) > MAX_LOGO_BYTES:
        raise ApiError(422, "system.logo_too_large", "Logo is too large")
    for content_type, size in (("image/png", _png_size(data)), ("image/jpeg", _jpeg_size(data))):
        if size is not None:
            if not all(16 <= s <= MAX_LOGO_SIDE for s in size):
                raise ApiError(422, "system.logo_dimensions", "Logo must be 16–2000 px")
            return content_type, data
    raise ApiError(422, "system.logo_invalid", "Not a valid image")


def logo_version(db: Session) -> str | None:
    sha = db.scalar(select(BrandLogo.sha256).where(BrandLogo.id == 1))
    return sha[:16] if sha else None


def logo_data_uri(db: Session) -> str | None:
    logo = db.get(BrandLogo, 1)
    return f"data:{logo.content_type};base64,{base64.b64encode(logo.data).decode('ascii')}" if logo else None

