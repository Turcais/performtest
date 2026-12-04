"""
Eski Ölçüt (Streamlit) çalışma klasörünü okur: Genel klasör ya da `kulupler/<kod>/`.

Dosyalar: sporcular.xlsx (zorunlu), test_sonuclari.xlsx, ilgi_anketi.xlsx, ayarlar.json (çalışmalar),
degisiklik_kaydi.xlsx (38s), kulup.json (38n). Eski uygulamanın okuduğu gibi pandas ile okunur.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .plan import (
    CHANGE_ACTIONS,
    SEX_MAP,
    AthletePlan,
    ChangePlan,
    ClubPlan,
    ImportPlan,
    ResultPlan,
    SessionPlan,
    StudyPlan,
    SurveyPlan,
    clean,
    is_blank,
    number,
    parse_date,
    parse_local_timestamp,
    text_value,
)

# olcut.norm.META_KOLONLAR + 38s "Silindi" (test_legacy_import eşitliği denetler).
META_COLUMNS = ("Sporcu", "Kategori", "Batarya", "Branş", "Test", "Tarih", "Notlar", "Tarih_dt", "Test Yaşı",
                "Oturum", "Yer", "Uygulayıcı", "Oturum Adı")
DELETED_COLUMN = "Silindi"
STUDIES_KEY = "calismalar"  # olcut.katalog_islemleri.CALISMA_ANAHTAR

ATHLETE_COLUMNS = {
    "Ad", "Soyad", "Yaş", "Cinsiyet", "Spor Dalı", "Derece", "Boy (cm)", "Kilo (kg)", "Haftalık Antrenman",
    "Antrenman Bilgisi Tarihi", "Doğum Tarihi", "Grup/Sınıf",
}
SURVEY_META = {"Sporcu", "Tarih", "Anket"}


def _read_excel(path: Path):
    import pandas as pd

    return pd.read_excel(path)


def read_folder(folder: str | Path, club_code: str) -> ImportPlan:
    folder = Path(folder)
    plan = ImportPlan(club=ClubPlan(code=club_code), source="legacy-xlsx")
    rep = plan.report
    _read_club(folder, plan)

    sp_path = folder / "sporcular.xlsx"
    if not sp_path.exists():
        rep.error(f"sporcular.xlsx bulunamadı: {folder}")
        return plan
    _read_athletes(_read_excel(sp_path), plan)

    _read_studies(folder, plan)
    tr_path = folder / "test_sonuclari.xlsx"
    if tr_path.exists():
        _read_results(_read_excel(tr_path), plan)
    else:
        rep.info.append("test_sonuclari.xlsx yok: sonuç aktarılmayacak")
    il_path = folder / "ilgi_anketi.xlsx"
    if il_path.exists():
        _read_surveys(_read_excel(il_path), plan)
    dk_path = folder / "degisiklik_kaydi.xlsx"
    if dk_path.exists():
        _read_changes(_read_excel(dk_path), plan)

    draft = folder / "oturum_taslagi.json"
    if draft.exists():
        rep.warn("Yarım kalan oturum taslağı (oturum_taslagi.json) aktarılmaz; gerekiyorsa önce eski "
                 "uygulamada kaydedin.")
    plan.validate_links()
    return plan


def _read_club(folder: Path, plan: ImportPlan) -> None:
    path = folder / "kulup.json"
    if not path.exists():
        return
    try:
        k = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        plan.report.error(f"kulup.json okunamadı: {e}")
        return
    c = plan.club
    c.name = str(k.get("ad") or "").strip()
    c.city = str(k.get("sehir") or "").strip()
    c.comparison_consent = bool(k.get("karsilastirma_onayi", False))
    c.archived = bool(k.get("arsiv", False))
    c.extra = {key: k[key] for key in ("branslar", "iletisim", "sozlesme_baslangic", "sozlesme_bitis") if key in k}


def _athlete_from_row(row: dict[str, Any], plan: ImportPlan, source_row: int | None) -> AthletePlan | None:
    rep = plan.report
    first, last = text_value(row.get("Ad"), 100), text_value(row.get("Soyad"), 100)
    # Eski kimlik, eski uygulamanın eşleştirdiği gibi: Ad + " " + Soyad (astype(str)).
    legacy_name = f"{row.get('Ad')} {row.get('Soyad')}"
    where = f"sporcular.xlsx satır {source_row}" if source_row else "sporcu"
    if not first:
        rep.error(f"{where}: ad boş")
        return None
    sex = SEX_MAP.get(text_value(row.get("Cinsiyet")).lower())
    if sex is None:
        rep.error(f"{where} ({legacy_name}): cinsiyet tanınmadı: {row.get('Cinsiyet')!r} (Kadın/Erkek)")
        return None
    a = AthletePlan(key=legacy_name, legacy_name=legacy_name, first_name=first, last_name=last, sex=sex,
                    source_row=source_row)
    try:
        a.birth_date = parse_date(row.get("Doğum Tarihi"))
    except ValueError:
        rep.error(f"{where} ({legacy_name}): doğum tarihi çözülemedi: {row.get('Doğum Tarihi')!r}")
    try:
        a.training_info_date = parse_date(row.get("Antrenman Bilgisi Tarihi"))
    except ValueError:
        rep.warn(f"{where} ({legacy_name}): antrenman bilgisi tarihi çözülemedi, boş bırakıldı")
    for attr, col in (("profile_age", "Yaş"), ("height_cm", "Boy (cm)"), ("weight_kg", "Kilo (kg)")):
        try:
            setattr(a, attr, number(row.get(col)))
        except ValueError:
            rep.error(f"{where} ({legacy_name}): {col} sayı değil: {row.get(col)!r}")
    a.sport = text_value(row.get("Spor Dalı"), 120)
    a.level = text_value(row.get("Derece"), 120)
    a.weekly_training = text_value(row.get("Haftalık Antrenman"), 120)
    a.group_name = text_value(row.get("Grup/Sınıf"), 120)
    a.extra = {k: clean(v) for k, v in row.items() if k not in ATHLETE_COLUMNS and not is_blank(v)}
    return a


def _read_athletes(df, plan: ImportPlan) -> None:
    for c in ("Ad", "Soyad", "Cinsiyet"):
        if c not in df.columns:
            plan.report.error(f"sporcular.xlsx'te '{c}' sütunu yok")
            return
    for i, row in enumerate(df.to_dict("records")):
        a = _athlete_from_row(row, plan, i + 2)
        if a:
            plan.athletes.append(a)
    extra_cols = sorted(set(df.columns) - ATHLETE_COLUMNS)
    if extra_cols:
        plan.report.info.append("sporcular.xlsx'teki tanınmayan sütunlar 'extra' alanında saklanır: "
                                + ", ".join(extra_cols))


def _read_studies(folder: Path, plan: ImportPlan) -> None:
    path = folder / "ayarlar.json"
    if not path.exists():
        return
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        plan.report.warn(f"ayarlar.json okunamadı, çalışmalar aktarılmadı: {e}")
        return
    raw = settings.get(STUDIES_KEY) or {}
    if not isinstance(raw, dict):
        return
    for name, design in raw.items():
        if isinstance(design, dict) and str(name).strip():
            plan.studies.append(StudyPlan(key=str(name), name=str(name).strip()[:200], design=design))


def _result_from_row(row: dict[str, Any], plan: ImportPlan, source_row: int) -> ResultPlan | None:
    rep = plan.report
    athlete = row.get("Sporcu")
    test = text_value(row.get("Test"), 300)
    if is_blank(athlete) or not test:
        rep.error(f"test_sonuclari.xlsx satır {source_row}: sporcu ya da test adı boş")
        return None
    try:
        measured_on = parse_date(row.get("Tarih"))
    except ValueError:
        measured_on = None
    if measured_on is None:
        rep.error(f"test_sonuclari.xlsx satır {source_row}: tarih çözülemedi: {row.get('Tarih')!r}")
        return None
    measures = {k: clean(v) for k, v in row.items()
                if k not in META_COLUMNS and k != DELETED_COLUMN and not is_blank(v)}
    try:
        age = number(row.get("Test Yaşı"))
    except ValueError:
        rep.error(f"test_sonuclari.xlsx satır {source_row}: test yaşı sayı değil: {row.get('Test Yaşı')!r}")
        age = None
    deleted_at = None
    if not is_blank(row.get(DELETED_COLUMN)):
        try:
            deleted_at = parse_local_timestamp(row.get(DELETED_COLUMN))
        except ValueError:
            rep.error(f"test_sonuclari.xlsx satır {source_row}: silinme zamanı çözülemedi")
    session = text_value(row.get("Oturum")) or None
    return ResultPlan(
        athlete_key=str(athlete), session_key=session, test_name=test, measured_on=measured_on, measures=measures,
        category=text_value(row.get("Kategori"), 200), battery=text_value(row.get("Batarya"), 200),
        branch=text_value(row.get("Branş"), 200), age_at_test=age, notes=text_value(row.get("Notlar")),
        location=text_value(row.get("Yer"), 200), administrator=text_value(row.get("Uygulayıcı"), 200),
        deleted_at=deleted_at, source_row=source_row,
    )


def _read_results(df, plan: ImportPlan) -> None:
    rows = df.to_dict("records")
    names: dict[str, str] = {}
    for i, row in enumerate(rows):
        r = _result_from_row(row, plan, i + 2)
        if r:
            plan.results.append(r)
            if r.session_key and r.session_key not in names:
                names[r.session_key] = text_value(row.get("Oturum Adı"), 200)
            elif r.session_key and not names[r.session_key]:
                names[r.session_key] = text_value(row.get("Oturum Adı"), 200)
    build_sessions(plan, names)


def build_sessions(plan: ImportPlan, display_names: dict[str, str]) -> None:
    """Sonuçlardaki "Oturum" değerlerinden ölçüm oturumları; çalışma oturumu ("çalışma · zaman") çalışmaya bağlanır."""
    studies = {s.key for s in plan.studies}
    for key in sorted({r.session_key for r in plan.results if r.session_key}):
        rows = [r for r in plan.results if r.session_key == key]
        locs = {r.location for r in rows if r.location}
        admins = {r.administrator for r in rows if r.administrator}
        study = next((s for s in studies if key.startswith(f"{s} · ")), None)
        plan.sessions.append(SessionPlan(
            key=key, name=(display_names.get(key) or key)[:200], held_on=min(r.measured_on for r in rows),
            location=locs.pop() if len(locs) == 1 else "", administrator=admins.pop() if len(admins) == 1 else "",
            study_key=study,
        ))


def _read_surveys(df, plan: ImportPlan) -> None:
    for i, row in enumerate(df.to_dict("records")):
        if is_blank(row.get("Sporcu")):
            plan.report.error(f"ilgi_anketi.xlsx satır {i + 2}: sporcu boş")
            continue
        try:
            when = parse_date(row.get("Tarih"))
        except ValueError:
            when = None
        if when is None:
            plan.report.error(f"ilgi_anketi.xlsx satır {i + 2}: tarih çözülemedi")
            continue
        answers = {k: clean(v) for k, v in row.items() if k not in SURVEY_META and not is_blank(v)}
        plan.surveys.append(SurveyPlan(athlete_key=str(row["Sporcu"]), surveyed_on=when,
                                       survey=text_value(row.get("Anket"), 200), answers=answers))


def _read_changes(df, plan: ImportPlan) -> None:
    for i, row in enumerate(df.to_dict("records")):
        action = CHANGE_ACTIONS.get(text_value(row.get("İşlem")).lower())
        if action is None:
            plan.report.warn(f"degisiklik_kaydi.xlsx satır {i + 2}: işlem tanınmadı ({row.get('İşlem')!r}), atlandı")
            continue
        try:
            when = parse_local_timestamp(row.get("Zaman"))
        except ValueError:
            when = None
        try:
            excel_row = int(number(row.get("Satır")) or 0) or None
        except ValueError:
            excel_row = None
        sporcu = row.get("Sporcu")
        plan.changes.append(ChangePlan(
            occurred_at=when, action=action, result_row=excel_row,
            athlete_key=None if is_blank(sporcu) else str(sporcu), field_name=text_value(row.get("Alan"), 200),
            old_value=clean(row.get("Eski değer")), new_value=clean(row.get("Yeni değer")),
            note=text_value(row.get("Açıklama")),
        ))
