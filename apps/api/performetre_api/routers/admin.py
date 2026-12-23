"""
/api/v1/admin — sistem yönetimi (yalnız super_admin).

Kulüp yöneticisinin kendi ekibini yönetmesi ayrı, kulüp kapsamlı uçlardadır (`routers/team.py`).
"""
from __future__ import annotations

import csv
import io
import json
import re
import secrets
import string
import unicodedata
import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session, selectinload

from .. import audit
from ..auth import DB, SuperAdmin, utcnow
from ..config import get_settings
from ..db import new_session
from ..errors import ApiError, conflict, not_found
from ..mfa import disable_mfa
from ..models import AuditEvent, AuthSession, Club, ClubRole, Guardianship, Invitation, LoginAttempt, Membership, User
from ..schemas import (
    AdminUserOut,
    AnonymizeIn,
    AuditEventOut,
    AuditPageOut,
    ClubCreateIn,
    ClubOut,
    ClubUpdateIn,
    ImpersonateIn,
    ImpersonationOut,
    MembershipIn,
    MembershipOut,
    MembershipsReplaceIn,
    OverviewOut,
    TemporaryPasswordOut,
    UserCreatedOut,
    UserCreateIn,
    UserListOut,
    UserUpdateIn,
)
from ..security.passwords import hash_password

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_ALPHABET = string.ascii_letters + string.digits
_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def temporary_password() -> str:
    """16 karakter, okunması kolay gruplar: Abcd-Efgh-Ijkl-Mnop (~95 bit)."""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(4))


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.translate(_TR_MAP)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:64] or "kulup"


def _user_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id, email=user.email, full_name=user.full_name, is_superadmin=user.is_superadmin,
        is_active=user.is_active, preferred_locale=user.preferred_locale,  # type: ignore[arg-type]
        must_change_password=user.must_change_password, mfa_enabled=user.totp_enabled_at is not None, anonymized_at=user.anonymized_at, created_at=user.created_at,
        last_login_at=user.last_login_at,
        memberships=[MembershipOut.model_validate(m) for m in sorted(user.memberships, key=lambda m: m.club.name)],
    )


def _get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.scalars(
        select(User).where(User.id == user_id).options(selectinload(User.memberships).selectinload(Membership.club))
    ).one_or_none()
    if user is None:
        raise not_found("admin.user_not_found")
    return user


def _editable_user(db: Session, user_id: uuid.UUID) -> User:
    user = _get_user(db, user_id)
    if user.anonymized_at is not None:
        raise conflict("admin.user_anonymized")
    return user


def _active_superadmins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.is_superadmin, User.is_active)) or 0


def _revoke_invitations_by(db: Session, user: User, keep_clubs: Sequence[uuid.UUID] = ()) -> None:
    """Yetkisi biten kişinin bekleyen davetleri düşer: elinde geçerli bir davet bağlantısı kalmasın."""
    db.execute(update(Invitation).where(Invitation.created_by == user.id, Invitation.club_id.not_in(keep_clubs),
                                        Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


def _apply_memberships(db: Session, user: User, items: list[MembershipIn]) -> None:
    club_ids = [m.club_id for m in items]
    if len(set(club_ids)) != len(club_ids):
        raise ApiError(422, "admin.duplicate_membership", "Duplicate club in memberships")
    if club_ids:
        found = set(db.scalars(select(Club.id).where(Club.id.in_(club_ids), Club.archived_at.is_(None))))
        missing = [str(c) for c in club_ids if c not in found]
        if missing:
            raise ApiError(422, "admin.club_not_found", "Unknown or archived club", {"club_ids": missing})
    # Artık veli olmadığı kulüplerdeki sporcu bağları da kalkar (yeniden veli olunca eski bağ canlanmasın).
    parent_of = [m.club_id for m in items if m.role == ClubRole.PARENT.value]
    db.execute(delete(Guardianship).where(Guardianship.user_id == user.id, Guardianship.club_id.not_in(parent_of)))
    if not user.is_superadmin:
        admin_of = [m.club_id for m in items if m.role == ClubRole.CLUB_ADMIN.value]
        _revoke_invitations_by(db, user, keep_clubs=admin_of)
    db.execute(delete(Membership).where(Membership.user_id == user.id))
    db.flush()
    for m in items:
        db.add(Membership(user_id=user.id, club_id=m.club_id, role=m.role))
    db.flush()
    db.expire(user, ["memberships"])


# ── Genel bakış ────────────────────────────────────────────────────────────


def overview(db: Session) -> OverviewOut:
    since = utcnow() - timedelta(hours=24)
    count = lambda q: db.scalar(q) or 0  # noqa: E731
    return OverviewOut(
        clubs_active=count(select(func.count()).select_from(Club).where(Club.archived_at.is_(None))),
        clubs_archived=count(select(func.count()).select_from(Club).where(Club.archived_at.is_not(None))),
        users_active=count(select(func.count()).select_from(User).where(User.is_active)),
        users_inactive=count(select(func.count()).select_from(User).where(User.is_active.is_(False))),
        sessions_active=count(select(func.count()).select_from(AuthSession).where(AuthSession.expires_at > utcnow())),
        # Kaynak denetim kaydı (değiştirilemez); login_attempts kısa ömürlü kilit sayacıdır.
        failed_logins_24h=count(
            select(func.count()).select_from(AuditEvent).where(
                AuditEvent.action == "auth.login", AuditEvent.outcome != "success", AuditEvent.occurred_at >= since
            )
        ),
        denied_24h=count(
            select(func.count()).select_from(AuditEvent).where(
                AuditEvent.action != "auth.login", AuditEvent.outcome == "denied", AuditEvent.occurred_at >= since
            )
        ),
    )


@router.get("/overview", response_model=OverviewOut)
def get_overview(_: SuperAdmin, db: DB) -> OverviewOut:
    return overview(db)


# ── Kullanıcılar ───────────────────────────────────────────────────────────


@router.get("/users", response_model=UserListOut)
def list_users(
    _: SuperAdmin,
    db: DB,
    q: str = Query(default="", max_length=100),
    status_filter: str = Query(default="all", alias="status", pattern="^(all|active|inactive)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> UserListOut:
    stmt = select(User)
    if q:
        escaped = q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        stmt = stmt.where(or_(func.lower(User.full_name).like(like), User.email.like(like)))
    if status_filter != "all":
        stmt = stmt.where(User.is_active.is_(status_filter == "active"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(
        stmt.options(selectinload(User.memberships).selectinload(Membership.club))
        .order_by(User.full_name, User.id).limit(limit).offset(offset)
    )
    return UserListOut(items=[_user_out(u) for u in users], total=total)


@router.post("/users", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreateIn, request: Request, admin: SuperAdmin, db: DB) -> UserCreatedOut:
    if db.scalar(select(User.id).where(User.email == body.email)):
        raise conflict("admin.email_taken")
    password = temporary_password()
    user = User(
        email=body.email, full_name=body.full_name, password_hash=hash_password(password),
        is_superadmin=body.is_superadmin, preferred_locale=body.preferred_locale, must_change_password=True,
    )
    db.add(user)
    db.flush()
    _apply_memberships(db, user, body.memberships)
    audit.record(db, request, "admin.user_create", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id),
                 details={"email": user.email, "is_superadmin": user.is_superadmin,
                          "memberships": [{"club_id": str(m.club_id), "role": m.role} for m in body.memberships]})
    db.commit()
    return UserCreatedOut(user=_user_out(_get_user(db, user.id)), temporary_password=password)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(user_id: uuid.UUID, body: UserUpdateIn, request: Request, admin: SuperAdmin, db: DB) -> AdminUserOut:
    user = _editable_user(db, user_id)
    changes = body.model_dump(exclude_none=True)
    if user.id == admin.id and (changes.get("is_active") is False or changes.get("is_superadmin") is False):
        raise ApiError(409, "admin.cannot_demote_self", "You cannot deactivate or demote yourself")
    losing_admin = user.is_superadmin and user.is_active and (
        changes.get("is_active") is False or changes.get("is_superadmin") is False
    )
    if losing_admin and _active_superadmins(db) <= 1:
        raise ApiError(409, "admin.last_superadmin", "At least one active super admin is required")
    before = {k: getattr(user, k) for k in changes}
    for k, v in changes.items():
        setattr(user, k, v)
    if changes.get("is_active") is False or changes.get("is_superadmin") is not None:
        # Yetki değişince açık oturumlar kapanır; yeni yetkiyle yeniden giriş gerekir.
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    if changes.get("is_active") is False:
        _revoke_invitations_by(db, user)
    elif changes.get("is_superadmin") is False:
        _revoke_invitations_by(db, user, [m.club_id for m in user.memberships if m.role == ClubRole.CLUB_ADMIN.value])
    audit.record(db, request, "admin.user_update", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id), details={"before": before, "after": changes})
    db.commit()
    return _user_out(_get_user(db, user.id))


@router.put("/users/{user_id}/memberships", response_model=AdminUserOut)
def replace_memberships(user_id: uuid.UUID, body: MembershipsReplaceIn, request: Request, admin: SuperAdmin, db: DB) -> AdminUserOut:
    user = _editable_user(db, user_id)
    before = [{"club_id": str(m.club_id), "role": m.role} for m in user.memberships]
    _apply_memberships(db, user, body.memberships)
    audit.record(db, request, "admin.user_memberships", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id),
                 details={"before": before, "after": [{"club_id": str(m.club_id), "role": m.role} for m in body.memberships]})
    db.commit()
    return _user_out(_get_user(db, user.id))


@router.post("/users/{user_id}/revoke-sessions", status_code=status.HTTP_204_NO_CONTENT)
def revoke_user_sessions(user_id: uuid.UUID, request: Request, admin: SuperAdmin, db: DB) -> None:
    user = _get_user(db, user_id)
    result = db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, request, "admin.user_revoke_sessions", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id), details={"count": result.rowcount})  # type: ignore[attr-defined]
    db.commit()


@router.post("/users/{user_id}/reset-password", response_model=TemporaryPasswordOut)
def reset_password(user_id: uuid.UUID, request: Request, admin: SuperAdmin, db: DB) -> TemporaryPasswordOut:
    user = _editable_user(db, user_id)
    password = temporary_password()
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.password_changed_at = utcnow()
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, request, "admin.user_reset_password", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id))
    db.commit()
    return TemporaryPasswordOut(temporary_password=password)


@router.post("/users/{user_id}/impersonate", response_model=ImpersonationOut)
def impersonate(user_id: uuid.UUID, body: ImpersonateIn, request: Request, admin: SuperAdmin, db: DB) -> ImpersonationOut:
    """
    "Bu kullanıcı gibi gör": bu oturum süre dolana kadar kullanıcının gözünden, SALT OKUNUR çalışır. Gerekçe zorunlu;
    başlama, bitiş ve arada yapılan her kayıtlı iş yöneticinin kendi adıyla denetim kaydına yazılır.
    """
    user = _editable_user(db, user_id)
    if user.id == admin.id or user.is_superadmin or not user.is_active:
        raise ApiError(409, "admin.cannot_impersonate", "Only active, non-admin accounts can be viewed")
    session = db.get(AuthSession, admin.session.id)
    assert session is not None
    session.impersonated_user_id = user.id
    session.impersonation_reason = body.reason
    session.impersonation_expires_at = utcnow() + timedelta(minutes=get_settings().impersonation_minutes)
    audit.record(db, request, "admin.impersonate_start", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id),
                 details={"reason": body.reason, "minutes": get_settings().impersonation_minutes})
    db.commit()
    return ImpersonationOut(admin_name=admin.user.full_name, expires_at=session.impersonation_expires_at)


@router.post("/users/{user_id}/reset-mfa", status_code=status.HTTP_204_NO_CONTENT)
def reset_mfa(user_id: uuid.UUID, request: Request, admin: SuperAdmin, db: DB) -> None:
    """Telefonunu ve kurtarma kodlarını kaybeden kullanıcı için. Kendi hesabında kullanılamaz (ayarlardan)."""
    user = _editable_user(db, user_id)
    if user.id == admin.id:
        raise ApiError(409, "admin.cannot_reset_own_mfa", "Use account settings for your own account")
    disable_mfa(db, user)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, request, "admin.user_reset_mfa", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id))
    db.commit()


@router.post("/users/{user_id}/anonymize", response_model=AdminUserOut)
def anonymize_user(user_id: uuid.UUID, body: AnonymizeIn, request: Request, admin: SuperAdmin, db: DB) -> AdminUserOut:
    """
    KVKK: hesap silme. Satır denetim kaydı için kalır ama kişiyi göstermez: ad, e-posta, parola, üyelikler, veli
    bağları, oturumlar, giriş denemeleri silinir; denetim kaydındaki e-posta takma adla değişir. Geri alınamaz.
    """
    user = _editable_user(db, user_id)
    if user.id == admin.id:
        raise ApiError(409, "admin.cannot_demote_self", "You cannot erase your own account")
    if user.is_superadmin and user.is_active and _active_superadmins(db) <= 1:
        raise ApiError(409, "admin.last_superadmin", "At least one active super admin is required")
    if body.confirm.strip().lower() != user.email:
        raise ApiError(422, "privacy.confirm_mismatch", "Confirmation does not match")
    email, label = user.email, f"anonim-{secrets.token_hex(6)}@silindi.invalid"
    _apply_memberships(db, user, [])
    _revoke_invitations_by(db, user)
    disable_mfa(db, user)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.execute(delete(LoginAttempt).where(LoginAttempt.email == email))
    db.execute(update(Invitation).where(Invitation.email == email, Invitation.accepted_at.is_(None),
                                        Invitation.revoked_at.is_(None)).values(revoked_at=utcnow()))
    db.execute(update(Invitation).where(Invitation.email == email).values(email=label))
    user.email, user.full_name = label, "Anonim kullanıcı"
    user.password_hash = hash_password(secrets.token_urlsafe(48))
    user.is_superadmin, user.is_active, user.anonymized_at, user.last_login_at = False, False, utcnow(), None
    user.must_change_password = False
    db.flush()
    db.execute(text("SELECT privacy_scrub_audit(:u, :e, :l)"), {"u": user.id, "e": email, "l": label})
    audit.record(db, request, "admin.user_anonymize", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="user", target_id=str(user.id))
    db.commit()
    return _user_out(_get_user(db, user.id))


# ── Kulüpler ───────────────────────────────────────────────────────────────


def _club_out(db: Session, club: Club) -> ClubOut:
    out = ClubOut.model_validate(club)
    out.member_count = db.scalar(select(func.count()).select_from(Membership).where(Membership.club_id == club.id)) or 0
    return out


@router.get("/clubs", response_model=list[ClubOut])
def list_clubs(_: SuperAdmin, db: DB, include_archived: bool = False) -> list[ClubOut]:
    counts = (
        select(Membership.club_id, func.count().label("n")).group_by(Membership.club_id).subquery()
    )
    stmt = select(Club, func.coalesce(counts.c.n, 0)).outerjoin(counts, counts.c.club_id == Club.id)
    if not include_archived:
        stmt = stmt.where(Club.archived_at.is_(None))
    out: list[ClubOut] = []
    for club, n in db.execute(stmt.order_by(Club.name)):
        item = ClubOut.model_validate(club)
        item.member_count = n
        out.append(item)
    return out


@router.post("/clubs", response_model=ClubOut, status_code=status.HTTP_201_CREATED)
def create_club(body: ClubCreateIn, request: Request, admin: SuperAdmin, db: DB) -> ClubOut:
    code = body.code or slugify(body.name)
    if body.code is None:
        base, n = code, 2
        while db.scalar(select(Club.id).where(Club.code == code)):
            suffix = f"-{n}"
            code = f"{base[: 64 - len(suffix)]}{suffix}"
            n += 1
    elif db.scalar(select(Club.id).where(Club.code == code)):
        raise conflict("admin.club_code_taken")
    club = Club(code=code, name=body.name, city=body.city, country=body.country, comparison_consent=body.comparison_consent)
    db.add(club)
    db.flush()
    audit.record(db, request, "admin.club_create", actor_id=admin.id, actor_email=admin.user.email,
                 club_id=club.id, target_type="club", target_id=str(club.id), details={"code": code, "name": club.name})
    db.commit()
    db.refresh(club)
    return _club_out(db, club)


@router.patch("/clubs/{club_id}", response_model=ClubOut)
def update_club(club_id: uuid.UUID, body: ClubUpdateIn, request: Request, admin: SuperAdmin, db: DB) -> ClubOut:
    club = db.get(Club, club_id)
    if club is None:
        raise not_found("admin.club_not_found")
    changes = body.model_dump(exclude_none=True)
    archived = changes.pop("archived", None)
    for k, v in changes.items():
        setattr(club, k, v)
    if archived is not None:
        club.archived_at = utcnow() if archived else None
        changes["archived"] = archived
    audit.record(db, request, "admin.club_update", actor_id=admin.id, actor_email=admin.user.email,
                 club_id=club.id, target_type="club", target_id=str(club.id), details={"after": changes})
    db.commit()
    db.refresh(club)
    return _club_out(db, club)


# ── Denetim kaydı ──────────────────────────────────────────────────────────


def _audit_filter(action: str, outcome: str, actor: str, date_from: date | None, date_to: date | None) -> list:
    """Tarihler UTC gün sınırıyla; `date_to` dahil."""
    where = []
    if action:
        where.append(AuditEvent.action.startswith(action, autoescape=True))
    if outcome:
        where.append(AuditEvent.outcome == outcome)
    if actor:
        where.append(AuditEvent.actor_email == actor.strip().lower())
    if date_from:
        where.append(AuditEvent.occurred_at >= datetime.combine(date_from, time(), UTC))
    if date_to:
        where.append(AuditEvent.occurred_at < datetime.combine(date_to, time(), UTC) + timedelta(days=1))
    return where


@router.get("/audit", response_model=AuditPageOut)
def list_audit(
    _: SuperAdmin,
    db: DB,
    action: str = Query(default="", max_length=80),
    outcome: str = Query(default="", pattern="^(|success|denied|failure)$"),
    actor: str = Query(default="", max_length=320),
    date_from: date | None = None,
    date_to: date | None = None,
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
) -> AuditPageOut:
    # İmleçli sayfalama: büyük tablolarda OFFSET yavaşlamaz.
    stmt = select(AuditEvent).where(*_audit_filter(action, outcome, actor, date_from, date_to))
    if before_id:
        stmt = stmt.where(AuditEvent.id < before_id)
    rows = list(db.scalars(stmt.order_by(AuditEvent.id.desc()).limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    return AuditPageOut(
        items=[AuditEventOut.model_validate(r) for r in rows],
        next_before_id=rows[-1].id if has_more and rows else None,
    )


_AUDIT_COLUMNS = ("id", "occurred_at", "actor_email", "action", "outcome", "club_id", "target_type", "target_id", "ip",
                  "user_agent", "request_id", "details")


def _csv_cell(v: object) -> str:
    """Formül koruması (38j kuralı): e-posta ve tarayıcı bilgisi dışarıdan gelir, Excel'de çalışmamalı."""
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.isoformat()
    s = json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _audit_rows(where: list, last_id: int) -> Iterator[str]:
    """Parça parça okur: kayıt sayısı ne olursa olsun bellek sabit. Kendi bağlantısı (istek oturumu kapanmış olabilir)."""
    def line(cells: Sequence[str]) -> str:
        buf = io.StringIO()
        csv.writer(buf, delimiter=";", lineterminator="\r\n").writerow(cells)
        return buf.getvalue()

    yield "\ufeff" + line(_AUDIT_COLUMNS)
    db = new_session()
    try:
        while True:
            rows = list(db.scalars(select(AuditEvent).where(*where, AuditEvent.id <= last_id)
                                   .order_by(AuditEvent.id.desc()).limit(1000)))
            if not rows:
                return
            yield "".join(line([_csv_cell(getattr(r, c)) for c in _AUDIT_COLUMNS]) for r in rows)
            last_id = rows[-1].id - 1
            db.expunge_all()
    finally:
        db.close()


@router.get("/audit/export")
def export_audit(
    request: Request,
    admin: SuperAdmin,
    db: DB,
    action: str = Query(default="", max_length=80),
    outcome: str = Query(default="", pattern="^(|success|denied|failure)$"),
    actor: str = Query(default="", max_length=320),
    date_from: date | None = None,
    date_to: date | None = None,
) -> StreamingResponse:
    """Süzgece uyan bütün kayıtlar CSV olarak (UTF-8 BOM, ";"; en yeni önce). Dışa aktarmanın kendisi de kaydedilir."""
    last_id = db.scalar(select(func.max(AuditEvent.id))) or 0
    audit.record(db, request, "admin.audit_export", actor_id=admin.id, actor_email=admin.user.email,
                 details={"action": action, "outcome": outcome, "date_from": str(date_from or ""), "date_to": str(date_to or "")})
    db.commit()
    return StreamingResponse(
        _audit_rows(_audit_filter(action, outcome, actor, date_from, date_to), last_id), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="Denetim_kaydi_{utcnow():%d%m%Y}.csv"',
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
