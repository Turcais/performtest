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
    Principal,
    check_origin,
    clear_session_cookies,
    create_session,
    end_impersonation,
    memberships_of,
    mfa_setup_required,
    set_session_cookies,
    utcnow,
)
from ..config import get_settings
from ..errors import ApiError, not_found
from ..models import AuthSession, LoginAttempt, User
from ..mfa import disable_mfa, issue_recovery_codes, verify_second_factor
from ..schemas import (
    FeaturesOut,
    ImpersonationOut,
    LoginIn,
    LoginOut,
    MembershipOut,
    MeOut,
    MeUpdateIn,
    MfaConfirmIn,
    MfaReauthIn,
    MfaSetupIn,
    MfaSetupOut,
    PasswordChangeIn,
    RecoveryCodesOut,
    SessionOut,
)
from ..settings_service import FeatureSettings, load as load_setting
from ..security import totp
from ..security.passwords import hash_password, needs_rehash, password_problems, verify_password
from ..security.tokens import hash_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

ATTEMPT_KEEP_DAYS = 30


def me_out(db, user: User) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_superadmin=user.is_superadmin,
        preferred_locale=user.preferred_locale,  # type: ignore[arg-type]
        must_change_password=user.must_change_password,
        mfa_enabled=user.totp_enabled_at is not None,
        mfa_setup_required=mfa_setup_required(user),
        memberships=[MembershipOut.model_validate(m) for m in memberships_of(db, user.id)],
        features=FeaturesOut(**load_setting(db, FeatureSettings).model_dump()),
    )


def principal_me(db, principal: Principal) -> MeOut:
    out = me_out(db, principal.user)
    if principal.impersonator is not None:
        assert principal.session.impersonation_expires_at is not None
        # Hesap kapıları (geçici parola, doğrulama kurulumu) hesabın sahibini ilgilendirir; bakışı engellemez.
        out.must_change_password = out.mfa_setup_required = False
        out.impersonation = ImpersonationOut(admin_name=principal.impersonator.full_name,
                                             expires_at=principal.session.impersonation_expires_at)
    return out


def _serialize_attempts(db, email: str) -> None:
    """
    Aynı hesaba eşzamanlı denemeleri sıraya koyar (işlem sonuna kadar): yoksa paralel istekler, hiçbiri henüz
    kaydedilmemişken sayılır ve kilit aşılırdı.
    """
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended("login:" + email, 0))))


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
    _serialize_attempts(db, body.email)
    # Sınır hem hesap hem IP başına: dağıtık parola denemesi de yavaşlar.
    if _recent_failures(db, email=body.email) >= settings.login_max_failures_per_account or (
        ip and _recent_failures(db, ip=ip) >= settings.login_max_failures_per_ip
    ):
        db.rollback()  # kilidi ve bağlantıyı bırak: aşağıdaki kayıt ayrı bağlantı açar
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

    second = "none"
    if user.totp_enabled_at is not None:
        if body.mfa_code is None:
            # Parola doğru, ikinci adım eksik: deneme sayılmaz, oturum açılmaz.
            raise ApiError(401, "auth.mfa_required", "Two-factor code required")
        method = verify_second_factor(db, user, body.mfa_code)
        if method is None:
            # Yanlış kod da parola gibi hesap ve IP sınırına sayılır (kod denemesi 5'te kilitlenir).
            db.add(LoginAttempt(email=body.email, ip=ip, succeeded=False))
            audit.record(db, request, "auth.login", outcome="failure", actor_id=user.id, actor_email=user.email,
                         details={"reason": "bad_mfa_code"})
            db.commit()
            raise ApiError(401, "auth.mfa_invalid", "Invalid two-factor code")
        second = method

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.last_login_at = utcnow()
    db.add(LoginAttempt(email=body.email, ip=ip, succeeded=True))
    # Kilit için gereği kalmamış denemeler (e-posta ve IP içerir) ve süresi dolmuş oturumlar birikmesin.
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < utcnow() - timedelta(days=ATTEMPT_KEEP_DAYS)))
    db.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    token = create_session(db, request, user, body.client)
    audit.record(db, request, "auth.login", actor_id=user.id, actor_email=user.email, details={"client": body.client, "mfa": second})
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
    return principal_me(db, principal)


@router.post("/impersonation/stop", status_code=status.HTTP_204_NO_CONTENT)
def stop_impersonation(request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    """Yönetici kendi hesabına döner. Bürünme yoksa (süresi dolmuşsa) bir şey yapmaz."""
    session = principal.session
    if session.impersonated_user_id is not None:
        target = session.impersonated_user_id
        end_impersonation(session)
        audit.record(db, request, "admin.impersonate_stop", actor_id=session.user_id, actor_email=session.user.email,
                     target_type="user", target_id=str(target))
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    user = _reauth(db, request, principal, body.current_password, "auth.password_change")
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


# ── İki adımlı doğrulama ───────────────────────────────────────────────────


def _reauth(db, request: Request, principal: CurrentPrincipal, password: str, action: str) -> User:
    """Güvenlik ayarı değişmeden önce parola yeniden istenir (açık kalmış oturum tek başına yetmez)."""
    user = db.get(User, principal.id)
    assert user is not None
    _serialize_attempts(db, user.email)
    if _recent_failures(db, email=user.email) >= get_settings().login_max_failures_per_account:
        raise ApiError(429, "auth.locked", "Too many failed attempts",
                       {"retry_after_minutes": get_settings().login_window_minutes})
    if not verify_password(password, user.password_hash):
        _reauth_failed(db, request, user, action, "bad_password")
        raise ApiError(400, "auth.current_password_wrong", "Current password is incorrect")
    return user


def _reauth_failed(db, request: Request, user: User, action: str, reason: str) -> None:
    db.add(LoginAttempt(email=user.email, ip=request.state.client_ip, succeeded=False))
    audit.record(db, request, action, outcome="failure", actor_id=user.id, actor_email=user.email,
                 details={"reason": reason})
    db.commit()


@router.post("/mfa/setup", response_model=MfaSetupOut)
def mfa_setup(body: MfaSetupIn, request: Request, principal: CurrentPrincipal, db: DB) -> MfaSetupOut:
    """Yeni anahtar üretir; `confirm` ile doğrulanana kadar etkin değildir."""
    user = _reauth(db, request, principal, body.password, "auth.mfa_setup")
    if user.totp_enabled_at is not None:
        raise ApiError(409, "auth.mfa_already_enabled", "Two-factor authentication is already enabled")
    settings = get_settings()
    secret = totp.new_secret()
    user.totp_secret = totp.encrypt_secret(secret, user.id, settings.secret_key)
    user.totp_last_step = None
    db.commit()
    return MfaSetupOut(secret=totp.secret_b32(secret), otpauth_uri=totp.otpauth_uri(secret, user.email, settings.app_name))


@router.post("/mfa/confirm", response_model=RecoveryCodesOut)
def mfa_confirm(body: MfaConfirmIn, request: Request, principal: CurrentPrincipal, db: DB) -> RecoveryCodesOut:
    user = db.get(User, principal.id)
    assert user is not None
    if user.totp_enabled_at is not None:
        raise ApiError(409, "auth.mfa_already_enabled", "Two-factor authentication is already enabled")
    if user.totp_secret is None:
        raise ApiError(409, "auth.mfa_not_started", "Start the setup first")
    # Kurulum bitmeden kurtarma kodu yoktur: yalnız uygulamadaki kod geçerlidir.
    if verify_second_factor(db, user, body.code) is None:
        raise ApiError(400, "auth.mfa_invalid", "Invalid two-factor code")
    user.totp_enabled_at = utcnow()
    codes = issue_recovery_codes(db, user)
    # İkinci adım olmadan açılmış öbür oturumlar kapanır.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.id != principal.session.id))
    audit.record(db, request, "auth.mfa_enable", actor_id=user.id, actor_email=user.email)
    db.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/mfa/recovery-codes", response_model=RecoveryCodesOut)
def mfa_recovery_codes(body: MfaReauthIn, request: Request, principal: CurrentPrincipal, db: DB) -> RecoveryCodesOut:
    """Yeni kurtarma kodları; eskileri geçersiz olur."""
    user = _mfa_reauth(db, request, principal, body, "auth.mfa_recovery_codes")
    codes = issue_recovery_codes(db, user)
    audit.record(db, request, "auth.mfa_recovery_codes", actor_id=user.id, actor_email=user.email)
    db.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
def mfa_disable(body: MfaReauthIn, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    if principal.is_superadmin and get_settings().superadmin_mfa_required:
        raise ApiError(409, "auth.mfa_mandatory", "Two-factor authentication is mandatory for system administrators")
    user = _mfa_reauth(db, request, principal, body, "auth.mfa_disable")
    disable_mfa(db, user)
    audit.record(db, request, "auth.mfa_disable", actor_id=user.id, actor_email=user.email)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _mfa_reauth(db, request: Request, principal: CurrentPrincipal, body: MfaReauthIn, action: str) -> User:
    user = _reauth(db, request, principal, body.password, action)
    if user.totp_enabled_at is None:
        raise ApiError(409, "auth.mfa_not_enabled", "Two-factor authentication is not enabled")
    if verify_second_factor(db, user, body.code) is None:
        _reauth_failed(db, request, user, action, "bad_mfa_code")
        raise ApiError(400, "auth.mfa_invalid", "Invalid two-factor code")
    return user


def reauth(db, request: Request, principal: CurrentPrincipal, password: str, code: str | None, action: str) -> User:
    """Hassas iş öncesi parola + (açıksa) ikinci adım; başarısız denemeler hesap kilidine sayılır."""
    user = _reauth(db, request, principal, password, action)
    if user.totp_enabled_at is not None and (code is None or verify_second_factor(db, user, code) is None):
        if code is None:
            raise ApiError(400, "auth.mfa_required", "Two-factor code required")
        _reauth_failed(db, request, user, action, "bad_mfa_code")
        raise ApiError(400, "auth.mfa_invalid", "Invalid two-factor code")
    return user


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(principal: CurrentPrincipal, db: DB) -> list[SessionOut]:
    if principal.impersonator is not None:  # kişinin cihazları ve IP adresleri yöneticiye gösterilmez
        return []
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
