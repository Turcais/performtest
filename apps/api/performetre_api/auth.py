"""
Kimlik doğrulama (AuthN) ve yetkilendirme (AuthZ) bağımlılıkları.

AuthN: oturum token'ı web'de `HttpOnly` çerezden, mobilde `Authorization: Bearer`
başlığından gelir. Token veritabanındaki SHA-256 özetiyle eşleşmeli, kayan ve
mutlak süresi dolmamış, kullanıcı etkin olmalı.

AuthZ: kapalı varsayılan. Genel yetki `is_superadmin`; kulüp yetkisi üyelik
tablosundan okunur — kulüp kimliği istek gövdesine değil, üyeliğe dayanır.
Her ret denetim kaydına yazılır.
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import audit
from .config import Settings, get_settings
from .db import RlsContext, get_db, set_rls_context
from .errors import ApiError, forbidden, unauthorized
from .models import AuthSession, ClubRole, Membership, User
from .security.tokens import constant_time_equals, csrf_token_for, hash_token, new_session_token

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
TOUCH_INTERVAL = timedelta(minutes=5)

# Rol hiyerarşisi: üstteki rol alttakinin her şeyini yapabilir.
ROLE_RANK: dict[str, int] = {ClubRole.PARENT.value: 1, ClubRole.COACH.value: 2, ClubRole.CLUB_ADMIN.value: 3}

# Geçici parola ile girenin yalnız erişebileceği yollar.
_PASSWORD_CHANGE_ALLOWED = ("/api/v1/auth/me", "/api/v1/auth/password", "/api/v1/auth/logout")
# İki adımlı doğrulamayı henüz kurmamış sistem yöneticisinin erişebileceği yollar.
_MFA_SETUP_ALLOWED = (*_PASSWORD_CHANGE_ALLOWED, "/api/v1/auth/mfa/setup", "/api/v1/auth/mfa/confirm")

IMPERSONATION_STOP = "/api/v1/auth/impersonation/stop"
_IMPERSONATION_WRITES = ("/api/v1/auth/logout", IMPERSONATION_STOP)


def mfa_setup_required(user: User) -> bool:
    return user.is_superadmin and user.totp_enabled_at is None and get_settings().superadmin_mfa_required


def session_cookie_name(settings: Settings) -> str:
    # __Host- öneki: yalnız HTTPS, Path=/, Domain yok → alt alan adı çerez enjekte edemez.
    return "__Host-pf_session" if settings.cookie_secure and not settings.cookie_domain else "pf_session"


def csrf_cookie_name(settings: Settings) -> str:
    return "__Host-pf_csrf" if settings.cookie_secure and not settings.cookie_domain else "pf_csrf"


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class Principal:
    user: User
    session: AuthSession
    via: Literal["cookie", "bearer"]
    roles: dict[uuid.UUID, str] = field(default_factory=dict)  # club_id → rol
    # Doluysa: sistem yöneticisi `user`'ın gözünden bakıyor (salt okunur, süreli).
    impersonator: User | None = None

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def is_superadmin(self) -> bool:
        return self.user.is_superadmin

    def club_role(self, club_id: uuid.UUID) -> str | None:
        return self.roles.get(club_id)

    def has_club_role(self, club_id: uuid.UUID, minimum: ClubRole) -> bool:
        if self.is_superadmin:
            return True
        role = self.roles.get(club_id)
        return role is not None and ROLE_RANK[role] >= ROLE_RANK[minimum.value]

    def rls_context(self) -> RlsContext:
        """Veritabanı satır süzgecinin göreceği kimlik (bkz. göç 0002)."""
        staff = frozenset(c for c, r in self.roles.items() if ROLE_RANK[r] >= ROLE_RANK[ClubRole.COACH.value])
        parent = frozenset(c for c, r in self.roles.items() if r == ClubRole.PARENT.value)
        return RlsContext(user_id=self.id, staff_club_ids=staff, parent_club_ids=parent,
                          superadmin=self.is_superadmin, read_only=self.impersonator is not None)


# ── Oturum oluşturma / sonlandırma ─────────────────────────────────────────


def create_session(db: Session, request: Request, user: User, client: Literal["web", "mobile"]) -> str:
    settings = get_settings()
    token = new_session_token()
    lifetime = (
        timedelta(hours=settings.superadmin_session_absolute_hours)
        if user.is_superadmin
        else timedelta(days=settings.session_absolute_days)
    )
    now = utcnow()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(token),
            client=client,
            last_seen_at=now,
            expires_at=now + lifetime,
            ip=request.state.client_ip,
            user_agent=request.state.user_agent,
        )
    )
    return token


def set_session_cookies(response: Response, token: str, expires_at: datetime) -> None:
    settings = get_settings()
    common = {
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
        "domain": settings.cookie_domain,
        "expires": expires_at.astimezone(UTC),
    }
    response.set_cookie(session_cookie_name(settings), token, httponly=True, **common)  # type: ignore[arg-type]
    # CSRF token'ı JavaScript okuyup X-CSRF-Token başlığında geri gönderir.
    response.set_cookie(csrf_cookie_name(settings), csrf_token_for(token, settings.secret_key), httponly=False, **common)  # type: ignore[arg-type]


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (session_cookie_name(settings), csrf_cookie_name(settings)):
        response.delete_cookie(name, path="/", domain=settings.cookie_domain, secure=settings.cookie_secure, samesite="lax")


# ── Oturum çözümleme ───────────────────────────────────────────────────────


def _extract_token(request: Request) -> tuple[str | None, Literal["cookie", "bearer"]]:
    auth = request.headers.get("authorization", "")
    if auth[:7].lower() == "bearer ":
        return auth[7:].strip() or None, "bearer"
    return request.cookies.get(session_cookie_name(get_settings())), "cookie"


def check_origin(request: Request) -> None:
    """Tarayıcıdan gelen durum değiştiren isteklerde Origin izinli olmalı (CSRF'e ek savunma).

    Origin yoksa (mobil uygulama, sunucudan sunucuya) geçer; tarayıcılar çapraz kökenli POST'ta her zaman gönderir.
    """
    origin = request.headers.get("origin")
    if origin is None:
        return
    settings = get_settings()
    own = f"{request.url.scheme}://{request.url.netloc}"
    if origin.rstrip("/") not in settings.cors_origins and origin.rstrip("/") != own:
        raise forbidden("auth.origin_rejected")


def _load_principal(request: Request, db: Session) -> Principal | None:
    token, via = _extract_token(request)
    if not token or len(token) > 200:
        return None
    settings = get_settings()
    session = db.scalars(
        select(AuthSession)
        .where(AuthSession.token_hash == hash_token(token))
        .options(selectinload(AuthSession.user).selectinload(User.memberships).selectinload(Membership.club),
                 selectinload(AuthSession.impersonated_user).selectinload(User.memberships).selectinload(Membership.club))
    ).one_or_none()
    if session is None:
        return None
    now = utcnow()
    idle_minutes = settings.mobile_session_idle_minutes if session.client == "mobile" else settings.session_idle_minutes
    idle_limit = session.last_seen_at + timedelta(minutes=idle_minutes)
    if session.expires_at <= now or idle_limit <= now or not session.user.is_active:
        db.delete(session)
        db.commit()
        return None

    if via == "cookie" and request.method not in SAFE_METHODS:
        check_origin(request)
        sent = request.headers.get("x-csrf-token", "")
        if not sent or not constant_time_equals(sent, csrf_token_for(token, settings.secret_key)):
            raise forbidden("auth.csrf_failed")

    if now - session.last_seen_at >= TOUCH_INTERVAL:
        session.last_seen_at = now
        db.commit()

    user, impersonator = session.user, None
    target = session.impersonated_user
    if target is not None:
        if (session.impersonation_expires_at <= now or not session.user.is_superadmin or not target.is_active
                or target.is_superadmin):
            if request.url.path != IMPERSONATION_STOP:
                end_impersonation(session)
                db.commit()
                # Bu istek yönetici yetkisiyle SÜRMEZ: ekran hâlâ öbür kullanıcınınkidir; web sayfayı yeniler.
                raise ApiError(409, "auth.impersonation_ended", "Impersonation has ended")
        user, impersonator = target, session.user

    # Arşivlenmiş kulübün üyeliği yetki vermez (eski uygulamada da arşivli kulübe geçilemiyordu).
    roles = {m.club_id: m.role for m in user.memberships if m.club.archived_at is None}
    return Principal(user=user, session=session, via=via, roles=roles, impersonator=impersonator)


def end_impersonation(session: AuthSession) -> None:
    session.impersonated_user_id = session.impersonation_expires_at = session.impersonation_reason = None


def optional_principal(request: Request, db: Annotated[Session, Depends(get_db)]) -> Principal | None:
    return _load_principal(request, db)


def current_principal(request: Request, db: Annotated[Session, Depends(get_db)]) -> Principal:
    principal = _load_principal(request, db)
    if principal is None:
        raise unauthorized()
    request.state.principal = principal
    if principal.impersonator is not None:
        # Hesap işlemleri (parola, doğrulama, profil, oturumlar) hiç denenmez; geri kalan yazmaları veritabanı reddeder.
        if request.method not in SAFE_METHODS and request.url.path.startswith("/api/v1/auth/"):
            if request.url.path not in _IMPERSONATION_WRITES:
                raise forbidden("auth.impersonation_read_only")
            return principal
        set_rls_context(db, principal.rls_context())
        return principal
    if principal.user.must_change_password and request.url.path not in _PASSWORD_CHANGE_ALLOWED:
        raise forbidden("auth.password_change_required")
    if mfa_setup_required(principal.user) and request.url.path not in _MFA_SETUP_ALLOWED:
        raise forbidden("auth.mfa_setup_required")
    # Veritabanı da aynı kimlikle süzer (RLS): uygulama katmanında unutulan bir kulüp süzgeci veri sızdırmaz.
    set_rls_context(db, principal.rls_context())
    return principal


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]
DB = Annotated[Session, Depends(get_db)]


def deny(request: Request, principal: Principal, reason: str, club_id: uuid.UUID | None = None) -> ApiError:
    audit.record_independent(
        request,
        "auth.denied",
        outcome="denied",
        actor_id=principal.id,
        actor_email=principal.user.email,
        club_id=club_id,
        details={"path": request.url.path, "method": request.method, "reason": reason},
    )
    return forbidden()


def require_superadmin(request: Request, principal: CurrentPrincipal) -> Principal:
    if not principal.is_superadmin:
        raise deny(request, principal, "superadmin_required")
    return principal


SuperAdmin = Annotated[Principal, Depends(require_superadmin)]


def require_club_role(minimum: ClubRole) -> Callable[..., Principal]:
    """Yol parametresindeki `club_id` için en az `minimum` rolü ister."""

    def dependency(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal) -> Principal:
        if not principal.has_club_role(club_id, minimum):
            raise deny(request, principal, f"club_role_required:{minimum.value}", club_id)
        return principal

    return dependency


def memberships_of(db: Session, user_id: uuid.UUID) -> list[Membership]:
    return list(
        db.scalars(select(Membership).where(Membership.user_id == user_id).options(selectinload(Membership.club)))
    )
