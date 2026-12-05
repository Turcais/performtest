"""
Sunucuda PDF: raporun HTML'i başsız Chromium ile A4'e yazdırılır (eski `disa_aktarma._tarayici_ile`, aynı
bayraklar ve toplam süre sınırı; `@page` / `@media print` kuralları rapor CSS'inde).

Sunucu sertleştirmesi (eski masaüstü yoluna ek):
- Yazdırılan belgeye CSP eklenir: betik yok, ağ yok (yalnız satır içi stil ve data: görsel).
- Betik, belgeye eklenen CSP ile engellenir (`default-src 'none'`; `--blink-settings=scriptEnabled=false`
  yeni başsız kipte yazdırmayı bozduğu için kullanılmaz), ağ isteği yok (`--host-resolver-rules`).
- Aynı anda en çok `pdf_max_concurrent` yazdırma; dolu ise beklemeden 503 (kaynak tükenmesine karşı).
- Konteynerde (ayrıcalıksız kullanıcı, kullanıcı ad alanı yok) Chromium'un kendi kum havuzu çalışamaz;
  `--no-sandbox` yalnız bu durumda ve yalnız kendi ürettiğimiz, kaçışlı HTML için kullanılır.
"""
from __future__ import annotations

import shutil
import threading
from functools import cache

from ..config import get_settings
from ..engine import load

PRINT_CSP = ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
             'style-src \'unsafe-inline\'; img-src data:">')

_FLAGS = ("--no-sandbox", "--disable-dev-shm-usage",
          "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking", "--disable-sync",
          "--metrics-recording-only", "--mute-audio")


class PdfUnavailable(RuntimeError):
    """Yazdırıcı yok, meşgul ya da süre doldu."""


@cache
def _slots() -> threading.BoundedSemaphore:
    return threading.BoundedSemaphore(max(1, get_settings().pdf_max_concurrent))


def browser_path() -> str | None:
    configured = get_settings().chromium_path
    if configured:
        return configured if shutil.which(configured) or _exists(configured) else None
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _exists(path: str) -> bool:
    import os

    return os.path.isfile(path) and os.access(path, os.X_OK)


def with_print_csp(html: str) -> str:
    return html.replace("<head>", "<head>" + PRINT_CSP, 1)


def html_to_pdf(html: str) -> bytes:
    path = browser_path()
    if not path:
        raise PdfUnavailable("pdf.unavailable")
    slots = _slots()
    if not slots.acquire(blocking=False):
        raise PdfUnavailable("pdf.busy")
    try:
        data = load("disa_aktarma")._tarayici_ile(with_print_csp(html), tarayici=[path, *_FLAGS],
                                                   sure=get_settings().pdf_timeout_seconds)
    finally:
        slots.release()
    if not data or data[:4] != b"%PDF":
        raise PdfUnavailable("pdf.failed")
    return data


def file_name(*parts: str) -> str:
    """Eski `guvenli_dosya_adi` + GGAAYYYY + .pdf (ör. Veli_raporu_Elif_Demo_05122026.pdf)."""
    d = load("disa_aktarma")
    return d.guvenli_dosya_adi(*parts, d.tarih_eki()) + ".pdf"
