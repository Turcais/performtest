"""
Gelişim eğrisi (`engine/growth.py`): bant ve yer motorun kendi normlarıyla AYNI; normu olmayan yaş, doğum tarihi
ve TSYT doğum yılı kuralı; uç ve rapor. Yeni bilimsel değer yoktur.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from performetre_api.engine import growth, load
from performetre_api.reports.coach import coach_report_html
from performetre_api.reports.messages import LOCALES
from performetre_api.reports.parent import parent_report_html

from .test_results import _club, _coach

REPO = Path(__file__).resolve().parents[3]
GIRL = {"Doğum Tarihi": "14.05.2015", "Cinsiyet": "Kadın"}


def _series(test: str, variable: str, *measured: tuple[str, float]) -> dict:
    return {"test": test, "degisken": variable, "olcumler": list(measured)}


def test_every_norm_matches_the_engine_at_every_age():
    """Her norm anahtarı × cinsiyet × yaş: grafikteki aralık, motorun o yaştaki ölçüme uyguladığı hücredir."""
    norm, raporlar = load("norm"), load("raporlar")
    checked = 0
    for key, table in norm.NORMATIF_YAS.items():
        test, variable = key.split(" › ", 1)
        ages = [a for a in sorted(table["yaslar"]) if a <= 25]
        for sex in ("Erkek", "Kadın"):
            born = date(2000, 8, 20)
            series = _series(test, variable, *((f"01.10.{2000 + a}", 10.0) for a in ages))
            c = growth.curve({"Doğum Tarihi": born, "Cinsiyet": sex}, series)
            assert c["available"], key
            for a, p in zip(ages, c["points"], strict=True):
                found = norm.yas_persentil_bul(test, variable, a, sex, 10.0, born, date(2000 + a, 10, 1))
                low, high, _ = raporlar.norm_araligi(found["bantlar"])
                assert (p["low"], p["high"]) == (low, high), (key, sex, a)
                assert p["position"] == raporlar.veli_aralik_konumu({"deger": 10.0, "p10": low, "p90": high})
                checked += 1
    assert checked > 900


def test_steps_change_on_the_birthday():
    before = growth.curve(GIRL, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("13.05.2026", 130)))
    after = growth.curve(GIRL, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("14.05.2026", 130)))
    assert before["points"][0]["age"] < 11 <= after["points"][0]["age"]
    assert before["points"][0]["high"] < after["points"][0]["high"]
    assert [b["from_age"] for b in after["bands"]] == [10, 11, 12] and not after["by_birth_year"]


def test_tsyt_steps_change_at_new_year():
    """TSYT hücresi doğum yılına göre yaştır: 31 Aralık ile 1 Ocak ayrı hücre, doğum günü değil."""
    child = {"Doğum Tarihi": "20.08.2017", "Cinsiyet": "Erkek"}
    c = growth.curve(child, _series("20m Sürat (TSYT)", "Süre (sn)", ("31.12.2025", 4.6), ("01.01.2026", 4.6), ("01.10.2026", 4.6)))
    a, b, d = c["points"]
    assert c["by_birth_year"] and (a["low"], a["high"]) != (b["low"], b["high"]) == (d["low"], d["high"])
    for p in c["points"]:
        band = next(x for x in c["bands"] if x["from_age"] <= p["age"] < x["to_age"])
        assert (band["low"], band["high"]) == (p["low"], p["high"])


def test_no_norm_is_borrowed_from_another_age():
    c = growth.curve(GIRL, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("01.06.2023", 90), ("01.06.2024", 110)))
    assert [p["position"] for p in c["points"]] == [None, "icinde"] and c["points"][0]["low"] is None
    assert min(b["norm_age"] for b in c["bands"]) == 9
    only = growth.curve(GIRL, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("01.06.2022", 90)))
    assert only == {"available": False, "reason": "outside_norm_ages"}


@pytest.mark.parametrize("profile, series, reason", [
    (GIRL, _series("Yo-Yo IR1 (Genel)", "Tamamlanan Mesafe (m)", ("01.06.2026", 400)), "no_norm"),
    ({**GIRL, "Doğum Tarihi": float("nan")}, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("01.06.2026", 130)), "no_birth_date"),
    (GIRL, _series("Durarak Uzun Atlama", "Deneme 1 (cm)", ("", 130)), "no_dated_measurement"),
])
def test_reasons(profile, series, reason):
    assert growth.curve(profile, series) == {"available": False, "reason": reason}


def test_best_value_uses_trial_norms_only_with_the_same_unit():
    assert growth.norm_key("Durarak Uzun Atlama", "En İyi Değer (cm)") == "Durarak Uzun Atlama › Deneme 1 (cm)"
    assert growth.norm_key("Durarak Uzun Atlama", "En iyi deneme (cm)") == "Durarak Uzun Atlama › Deneme 1 (cm)"
    assert growth.norm_key("Durarak Uzun Atlama", "En İyi Süre (sn)") is None
    assert growth.norm_key("10m Sprint", "En İyi Süre (sn)") is None


def test_leap_day_birthday():
    born = date(2016, 2, 29)
    assert growth.decimal_age(born, date(2026, 2, 28)) < 10 == growth.decimal_age(born, date(2026, 3, 1))
    assert growth.decimal_age(born, date(2024, 2, 29)) == 8


def test_overview_returns_curves_unaffected_by_session_filter(app):
    club = _club(REPO / "tohum_veri", "demo-kulup", "Demo")
    coach = _coach(app, club["club"])
    url = f"/api/v1/athletes/{club['athletes']['Elif Demo']}/results-overview"
    whole = coach.get(url).json()["pairs"]
    one = coach.get(url, params={"session_id": str(next(iter(club["sessions"].values())))}).json()["pairs"]
    key = lambda p: (p["test"], p["variable"])  # noqa: E731
    curves = {key(p): p["curve"] for p in whole}
    assert sum(c["available"] for c in curves.values()) >= 8
    assert max(len(c["points"]) for c in curves.values()) == 2
    for p in one:
        assert len(p["measurements"]) == 1 and p["curve"] == curves[key(p)]
    # Yalnız yayımlanmış norm ve sporcunun kendisi: başka sporcunun değeri ya da adı yok.
    assert not any(n in str(curves) for n in club["athletes"])


@pytest.fixture
def demo_reports(monkeypatch):
    seed = REPO / "tohum_veri"
    monkeypatch.chdir(seed)
    analiz = load("analiz")
    names = [f"{a} {s}" for a, s in pd.read_excel("sporcular.xlsx")[["Ad", "Soyad"]].itertuples(index=False)]
    return {n: analiz.rapor_verisi(n) for n in names}


def test_reports_draw_the_band_in_every_locale(demo_reports):
    v = demo_reports["Elif Demo"]
    for locale in LOCALES:
        plain, curved = parent_report_html(v, locale), parent_report_html(v, locale, curves=True)
        assert curved.count("norm-bandi") >= 4 and "norm-bandi" not in plain, locale
        for html in (curved, coach_report_html(v, locale, curves=True)):
            body = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
            assert "{" not in body and "}" not in body, locale


def test_parent_report_keeps_endurance_and_body_size_out(demo_reports):
    """Dayanıklılık normu ve vücut ölçüsü veli raporuna eğriyle de girmez; antrenör raporunda vardır."""
    raporlar = load("raporlar")
    for name, v in demo_reports.items():
        html = parent_report_html(v, "tr", curves=True)
        labels = re.findall(r'aria-label="([^"]*): yaşa göre ölçümler', html)
        assert not set(labels) & (raporlar.VELI_DISARIDA | {"Boy ve Vücut Ağırlığı (TSYT)", "Oturma Yüksekliği (TSYT)"}), name
        assert "P50" not in html, name
