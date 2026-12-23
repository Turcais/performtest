"""
Rapor metinleri: `packages/i18n/reports/<dil>.json` (Türkçe kaynak + 6 dil, web metinleriyle aynı kurallar ve
aynı test: anahtar kümesi ve yer tutucular her dilde aynı). Klasör `PERFORMETRE_MESSAGES_ROOT` ile verilir;
verilmezse depo içindeki yer.

Sayı ve tarih biçimi dile göre (web'deki Intl çıktısıyla aynı ayırıcı ve ay adları). Türkçe, eski Ölçüt
raporuyla bayt bayt aynı kalsın diye eski biçimi kullanır (gg.aa.yyyy, ondalık virgül, en çok 2 ondalık).
"""
from __future__ import annotations

import json
import os
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from . import icu

LOCALES = ("tr", "en", "de", "fr", "es", "ru", "ar")
DEFAULT_LOCALE = "tr"
RTL_LOCALES = frozenset({"ar"})

# Intl.NumberFormat(locale) ondalık ayırıcısı (Node 22 / ICU ile denetlendi)
DECIMAL = {"tr": ",", "en": ".", "de": ",", "fr": ",", "es": ",", "ru": ",", "ar": "."}

# Intl.DateTimeFormat(locale, {month: "short"}) — grafik ay etiketi ("Eyl 26")
MONTHS_SHORT = {
    "tr": ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "de": ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."),
    "fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."),
    "es": ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"),
    "ru": ("янв.", "февр.", "март", "апр.", "май", "июнь", "июль", "авг.", "сент.", "окт.", "нояб.", "дек."),
    "ar": ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر",
           "ديسمبر"),
}

# Intl dateStyle "medium" içindeki ay adı (Rusçada ilgi hâli: "5 сент. 2026 г.")
_MONTHS_IN_DATE = {
    "en": MONTHS_SHORT["en"], "fr": MONTHS_SHORT["fr"], "es": MONTHS_SHORT["es"],
    "ru": ("янв.", "февр.", "мар.", "апр.", "мая", "июн.", "июл.", "авг.", "сент.", "окт.", "нояб.", "дек."),
}


def messages_root() -> Path:
    env = os.environ.get("PERFORMETRE_MESSAGES_ROOT")
    root = Path(env) if env else Path(__file__).resolve().parents[4] / "packages" / "i18n" / "reports"
    if not (root / f"{DEFAULT_LOCALE}.json").is_file():
        raise RuntimeError(f"Rapor metinleri bulunamadı: {root} (PERFORMETRE_MESSAGES_ROOT)")
    return root


def flatten(tree: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in tree.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten(v, key))
        else:
            out[key] = v
    return out


@cache
def catalog(locale: str) -> dict[str, str]:
    if locale not in LOCALES:
        raise ValueError(f"desteklenmeyen dil: {locale}")
    with open(messages_root() / f"{locale}.json", encoding="utf-8") as fh:
        return flatten(json.load(fh))


# Yöneticinin düzelttiği metinler (Faz 4d, text_service): dil → {anahtar: metin}. Yerinde değişmez, bütünüyle değişir.
_overrides: dict[str, dict[str, str]] = {}


def set_overrides(overrides: dict[str, dict[str, str]]) -> None:
    global _overrides
    _overrides = overrides


def effective(locale: str) -> dict[str, str]:
    """Yerleşik metin + düzeltmeler. `catalog()` yerleşik kalır: motorun Türkçe adlarını anahtara o bağlar."""
    changed = _overrides.get(locale)
    return {**catalog(locale), **changed} if changed else catalog(locale)


def parse_date(text: Any) -> date | None:
    """Motorun tarih metni "gg.aa.yyyy" (ya da ISO) → date."""
    s = str(text or "").strip()
    try:
        if len(s) >= 10 and s[2] == "." and s[5] == ".":
            return date(int(s[6:10]), int(s[3:5]), int(s[0:2]))
        if len(s) >= 10 and s[4] == "-":
            return date.fromisoformat(s[:10])
    except ValueError:
        return None
    return None


class Messages:
    """Bir dilin rapor metinleri ve biçimleyicileri."""

    def __init__(self, locale: str):
        self.locale = locale if locale in LOCALES else DEFAULT_LOCALE
        self._cat = effective(self.locale)
        self.rtl = self.locale in RTL_LOCALES
        self.dir = "rtl" if self.rtl else "ltr"

    def has(self, key: str) -> bool:
        return key in self._cat

    def raw(self, key: str) -> str:
        return self._cat[key]

    def t(self, key: str, **args: Any) -> str:
        """Düz metin (çağıran HTML'e kaçırır)."""
        return icu.format_message(self._cat[key], args, self.locale, number=self.int_text)

    def h(self, key: str, **args: Any) -> str:
        """HTML: argümanlar kaçırılır, iletideki küçük biçimlendirme (<b>) kalır."""
        return icu.format_message(self._cat[key], args, self.locale, html=True, number=self.int_text)

    # ── Sayı ──
    def int_text(self, x: Any) -> str:
        """Sayım (n, gün, test sayısı): basamak ayırıcısız, eski rapordaki gibi."""
        f = float(x)
        return str(int(f)) if f.is_integer() else self.num(f)

    def _dec(self, text: str) -> str:
        return text.replace(".", DECIMAL[self.locale])

    def num(self, x: Any) -> str:
        """Ölçüm değeri: en çok 2 ondalık (eski _konum_sayi)."""
        return self._dec(f"{round(float(x), 2):g}")

    def num1(self, x: Any) -> str:
        """En çok 1 ondalık (aralık sınırı)."""
        return self._dec(f"{round(float(x), 1):g}")

    def fixed(self, x: Any, digits: int) -> str:
        return self._dec(f"{float(x):.{digits}f}")

    def localized(self, text: str) -> str:
        """Eski raporun noktalı yazdığı sayı ("−0.52"): Türkçede aynen, öbür dillerde dilin ayırıcısıyla."""
        return text if self.locale == "tr" else self._dec(text)

    def percent(self, text: str) -> str:
        """Yüzde işareti dile göre: %38 · 38% · 38 %."""
        if self.locale == "tr":
            return f"%{text}"
        return f"{text}%" if self.locale in ("en", "ar") else f"{text}\u00a0%"

    # ── Tarih ──
    def date(self, text: Any) -> str:
        """Motorun "gg.aa.yyyy" tarihini dilin kısa biçimine çevirir; Türkçede aynen (eski rapor)."""
        if self.locale == "tr":
            return str(text or "")
        d = parse_date(text)
        if d is None:
            return str(text or "")
        if self.locale == "en":
            return f"{_MONTHS_IN_DATE['en'][d.month - 1]} {d.day}, {d.year}"
        if self.locale == "de":
            return f"{d.day:02d}.{d.month:02d}.{d.year}"
        if self.locale in ("fr", "es"):
            return f"{d.day} {_MONTHS_IN_DATE[self.locale][d.month - 1]} {d.year}"
        if self.locale == "ru":
            return f"{d.day} {_MONTHS_IN_DATE['ru'][d.month - 1]} {d.year} г."
        if self.locale == "ar":
            return f"{d.day:02d}‏/{d.month:02d}‏/{d.year}"
        return str(text)

    def month_label(self, text: Any) -> str:
        """Grafik ekseni: "Eyl 26" (eski rapor: TR_AY_KISA + yılın son iki hanesi)."""
        s = str(text or "")
        try:
            return f"{MONTHS_SHORT[self.locale][int(s[3:5]) - 1]} {s[8:10]}"
        except (ValueError, IndexError):
            return ""

    # ── Birim ──
    def unit(self, code: str) -> str:
        key = f"units.{code}"
        return self._cat.get(key, code) if code else ""
