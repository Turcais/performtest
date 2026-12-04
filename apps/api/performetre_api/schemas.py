"""İstek/yanıt şemaları. İstek şemaları `extra="forbid"`: beklenmeyen alan (ör. `is_superadmin`) reddedilir — toplu atama engeli."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Locale = Literal["tr", "en", "de", "fr", "es", "ru", "ar"]
Role = Literal["club_admin", "coach", "parent"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── Kimlik doğrulama ───────────────────────────────────────────────────────


class LoginIn(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    client: Literal["web", "mobile"] = "web"

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ClubRef(OutModel):
    id: uuid.UUID
    code: str
    name: str


class MembershipOut(OutModel):
    club: ClubRef
    role: Role


class MeOut(OutModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_superadmin: bool
    preferred_locale: Locale
    must_change_password: bool
    memberships: list[MembershipOut]


class LoginOut(BaseModel):
    user: MeOut
    # Yalnız client="mobile" için dolu; web'de token yalnız HttpOnly çerezde.
    token: str | None = None
    expires_at: datetime


class MeUpdateIn(StrictModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    preferred_locale: Locale | None = None


class PasswordChangeIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class SessionOut(OutModel):
    id: uuid.UUID
    client: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    ip: str | None
    user_agent: str
    current: bool = False


# ── Yönetim: kullanıcılar ──────────────────────────────────────────────────


class MembershipIn(StrictModel):
    club_id: uuid.UUID
    role: Role


class AdminUserOut(OutModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_superadmin: bool
    is_active: bool
    preferred_locale: Locale
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None
    memberships: list[MembershipOut]


class UserListOut(BaseModel):
    items: list[AdminUserOut]
    total: int


class UserCreateIn(StrictModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    is_superadmin: bool = False
    preferred_locale: Locale = "tr"
    memberships: list[MembershipIn] = Field(default_factory=list, max_length=50)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class UserCreatedOut(BaseModel):
    user: AdminUserOut
    # Geçici parola YALNIZ bir kez gösterilir; ilk girişte değiştirilmesi zorunludur.
    temporary_password: str


class UserUpdateIn(StrictModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None
    is_superadmin: bool | None = None
    preferred_locale: Locale | None = None


class MembershipsReplaceIn(StrictModel):
    memberships: list[MembershipIn] = Field(max_length=50)


class TemporaryPasswordOut(BaseModel):
    temporary_password: str


# ── Yönetim: kulüpler ──────────────────────────────────────────────────────


class ClubOut(OutModel):
    id: uuid.UUID
    code: str
    name: str
    city: str
    country: str
    comparison_consent: bool
    archived_at: datetime | None
    created_at: datetime
    member_count: int = 0


class ClubCreateIn(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
    city: str = Field(default="", max_length=120)
    country: str = Field(default="TR", pattern=r"^[A-Z]{2}$")
    comparison_consent: bool = False


class ClubUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    comparison_consent: bool | None = None
    archived: bool | None = None


# ── Denetim ────────────────────────────────────────────────────────────────


class AuditEventOut(OutModel):
    id: int
    occurred_at: datetime
    actor_user_id: uuid.UUID | None
    actor_email: str
    action: str
    outcome: str
    club_id: uuid.UUID | None
    target_type: str
    target_id: str
    ip: str | None
    request_id: str
    details: dict

    @field_validator("ip", mode="before")
    @classmethod
    def _ip_str(cls, v: object) -> object:
        return None if v is None else str(v)


class AuditPageOut(BaseModel):
    items: list[AuditEventOut]
    next_before_id: int | None


# ── Pano ───────────────────────────────────────────────────────────────────


class OverviewOut(BaseModel):
    clubs_active: int
    clubs_archived: int
    users_active: int
    users_inactive: int
    sessions_active: int
    failed_logins_24h: int
    denied_24h: int


class DashboardOut(BaseModel):
    user: MeOut
    overview: OverviewOut | None
    recent_activity: list[AuditEventOut]
