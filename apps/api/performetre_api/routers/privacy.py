"""
Veri gizliliği ve sporcu bakımı (Faz 4b): kişisel veri dökümü, anonimleştirme, saklama süresi, birleştirme, kulüp
değiştirme. Kulüp yöneticisi kendi kulübünde; kulüp değiştirme yalnız sistem yöneticisi (iki kulübün verisine dokunur).
Antrenör bu uçları kullanamaz: işlemler geri alınamaz ya da verinin tamamını dışarı çıkarır.
Açık taslaktaki sporcuya dokunulmaz (409 `privacy.in_open_draft`): taslak gönderilince eski kimlikle yeni ölçüm yazılırdı.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from .. import audit
from .. import privacy_service as svc
from ..auth import DB, CurrentPrincipal, Principal, SuperAdmin, deny
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import Athlete, Club, ClubRole
from ..schemas import (
    AnonymizeIn, AnonymizeOut, AthleteImpactOut, AthleteOut, MergeIn, MergePreviewIn, MergePreviewOut, RetentionIn,
    RetentionItemOut, RetentionOut, TransferIn, TransferOut,
)

router = APIRouter(prefix="/api/v1", tags=["privacy"], route_class=EngineRoute)


def _athlete(request: Request, principal: Principal, db: DB, athlete_id: uuid.UUID, lock: bool = False) -> Athlete:
    stmt = select(Athlete).where(Athlete.id == athlete_id)
    a = db.scalars(stmt.with_for_update() if lock else stmt).one_or_none()  # RLS: görülemiyorsa None
    if a is None:
        raise not_found("athletes.not_found")
    if not principal.has_club_role(a.club_id, ClubRole.CLUB_ADMIN):
        raise deny(request, principal, "club_role_required:club_admin", a.club_id)
    if lock and a.anonymized_at is not None:
        raise conflict("athletes.anonymized")
    return a


def _not_in_draft(db: DB, a: Athlete) -> None:
    n = svc.impact(db, a)["open_drafts"]
    if n:
        raise conflict("privacy.in_open_draft", {"drafts": n})


def _club(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.CLUB_ADMIN):
        raise deny(request, principal, "club_role_required:club_admin", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


@router.get("/athletes/{athlete_id}/impact", response_model=AthleteImpactOut)
def impact(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    """Onay penceresi için: bu sporcuya bağlı kayıt sayıları."""
    return svc.impact(db, _athlete(request, principal, db, athlete_id))


@router.get("/athletes/{athlete_id}/personal-data")
def personal_data(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    """KVKK bilgi/taşınabilirlik talebi: sporcunun bütün verisi (zip: JSON + Excel)."""
    a = _athlete(request, principal, db, athlete_id)
    content, name = svc.export_athlete(db, a)
    audit.record(db, request, "athletes.personal_data_export", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=a.club_id, target_type="athlete", target_id=str(a.id))
    db.commit()
    return Response(content, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"})


@router.post("/athletes/{athlete_id}/anonymize", response_model=AnonymizeOut)
def anonymize(athlete_id: uuid.UUID, body: AnonymizeIn, request: Request, principal: CurrentPrincipal, db: DB
              ) -> AnonymizeOut:
    """KVKK silme talebi: kimlik silinir, ölçümler kimliksiz kalır. Geri alınamaz."""
    a = _athlete(request, principal, db, athlete_id, lock=True)
    if " ".join(body.confirm.split()) != " ".join(f"{a.first_name} {a.last_name}".split()):
        raise ApiError(422, "privacy.confirm_mismatch", "Confirmation does not match")
    _not_in_draft(db, a)
    out = svc.anonymize_athlete(db, a)
    audit.record(db, request, "athletes.anonymize", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=a.club_id, target_type="athlete", target_id=str(a.id), details=out)
    db.commit()
    return AnonymizeOut(**out, athlete=AthleteOut.model_validate(a))


def _merge_pair(request: Request, principal: Principal, db: DB, target_id: uuid.UUID, source_id: uuid.UUID
                ) -> tuple[Athlete, Athlete]:
    if target_id == source_id:
        raise ApiError(422, "corrections.same_athlete", "Same athlete")
    # Hep aynı sırayla kilitlenir: ters yönde iki birleştirme birbirini beklemez.
    rows = {i: _athlete(request, principal, db, i, lock=True) for i in sorted((target_id, source_id))}
    target, source = rows[target_id], rows[source_id]
    if target.club_id != source.club_id:
        raise ApiError(422, "corrections.mixed_clubs", "Athletes belong to different clubs")
    return target, source


@router.post("/athletes/{athlete_id}/merge/preview", response_model=MergePreviewOut)
def merge_preview(athlete_id: uuid.UUID, body: MergePreviewIn, request: Request, principal: CurrentPrincipal, db: DB
                  ) -> dict:
    target, source = _merge_pair(request, principal, db, athlete_id, body.source_id)
    out = svc.merge(db, target, source, principal.id, apply=False)
    db.rollback()
    return out


@router.post("/athletes/{athlete_id}/merge", response_model=MergePreviewOut)
def merge(athlete_id: uuid.UUID, body: MergeIn, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    """Aynı kişinin iki kaydı: `source_id`nin bütün kayıtları bu sporcuya geçer ve source silinir. Geri alınamaz."""
    target, source = _merge_pair(request, principal, db, athlete_id, body.source_id)
    if target.sex != source.sex:
        raise ApiError(422, "privacy.merge_sex_conflict", "Athletes have different sex")
    if (target.birth_date and source.birth_date and target.birth_date != source.birth_date
            and not body.confirm_birth_date):
        raise conflict("privacy.merge_birth_conflict")
    _not_in_draft(db, source)
    out = svc.merge(db, target, source, principal.id, apply=True)
    audit.record(db, request, "athletes.merge", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=target.club_id, target_type="athlete", target_id=str(target.id),
                 details={"source_id": str(body.source_id), "results": out["results"]})
    db.commit()
    return out


@router.post("/athletes/{athlete_id}/transfer", response_model=TransferOut)
def transfer(athlete_id: uuid.UUID, body: TransferIn, request: Request, admin: SuperAdmin, db: DB) -> TransferOut:
    """Sporcu ölçümleriyle birlikte başka kulübe geçer; veli bağları düşer."""
    a = _athlete(request, admin, db, athlete_id, lock=True)
    club = _club(request, admin, db, body.club_id)
    if club.id == a.club_id:
        raise ApiError(422, "privacy.same_club", "Athlete is already in this club")
    _not_in_draft(db, a)
    old_club = a.club_id
    out = svc.transfer(db, a, club)
    # İki kulübün kaydında da görünsün; anonimleştirme eski kulüpleri bu kayıttan bulur.
    for cid in (old_club, club.id):
        audit.record(db, request, "athletes.transfer", actor_id=admin.id, actor_email=admin.user.email, club_id=cid,
                     target_type="athlete", target_id=str(a.id), details={"from": str(old_club), "to": str(club.id), **out})
    db.commit()
    return TransferOut(**out, athlete=AthleteOut.model_validate(a))


def _retention_out(db: DB, club: Club) -> RetentionOut:
    return RetentionOut(retention_years=club.retention_years, due=[
        RetentionItemOut(athlete=AthleteOut.model_validate(a), last_activity=d) for a, d in svc.retention_due(db, club)])


@router.get("/clubs/{club_id}/retention", response_model=RetentionOut)
def get_retention(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> RetentionOut:
    """Saklama süresi ve süresi dolan sporcular (en eskiden; en çok 500). Kendiliğinden hiçbir şey silinmez."""
    return _retention_out(db, _club(request, principal, db, club_id))


@router.put("/clubs/{club_id}/retention", response_model=RetentionOut)
def set_retention(club_id: uuid.UUID, body: RetentionIn, request: Request, principal: CurrentPrincipal, db: DB
                  ) -> RetentionOut:
    club = _club(request, principal, db, club_id)
    if club.retention_years != body.retention_years:
        audit.record(db, request, "club.retention_update", actor_id=principal.id, actor_email=principal.user.email,
                     club_id=club.id, target_type="club", target_id=str(club.id),
                     details={"before": club.retention_years, "after": body.retention_years})
        club.retention_years = body.retention_years
    db.commit()
    return _retention_out(db, club)
