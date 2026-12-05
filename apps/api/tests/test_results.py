"""
Sonuçlar ekranı (Faz 3, `/athletes/{id}/results-overview`):
- veri eski Sonuçlar sayfasının dosyadan hesapladığıyla AYNI (gelişim, yaşıt konumu, güçlü yönler, branş):
  17 demo sporcusu (tohum_veri) + regresyon kulübü (13 yaş, n ≥ 20 yaşıt havuzu),
- `nitelik_durumlari` ve `yasit_yetersiz` eski sayfa fonksiyonlarıyla aynı (sayfa modülü streamlit taklidiyle,
  ayrı süreçte),
- gizlilik: yanıtta başka sporcunun adı ve değeri yok; 11 yaş altında / n < 20'de yaşıt kartı ve yüzdelik yok,
- yetki: veli 403, başka kulübün oturumu 404; oturum süzgeci.
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api.cli import run_import
from performetre_api.engine import load
from performetre_api.engine.results import QUALITY_CODES, SPORT_GROUP_CODES, nitelik_durumlari
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, Club, Guardianship, Membership, TestSession

from .conftest import login, make_user, owner_session

REPO = Path(__file__).resolve().parents[3]


def _club(folder: Path, code: str, name: str) -> dict:
    assert run_import([read_folder(folder, code)], apply=True, club_name=name) == 0
    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == code)).one()
        athletes = {f"{a.first_name} {a.last_name}": a.id
                    for a in db.scalars(select(Athlete).where(Athlete.club_id == club.id))}
        sessions = {s.name: s.id for s in db.scalars(select(TestSession).where(TestSession.club_id == club.id))}
        return {"club": club.id, "athletes": athletes, "sessions": sessions}
    finally:
        db.close()


def _coach(app, club_id) -> TestClient:
    user = make_user(f"coach-{club_id}@example.org", memberships=[])
    db = owner_session()
    try:
        db.add(Membership(user_id=user.id, club_id=club_id, role="coach"))
        db.commit()
    finally:
        db.close()
    return login(TestClient(app, base_url="http://testserver"), f"coach-{club_id}@example.org")


@pytest.fixture
def demo_club(app):
    return _club(REPO / "tohum_veri", "demo-kulup", "Demo")


@pytest.fixture
def reg_folder(tmp_path):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    pd.DataFrame(sp).to_excel(tmp_path / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(tmp_path / "test_sonuclari.xlsx", index=False)
    return tmp_path


# ── Eski sayfanın dosyadan hesabı (beklenen) ────────────────────────────────


def _legacy_expected(folder: Path, name: str, monkeypatch) -> dict:
    """Eski `sonuclar_sporcu_sayfasi`nın 'Tüm kayıtlar' süzgeciyle kartlara verdiği değerler (dosyadan)."""
    analiz, norm, katalog, raporlar = load("analiz"), load("norm"), load("katalog_islemleri"), load("raporlar")
    monkeypatch.chdir(folder)
    df = katalog.test_tablosu_duzelt(pd.read_excel("test_sonuclari.xlsx"))
    df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    df_sp = pd.read_excel("sporcular.xlsx")
    ciftler = analiz.rapor_konum_degiskenleri(df, name)
    ozet = [analiz.gelisim_ozeti(df, name, t, d) for t, d in ciftler]
    konum = [analiz.grup_ici_konum(df, df_sp, name, t, d) for t, d in ciftler]
    df_s = df[df["Sporcu"] == name]
    kapsanan = sorted({katalog.nitelik_karti(t) for t in df_s["Test"].unique()} - {katalog.NITELIK_DIGER})
    kp = analiz.sporcu_profil_bilgisi(name)
    esl = analiz.brans_grubu_eslestir(analiz.sporcu_fsc_profili(df, name), kp.get("Yaş"))
    return {"ozet": ozet, "konum": konum, "uygun": [raporlar.veli_konum_uygun(k) for k in konum],
            "yer": [raporlar.veli_aralik_konumu(k) if raporlar.veli_konum_uygun(k) else None for k in konum],
            "nitelik": nitelik_durumlari(norm.sporcu_z_profili(df, name)), "kapsanan": kapsanan, "esl": esl}


def _assert_same(got: dict, exp: dict, name: str) -> None:
    analiz = load("analiz")
    assert len(got["pairs"]) == len(exp["ozet"]), name
    for p, o, k, ok, yer in zip(got["pairs"], exp["ozet"], exp["konum"], exp["uygun"], exp["yer"], strict=True):
        assert (p["test"], p["variable"], p["unit"]) == (o["test"], o["degisken"], o["birim"] or ""), name
        assert [m["value"] for m in p["measurements"]] == [v for _, v in o["olcumler"]], name
        assert [m["date"] for m in p["measurements"]] == [
            pd.to_datetime(t, format="%d.%m.%Y").date().isoformat() for t, _ in o["olcumler"]], name
        assert (p["diff"], p["percent"], p["good_direction"], p["first"]) == \
            (o["fark"], o["yuzde"], o["iyi_yonde"], o["ilk"]), name
        assert p["peers"]["available"] is ok, (name, p["test"])
        if ok:
            assert (p["peers"]["n"], p["peers"]["low"], p["peers"]["high"], p["peers"]["value"]) == \
                (k["n"], k["p10"], k["p90"], k["deger"])
            assert p["peers"]["position"] == yer and p["peers"]["percentile"] == k.get("yuzdelik")
    assert [(s["quality"], s["level"], s["tests"]) for s in got["strengths"]] == \
        [(QUALITY_CODES[d["nitelik"]], d["seviye"], d["test_sayisi"]) for d in exp["nitelik"]], name
    assert got["branch"]["covered"] == [QUALITY_CODES[c] for c in exp["kapsanan"]], name
    b, esl = got["branch"], exp["esl"]
    if len(exp["kapsanan"]) < 5:
        assert b["status"] == "too_few_qualities", name
    elif not esl["uygun"]:
        assert b["status"] == "unavailable", name
    elif esl["ayirt_edilemez"]:
        assert b["status"] == "indistinguishable" and b["window"] == [], name
    else:
        assert b["status"] == "ok", name
        assert b["window"] == [SPORT_GROUP_CODES[g] for g in analiz.fiziksel_pencere(esl)], name
        assert [(d["group"], d["distance"]) for d in b["distances"]] == \
            [(SPORT_GROUP_CODES[g], d) for g, d in esl["siralama"]]


def test_demo_overview_matches_legacy_page(app, demo_club, monkeypatch):
    coach = _coach(app, demo_club["club"])
    statuses = set()
    for name, aid in demo_club["athletes"].items():
        r = coach.get(f"/api/v1/athletes/{aid}/results-overview")
        assert r.status_code == 200, r.text
        got = r.json()
        _assert_same(got, _legacy_expected(REPO / "tohum_veri", name, monkeypatch), name)
        statuses.add(got["branch"]["status"])
        # Gizlilik: başka sporcunun adı yanıtta yok; 17 kişilik kulüpte (n < 20) yaşıt kartı ve yüzdelik yok
        others = [n for n in demo_club["athletes"] if n != name]
        assert not any(o in r.text for o in others)
        assert all(not p["peers"]["available"] and p["peers"].get("percentile") is None for p in got["pairs"])
    # Demo, branş kartının bütün hallerini içeriyor (Elif ayırt edilebilir, Mert ayırt edilemez, yetişkin yaş dışı)
    assert {"ok", "indistinguishable", "unavailable"} <= statuses


def test_reg_overview_matches_legacy_page_with_peer_pool(app, reg_folder, monkeypatch):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ORNEK_SPORCULAR
    finally:
        sys.path.remove(str(REPO / "araclar"))
    club = _club(reg_folder, "reg-sonuc", "Regresyon")
    coach = _coach(app, club["club"])
    available = 0
    for name in ORNEK_SPORCULAR:
        got = coach.get(f"/api/v1/athletes/{club['athletes'][name]}/results-overview").json()
        _assert_same(got, _legacy_expected(reg_folder, name, monkeypatch), name)
        available += sum(p["peers"]["available"] for p in got["pairs"])
        for p in got["pairs"]:
            assert "degerler" not in json.dumps(p["peers"])   # havuz değerleri yanıta girmez
    assert available > 0  # 13 yaş erkek havuzu (n ≥ 20): kart dolu, yüzdelik antrenör notu


def test_overview_authz_and_session_filter(app, demo_club, reg_folder):
    other = _club(reg_folder, "reg-baska", "Başka")
    coach = _coach(app, demo_club["club"])
    aid = demo_club["athletes"]["Elif Demo"]
    url = f"/api/v1/athletes/{aid}/results-overview"

    full = coach.get(url).json()
    pre = coach.get(url, params={"session_id": str(demo_club["sessions"]["Demo · Ön Test"])}).json()
    assert pre["summary"]["measurements"] < full["summary"]["measurements"]
    assert all(len(p["measurements"]) == 1 for p in pre["pairs"]) and pre["summary"]["improving_tests"] == 0
    assert pre["branch"] == full["branch"]  # branş bütün kayıtlarla (eski sayfa gibi)

    # Başka kulübün oturumu ve sporcusu: 404 (varlık sızmaz)
    foreign = next(iter(other["sessions"].values()), None)
    if foreign:
        assert coach.get(url, params={"session_id": str(foreign)}).status_code == 404
    assert coach.get(f"/api/v1/athletes/{next(iter(other['athletes'].values()))}/results-overview").status_code == 404

    # Veli: kendi çocuğu olsa bile bu ekran personelindir
    parent = make_user("veli-sonuc@example.org", memberships=[])
    db = owner_session()
    try:
        db.add_all([Membership(user_id=parent.id, club_id=demo_club["club"], role="parent"),
                    Guardianship(club_id=demo_club["club"], user_id=parent.id, athlete_id=aid)])
        db.commit()
    finally:
        db.close()
    p = login(TestClient(app, base_url="http://testserver"), "veli-sonuc@example.org")
    assert p.get(url).status_code == 403


def test_ported_helpers_equal_legacy_page_functions():
    """`nitelik_durumlari` ve `yasit_yetersiz` eski sayfadakilerle aynı (streamlit taklidiyle, ayrı süreçte)."""
    script = textwrap.dedent(f"""
        import json, os, sys, types
        from unittest import mock
        sys.modules["streamlit"] = mock.MagicMock()
        sys.path.insert(0, {str(REPO)!r})
        os.chdir({str(REPO / "tohum_veri")!r})
        import pandas as pd
        from olcut.sayfalar import sonuclar as S
        from olcut import analiz, norm, katalog_islemleri as K
        sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
        from performetre_api.engine import results as R
        df = K.test_tablosu_duzelt(pd.read_excel("test_sonuclari.xlsx"))
        df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
        df_sp = pd.read_excel("sporcular.xlsx")
        n = 0
        for ad in df["Sporcu"].unique():
            zp = norm.sporcu_z_profili(df, ad)
            assert S.nitelik_durumlari(zp) == R.nitelik_durumlari(zp), ad
            assert S.BRANS_EN_AZ_NITELIK == R.BRANS_EN_AZ_NITELIK
            for t, d in analiz.rapor_konum_degiskenleri(df, ad):
                k = analiz.grup_ici_konum(df, df_sp, ad, t, d)
                eski, yeni = S.yasit_yetersiz_nedeni(k), R.yasit_yetersiz(k)
                assert bool(eski) == bool(yeni), (ad, t, eski, yeni)
                n += 1
        assert {{k for k, _ in K.NITELIK_KARTLARI}} == set(R.QUALITY_CODES)
        print(n)
    """)
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-3000:]
    assert int(out.stdout.strip()) > 50


def test_sport_group_codes_cover_engine_groups():
    groups = set(load("analiz").grup_uzakliklari.__globals__["BRANS_GRUBU_PROFILLERI"]["gruplar"])
    assert groups == set(SPORT_GROUP_CODES)
