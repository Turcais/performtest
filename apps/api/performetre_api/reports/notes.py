"""
Motorun rapora yazdığı Türkçe açıklama notları → rapor dili.

Eski motor bazı cümleleri hesapla birlikte üretir ("9 yaş için norm satırı yok — en yakın 10 yaş normu
kullanıldı"). Her cümlenin kalıbı `coach.note.*` anahtarının YERLEŞİK Türkçe metnidir: kalıptaki yer tutucular
metinden geri okunur, cümle aynı anahtarla rapor dilinde yeniden yazılır. Kalıbı olmayan metin Türkçe kalır;
tests/test_reports.py motorun ürettiği her notun bir kalıba uyduğunu denetler.
"""
from __future__ import annotations

import re
from functools import cache

from .messages import Messages, catalog

PREFIX = "coach.note."
_Z_SUFFIX = re.compile(r"^(.*?) \(Z ([+\-−]?\d+\.\d+)\)$", re.S)
_SEX = {"kadın": "female", "erkek": "male"}


def _pattern(template: str) -> re.Pattern[str]:
    out, seen = [], set()
    for i, part in enumerate(re.split(r"\{(\w+)\}", template)):
        if i % 2 == 0:
            out.append(re.escape(part))
        elif part in seen:
            out.append(f"(?P={part})")
        else:
            seen.add(part)
            out.append(f"(?P<{part}>.+?)")
    return re.compile("".join(out), re.S)


@cache
def patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """(anahtar, kalıp); uzun kalıp önce (kısa olan, uzunun başıyla karışmasın)."""
    rows = [(k, v) for k, v in catalog("tr").items() if k.startswith(PREFIX)]
    return tuple((k, _pattern(v)) for k, v in sorted(rows, key=lambda r: -len(r[1])))


def match(text: str) -> tuple[str, dict[str, str]] | None:
    for key, pattern in patterns():
        if m := pattern.fullmatch(text):
            return key, m.groupdict()
    return None


def translate(m: Messages, text: str) -> str:
    """Bir ya da " · " ile birleştirilmiş notlar."""
    if not text:
        return text
    return " · ".join(_one(m, part) for part in text.split(" · "))


def _one(m: Messages, text: str) -> str:
    z = _Z_SUFFIX.match(text)
    body, suffix = (z[1], f" (Z {m.localized(z[2])})") if z else (text, "")
    found = match(body)
    if found is None:
        return text
    key, args = found
    if "sex" in args:
        args["sex"] = m.t("coach.sexInline", sex=_SEX.get(args["sex"], "male"))
    return m.t(key, **args) + suffix
