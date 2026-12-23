"""
Denetim kaydı.

`record()` işlemle aynı veritabanı işleminde yazar (işlem geri alınırsa kayıt
da geri alınır — olmamış bir işlem kaydedilmez).
`record_independent()` ayrı bir bağlantıda hemen yazar: yetki reddi ve
başarısız giriş gibi, isteğin kendisi hata ile bitse de kalması gereken olaylar.
"""
from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.orm import Session
from starlette.requests import Request

from .db import new_session
from .models import AuditEvent

log = logging.getLogger("performetre.audit")


def _event(
    request: Request | None,
    *,
    action: str,
    outcome: str,
    actor_id: uuid.UUID | None,
    actor_email: str,
    club_id: uuid.UUID | None,
    target_type: str,
    target_id: str,
    details: dict[str, Any] | None,
) -> AuditEvent:
    state = request.state if request is not None else None
    admin = _impersonator(request)
    if admin is not None:
        # Kimliğe bürünülmüşken yapılan her iş GERÇEK yöneticinin adıyla yazılır; kimin gözünden yapıldığı ayrıntıda.
        details = {**(details or {}), "impersonating": {"user_id": str(actor_id) if actor_id else None}}
        actor_id, actor_email = admin.id, admin.email
    return AuditEvent(
        actor_user_id=actor_id,
        actor_email=actor_email,
        action=action,
        outcome=outcome,
        club_id=club_id,
        target_type=target_type,
        target_id=target_id,
        ip=getattr(state, "client_ip", None),
        user_agent=getattr(state, "user_agent", "") or "",
        request_id=getattr(state, "request_id", "") or "",
        details=details or {},
    )


def _impersonator(request: Request | None):
    principal = getattr(request.state, "principal", None) if request is not None else None
    return principal.impersonator if principal is not None else None


def record(
    db: Session,
    request: Request | None,
    action: str,
    *,
    outcome: str = "success",
    actor_id: uuid.UUID | None = None,
    actor_email: str = "",
    club_id: uuid.UUID | None = None,
    target_type: str = "",
    target_id: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    event = _event(request, action=action, outcome=outcome, actor_id=actor_id, actor_email=actor_email,
                   club_id=club_id, target_type=target_type, target_id=target_id, details=details)
    if db.info.get("rls") is not None and db.info["rls"].read_only:
        _write_now(event)  # isteğin işlemi salt okunur: kayıt ayrı bağlantıda
    else:
        db.add(event)


def record_independent(request: Request | None, action: str, **kwargs: Any) -> None:
    defaults: dict[str, Any] = {"outcome": "success", "actor_id": None, "actor_email": "", "club_id": None,
                                "target_type": "", "target_id": "", "details": None}
    _write_now(_event(request, action=action, **{**defaults, **kwargs}))


def _write_now(event: AuditEvent) -> None:
    db = new_session()
    try:
        db.add(event)
        db.commit()
    except Exception:  # Denetim yazılamazsa isteği düşürmeyiz ama sessiz de kalmayız.
        db.rollback()
        log.exception("audit write failed", extra={"action": event.action})
    finally:
        db.close()
