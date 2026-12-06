"""
Karşılaştırma (Faz 3, `/clubs/{id}/comparison/*`):
- aynen yazılmış `sporcular_arasi` / `oturumlar_arasi` eski fonksiyonlarla dosya üzerinde AYNI,
- API sonucu eski ekranın dosyadan hesapladığıyla aynı (demo: 17 sporcu, iki oturum; Wilcoxon),
- dışa aktarma: Türkçe CSV eski çıktıyla bayt bayt aynı; öbür dillerde başlıklar ve sözcükler çevrili,
- kulüpler arası: yalnız onaylı + arşivde olmayan kulüpler; seçili kulüp onaysızsa kilitli; başka kulübün adı ve
  sporcu adı yanıtta yok; n < 10 hücrede değer yok; en küçük / en büyük hiç yok; denetim kaydı,
- yetki: veli 403, başka kulübün sporcusu/oturumu 422, aynı oturum iki tarafta 422.
"""
from __future__ import annotations

import io
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import select

from performetre_api.engine import comparison as cmp
from performetre_api.engine import load
from performetre_api.models import Club, Membership

from .conftest import audit_actions, login, make_user, owner_session
from .test_results import REPO, _club, _coach

DEMO = REPO / "tohum_veri"
ON, SON = "Demo · Ön Test", "Demo · Son Test"


def _legacy_df(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    ki = load("katalog_islemleri")
    df = ki.test_tablosu_duzelt(pd.read_excel(folder / "test_sonuclari.xlsx"))
    df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    return df, pd.read_excel(folder / "sporcular.xlsx")


def _cases(df: pd.DataFrame) -> list[tuple[str, str]]:
    k = load("karsilastirma")
    out = []
    for t in sorted(df["Test"].dropna().unique()):
        for v in k.sayisal_degiskenler(df, t)[:2]:
            out.append((t, v))
    return out


# ── Aynen yazılmış fonksiyonlar ─────────────────────────────────────────────


def test_ported_functions_equal_legacy(monkeypatch):
    k = load("karsilastirma")
    monkeypatch.chdir(DEMO)  # eski fonksiyon sporcu tablosunu çalışma klasöründen okur
    df, sp = _legacy_df(DEMO)
    names = sorted(df["Sporcu"].unique())
    kids, adults = [n for n in names if n.split()[0] in {"Elif", "Mert", "Can", "Ali", "Nisa"}], names[-4:]
    cases = _cases(df)
    assert len(cases) > 10
    for test, var in cases:
        for a, b, ot, z in ((kids, adults, None, True), (names, (), (SON,), False), (adults, kids, (ON, SON), True)):
            assert cmp.sporcular_arasi(df, sp, test, var, a, b, ot, z) == k.sporcular_arasi(df, test, var, a, b, ot, z)
        assert cmp.oturumlar_arasi(df, sp, test, var, [ON], [SON]) == k.oturumlar_arasi(df, test, var, [ON], [SON])


# ── API: Genel ve Oturumlar arası ───────────────────────────────────────────


@pytest.fixture
def demo(app):
    d = _club(DEMO, "demo-kulup", "Demo")
    d["client"] = _coach(app, d["club"])
    return d


def test_athletes_api_matches_legacy(demo, monkeypatch):
    k = load("karsilastirma")
    c, base, ids = demo["client"], f"/api/v1/clubs/{demo['club']}/comparison", demo["athletes"]
    kids = ["Elif Demo", "Mert Demo", "Kaan Demo", "Can Demo"]
    adults = ["Barış Demo", "Selin Demo", "Onur Demo", "Tolga Demo"]
    sel = {"group_a": [str(ids[n]) for n in adults], "group_b": [str(ids[n]) for n in kids],
           "session_ids": [str(demo["sessions"][SON])]}
    opts = c.post(f"{base}/athletes/options", json=sel)
    assert opts.status_code == 200, opts.text
    o = opts.json()
    monkeypatch.chdir(DEMO)
    df, sp = _legacy_df(DEMO)
    df_o = df[df["Oturum"].astype(str).isin([SON])]
    assert [t["test"] for t in o["tests"]] == k.ortak_testler(df_o, adults + kids)
    assert o["mixed"] is k.karisik_mi(k.sporcu_ozellikleri(adults + kids))
    assert o["tests"], "demo sporcularının ortak testi olmalı"
    checked = 0
    for t in o["tests"]:
        assert [v["name"] for v in t["variables"]] == k.sayisal_degiskenler(df_o, t["test"])
        for v in t["variables"][:1]:
            r = c.post(f"{base}/athletes", json={**sel, "test": t["test"], "variable": v["name"], "z": True})
            assert r.status_code == 200, r.text
            got = r.json()
            exp = k.sporcular_arasi(df, t["test"], v["name"], adults, kids, (SON,), z=True)
            name_of = {str(i): n for n, i in ids.items()}
            assert [(x["group"], name_of[x["athlete_id"]], x["value"], x["age"], x["z"]) for x in got["rows"]] == \
                [(e["Grup"], e["Sporcu"], e["Değer"], e["Yaş"], e["Z"]) for e in exp["satirlar"]]
            assert got["young"] is exp["kucuk"] and got["mixed"] is exp["karisik"]
            assert got["young"] is True and got["ranked"] is False  # 11 yaş altı var: sıralama yok
            for g, oz in exp["ozet"].items():
                s = got["summary"][g]
                assert (s["n"], s["mean"], s["min"], s["max"], s["p25"]) == \
                    (oz["n"], oz.get("ortalama"), oz.get("en_kucuk"), oz.get("en_buyuk"), oz.get("p25"))
                assert s["p25"] is None  # n < 20: yüzdelik yok
            assert sorted(name_of[i] for i in got["unmeasured"]) == exp["olcumsuz"]
            checked += 1
    assert checked >= 2

    # dışa aktarma: Türkçe CSV eski çıktıyla bayt bayt aynı
    t0, v0 = o["tests"][0]["test"], o["tests"][0]["variables"][0]["name"]
    body = {**sel, "test": t0, "variable": v0, "z": False}
    csv_tr = c.post(f"{base}/athletes/export?format=csv&lang=tr", json=body)
    assert csv_tr.status_code == 200
    assert csv_tr.headers["content-disposition"].startswith('attachment; filename="Karsilastirma_sporcular_')
    da = load("disa_aktarma")
    r = k.sporcular_arasi(df, t0, v0, adults, kids, (SON,), z=False)
    assert csv_tr.content == da.tablo_csv(k.sporcular_arasi_disa(df, r, t0, v0, (SON,)))
    csv_en = c.post(f"{base}/athletes/export?format=csv&lang=en", json=body).content.decode("utf-8-sig")
    assert csv_en.splitlines()[0].startswith("Athlete;Group;Age;Sex;Test;Variable;Unit;Measured on;Session;Value")
    assert "Kadın" not in csv_en and "Erkek" not in csv_en
    xlsx = c.post(f"{base}/athletes/export?format=xlsx&lang=de", json=body)
    sheets = pd.read_excel(io.BytesIO(xlsx.content), sheet_name=None)
    assert list(sheets) == ["Ergebnisse", "Gruppenübersicht"]
    assert "Mittelwert" in sheets["Gruppenübersicht"].columns


def test_sessions_api_matches_legacy(demo, monkeypatch):
    k = load("karsilastirma")
    c, base = demo["client"], f"/api/v1/clubs/{demo['club']}/comparison"
    sel = {"before": [str(demo["sessions"][ON])], "after": [str(demo["sessions"][SON])]}
    o = c.post(f"{base}/sessions/options", json=sel).json()
    monkeypatch.chdir(DEMO)
    df, _ = _legacy_df(DEMO)
    assert [t["test"] for t in o["tests"]] == k.oturum_testleri(df, [ON], [SON])
    name_of = {str(i): n for n, i in demo["athletes"].items()}
    tested = {"stat": 0, "low": 0}
    for t in o["tests"]:
        v = t["variables"][0]["name"]
        got = c.post(f"{base}/sessions", json={**sel, "test": t["test"], "variable": v}).json()
        exp = k.oturumlar_arasi(df, t["test"], v, [ON], [SON])
        assert [(name_of[x["athlete_id"]], x["before"], x["after"], x["diff"], x["age"]) for x in got["rows"]] == \
            [(e["Sporcu"], e["Önce"], e["Sonra"], e["Fark"], e["Yaş"]) for e in exp["satirlar"]]
        assert [cmp.VERDICT[e["Yorum"]] for e in exp["satirlar"]] == [x["verdict"] for x in got["rows"]]
        w = k.wilcoxon_isaretli_sira([e["Fark"] for e in exp["satirlar"]])
        st = got["stats"]
        if w.get("yetersiz"):
            assert st["insufficient"] and st["p"] is None and st["n"] == w["n"]
            tested["low"] += 1
        else:
            assert (st["n"], st["w"], st["p"], st["r"]) == (w["n"], w["w"], w["p"], w["r"])
            assert st["effect"] == cmp.EFFECT[k.etki_metni(w["r"])]
            tested["stat"] += 1
        # 11 yaş altı satırda yalnız arttı / azaldı / değişmedi
        for x in got["rows"]:
            if x["age"] is not None and x["age"] < 11:
                assert x["verdict"] in ("increased", "decreased", "same")
    assert tested["stat"] >= 1

    t0, v0 = o["tests"][0]["test"], o["tests"][0]["variables"][0]["name"]
    body = {**sel, "test": t0, "variable": v0, "stats": True}
    got = c.post(f"{base}/sessions/export?format=csv&lang=tr", json=body)
    r = k.oturumlar_arasi(df, t0, v0, [ON], [SON])
    w = k.wilcoxon_isaretli_sira([e["Fark"] for e in r["satirlar"]])
    disa = k.oturumlar_arasi_disa(r, t0, v0, k.oturum_adlari(df, [ON]), k.oturum_adlari(df, [SON]))
    assert got.content == load("disa_aktarma").tablo_csv(k.csv_ile_istatistik(disa, w))
    ar = c.post(f"{base}/sessions/export?format=xlsx&lang=ar", json=body)
    sheets = pd.read_excel(io.BytesIO(ar.content), sheet_name=None)
    assert "النتائج" in sheets and "الاتجاه" in sheets["النتائج"].columns

    # aynı oturum iki tarafta → 422
    same = {"before": sel["before"], "after": sel["before"]}
    assert c.post(f"{base}/sessions/options", json=same).status_code == 422


def test_comparison_authz(app, demo):
    base = f"/api/v1/clubs/{demo['club']}/comparison"
    other = _club(REPO / "tohum_veri" / "kulupler" / "demo-kulup-b", "demo-b", "B")
    foreign_athlete = next(iter(other["athletes"].values()))
    foreign_session = next(iter(other["sessions"].values()), None)
    c = demo["client"]
    assert c.post(f"{base}/athletes/options", json={"group_a": [str(foreign_athlete)]}).status_code == 422
    if foreign_session:
        assert c.post(f"{base}/sessions/options",
                      json={"before": [str(foreign_session)], "after": [str(demo["sessions"][SON])]}).status_code == 422
    # başka kulübün antrenörü: 403
    oc = _coach(app, other["club"])
    assert oc.post(f"{base}/athletes/options", json={}).status_code == 403
    assert oc.get(f"{base}/clubs/options").status_code == 403
    # veli: 403
    make_user("veli@example.org", memberships=[])
    db = owner_session()
    try:
        from performetre_api.models import User
        u = db.scalars(select(User).where(User.email == "veli@example.org")).one()
        db.add(Membership(user_id=u.id, club_id=demo["club"], role="parent"))
        db.commit()
    finally:
        db.close()
    from fastapi.testclient import TestClient
    pc = login(TestClient(app, base_url="http://testserver"), "veli@example.org")
    assert pc.post(f"{base}/athletes", json={"group_a": [], "test": "x", "variable": "y"}).status_code == 403
    assert pc.get(f"{base}/clubs/options").status_code == 403


# ── Kulüpler arası ──────────────────────────────────────────────────────────


def _reg_club_folder(tmp_path: Path, code: str, consent: bool) -> Path:
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    folder = tmp_path / code
    folder.mkdir()
    pd.DataFrame(sp).to_excel(folder / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(folder / "test_sonuclari.xlsx", index=False)
    (folder / "kulup.json").write_text(json.dumps({"ad": code.upper(), "karsilastirma_onayi": consent}),
                                       encoding="utf-8")
    return folder


def test_clubs_comparison(app, tmp_path):
    k = load("karsilastirma")
    folders = {code: _reg_club_folder(tmp_path, code, consent)
               for code, consent in (("reg-a", True), ("reg-c", True), ("reg-b", True), ("reg-x", False),
                                     ("reg-arsiv", True))}
    clubs = {code: _club(f, code, f"Kulüp {code} Adı") for code, f in folders.items()}
    db = owner_session()
    try:
        db.get(Club, clubs["reg-arsiv"]["club"]).archived_at = datetime.now(UTC)
        db.commit()
    finally:
        db.close()

    # onaysız kulüp: kilitli, ötekilerin hiçbir şeyi dönmez
    cx = _coach(app, clubs["reg-x"]["club"])
    ox = cx.get(f"/api/v1/clubs/{clubs['reg-x']['club']}/comparison/clubs/options").json()
    assert ox["status"] == "no_consent" and ox["participants"] == [] and ox["tests"] == []
    assert cx.post(f"/api/v1/clubs/{clubs['reg-x']['club']}/comparison/clubs",
                   json={"test": "30m Sprint", "variable": "Süre (sn)"}).status_code == 403

    ca = _coach(app, clubs["reg-b"]["club"])
    base = f"/api/v1/clubs/{clubs['reg-b']['club']}/comparison/clubs"
    o = ca.get(f"{base}/options")
    assert o.status_code == 200, o.text
    o = o.json()
    assert o["status"] == "ok" and o["consenting"] == 3  # arşivdeki ve onaysız kulüp yok
    assert o["participants"] == [{"own": True, "index": None, "name": "Kulüp reg-b Adı"},
                                 {"own": False, "index": 1, "name": None}, {"own": False, "index": 2, "name": None}]
    test = next(t for t in o["tests"] if t["test"] == "30m Sprint")
    ki = load("katalog_islemleri")
    order = ["reg-b", "reg-a", "reg-c"]
    veriler = [(code, pd.read_excel(folders[code] / "sporcular.xlsx"),
                ki.test_tablosu_duzelt(pd.read_excel(folders[code] / "test_sonuclari.xlsx"))) for code in order]
    label = {"reg-b": (True, None), "reg-a": (False, 1), "reg-c": (False, 2)}
    rows = []
    for var in test["variables"]:
        assert var["normed"] is bool(k.normlu_degisken("30m Sprint", var["name"]))
        r = ca.post(base, json={"test": "30m Sprint", "variable": var["name"], "z": True})
        assert r.status_code == 200, r.text
        for code in ("reg-a", "reg-c", "reg-x", "reg-arsiv"):
            assert f"Kulüp {code} Adı" not in r.text
        got = r.json()
        # beklenen: eski kulupler_arasi, dosyalardan; etiket sırası seçili kulüp + kod sırası
        exp = k.kulupler_arasi(veriler, "30m Sprint", var["name"], z=var["normed"])
        assert [(x["age_band"], x["sex"], (x["club"]["own"], x["club"]["index"]), x["n"], x["mean"], x["mean_age"],
                 x["mean_z"], x["p25"], x["p75"], x["insufficient"]) for x in got["rows"]] == \
            [(e["Yaş bandı"], cmp.SEX[e["Cinsiyet"]], label[e["Kulüp"]], e["n"], e["Ortalama"], e["Ort. yaş"],
              e.get("Ort. Z"), e["P25"], e["P75"], bool(e["Not"])) for e in exp["satirlar"]]
        assert all("min" not in x and "max" not in x for x in got["rows"])
        rows += got["rows"]
    assert any(x["mean"] is not None and x["p25"] is not None for x in rows)   # n ≥ 20 hücre
    assert any(x["insufficient"] and x["mean"] is None and x["mean_age"] is None for x in rows)
    assert "comparison.clubs" in audit_actions()

    bad = ca.post(base, json={"test": "Yok Böyle Test", "variable": "x"})
    assert bad.status_code == 422
