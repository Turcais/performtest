"""
E-posta gönderimi (SMTP). Ayar yöneticinindir (`settings_service.SmtpSettings`); parola veritabanında şifrelidir.

Gönderim istek içinde, veritabanı işlemi BİTTİKTEN sonra ve kısa süre sınırıyla yapılır; başarısız olursa iş
geri alınmaz (davet bağlantısı ekranda yine gösterilir). Hata dışarıya yalnız kısa kodla döner; sunucunun yanıtı
günlüğe yazılır.
"""
from __future__ import annotations

import html
import logging
import smtplib
import socket
import ssl
from datetime import timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import settings_service as st
from .auth import utcnow
from .config import get_settings
from .models import AuditEvent, Club, Invitation, ServiceStatus
from .reports.messages import Messages
from .security import secretbox

log = logging.getLogger("performetre.email")

TIMEOUT_SECONDS = 10
ALLOWED_PORTS = (25, 465, 587, 2525)
PURPOSE = "smtp"
# Bir kulüpten saatte en çok bu kadar davet e-postası; aynı adrese saatte en çok 3 (posta bombardımanına karşı).
CLUB_HOURLY = 100
ADDRESS_HOURLY = 3

SendResult = Literal["sent", "failed", "off", "limited"]


class EmailError(Exception):
    """`code`: not_configured | password_unreadable | connect | tls | auth | rejected | protocol"""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _deliver(cfg: st.SmtpSettings, message: EmailMessage) -> None:
    password = secretbox.unseal(cfg.password_sealed, PURPOSE, get_settings().secret_key) if cfg.password_sealed else ""
    if password is None:
        raise EmailError("password_unreadable")
    context = ssl.create_default_context()
    try:
        if cfg.security == "tls":
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=TIMEOUT_SECONDS, context=context)
        else:
            smtp = smtplib.SMTP(cfg.host, cfg.port, timeout=TIMEOUT_SECONDS)
        with smtp:
            if cfg.security == "starttls":
                smtp.starttls(context=context)  # desteklenmiyorsa hata: parola hiçbir zaman açık gitmez
            if cfg.username:
                smtp.login(cfg.username, password)
            smtp.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError("auth") from exc
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
        raise EmailError("rejected") from exc
    except (ssl.SSLError, smtplib.SMTPNotSupportedError) as exc:
        raise EmailError("tls") from exc
    except (OSError, socket.gaierror, smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected) as exc:
        raise EmailError("connect") from exc
    except smtplib.SMTPException as exc:
        raise EmailError("protocol") from exc


def _record_status(db: Session, code: str) -> None:
    row = {"ok": code == "sent", "detail": code, "seen_at": utcnow()}
    db.execute(insert(ServiceStatus).values(name="email", **row).on_conflict_do_update(index_elements=["name"], set_=row))


def send(db: Session, to: str, subject: str, text: str, body_html: str, locale: str) -> None:
    """Gönderir ve son durumu yazar (çağıran commit eder). Başarısızlıkta EmailError."""
    cfg = st.load(db, st.SmtpSettings)
    if not cfg.host or not cfg.from_email:
        raise EmailError("not_configured")
    brand = st.load(db, st.BrandSettings)
    message = EmailMessage()
    message["Subject"] = " ".join(subject.split())  # başlıkta satır sonu olamaz
    message["From"] = Address(cfg.from_name or brand.org_name or get_settings().app_name, addr_spec=cfg.from_email)
    message["To"] = Address(addr_spec=to)
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=cfg.from_email.rpartition("@")[2])
    message["Auto-Submitted"] = "auto-generated"
    message["Content-Language"] = locale
    message.set_content(text)
    message.add_alternative(body_html, subtype="html")
    db.rollback()  # ağ beklerken veritabanı işlemi açık kalmasın
    try:
        _deliver(cfg, message)
    except EmailError as exc:
        log.warning("e-posta gönderilemedi (%s): %s", exc.code, exc.__cause__)
        _record_status(db, exc.code)
        raise
    _record_status(db, "sent")


def render(m: Messages, title: str, paragraphs: list[str], link: tuple[str, str] | None = None) -> tuple[str, str]:
    """(düz metin, HTML). Paragraflar düz metindir; HTML'e burada kaçırılır. Uzak görsel yok (izleme pikseli olmaz)."""
    text = "\n\n".join([title, *paragraphs[:1], *([f"{link[0]}:\n{link[1]}"] if link else []), *paragraphs[1:]]) + "\n"
    p = [f'<p style="margin:0 0 16px">{html.escape(x)}</p>' for x in paragraphs]
    if link:
        url = html.escape(link[1], quote=True)
        # E-posta istemcileri CSS değişkeni bilmez: marka rengi (packages/tokens petrol 600) sabit yazılır.
        p.insert(1, f'<p style="margin:0 0 16px"><a href="{url}" style="display:inline-block;padding:12px 20px;'
                    f'border-radius:8px;background:#0D6B64;color:#fff;text-decoration:none;font-weight:600">'
                    f'{html.escape(link[0])}</a></p>'
                    f'<p style="margin:0 0 16px;font-size:14px;word-break:break-all" dir="ltr">{url}</p>')
    body = (f'<!doctype html><html lang="{m.locale}" dir="{m.dir}"><head><meta charset="utf-8">'
            f'<title>{html.escape(title)}</title></head>'
            f'<body style="margin:0;padding:24px;font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;'
            f'color:#1A1A18;background:#fff"><div style="max-width:560px;margin:0 auto">'
            f'<h1 style="font-size:20px;margin:0 0 16px">{html.escape(title)}</h1>{"".join(p)}</div></body></html>')
    return text, body


def _sent_last_hour(db: Session, club_id, email: str | None = None) -> int:
    q = select(func.count()).select_from(AuditEvent).where(
        AuditEvent.action == "club.invite_email", AuditEvent.club_id == club_id,
        AuditEvent.occurred_at >= utcnow() - timedelta(hours=1))
    if email is not None:
        q = q.where(AuditEvent.details["email"].astext == email)
    return db.scalar(q) or 0


def send_invitation(db: Session, inv: Invitation, club: Club, token: str) -> tuple[SendResult, str | None]:
    """Davet bağlantısını davetlinin dilinde gönderir: (sonuç, hata kodu). Hata fırlatmaz. Çağıran denetim kaydını yazar."""
    if not st.load(db, st.SmtpSettings).enabled:
        return "off", None
    if _sent_last_hour(db, club.id) >= CLUB_HOURLY or _sent_last_hour(db, club.id, inv.email) >= ADDRESS_HOURLY:
        return "limited", None
    m = Messages(inv.locale)
    args = {"club": club.name, "role": m.t(f"email.role.{inv.role}")}
    url = f"{get_settings().web_url}/{inv.locale}/invite#{token}"
    text, body = render(
        m, m.t("email.invite.title", **args),
        [m.t("email.invite.body", **args),
         m.t("email.invite.expires", date=m.date(inv.expires_at.strftime("%d.%m.%Y"))),
         m.t("email.invite.ignore")],
        (m.t("email.invite.button"), url),
    )
    try:
        send(db, inv.email, m.t("email.invite.subject", **args), text, body, inv.locale)
    except EmailError as exc:
        return "failed", exc.code
    return "sent", None


def send_test(db: Session, to: str, locale: str) -> None:
    m = Messages(locale)
    text, body = render(m, m.t("email.test.title"), [m.t("email.test.body")])
    send(db, to, m.t("email.test.title"), text, body, m.locale)
