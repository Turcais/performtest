"""
Karşılaştırma (Faz 3): eski `olcut/karsilastirma.py` (hesap) ve `olcut/sayfalar/karsilastirma.py` (ekran kuralları).

Hesap motorundur; burada yalnız veri tabloları kurulur, sonuç dilden bağımsız kodlarla döner (cümleleri web 7 dilde
kurar). Üç bölüm:
- Genel (sporcular arası): Grup A / B, oturum süzgeci, ortak testler; sporcu başına son ölçüm; grup özeti
  (n ≥ 20 ise çeyrekler); karışık yaş/cinsiyette uyarı ve isteğe bağlı Z; 11 yaş altı sporcu varsa sıralama yok.
- Oturumlar arası: Önce / Sonra / Fark, yön testin yönünden (11 yaş altında yalnız arttı/azaldı); Wilcoxon işaretli
  sıra testi ve etki büyüklüğü yalnız değişen sporcu ≥ 6.
- Kulüpler arası: yalnız karşılaştırmaya onay vermiş, arşivde olmayan kulüpler (en az iki; seçili kulüp onaysızsa
  kilitli); yaş bandı × cinsiyet hücresi, değer yalnız n ≥ 10; en küçük/en büyük hiç yok; sporcu adı yok.

Eski `sporcular_arasi` ve `oturumlar_arasi` sporcu tablosunu dosyadan okur (`sporcu_ozellikleri(secili)`); motor
değiştirilmediği ve modül özniteliğini geçici değiştirmek eşzamanlı isteklerde kulüpler arası sızıntı demek olduğu
için bu iki fonksiyon burada AYNEN, tek farkla (sporcu tablosu parametre) yazılmıştır. Eşitlikleri
`tests/test_comparison.py` eski fonksiyonlarla dosya üzerinden denetler.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Athlete, Club, TestResult, TestSession
from . import frames, load

VERDICT = {"daha iyi": "better", "daha kötü": "worse", "değişmedi": "same", "arttı": "increased", "azaldı": "decreased"}
EFFECT = {"ihmal edilebilir": "negligible", "küçük": "small", "orta": "medium", "büyük": "large"}
METHOD = {"kesin": "exact", "normal yaklaşım": "normal"}
SEX = {"Kadın": "female", "Erkek": "male"}
MAX_SELECTION = 2000


def _k():
    return load("karsilastirma")


def _f(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def _iso(dmy: Any) -> str | None:
    s = str(dmy or "")
    if len(s) == 10 and s[2] == "." and s[5] == ".":
        return f"{s[6:10]}-{s[3:5]}-{s[0:2]}"
    return None


def _direction(yon: bool | None) -> str | None:
    return None if yon is None else ("lower_better" if yon else "higher_better")


# ── Eski hesap, sporcu tablosu parametreyle (aynen) ─────────────────────────


def sporcular_arasi(df, df_sporcu, test, degisken, grup_a, grup_b=(), oturumlar=None, z=False):
    """Eski `karsilastirma.sporcular_arasi`; tek fark: `sporcu_ozellikleri(secili, df_sporcu)`."""
    k = _k()
    secili = list(dict.fromkeys(list(grup_a) + list(grup_b)))
    ozellik = k.sporcu_ozellikleri(secili, df_sporcu)
    degerler = k.oturum_degerleri(df, test, degisken, list(oturumlar) if oturumlar else None, ayrintili=True)
    olcum = {s: dict(ozellik.get(s, {}), yas=k.olcum_yasi(ozellik.get(s, {}), d["test_yasi"], d["tarih"]))
             for s, d in degerler.items()}
    yasli = {s: olcum.get(s, ozellik.get(s, {})) for s in secili}
    birim = k.degisken_birimi(test, degisken)
    kucuk = k.kucuk_var_mi(yasli)
    yon = k.degisken_yonu(test, degisken)
    satirlar, olcumsuz, ozet = [], [], {}
    for grup, uyeler in (("A", grup_a), ("B", grup_b)):
        g = []
        for s in uyeler:
            if s not in degerler:
                olcumsuz.append(s)
                continue
            d = degerler[s]
            v, tarih, o = d["deger"], d["tarih"], olcum[s]
            satir = {"Grup": grup, "Sporcu": s, "Yaş": o.get("yas"), "Cinsiyet": o.get("cinsiyet") or "—",
                     "Ölçüm tarihi": tarih, "Değer": v, "Birim": birim}
            if z:
                zs = (k.yas_z_skoru(test, degisken, o.get("yas"), o.get("cinsiyet"), v, o.get("dogum"), d["tarih_dt"])
                      if o.get("yas") is not None and o.get("cinsiyet") in ("Erkek", "Kadın") else None)
                satir["Z"] = round(zs["z_performans"], 2) if zs and zs.get("z_performans") is not None else None
            g.append(satir)
        if kucuk or yon is None:
            g.sort(key=lambda r: r["Sporcu"])
        else:
            g.sort(key=lambda r: r["Değer"], reverse=not yon)
        satirlar += g
        if uyeler:
            ozet[grup] = k.grup_ozeti([r["Değer"] for r in g])
    return {"satirlar": satirlar, "ozet": ozet, "karisik": k.karisik_mi(yasli), "kucuk": kucuk,
            "olcumsuz": sorted(set(olcumsuz)), "birim": birim}


def oturumlar_arasi(df, df_sporcu, test, degisken, sol, sag):
    """Eski `karsilastirma.oturumlar_arasi`; tek fark: `sporcu_ozellikleri(..., df_sporcu)`."""
    k = _k()
    ham = k.oturumlar_arasi_fark(df, test, degisken, list(sol), list(sag))
    ozellik = k.sporcu_ozellikleri([r["Sporcu"] for r in ham], df_sporcu)
    sonra = k.oturum_degerleri(df, test, degisken, list(sag), ayrintili=True)
    yasli = {s: dict(o, yas=k.olcum_yasi(o, sonra.get(s, {}).get("test_yasi"), sonra.get(s, {}).get("tarih")))
             for s, o in ozellik.items()}
    satirlar = []
    for r in ham:
        o = yasli.get(r["Sporcu"], {})
        yorum = r["Yorum"]
        if (o.get("yas") is None or o["yas"] < k.KARS_SIRALAMA_EN_AZ_YAS) and yorum in ("daha iyi", "daha kötü"):
            yorum = "arttı" if r["Fark"] > 0 else "azaldı"
        satirlar.append({"Sporcu": r["Sporcu"], "Yaş": o.get("yas"), "Önce": r["Önceki"], "Sonra": r["Sonraki"],
                         "Fark": r["Fark"], "Yön": f"{k.KARS_YON_ISARETI[yorum]} {yorum}", "Yorum": yorum})
    return {"satirlar": satirlar, "kucuk": k.kucuk_var_mi(yasli), "birim": k.degisken_birimi(test, degisken)}


def kulup_etiketleri(katilan: Sequence[str], aktif: str | None) -> dict[str, dict[str, Any]]:
    """Eski `kulup_etiketleri`: seçili kulüp adıyla, ötekiler kod sırasıyla "Kulüp 1, 2…" (dilden bağımsız)."""
    etiket: dict[str, dict[str, Any]] = {}
    if aktif in katilan:
        etiket[aktif] = {"own": True, "index": None}
    i = 1
    for kod in sorted(katilan):
        if kod != aktif:
            etiket[kod], i = {"own": False, "index": i}, i + 1
    return etiket


# ── Veri ────────────────────────────────────────────────────────────────────


@dataclass
class ClubData:
    data: frames.EngineData
    df: pd.DataFrame                     # sonuç tablosu: kanonik test adı, Tarih_dt, "Oturum Adı"
    sessions: dict[uuid.UUID, TestSession]

    @property
    def key_to_id(self) -> dict[str, uuid.UUID]:
        return {v: k for k, v in self.data.keys.items()}

    def session_keys(self, ids: Sequence[uuid.UUID]) -> list[str]:
        """Oturum kimlikleri → motorun "Oturum" anahtarı (kulüpte benzersiz oturum adı)."""
        return [self.sessions[i].name for i in ids]


def _prepare(data: frames.EngineData) -> pd.DataFrame:
    """Eski ekranın okuması: test_tablosu_duzelt (takma ad → asıl ad) + Tarih_dt; oturum adı sütunu."""
    ki = load("katalog_islemleri")
    norm = load("norm")
    df = ki.test_tablosu_duzelt(data.test.copy())
    if df.empty:
        df["Tarih_dt"] = pd.Series(dtype="datetime64[ns]")
    else:
        df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    if "Oturum" in df.columns:
        df[norm.OTURUM_ADI_KOLON] = df["Oturum"]
    return df


def build_club(athletes: Sequence[Athlete], results: Sequence[TestResult],
               sessions: dict[uuid.UUID, TestSession]) -> ClubData:
    data = frames.build(athletes, results, sessions)
    return ClubData(data=data, df=_prepare(data), sessions=sessions)


def load_club(db: Session, club_id: uuid.UUID) -> ClubData:
    athletes = db.scalars(select(Athlete).where(Athlete.club_id == club_id)
                          .order_by(Athlete.created_at, Athlete.id)).all()
    results = db.scalars(select(TestResult).where(TestResult.club_id == club_id, TestResult.deleted_at.is_(None))
                         .order_by(TestResult.created_at, TestResult.source_row, TestResult.id)).all()
    sessions = {s.id: s for s in db.scalars(select(TestSession).where(TestSession.club_id == club_id))}
    return build_club(athletes, results, sessions)


def load_clubs(db: Session, club_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, ClubData]:
    """Kulüpler arası: her kulübün kendi tablosu (sporcu anahtarları kulüp içinde)."""
    athletes = db.scalars(select(Athlete).where(Athlete.club_id.in_(club_ids))
                          .order_by(Athlete.created_at, Athlete.id)).all()
    results = db.scalars(select(TestResult).where(TestResult.club_id.in_(club_ids), TestResult.deleted_at.is_(None))
                         .order_by(TestResult.created_at, TestResult.source_row, TestResult.id)).all()
    sessions = {s.id: s for s in db.scalars(select(TestSession).where(TestSession.club_id.in_(club_ids)))}
    return {cid: build_club([a for a in athletes if a.club_id == cid], [r for r in results if r.club_id == cid],
                            {i: s for i, s in sessions.items() if s.club_id == cid})
            for cid in club_ids}


# ── Seçenekler ──────────────────────────────────────────────────────────────


def variables_out(df: pd.DataFrame, test: str) -> list[dict[str, Any]]:
    k = _k()
    return [{"name": v, "unit": k.degisken_birimi(test, v) or "", "normed": bool(k.normlu_degisken(test, v))}
            for v in k.sayisal_degiskenler(df, test)]


def _session_filtered(cd: ClubData, session_ids: Sequence[uuid.UUID]) -> pd.DataFrame:
    if not session_ids:
        return cd.df
    return cd.df[cd.df["Oturum"].astype(str).isin(cd.session_keys(session_ids))]


def athletes_options(cd: ClubData, group_a: Sequence[uuid.UUID], group_b: Sequence[uuid.UUID],
                     session_ids: Sequence[uuid.UUID]) -> dict[str, Any]:
    """Eski ekran: ortak testler (seçilenlerin HEPSİ), değişkenler (oturum süzgeciyle), karışık yaş/cinsiyet."""
    k = _k()
    keys = cd.data.keys
    secili = list(dict.fromkeys([keys[i] for i in [*group_a, *group_b]]))
    df_o = _session_filtered(cd, session_ids)
    tests = k.ortak_testler(df_o, secili)
    mixed = bool(secili) and k.karisik_mi(k.sporcu_ozellikleri(secili, cd.data.sporcular))
    return {"tests": [{"test": t, "variables": variables_out(df_o, t)} for t in tests], "mixed": bool(mixed),
            "both_groups": [i for i in dict.fromkeys(group_a) if i in set(group_b)]}


def sessions_options(cd: ClubData, before: Sequence[uuid.UUID], after: Sequence[uuid.UUID]) -> dict[str, Any]:
    k = _k()
    tests = k.oturum_testleri(cd.df, cd.session_keys(before), cd.session_keys(after))
    return {"tests": [{"test": t, "variables": variables_out(cd.df, t)} for t in tests]}


# ── Sonuçlar ────────────────────────────────────────────────────────────────


def _summary(oz: dict) -> dict[str, Any]:
    if not oz.get("n"):
        return {"n": 0, "mean": None, "min": None, "max": None, "p25": None, "p75": None}
    return {"n": int(oz["n"]), "mean": _f(oz["ortalama"]), "min": _f(oz["en_kucuk"]), "max": _f(oz["en_buyuk"]),
            "p25": _f(oz.get("p25")), "p75": _f(oz.get("p75"))}


def _display_name(a: Athlete) -> str:
    return f"{a.first_name} {a.last_name}"


def athletes_compare(cd: ClubData, names: dict[uuid.UUID, str], group_a: Sequence[uuid.UUID],
                     group_b: Sequence[uuid.UUID], session_ids: Sequence[uuid.UUID], test: str, variable: str,
                     z: bool) -> tuple[dict[str, Any], dict]:
    """Döner: (API yanıtı, ham motor sonucu — dışa aktarma aynı sonuçtan yazılır)."""
    k = _k()
    keys = cd.data.keys
    to_id = cd.key_to_id
    oturumlar = tuple(cd.session_keys(session_ids)) if session_ids else None
    r = sporcular_arasi(cd.df, cd.data.sporcular, test, variable, [keys[i] for i in group_a],
                        [keys[i] for i in group_b], oturumlar, z=z)
    rows = []
    for s in r["satirlar"]:
        aid = to_id[s["Sporcu"]]
        rows.append({"group": s["Grup"], "athlete_id": str(aid), "name": names[aid], "age": _f(s["Yaş"]),
                     "sex": SEX.get(s["Cinsiyet"]), "measured_on": _iso(s["Ölçüm tarihi"]), "value": _f(s["Değer"]),
                     "z": _f(s.get("Z"))})
    out = {
        "test": test, "variable": variable, "unit": r["birim"] or "",
        "direction": _direction(k.degisken_yonu(test, variable)),
        "mixed": bool(r["karisik"]), "young": bool(r["kucuk"]), "z_shown": bool(z),
        "ranked": not r["kucuk"] and k.degisken_yonu(test, variable) is not None,
        "unmeasured": [str(to_id[s]) for s in r["olcumsuz"]],
        "rows": rows,
        "summary": {g: _summary(oz) for g, oz in r["ozet"].items()},
        "percentile_min_n": int(k.KARS_YUZDELIK_EN_AZ_N),
    }
    return out, r


def wilcoxon_out(farklar: list[float]) -> dict[str, Any]:
    k = _k()
    w = k.wilcoxon_isaretli_sira(farklar)
    if w.get("yetersiz"):
        return {"n": int(w["n"]), "insufficient": True, "min_n": int(k.KARS_ISTATISTIK_EN_AZ_N), "method": None,
                "w": None, "w_plus": None, "w_minus": None, "p": None, "r": None, "effect": None}
    return {"n": int(w["n"]), "insufficient": False, "min_n": int(k.KARS_ISTATISTIK_EN_AZ_N),
            "method": METHOD[w["yontem"]], "w": _f(w["w"]), "w_plus": _f(w["w_arti"]), "w_minus": _f(w["w_eksi"]),
            "p": _f(w["p"]), "r": _f(w["r"]), "effect": EFFECT[k.etki_metni(w["r"])]}


def sessions_compare(cd: ClubData, names: dict[uuid.UUID, str], before: Sequence[uuid.UUID],
                     after: Sequence[uuid.UUID], test: str, variable: str) -> tuple[dict[str, Any], dict, dict]:
    """Döner: (API yanıtı, ham motor sonucu, ham Wilcoxon)."""
    k = _k()
    to_id = cd.key_to_id
    r = oturumlar_arasi(cd.df, cd.data.sporcular, test, variable, cd.session_keys(before), cd.session_keys(after))
    rows = []
    for s in r["satirlar"]:
        aid = to_id[s["Sporcu"]]
        rows.append({"athlete_id": str(aid), "name": names[aid], "age": _f(s["Yaş"]), "before": _f(s["Önce"]),
                     "after": _f(s["Sonra"]), "diff": _f(s["Fark"]), "verdict": VERDICT[s["Yorum"]]})
    farklar = [s["Fark"] for s in r["satirlar"]]
    w = k.wilcoxon_isaretli_sira(farklar)
    out = {
        "test": test, "variable": variable, "unit": r["birim"] or "",
        "direction": _direction(k.degisken_yonu(test, variable)), "young": bool(r["kucuk"]),
        "rows": rows, "n": len(rows),
        "mean_diff": (sum(farklar) / len(farklar)) if farklar else None,
        "stats": wilcoxon_out(farklar),
    }
    return out, r, w


def clubs_options(own: ClubData | None, datas: dict[str, ClubData]) -> list[dict[str, Any]]:
    """Eski ekran: en az iki kulüpte ölçülen testler; değişkenler bütün kulüplerin birleşik tablosundan."""
    sayim: dict[str, int] = {}
    for cd in datas.values():
        df_t = cd.df
        for t in (set(df_t["Test"].dropna().astype(str)) if not df_t.empty and "Test" in df_t.columns else set()):
            sayim[t] = sayim.get(t, 0) + 1
    tests = sorted(t for t, n in sayim.items() if n >= 2)
    frames_ = [cd.df for cd in datas.values() if not cd.df.empty]
    tum = pd.concat(frames_, ignore_index=True) if frames_ else pd.DataFrame(columns=["Test"])
    return [{"test": t, "variables": variables_out(tum, t)} for t in tests]


def clubs_compare(datas: dict[str, ClubData], labels: dict[str, dict[str, Any]], names: dict[str, str],
                  test: str, variable: str, z: bool) -> dict[str, Any]:
    """
    Eski `kulupler_arasi` (veriler = [(etiket, df_sporcu, df_test)]); etiket olarak kulüp kodu verilir, yanıtta
    dilden bağımsız etikete çevrilir. Sıra eski kuraldaki gibi: bant → cinsiyet → kulüp (etiket sırası).
    """
    k = _k()
    veriler = [(kod, datas[kod].data.sporcular, datas[kod].df) for kod in labels]
    r = k.kulupler_arasi(veriler, test, variable, z=z)
    rows = []
    for s in r["satirlar"]:
        lab = labels[s["Kulüp"]]
        rows.append({
            "age_band": s["Yaş bandı"], "sex": SEX[s["Cinsiyet"]],
            "club": {"own": lab["own"], "index": lab["index"], "name": names[s["Kulüp"]] if lab["own"] else None},
            "n": int(s["n"]), "mean_age": _f(s["Ort. yaş"]), "mean": _f(s["Ortalama"]),
            "mean_z": _f(s.get("Ort. Z")), "p25": _f(s["P25"]), "p75": _f(s["P75"]),
            "insufficient": bool(s["Not"]),
        })
    return {"test": test, "variable": variable, "unit": r["birim"] or "", "z_shown": bool(z),
            "min_n": int(k.KULUPLER_ARASI_EN_AZ_N), "rows": rows}


def display_names(athletes: Sequence[Athlete]) -> dict[uuid.UUID, str]:
    return {a.id: _display_name(a) for a in athletes}


def club_rows(db: Session) -> list[Club]:
    """Onay vermiş, arşivde olmayan kulüpler (kulüp tablosu RLS'siz: ad ve onay herkese açık değil, yalnız burada)."""
    return list(db.scalars(select(Club).where(Club.comparison_consent.is_(True), Club.archived_at.is_(None))
                           .order_by(Club.code)))
