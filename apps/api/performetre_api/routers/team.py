"""
/api/v1/clubs/{club_id}/members ve /invitations — kulüp yöneticisinin kendi ekibi; /api/v1/invitations — daveti kabul.

Yetki
- Ekip uçları: o kulübün yöneticisi (ya da sistem yöneticisi). Antrenör ve veli 403.
- Kulüp yöneticisi yalnız ÜYELİĞİ yönetir (rol, veli ↔ sporcu bağı, ekipten çıkarma). Hesabın kendisi
  (parola, pasifleştirme, sistem yetkisi) başka kulüpleri de etkileyebileceği için sistem yöneticisindedir.
- Davet edilen e-postanın sistemde hesabı olup olmadığı davet edene söylenmez; yalnız bağlantıyı açan görür.

Kabul: hesabı yoksa ad + parola ile hesap açılır; varsa o hesapla oturum açılmış olmalıdır (bağlantıyı ele
geçiren biri başkasının hesabına üyelik ekleyemez, hesabın parolasını da değiştiremez).
"""
from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import audit, email_service
from ..auth import (
    DB,
    CurrentPrincipal,
    Principal,
    check_origin,
    create_session,
    require_club_role,
    set_session_cookies,
    utcnow,
)
from ..config import get_settings
from ..db import RlsContext, set_rls_context
from ..errors import ApiError, conflict, not_found
from ..models import Athlete, AuthSession, Club, ClubRole, Guardianship, Invitation, Membership, User
from ..schemas import (
    InvitationCreatedOut,
    InvitationCreateIn,
    InvitationOut,
    InvitationPreviewOut,
    InvitationRegisterIn,
    InvitationTokenIn,
    LinkedAthleteOut,
    LoginOut,
    MeOut,
    TeamMemberOut,
    TeamMemberUpdateIn,
)
from ..security.passwords import hash_password, password_problems
from ..security.tokens import hash_token, new_session_token
from .auth import me_out
from .reports import fresh_report_texts

router = APIRouter(prefix="/api/v1", tags=["team"])

ClubAdmin = Annotated[Principal, Depends(require_club_role(ClubRole.CLUB_ADMIN))]
PARENT = ClubRole.PARENT.value


# ── Yardımcılar ────────────────────────────────────────────────────────────


def _club(db: Session, club_id: uuid.UUID) -> Club:
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _athletes(db: Session, club_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, Athlete]:
    if not ids:
        return {}
    rows = db.scalars(select(Athlete).where(Athlete.club_id == club_id, Athlete.id.in_(ids)))
    return {a.id: a for a in rows}


def _checked_athletes(db: Session, club_id: uuid.UUID, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    unique = list(dict.fromkeys(ids))
    if sum(a.anonymized_at is None for a in _athletes(db, club_id, unique).values()) != len(unique):
        raise ApiError(422, "team.unknown_athlete", "Unknown athlete in this club")
    return unique


def _set_guardianships(db: Session, club_id: uuid.UUID, user_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
    existing = set(db.scalars(select(Guardianship.athlete_id).where(Guardianship.club_id == club_id,
                                                                    Guardianship.user_id == user_id)))
    db.execute(delete(Guardianship).where(Guardianship.club_id == club_id, Guardianship.user_id == user_id,
                                          Guardianship.athlete_id.not_in(ids)))
    db.add_all(Guardianship(club_id=club_id, user_id=user_id, athlete_id=a) for a in ids if a not in existing)


def _member(db: Session, club_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    m = db.scalars(select(Membership).where(Membership.club_id == club_id, Membership.user_id == user_id)
                   .options(selectinload(Membership.user))).one_or_none()
    if m is None:
        raise not_found("team.member_not_found")
    return m


def _members_out(db: Session, principal: Principal, members: list[Membership], club_id: uuid.UUID) -> list[TeamMemberOut]:
    links: dict[uuid.UUID, list[LinkedAthleteOut]] = {}
    rows = db.execute(
        select(Guardianship.user_id, Athlete).join(Athlete, Athlete.id == Guardianship.athlete_id)
        .where(Guardianship.club_id == club_id, Guardianship.user_id.in_([m.user_id for m in members]))
        .order_by(Athlete.first_name, Athlete.last_name, Athlete.id)
    )
    for user_id, athlete in rows:
        links.setdefault(user_id, []).append(LinkedAthleteOut.model_validate(athlete))
    return [
        TeamMemberOut(
            user_id=m.user_id, full_name=m.user.full_name, email=m.user.email, role=m.role,  # type: ignore[arg-type]
            is_active=m.user.is_active, is_self=m.user_id == principal.id, joined_at=m.created_at,
            athletes=links.get(m.user_id, []) if m.role == PARENT else [],
        )
        for m in members
    ]


# ── Üyeler ─────────────────────────────────────────────────────────────────


@router.get("/clubs/{club_id}/members", response_model=list[TeamMemberOut])
def list_members(club_id: uuid.UUID, principal: ClubAdmin, db: DB) -> list[TeamMemberOut]:
    _club(db, club_id)
    members = list(db.scalars(
        select(Membership).join(User, User.id == Membership.user_id).where(Membership.club_id == club_id)
        .options(selectinload(Membership.user)).order_by(User.full_name, User.id)
    ))
    return _members_out(db, principal, members, club_id)


@router.patch("/clubs/{club_id}/members/{user_id}", response_model=TeamMemberOut)
def update_member(club_id: uuid.UUID, user_id: uuid.UUID, body: TeamMemberUpdateIn, request: Request,
                  principal: ClubAdmin, db: DB) -> TeamMemberOut:
    _club(db, club_id)
    m = _member(db, club_id, user_id)
    role = body.role or m.role
    if user_id == principal.id and role != m.role:
        raise ApiError(409, "team.cannot_change_self", "You cannot change your own role")
    if role != PARENT and body.athlete_ids:
        raise ApiError(422, "team.athletes_only_parent", "Only parents can be linked to athletes")
    before = m.role
    m.role = role
    if role != ClubRole.CLUB_ADMIN.value:
        revoke_invitations_by(db, user_id, club_id)
    linked: list[uuid.UUID] | None = None
    if role != PARENT:
        linked = []
    elif body.athlete_ids is not None:
        linked = _checked_athletes(db, club_id, body.athlete_ids)
    if linked is not None:
        _set_guardianships(db, club_id, user_id, linked)
    audit.record(db, request, "club.member_update", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="user", target_id=str(user_id),
                 details={"role_before": before, "role_after": role,
                          "athlete_ids": None if linked is None else [str(a) for a in linked]})
    db.commit()
    return _members_out(db, principal, [_member(db, club_id, user_id)], club_id)[0]


@router.delete("/clubs/{club_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(club_id: uuid.UUID, user_id: uuid.UUID, request: Request, principal: ClubAdmin, db: DB) -> None:
    """Ekipten çıkarır; hesap silinmez. Yaptığı ölçümler ve kayıtlar kulüpte kalır."""
    _club(db, club_id)
    if user_id == principal.id:
        raise ApiError(409, "team.cannot_change_self", "You cannot remove yourself")
    m = _member(db, club_id, user_id)
    _set_guardianships(db, club_id, user_id, [])
    revoke_invitations_by(db, user_id, club_id)
    audit.record(db, request, "club.member_remove", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="user", target_id=str(user_id), details={"role": m.role})
    db.delete(m)
    db.commit()


# ── Davetler (kulüp yöneticisi) ────────────────────────────────────────────


def _pending(club_id: uuid.UUID):
    return select(Invitation).where(Invitation.club_id == club_id, Invitation.accepted_at.is_(None),
                                    Invitation.revoked_at.is_(None))


def revoke_invitations_by(db: Session, user_id: uuid.UUID, club_id: uuid.UUID) -> None:
    """Yöneticiliği biten kişinin bekleyen davetleri düşer: elinde geçerli bir davet bağlantısı kalmasın."""
    db.execute(update(Invitation).where(Invitation.club_id == club_id, Invitation.created_by == user_id,
                                        Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


def _invitations_out(db: Session, club_id: uuid.UUID, items: list[Invitation]) -> list[InvitationOut]:
    athletes = _athletes(db, club_id, [a for i in items for a in i.athlete_ids])
    now = utcnow()
    return [
        InvitationOut(
            id=i.id, email=i.email, role=i.role, locale=i.locale, created_at=i.created_at,  # type: ignore[arg-type]
            expires_at=i.expires_at, expired=i.expires_at <= now,
            athletes=[LinkedAthleteOut.model_validate(athletes[a]) for a in i.athlete_ids if a in athletes],
        )
        for i in items
    ]


def _expiry():
    return utcnow() + timedelta(days=get_settings().invitation_days)


@router.get("/clubs/{club_id}/invitations", response_model=list[InvitationOut])
def list_invitations(club_id: uuid.UUID, _: ClubAdmin, db: DB) -> list[InvitationOut]:
    """Bekleyen davetler (süresi geçmiş olanlar işaretli). Bağlantı yeniden gösterilemez; yenilenebilir."""
    _club(db, club_id)
    return _invitations_out(db, club_id, list(db.scalars(_pending(club_id).order_by(Invitation.created_at.desc()))))


@router.post("/clubs/{club_id}/invitations", response_model=InvitationCreatedOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(fresh_report_texts)])
def create_invitation(club_id: uuid.UUID, body: InvitationCreateIn, request: Request, principal: ClubAdmin,
                      db: DB) -> InvitationCreatedOut:
    club = _club(db, club_id)
    if body.role != PARENT and body.athlete_ids:
        raise ApiError(422, "team.athletes_only_parent", "Only parents can be linked to athletes")
    athlete_ids = _checked_athletes(db, club_id, body.athlete_ids)
    if db.scalar(select(Membership.id).join(User, User.id == Membership.user_id)
                 .where(Membership.club_id == club_id, User.email == body.email)):
        raise conflict("team.already_member")
    old = db.scalars(_pending(club_id).where(Invitation.email == body.email)).one_or_none()
    if old is not None:
        if old.expires_at > utcnow():
            raise conflict("team.already_invited")
        old.revoked_at = utcnow()
        db.flush()
    token = new_session_token()
    inv = Invitation(club_id=club_id, email=body.email, role=body.role, athlete_ids=athlete_ids, locale=body.locale,
                     token_hash=hash_token(token), created_by=principal.id, expires_at=_expiry())
    db.add(inv)
    try:
        db.flush()
    except IntegrityError:  # aynı anda ikinci davet (uq_invitations_pending)
        db.rollback()
        raise conflict("team.already_invited") from None
    audit.record(db, request, "club.invite_create", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="invitation", target_id=str(inv.id),
                 details={"email": inv.email, "role": inv.role, "athlete_ids": [str(a) for a in athlete_ids]})
    db.commit()
    return _created(db, request, principal, inv, club, token)


def _created(db: Session, request: Request, principal: Principal, inv: Invitation, club: Club, token: str
             ) -> InvitationCreatedOut:
    """Davet kaydedildikten SONRA e-posta: gönderilemezse davet durur, bağlantı ekranda gösterilir."""
    result, code = email_service.send_invitation(db, inv, club, token)
    if result != "off":
        audit.record(db, request, "club.invite_email", outcome="success" if result == "sent" else "failure",
                     actor_id=principal.id, actor_email=principal.user.email, club_id=club.id,
                     target_type="invitation", target_id=str(inv.id),
                     details={"email": inv.email, "result": code or result})
        db.commit()
    return InvitationCreatedOut(invitation=_invitations_out(db, club.id, [inv])[0], token=token, email=result)


def _pending_one(db: Session, club_id: uuid.UUID, invitation_id: uuid.UUID) -> Invitation:
    inv = db.scalars(_pending(club_id).where(Invitation.id == invitation_id).with_for_update()).one_or_none()
    if inv is None:
        raise not_found("team.invitation_not_found")
    return inv


@router.post("/clubs/{club_id}/invitations/{invitation_id}/renew", response_model=InvitationCreatedOut,
             dependencies=[Depends(fresh_report_texts)])
def renew_invitation(club_id: uuid.UUID, invitation_id: uuid.UUID, request: Request, principal: ClubAdmin,
                     db: DB) -> InvitationCreatedOut:
    """Yeni bağlantı ve yeni süre; eski bağlantı geçersiz olur."""
    club = _club(db, club_id)
    inv = _pending_one(db, club_id, invitation_id)
    token = new_session_token()
    inv.token_hash = hash_token(token)
    inv.expires_at = _expiry()
    inv.created_by = principal.id
    audit.record(db, request, "club.invite_renew", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="invitation", target_id=str(inv.id), details={"email": inv.email})
    db.commit()
    return _created(db, request, principal, inv, club, token)


@router.delete("/clubs/{club_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(club_id: uuid.UUID, invitation_id: uuid.UUID, request: Request, principal: ClubAdmin,
                      db: DB) -> None:
    inv = _pending_one(db, club_id, invitation_id)
    inv.revoked_at = utcnow()
    audit.record(db, request, "club.invite_revoke", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="invitation", target_id=str(inv.id), details={"email": inv.email})
    db.commit()


# ── Daveti kabul ───────────────────────────────────────────────────────────


def _open_invitation(db: Session, token: str, *, lock: bool = False) -> tuple[Invitation, Club]:
    """Geçerli davet. Yanlış, süresi geçmiş, kullanılmış ve iptal edilmiş davet aynı yanıtı verir."""
    stmt = select(Invitation).where(Invitation.token_hash == hash_token(token))
    inv = db.scalars(stmt.with_for_update() if lock else stmt).one_or_none()
    club = db.get(Club, inv.club_id) if inv is not None else None
    if (inv is None or club is None or club.archived_at is not None or inv.accepted_at is not None
            or inv.revoked_at is not None or inv.expires_at <= utcnow()):
        raise not_found("invitations.invalid")
    return inv, club


def _join(db: Session, request: Request, inv: Invitation, user: User) -> None:
    """Üyeliği ve veli bağlarını yazar, daveti tüketir (çağıran commit eder)."""
    if db.scalar(select(Membership.id).where(Membership.user_id == user.id, Membership.club_id == inv.club_id)):
        raise conflict("team.already_member")
    db.add(Membership(user_id=user.id, club_id=inv.club_id, role=inv.role))
    inv.accepted_at = utcnow()
    db.flush()
    if inv.role == PARENT and inv.athlete_ids:
        # Bu işlem için kapsam: yalnız davetin kulübü. Davetten sonra silinen sporcu sessizce atlanır.
        set_rls_context(db, RlsContext(user_id=user.id, staff_club_ids=frozenset({inv.club_id})))
        _set_guardianships(db, inv.club_id, user.id, list(_athletes(db, inv.club_id, inv.athlete_ids)))
        db.flush()
    audit.record(db, request, "club.invite_accept", actor_id=user.id, actor_email=user.email, club_id=inv.club_id,
                 target_type="invitation", target_id=str(inv.id), details={"role": inv.role})


@router.post("/invitations/preview", response_model=InvitationPreviewOut, tags=["invitations"])
def preview_invitation(body: InvitationTokenIn, request: Request, db: DB) -> InvitationPreviewOut:
    check_origin(request)
    inv, club = _open_invitation(db, body.token)
    return InvitationPreviewOut(
        club_name=club.name, email=inv.email, role=inv.role, expires_at=inv.expires_at,  # type: ignore[arg-type]
        account_exists=db.scalar(select(User.id).where(User.email == inv.email)) is not None,
    )


@router.post("/invitations/register", response_model=LoginOut, status_code=status.HTTP_201_CREATED, tags=["invitations"])
def register_with_invitation(body: InvitationRegisterIn, request: Request, response: Response, db: DB) -> LoginOut:
    """Hesabı olmayan davetli: hesabını açar, kulübe katılır ve oturumu başlar."""
    check_origin(request)
    inv, _ = _open_invitation(db, body.token, lock=True)
    if db.scalar(select(User.id).where(User.email == inv.email)):
        raise conflict("invitations.account_exists")
    problems = password_problems(body.password, email=inv.email, full_name=body.full_name)
    if problems:
        raise ApiError(422, "common.validation", "Validation failed",
                       {"fields": [{"field": "password", "type": p} for p in problems]})
    user = User(email=inv.email, full_name=body.full_name, password_hash=hash_password(body.password),
                preferred_locale=body.preferred_locale, last_login_at=utcnow())
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # aynı e-posta başka bir davetle aynı anda açıldı
        db.rollback()
        raise conflict("invitations.account_exists") from None
    _join(db, request, inv, user)
    token = create_session(db, request, user, "web")
    db.commit()
    session = db.scalars(select(AuthSession).where(AuthSession.token_hash == hash_token(token))).one()
    set_session_cookies(response, token, session.expires_at)
    return LoginOut(user=me_out(db, user), expires_at=session.expires_at)


@router.post("/invitations/accept", response_model=MeOut, tags=["invitations"])
def accept_invitation(body: InvitationTokenIn, request: Request, principal: CurrentPrincipal, db: DB) -> MeOut:
    """Hesabı olan davetli: davetin e-postasıyla oturum açmış olmalı."""
    inv, _ = _open_invitation(db, body.token, lock=True)
    if principal.user.email != inv.email:
        raise ApiError(403, "invitations.other_account", "This invitation was sent to another e-mail address")
    _join(db, request, inv, principal.user)
    db.commit()
    return me_out(db, principal.user)
