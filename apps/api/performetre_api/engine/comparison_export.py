"""
Karşılaştırma dışa aktarımı (eski Paket 38i): ekrandaki sonuç olduğu gibi yazılır, hesap yeniden yapılmaz.

Tablolar eski `*_disa` fonksiyonlarından gelir (sıra/yüzdelik sütunu yok; çeyrekler yalnız her grupta n ≥ 20;
11 yaş altında yön yalnız arttı/azaldı). Türkçede çıktı eski uygulamanınkiyle BAYT BAYT aynıdır (aynı fonksiyonlar:
UTF-8 BOM, ";" ayırıcı, ondalık virgül, formül koruması). Öbür dillerde sütun adları, sayfa adları ve sözcük
hücreleri (yön, cinsiyet, etki, yöntem) `packages/i18n/reports/<dil>.json` → `comparison.*` ile çevrilir; ondalık
ayırıcı dilin ayırıcısıdır; test ve değişken adları katalog çevirisinden gelir, sporcu adı olduğu gibi kalır.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from ..reports.messages import DECIMAL, Messages
from . import load
from .catalog_text import TURKISH, Translator

# Eski sütun adı → ileti anahtarı (comparison.columns.*)
COLUMNS = {
    "Sporcu": "athlete", "Grup": "group", "Yaş": "age", "Cinsiyet": "sex", "Test": "test", "Değişken": "variable",
    "Birim": "unit", "Ölçüm tarihi": "measuredOn", "Oturum": "session", "Değer": "value", "Z": "z", "n": "n",
    "Ortalama": "mean", "En küçük": "min", "En büyük": "max", "P25": "p25", "P75": "p75",
    "Önce oturum": "beforeSession", "Sonra oturum": "afterSession", "Önce": "before", "Sonra": "after",
    "Fark": "diff", "Yön": "direction", "Yöntem": "method", "W": "w", "p": "p", "Etki büyüklüğü r": "effectR",
    "Etki": "effect", "Not": "note", "p (Wilcoxon)": "pWilcoxon",
}
_VERDICT = {"daha iyi": "better", "daha kötü": "worse", "değişmedi": "same", "arttı": "increased", "azaldı": "decreased"}
_SEX = {"Kadın": "female", "Erkek": "male"}
_EFFECT = {"ihmal edilebilir": "negligible", "küçük": "small", "orta": "medium", "büyük": "large"}
_METHOD = {"kesin": "exact", "normal yaklaşım": "normal"}
MEDIA = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv; charset=utf-8"}


def _cell(column: str, v: Any, m: Messages, names: Translator) -> Any:
    if not isinstance(v, str):
        return v
    if column == "Yön":
        mark, _, word = v.partition(" ")
        return f"{mark} {m.t(f'comparison.verdict.{_VERDICT[word]}')}" if word in _VERDICT else v
    if column == "Cinsiyet" and v in _SEX:
        return m.t(f"comparison.sex.{_SEX[v]}")
    if column == "Etki" and v in _EFFECT:
        return m.t(f"comparison.effect.{_EFFECT[v]}")
    if column == "Yöntem" and v in _METHOD:
        return m.t(f"comparison.method.{_METHOD[v]}")
    if column == "Test" and v == "Wilcoxon işaretli sıra":
        return m.t("comparison.wilcoxon")
    if column in ("Test", "Değişken"):
        return names.text(v)
    if column == "Birim":
        return m.unit(v)
    if column == "Ölçüm tarihi":
        return m.date(v)
    return v


def localize(table: pd.DataFrame, m: Messages, names: Translator, insufficient: dict | None = None) -> pd.DataFrame:
    """Türkçede tablo aynen; öbür dillerde sözcük hücreleri ve sütun adları çevrilir."""
    if m.locale == "tr" or table is None or table.empty:
        return table
    t = table.copy()
    for c in t.columns:
        if c == "Not" and insufficient is not None:
            t[c] = m.t("comparison.insufficient", k=insufficient["n"], min=insufficient["min"])
        elif t[c].dtype == object or pd.api.types.is_string_dtype(t[c]):
            t[c] = t[c].map(lambda v, c=c: _cell(c, v, m, names)).astype(object)
    return t.rename(columns={c: m.t(f"comparison.columns.{COLUMNS[c]}") for c in t.columns if c in COLUMNS})


def to_csv(table: pd.DataFrame, m: Messages) -> bytes:
    da = load("disa_aktarma")
    if m.locale == "tr":
        return da.tablo_csv(table)
    text = da.formul_korumasi(table).to_csv(index=False, sep=";", decimal=DECIMAL[m.locale], lineterminator="\r\n")
    return ("﻿" + text).encode("utf-8")


def to_xlsx(sheets: dict[str, pd.DataFrame], m: Messages) -> bytes:
    da = load("disa_aktarma")
    names = {"Sonuçlar": "results", "Grup özeti": "groups", "İstatistik": "stats"}
    return da.tablo_xlsx({m.t(f"comparison.sheets.{names[k]}"): v for k, v in sheets.items()})


def file_name(kind: str, fmt: str) -> str:
    da = load("disa_aktarma")
    return f"{da.guvenli_dosya_adi('Karsilastirma', kind, da.tarih_eki())}.{fmt}"


def athletes_export(df: pd.DataFrame, r: dict, test: str, variable: str, sessions: tuple | None, fmt: str,
                    m: Messages, names: Translator = TURKISH) -> bytes:
    """Eski ekran: Excel = "Sonuçlar" + "Grup özeti"; CSV = sonuç tablosu."""
    k = load("karsilastirma")
    disa = localize(k.sporcular_arasi_disa(df, r, test, variable, sessions), m, names)
    if fmt == "csv":
        return to_csv(disa, m)
    return to_xlsx({"Sonuçlar": disa, "Grup özeti": localize(k.grup_ozeti_disa(r), m, names)}, m)


def sessions_export(df: pd.DataFrame, r: dict, w: dict | None, test: str, variable: str, before: list[str],
                    after: list[str], fmt: str, m: Messages,
                    names: Translator = TURKISH) -> bytes:
    """Eski ekran: Excel = "Sonuçlar" + "İstatistik" (istatistik açıksa); CSV = sonuç + p ve r sütunları."""
    k = load("karsilastirma")
    disa = k.oturumlar_arasi_disa(r, test, variable, k.oturum_adlari(df, before), k.oturum_adlari(df, after))
    low = {"n": w["n"], "min": k.KARS_ISTATISTIK_EN_AZ_N} if w and w.get("yetersiz") else None
    if fmt == "csv":
        return to_csv(localize(k.csv_ile_istatistik(disa, w), m, names), m)
    return to_xlsx({"Sonuçlar": localize(disa, m, names), "İstatistik": localize(k.istatistik_disa(w), m, names, low)}, m)
