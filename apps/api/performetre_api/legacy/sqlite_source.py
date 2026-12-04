"""
Eski Flask API'nin SQLite veritabanını (varsayılan `yerel_veri/olcut_yerli.db`) okur.

Kulüp başına bir plan üretir. Kullanıcı hesapları TAŞINMAZ (parola özetleri eski, roller farklı):
yalnız sayıları raporlanır; hesaplar yeni sistemde yönetici tarafından açılır.
Silinmiş işaretli sporcular ve onların sonuçları aktarılmaz (raporlanır).
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .plan import (
    SEX_MAP,
    AthletePlan,
    ClubPlan,
    ImportPlan,
    ResultPlan,
    SurveyPlan,
    clean,
    number,
    parse_date,
    text_value,
)
from .xlsx_source import build_sessions


def _rows(con: sqlite3.Connection, sql: str, *args: Any) -> list[dict[str, Any]]:
    try:
        cur = con.execute(sql, args)
    except sqlite3.OperationalError:
        return []  # tablo yok (eski sürüm)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _json(value: Any) -> Any:
    try:
        return json.loads(value) if value else {}
    except (TypeError, ValueError):
        return None


def read_sqlite(path: str | Path) -> tuple[list[ImportPlan], list[str]]:
    """(kulüp planları, genel notlar). Dosya salt okunur açılır."""
    path = Path(path)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        notes: list[str] = []
        users = _rows(con, "SELECT rol, kulup_kodu, aktif FROM kullanicilar")
        if users:
            by_role: dict[str, int] = {}
            for u in users:
                by_role[u["rol"]] = by_role.get(u["rol"], 0) + 1
            notes.append("Kullanıcı hesapları aktarılmaz (yeni sistemde yeniden açılır): "
                         + ", ".join(f"{r}: {n}" for r, n in sorted(by_role.items())))
        plans = [_club_plan(con, c) for c in _rows(con, "SELECT * FROM kulupler ORDER BY kod")]
        known = {p.club.code for p in plans}
        orphan = {r["kulup_kodu"] for r in _rows(con, "SELECT DISTINCT kulup_kodu FROM sporcular")} - known
        for code in sorted(orphan):
            plans.append(_club_plan(con, {"kod": code, "ad": code}))
            notes.append(f"'{code}' kulübünün kulüp kaydı yok; sporcuları bu kodla aktarılır")
        return plans, notes
    finally:
        con.close()


def _club_plan(con: sqlite3.Connection, k: dict[str, Any]) -> ImportPlan:
    code = str(k["kod"])
    plan = ImportPlan(
        club=ClubPlan(code=code, name=str(k.get("ad") or "").strip(), city=str(k.get("sehir") or "").strip(),
                      comparison_consent=bool(k.get("karsilastirma_onayi", 0)), archived=bool(k.get("arsiv", 0)),
                      extra={"branslar": _json(k.get("branslar_json")) or [], "iletisim": k.get("iletisim") or "",
                             "sozlesme_baslangic": k.get("sozlesme_baslangic") or "",
                             "sozlesme_bitis": k.get("sozlesme_bitis") or ""}),
        source="legacy-sqlite",
    )
    rep = plan.report
    by_name: dict[str, str] = {}
    skipped: set[str] = set()
    for s in _rows(con, "SELECT * FROM sporcular WHERE kulup_kodu = ? ORDER BY olusturma_zamani, id", code):
        if s.get("silindi_mi"):
            skipped.add(str(s["id"]))
            by_name.setdefault(str(s.get("tam_ad")), "")
            continue
        sex = SEX_MAP.get(text_value(s.get("cinsiyet")).lower())
        name = str(s.get("tam_ad") or f"{s.get('ad')} {s.get('soyad')}")
        if sex is None:
            rep.error(f"{name}: cinsiyet tanınmadı: {s.get('cinsiyet')!r}")
            continue
        a = AthletePlan(key=str(s["id"]), legacy_name=name, first_name=text_value(s.get("ad"), 100),
                        last_name=text_value(s.get("soyad"), 100), sex=sex)
        try:
            a.birth_date = parse_date(s.get("dogum_tarihi"))
            a.training_info_date = parse_date(s.get("antrenman_bilgisi_tarihi"))
        except ValueError:
            rep.error(f"{name}: tarih çözülemedi")
        for attr, col in (("profile_age", "yas"), ("height_cm", "boy_cm"), ("weight_kg", "kilo_kg")):
            try:
                setattr(a, attr, number(s.get(col)))
            except ValueError:
                rep.error(f"{name}: {col} sayı değil")
        a.sport, a.level = text_value(s.get("spor_dali"), 120), text_value(s.get("derece"), 120)
        a.weekly_training = text_value(s.get("haftalik_antrenman"), 120)
        a.group_name = text_value(s.get("grup_sinif"), 120)
        a.extra = {k: clean(s.get(k)) for k in ("kvkk_onayli", "kvkk_onay_tarihi", "anonimlestirildi")
                   if clean(s.get(k)) is not None}
        if not a.first_name:
            rep.error(f"Sporcu {s['id']}: ad boş")
            continue
        plan.athletes.append(a)
        by_name[name] = a.key
    if skipped:
        rep.warn(f"Silinmiş işaretli {len(skipped)} sporcu ve sonuçları aktarılmadı")

    skipped_results = 0
    for i, r in enumerate(_rows(con, "SELECT * FROM test_sonuclari WHERE kulup_kodu = ? ORDER BY tarih, id", code)):
        key = str(r["sporcu_id"]) if r.get("sporcu_id") else by_name.get(str(r.get("sporcu_adi")), str(r.get("sporcu_adi")))
        if key in skipped or key == "":
            skipped_results += 1
            continue
        measures = _json(r.get("olcumler_json"))
        if not isinstance(measures, dict):
            rep.error(f"Sonuç {r['id']}: ölçüm verisi (olcumler_json) bozuk")
            continue
        try:
            when = parse_date(r.get("tarih"))
        except ValueError:
            when = None
        if when is None:
            rep.error(f"Sonuç {r['id']}: tarih çözülemedi: {r.get('tarih')!r}")
            continue
        try:
            age = number(r.get("test_yasi"))
        except ValueError:
            age = None
        plan.results.append(ResultPlan(
            athlete_key=key, session_key=text_value(r.get("oturum")) or None, test_name=text_value(r.get("test_adi"), 300),
            measured_on=when, measures={k: clean(v) for k, v in measures.items() if clean(v) is not None},
            category=text_value(r.get("kategori"), 200), battery=text_value(r.get("batarya"), 200),
            branch=text_value(r.get("brans"), 200), age_at_test=age, notes=text_value(r.get("notlar")),
            location=text_value(r.get("yer"), 200), administrator=text_value(r.get("uygulayici"), 200),
            deleted_at=None, source_row=i + 1,
        ))
        if r.get("silindi_mi"):  # eski kayıtta silinme zamanı yok: aktarma zamanı yazılır
            plan.results[-1].deleted_at = datetime.now(UTC)
    if skipped_results:
        rep.warn(f"Silinmiş sporculara ait {skipped_results} sonuç aktarılmadı")
    build_sessions(plan, {})

    for s in _rows(con, "SELECT * FROM ilgi_anketleri WHERE kulup_kodu = ? ORDER BY tarih", code):
        key = by_name.get(str(s.get("sporcu_adi")))
        if key == "":
            continue
        answers = _json(s.get("yanitlar_json"))
        try:
            when = parse_date(s.get("tarih"))
        except ValueError:
            when = None
        if not isinstance(answers, dict) or when is None:
            rep.error(f"İlgi anketi {s.get('id')}: yanıt ya da tarih bozuk")
            continue
        plan.surveys.append(SurveyPlan(athlete_key=key or str(s.get("sporcu_adi")), surveyed_on=when,
                                       survey=text_value(s.get("anket_turu"), 200), answers=answers))
    plan.validate_links()
    return plan
