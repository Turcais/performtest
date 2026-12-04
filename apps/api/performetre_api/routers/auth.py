"""/api/v1/auth — giriş, çıkış, profil, parola, oturumlar."""
from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import delete, func, select

from .. import audit
from ..auth import (
    DB,
    CurrentPrincipal,
    check_origin,
    clear_session_cookies,
    create_session,
    memberships_of,
    set_session_cookies,
    utcnow,
)
from ..config import get_settings
from ..errors import ApiError, not_found
from ..models import AuthSession, LoginAttempt, User
from ..schemas import LoginIn, LoginOut, MeOut, MeUpdateIn, MembershipOut, PasswordChangeIn, SessionOut
from ..security.passwords import hash_password, needs_rehash, password_problems, verify_password
from ..security.tokens import hash_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def me_out(db, user: User) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_superadmin=user.is_superadmin,
        preferred_locale=user.preferred_locale,  # type: ignore[arg-type]
        must_change_password=user.must_change_password,
        memberships=[MembershipOut.model_validate(m) for m in memberships_of(db, user.id)],
    )


def _recent_failures(db, *, email: str | None = None, ip: str | None = None) -> int:
    settings = get_settings()
    since = utcnow() - timedelta(minutes=settings.login_window_minutes)
    q = select(func.count()).select_from(LoginAttempt).where(LoginAttempt.succeeded.is_(False), LoginAttempt.created_at >= since)
    q = q.where(LoginAttempt.email == email) if email is not None else q.where(LoginAttempt.ip == ip)
    return db.scalar(q) or 0


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, response: Response, db: DB) -> LoginOut:
    # Giriş CSRF'ine karşı: başka bir siteden gelen form/fetch kurbanı saldırganın hesabına sokamaz,
    # parola denemesi de yabancı kökenden yapılamaz.
    check_origin(request)
    settings = get_settings()
    ip = request.state.client_ip
    locked_error = ApiError(
        429, "auth.locked", "Too many failed attempts",
        {"retry_after_minutes": settings.login_window_minutes},
        headers={"Retry-After": str(settings.login_window_minutes * 60)},
    )
    # Sınır hem hesap hem IP başına: dağıtık parola denemesi de yavaşlar.
    if _recent_failures(db, email=body.email) >= settings.login_max_failures_per_account or (
        ip and _recent_failures(db, ip=ip) >= settings.login_max_failures_per_ip
    ):
        audit.record_independent(request, "auth.login", outcome="denied", actor_email=body.email, details={"reason": "locked"})
        raise locked_error

    user = db.scalars(select(User).where(User.email == body.email)).one_or_none()
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        db.add(LoginAttempt(email=body.email, ip=ip, succeeded=False))
        audit.record(db, request, "auth.login", outcome="failure", actor_id=user.id if user else None,
                     actor_email=body.email, details={"reason": "inactive" if ok and user else "bad_credentials"})
        db.commit()
        # Aynı yanıt: hesabın varlığı, pasifliği ya da parolanın yanlışlığı ayırt edilemez.
        raise ApiError(401, "auth.invalid_credentials", "Invalid email or password")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.last_login_at = utcnow()
    db.add(LoginAttempt(email=body.email, ip=ip, succeeded=True))
    token = create_session(db, request, user, body.client)
    audit.record(db, request, "auth.login", actor_id=user.id, actor_email=user.email, details={"client": body.client})
    db.commit()

    session = db.scalars(select(AuthSession).where(AuthSession.token_hash == hash_token(token))).one()
    if body.client == "web":
        set_session_cookies(response, token, session.expires_at)
    return LoginOut(user=me_out(db, user), token=token if body.client == "mobile" else None, expires_at=session.expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, principal: CurrentPrincipal, db: DB) -> Response:
    db.execute(delete(AuthSession).where(AuthSession.id == principal.session.id))
    audit.record(db, request, "auth.logout", actor_id=principal.id, actor_email=principal.user.email)
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    clear_session_cookies(response)
    return response


@router.get("/me", response_model=MeOut)
def get_me(principal: CurrentPrincipal, db: DB) -> MeOut:
    return me_out(db, principal.user)


@router.patch("/me", response_model=MeOut)
def update_me(body: MeUpdateIn, request: Request, principal: CurrentPrincipal, db: DB) -> MeOut:
    user = db.get(User, principal.id)
    assert user is not None
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v)
    audit.record(db, request, "auth.profile_update", actor_id=user.id, actor_email=user.email, details={"fields": sorted(changes)})
    db.commit()
    return me_out(db, user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChangeIn, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    user = db.get(User, principal.id)
    assert user is not None
    if not verify_password(body.current_password, user.password_hash):
        audit.record_independent(request, "auth.password_change", outcome="failure", actor_id=user.id,
                                 actor_email=user.email, details={"reason": "bad_current"})
        raise ApiError(400, "auth.current_password_wrong", "Current password is incorrect")
    if body.new_password == body.current_password:
        raise ApiError(422, "common.validation", "Validation failed", {"fields": [{"field": "new_password", "type": "password.same_as_old"}]})
    problems = password_problems(body.new_password, email=user.email, full_name=user.full_name)
    if problems:
        raise ApiError(422, "common.validation", "Validation failed",
                       {"fields": [{"field": "new_password", "type": p} for p in problems]})
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False
    # Parola değişince bu oturum dışındaki bütün oturumlar kapanır.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.id != principal.session.id))
    audit.record(db, request, "auth.password_change", actor_id=user.id, actor_email=user.email)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(principal: CurrentPrincipal, db: DB) -> list[SessionOut]:
    rows = db.scalars(
        select(AuthSession).where(AuthSession.user_id == principal.id).order_by(AuthSession.last_seen_at.desc())
    )
    return [
        SessionOut(
            id=s.id, client=s.client, created_at=s.created_at, last_seen_at=s.last_seen_at,
            expires_at=s.expires_at, ip=str(s.ip) if s.ip else None, user_agent=s.user_agent,
            current=s.id == principal.session.id,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(session_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    # Yalnız kendi oturumu: başkasının oturum kimliği "bulunamadı" döner (varlık sızdırılmaz).
    result = db.execute(delete(AuthSession).where(AuthSession.id == session_id, AuthSession.user_id == principal.id))
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise not_found()
    audit.record(db, request, "auth.session_revoke", actor_id=principal.id, actor_email=principal.user.email,
                 target_type="session", target_id=str(session_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
