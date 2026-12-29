"""
Sonuçlar ekranı (Faz 3): eski `olcut/sayfalar/sonuclar.py` dört soru kartının ve ayrıntılı analizin VERİSİ.

Hesap motorundur (gelisim_ozeti, grup_ici_konum, veli_aralik_konumu, sporcu_z_profili, rapor_verisi); burada
yalnız eski sayfanın yaptığı seçim ve süzme yapılır, sonuç dilden bağımsız kodlarla döner (cümleleri web 7
dilde kurar). Eski sayfadaki kurallar aynen:
- Oturum süzgeci gelişim, özet kutuları ve güçlü yönlere uygulanır; yaşıt konumu ve branş bütün kayıtlarla.
- Yaşıt kartı yalnız `veli_konum_uygun` ise (yaş ≥ 11, n ≥ 20, yön tanımlı, vücut ölçüsü değil). Havuzdaki
  öbür sporcuların değerleri YANITA GİRMEZ: yalnız P10–P90, sporcunun kendi değeri ve (n ≥ 20) yüzdelik.
- Branş kartı en az BRANS_EN_AZ_NITELIK farklı nitelik; "ayırt edilemez" ise grup adı yok (Paket 38p).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Athlete, InterestSurvey, TestResult, TestSession
from . import frames, growth, load
from .catalog import CARD_CODES

# Eski sayfanın sabitleri (olcut/sayfalar/sonuclar.py; sayfa modülü streamlit ister, API'de yüklenmez).
BRANS_EN_AZ_NITELIK = 5

# Nitelik kodları katalogla aynı (web çevirileri `catalog.card.*`).
QUALITY_CODES = {ad: kod for ad, kod in CARD_CODES.items() if kod != "other"}
SPORT_GROUP_CODES = {"Top sporları": "ball", "Dans": "dance", "Jimnastik": "gymnastics",
                     "Dövüş sporları": "martial", "Raket sporları": "racket", "Yüzme": "swimming"}
_STATE = {"ust": "strong", "orta": "middle", "alt": "develop"}


def _iso(dmy: str | None) -> str | None:
    if not dmy:
        return None
    try:
        return datetime.strptime(dmy, "%d.%m.%Y").date().isoformat()
    except ValueError:
        return None


def _direction(yon: bool | None) -> str | None:
    return None if yon is None else ("lower_better" if yon else "higher_better")


def _f(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


# ── Eski sayfanın yardımcıları (aynen) ─────────────────────────────────────


def nitelik_durumlari(zp: dict | None) -> list[dict[str, Any]]:
    """Eski `sonuclar.nitelik_durumlari`: nitelik başına normatif seviye (1-6) ortalaması, her testten en iyisi."""
    k = load("katalog_islemleri")
    tema = load("tema")
    raporlar = load("raporlar")
    gruplar: dict[str, dict[str, int]] = {}
    for r in (zp or {}).get("satirlar", []):
        if r.get("Tür") != "Performans" or not r.get("Kategori"):
            continue
        sev = tema.kategori_bilgisi(r["Kategori"])["seviye"]
        kart = k.nitelik_karti(r["Test"])
        if sev is None or kart in (k.NITELIK_DIGER, "Vücut ölçüleri"):
            continue
        g = gruplar.setdefault(kart, {})
        g[r["Test"]] = max(g.get(r["Test"], 0), sev)
    sonuc = []
    for kart, _ in k.NITELIK_KARTLARI:
        if kart in gruplar:
            s = list(gruplar[kart].values())
            ort = sum(s) / len(s)
            sonuc.append({"nitelik": kart, "seviye": round(ort, 1), "test_sayisi": len(s),
                          "durum": raporlar._veli_duzeyi(ort)})
    return sonuc


def yasit_yetersiz(k: dict) -> tuple[str, dict[str, Any]] | None:
    """Eski `sonuclar.yasit_yetersiz_nedeni`, kodla: (neden, argümanlar); kart gösterilebiliyorsa None."""
    analiz = load("analiz")
    katalog = load("katalog_islemleri")
    if k.get("durum") != "tamam":
        return "not_enough_data", {"n": k.get("n", 0)}
    if katalog.test_niteligi(k["test"]) == "antropometri":
        return "body_measure", {}
    if k.get("yas") is None or k["yas"] < analiz.VELI_KONUM_EN_AZ_YAS:
        return "under_age", {"min_age": analiz.VELI_KONUM_EN_AZ_YAS}
    if k["n"] < analiz.GRUP_KONUM_YUZDELIK_N:
        return "small_group", {"min_n": analiz.GRUP_KONUM_YUZDELIK_N, "n": k["n"]}
    if k.get("yon") is None:
        return "no_direction", {}
    return None


def varsayilan_cift(ozetler: list[dict]) -> int | None:
    """Eski `varsayilan_gelisim_cifti`: en çok ölçümü olan, eşitse son ölçümü en yeni olan."""
    ortak = load("ortak")

    def anahtar(o: dict) -> tuple[int, date]:
        t = ortak._tarih_gunu(o["olcumler"][-1][0]) if o["olcumler"] else None
        return (len(o["olcumler"]), t or date.min)

    return max(range(len(ozetler)), key=lambda i: anahtar(ozetler[i])) if ozetler else None


# ── Veri ────────────────────────────────────────────────────────────────────


def _frames(db: Session, club_id: uuid.UUID, session_id: uuid.UUID | None) -> tuple[frames.EngineData,
                                                                                   frames.EngineData]:
    """(bütün kayıtlar, oturumla süzülmüş kayıtlar) — aynı sporcu anahtarlarıyla."""
    athletes = db.scalars(select(Athlete).where(Athlete.club_id == club_id)
                          .order_by(Athlete.created_at, Athlete.id)).all()
    results = db.scalars(select(TestResult).where(TestResult.club_id == club_id, TestResult.deleted_at.is_(None))
                         .order_by(TestResult.created_at, TestResult.source_row, TestResult.id)).all()
    sessions = {s.id: s for s in db.scalars(select(TestSession).where(TestSession.club_id == club_id))}
    surveys = db.scalars(select(InterestSurvey).where(InterestSurvey.club_id == club_id)
                         .order_by(InterestSurvey.created_at, InterestSurvey.id)).all()
    full = frames.build(athletes, results, sessions, surveys)
    if session_id is None:
        return full, full
    return full, frames.build(athletes, [r for r in results if r.session_id == session_id], sessions, surveys)


def _with_dates(df):
    import pandas as pd

    df = df.copy()
    if not df.empty:
        df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    else:
        df["Tarih_dt"] = pd.Series(dtype="datetime64[ns]")
    return df


def _pair_out(o: dict) -> dict[str, Any]:
    return {
        "test": o["test"], "variable": o["degisken"], "unit": o["birim"] or "",
        "direction": _direction(o["yon"]),
        "measurements": [{"date": _iso(t), "value": v} for t, v in o["olcumler"]],
        "first": bool(o["ilk"]), "diff": _f(o["fark"]), "percent": _f(o["yuzde"]),
        "good_direction": o["iyi_yonde"],
    }


def _peers_out(k: dict) -> dict[str, Any]:
    raporlar = load("raporlar")
    if raporlar.veli_konum_uygun(k):
        return {"available": True, "n": k["n"], "low": k["p10"], "high": k["p90"], "value": k["deger"],
                "unit": k["birim"] or "", "position": raporlar.veli_aralik_konumu(k),
                "percentile": k.get("yuzdelik"), "sex": frames_sex(k.get("cinsiyet")),
                "age_band": list(k["bant"]) if k.get("bant") else None}
    neden = yasit_yetersiz(k) or ("not_enough_data", {"n": k.get("n", 0)})
    return {"available": False, "reason": neden[0], "reason_args": neden[1]}


def frames_sex(tr: str | None) -> str | None:
    return {v: k for k, v in frames.SEX_TR.items()}.get(tr or "")


def _branch_out(v: dict, covered: list[str]) -> dict[str, Any]:
    analiz = load("analiz")
    esl = v.get("esl") or {}
    out: dict[str, Any] = {"required_qualities": BRANS_EN_AZ_NITELIK, "covered": covered,
                           "threshold": analiz.ESLESTIRME_AYIRT_ESIGI}
    if len(covered) < BRANS_EN_AZ_NITELIK:
        k = load("katalog_islemleri")
        missing = [QUALITY_CODES[ad] for ad, _ in k.NITELIK_KARTLARI if QUALITY_CODES[ad] not in covered]
        return {**out, "status": "too_few_qualities", "missing": missing}
    if not esl.get("uygun"):
        return {**out, "status": "unavailable", **_branch_reason(v, esl)}
    distances = [{"group": SPORT_GROUP_CODES[g], "distance": d} for g, d in esl["siralama"]]
    base = {**out, "spread": esl["yayilim"], "distances": distances, "variables_used": len(esl["kullanilan"]),
            "excluded_by_age": list(esl.get("dislanan_yas") or [])}
    if esl.get("ayirt_edilemez"):
        return {**base, "status": "indistinguishable", "window": []}
    return {**base, "status": "ok", "window": [SPORT_GROUP_CODES[g] for g in analiz.fiziksel_pencere(esl)]}


def _branch_reason(v: dict, esl: dict) -> dict[str, Any]:
    """Motorun Türkçe nedeni → kod (aynı koşullar, aynı sırayla; metin `reason_tr` olarak da döner)."""
    analiz = load("analiz")
    lo, hi = analiz.ESLESTIRME_YAS_ARALIGI
    age = _f((v.get("bilgi") or {}).get("Yaş"))
    if age is None:
        code, args = "no_age", {}
    elif not lo <= int(age) <= hi:
        code, args = "age_out_of_range", {"min_age": lo, "max_age": hi, "age": int(age)}
    else:
        code, args = "too_few_tests", {"min": analiz.ESLESTIRME_EN_AZ_DEGISKEN, "count": len(esl.get("kullanilan") or [])}
    return {"reason": code, "reason_args": args, "reason_tr": esl.get("neden")}


def _interest_out(v: dict) -> dict[str, Any] | None:
    pen = v.get("pen")
    if not pen:
        return None
    codes = lambda xs: [SPORT_GROUP_CODES.get(g, g) for g in xs or []]  # noqa: E731
    return {"likes": codes(pen.get("seviyor")), "physical": codes(pen.get("fiziksel")),
            "both": codes(pen.get("kesisim")), "physical_indistinguishable": bool(pen.get("fiziksel_ayirt_edilemez")),
            "scores": {SPORT_GROUP_CODES.get(g, g): _f(s) for g, s in (v.get("puan") or {}).items()}}


def _norm_rows(zp: dict | None) -> list[dict[str, Any]]:
    tema = load("tema")
    rows = []
    for r in (zp or {}).get("satirlar", []):
        level = tema.kategori_bilgisi(r["Kategori"])["seviye"] if r.get("Kategori") else None
        rows.append({
            "test": r.get("Test"), "variable": r.get("Değişken"), "value": _f(r.get("Değer")),
            "date": _iso(r.get("Tarih")), "norm_age": r.get("Norm yaşı"), "percentile": _f(r.get("Performans persentili")),
            "level": level, "z": _f(r.get("Z")),
            "kind": "performance" if r.get("Tür") == "Performans" else "descriptive",
            "note_tr": r.get("Not") or None,
        })
    return rows


def _composites(v: dict) -> list[dict[str, Any]]:
    out = []
    for name, b in (v.get("bilesikler") or {}).items():
        out.append({"name": name, "value": _f(b.get("deger")), "missing": list(b.get("eksik") or []),
                    "notes_tr": list(b.get("notlar") or [])})
    return out


def results_overview(db: Session, athlete: Athlete, session_id: uuid.UUID | None = None) -> dict[str, Any]:
    import pandas as pd

    from .service import jsonable, report_data

    analiz = load("analiz")
    norm = load("norm")
    katalog = load("katalog_islemleri")
    full, scoped = _frames(db, athlete.club_id, session_id)
    key = full.keys[athlete.id]
    df_tum, df_test = _with_dates(full.test), _with_dates(scoped.test)
    df_s = df_test[df_test["Sporcu"] == key] if not df_test.empty else df_test

    v = report_data(full, athlete.id)
    ciftler = analiz.rapor_konum_degiskenleri(df_test, key)
    ozetler = [analiz.gelisim_ozeti(df_test, key, t, d) for t, d in ciftler]
    pairs = []
    for (t, d), o in zip(ciftler, ozetler, strict=True):
        k = analiz.grup_ici_konum(df_tum, full.sporcular, key, t, d)
        # Gelişim eğrisi bütün ölçümlerle çizilir (oturum süzgeci yalnız kartları daraltır).
        whole = o if session_id is None else analiz.gelisim_ozeti(df_tum, key, t, d)
        pairs.append({**_pair_out(o), "peers": _peers_out(k), "curve": growth.curve(v["bilgi"], whole)})

    notes = 0
    if "Notlar" in df_s.columns:
        n = df_s["Notlar"].fillna("").astype(str).str.strip()
        notes = int(((n != "") & (n != "nan")).sum())
    last = df_s["Tarih_dt"].max() if not df_s.empty else pd.NaT

    zp = norm.sporcu_z_profili(df_test, key, bilgi=v["bilgi"])     # eski sayfa: süzülmüş tabloyla

    covered = sorted({katalog.nitelik_karti(t) for t in df_s["Test"].unique()} - {katalog.NITELIK_DIGER}) \
        if not df_s.empty else []
    strengths = [{"quality": QUALITY_CODES[d["nitelik"]], "level": d["seviye"], "tests": d["test_sayisi"],
                  "state": _STATE[d["durum"]]} for d in nitelik_durumlari(zp)]

    return jsonable({
        "athlete_id": str(athlete.id),
        "session_id": str(session_id) if session_id else None,
        "summary": {"tests": int(df_s["Test"].nunique()) if not df_s.empty else 0, "measurements": int(len(df_s)),
                    "improving_tests": len({o["test"] for o in ozetler if o.get("iyi_yonde") is True}),
                    "noted_measurements": notes,
                    "last_measured_on": last.date().isoformat() if pd.notna(last) else None},
        "pairs": pairs,
        "default_pair": varsayilan_cift(ozetler),
        "strengths": strengths,
        "branch": _branch_out(v, [QUALITY_CODES[c] for c in covered]),
        "analysis": {
            "norms": _norm_rows(zp),
            "composites": _composites(v),
            "interest": _interest_out(v),
            "limits_tr": [list(x) for x in (v.get("sinirlar") or [])],
            "sources": list(v.get("kaynaklar") or []),
        },
    })

