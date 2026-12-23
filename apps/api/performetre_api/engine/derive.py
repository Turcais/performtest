"""
Türetilen değerler: bütün giriş yollarının (tek test, saha modu, kayıt düzelt) ortak kapısı.

SWFT dışındaki testlerde eski `norm.turetilmis_degerler`. SWFT'nin formülü de eskisi (`norm.swft_turetilmis`);
farkı: girdisi eksik değer yazılmaz. Eski ekran üç periyodu ve iki nabzı birlikte istediği için eksik kayıt
oluşmuyordu; saha modunda kısmi kayıt normaldir ve eksik periyotla hesaplanan indeks yanıltır.
"""
from __future__ import annotations

from typing import Any

from . import load

PERIODS = tuple(f"Periyot {i} Atış Sayısı" for i in (1, 2, 3))
HEART_RATES = ("HR0 (bpm)", "HR1-dk (bpm)")


def is_swft(test: str) -> bool:
    norm = load("norm")
    return norm.kanonik_test(test) == norm.SWFT_TEST


def derive(test: str, values: dict[str, Any], profile: dict[str, Any], weight: float) -> tuple[dict[str, Any], list[str]]:
    """(türetilenler, hesaplama notları)."""
    norm, ortak = load("norm"), load("ortak")
    if not is_swft(test):
        return norm.turetilmis_degerler(test, values, profile, weight)

    def entered(keys: tuple[str, ...]) -> bool:
        return all(ortak._girildi(values.get(k)) and str(values.get(k)).strip() for k in keys)

    if not entered(PERIODS):
        return {}, []
    out = norm.swft_turetilmis(values, weight)
    if weight <= 0:
        out.pop("TnThrows/BM")
    if not entered(HEART_RATES) or out["Toplam Atış (TnThrows)"] <= 0:
        out.pop("SWFT Index")
    return out, []
