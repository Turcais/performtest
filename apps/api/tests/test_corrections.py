"""
Kayıt düzelt: ESKİ YOL (olcut/duzeltme.py, dosyalar) == YENİ YOL (API, veritabanı) — her kaydın düzeltme
önizlemesi (değişen alanlar, türetilenler, test yaşı, uyarılar), taşıma önizlemesi ve uygulandıktan sonraki
rapor verisi. Ayrıca yetki, bayat belirteç (409), silme/geri alma ve değişiklik kaydı.
"""
from __future__ import annotations

import sys

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api.cli import run_import
from performetre_api.engine import load
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, ChangeLogEntry, Club, TestResult

from .conftest import audit_actions, login, make_user, owner_session
from .test_engine_bridge import REPO, _compare, _new_path, _old_path

CODE = "duzelt"


@pytest.fixture
def world(app, tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ORNEK_SPORCULAR, ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    pd.DataFrame(sp).to_excel(tmp_path / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(tmp_path / "test_sonuclari.xlsx", index=False)
    assert run_import([read_folder(tmp_path, CODE)], apply=True, club_name="Düzelt") == 0
    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == CODE)).one()
        by_row = {r.source_row: r.id for r in db.scalars(select(TestResult).where(TestResult.club_id == club.id))}
        athletes = {f"{a.first_name} {a.last_name}": a.id
                    for a in db.scalars(select(Athlete).where(Athlete.club_id == club.id))}
    finally:
        db.close()
    make_user("coach@example.org", memberships=[(club, "coach")])
    make_user("parent@example.org", memberships=[(club, "parent")])
    monkeypatch.chdir(tmp_path)  # eski yol Genel çalışma alanında dosyaları buradan okur/yazar
    coach = login(TestClient(app, base_url="http://testserver"), "coach@example.org")
    return {"folder": tmp_path, "club": club, "rows": by_row, "athletes": athletes, "coach": coach, "app": app,
            "names": ORNEK_SPORCULAR, "n_sample": 17}


def _legacy():
    d = load("duzeltme")
    load("kayit")._GECMIS_ONBELLEK.clear()
    return d


def _fmt_changes(changes):
    dm = load("kayit").deger_metni
    return [(f, dm(o), dm(n)) for f, o, n in changes]


def _api_changes(out):
    dm = load("kayit").deger_metni
    return [(c["field"], dm(c["old"]) if not isinstance(c["old"], dict) else c["old"]["name"],
             dm(c["new"]) if not isinstance(c["new"], dict) else c["new"]["name"]) for c in out["changes"]]


def _api_warnings(out, name):
    return [f"{name}: {w['text_tr']}" for w in out["warnings"]]


def test_correct_preview_matches_legacy_for_every_record(world):
    d, coach = _legacy(), world["coach"]
    df = d.ham_tablo()
    checked = 0
    for n in range(world["n_sample"]):
        row = df.loc[n]
        entered = d.girilen_degiskenler(row)
        for var in entered:
            v = row.get(var)
            if not load("ortak")._girildi(v):
                continue
            for new in (str(float(v) * 1.5).replace(".", ","), "0", " 7 "):
                old = d.duzeltme_onizleme(n, var, new, df)
                r = coach.post(f"/api/v1/results/{world['rows'][n + 2]}/correct/preview",
                               json={"variable": var, "value": new})
                assert r.status_code == 200, r.text
                out = r.json()
                assert _api_changes(out) == _fmt_changes(old["degisiklikler"]), (n, var, new)
                assert _api_warnings(out, row["Sporcu"]) == old["uyarilar"], (n, var, new)
                checked += 1
    assert checked >= 40


def test_correct_preview_errors_match_legacy(world):
    d, coach = _legacy(), world["coach"]
    df = d.ham_tablo()
    url = f"/api/v1/results/{world['rows'][2 + 2]}/correct/preview"  # Ece: Dikey Sıçrama (iki deneme + en iyi)
    with pytest.raises(d.DuzeltmeHatasi):
        d.duzeltme_onizleme(2, "En İyi Değer (cm)", "30", df)
    r = coach.post(url, json={"variable": "En İyi Değer (cm)", "value": "30"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "corrections.not_entered_variable"
    url0 = f"/api/v1/results/{world['rows'][0 + 2]}/correct/preview"  # tek değişkenli kayıt boşaltılamaz
    with pytest.raises(d.DuzeltmeHatasi):
        d.duzeltme_onizleme(0, "Süre (sn)", "", df)
    assert coach.post(url0, json={"variable": "Süre (sn)", "value": " "}).json()["error"]["code"] == \
        "corrections.would_be_empty"


def test_move_preview_matches_legacy(world):
    d, coach = _legacy(), world["coach"]
    df = d.ham_tablo()
    for rows, target in (([0, 1, 2], "Mert T"), ([8, 10], "Ayşe D"), ([14], "Ece K"), ([4, 7], "Ali Y")):
        old = d.tasima_onizleme(rows, target, df)
        r = coach.post("/api/v1/results/move/preview",
                       json={"result_ids": [str(world["rows"][n + 2]) for n in rows],
                             "target_athlete_id": str(world["athletes"][target])})
        assert r.status_code == 200, r.text
        for n, out in zip(rows, r.json(), strict=True):
            assert _api_changes(out) == _fmt_changes(old[n]["degisiklikler"]), (n, target)
            assert _api_warnings(out, target) == old[n]["uyarilar"], (n, target)
    r = coach.post("/api/v1/results/move/preview", json={"result_ids": [str(world["rows"][2])],
                                                          "target_athlete_id": str(world["athletes"]["Ece K"])})
    assert r.json()["error"]["code"] == "corrections.same_athlete"


def _token(coach, club, rid):
    rows = coach.get(f"/api/v1/clubs/{club.id}/results").json() + \
        coach.get(f"/api/v1/clubs/{club.id}/results", params={"deleted": True}).json()
    return next(x["updated_at"] for x in rows if x["id"] == str(rid))


def test_apply_old_path_equals_new_path(world, monkeypatch):
    d, coach, club, rows = _legacy(), world["coach"], world["club"], world["rows"]
    ids = lambda ns: [str(rows[n + 2]) for n in ns]  # noqa: E731

    # 1) Değer düzelt: Ece'nin ikinci 20m'si; Mert'in Esneklik 1. denemesi (en iyi yeniden hesaplanır).
    for n, var, val in ((1, "Süre (sn)", "4,9"), (6, "Deneme 1 (cm)", "25")):
        d.kayit_duzelt(n, var, val, "yanlış girilmiş")
        r = coach.post(f"/api/v1/results/{rows[n + 2]}/correct",
                       json={"variable": var, "value": val, "note": "yanlış girilmiş",
                             "expected_updated_at": _token(coach, club, rows[n + 2])})
        assert r.status_code == 200 and r.json()["changes"] >= 1, r.text
    # 2) Taşı: Mert'in El Kavrama'sı Ece'ye (test yaşı ve türetilenler Ece'ye göre).
    d.kayit_tasi([7], "Ece K")
    r = coach.post("/api/v1/results/move", json={"result_ids": ids([7]), "target_athlete_id":
                                                 str(world["athletes"]["Ece K"]),
                                                 "expected": {ids([7])[0]: _token(coach, club, rows[9])}})
    assert r.status_code == 200, r.text
    # 3) Sil (iki kayıt) ve birini geri al.
    d.kayit_sil([4, 5])
    r = coach.post("/api/v1/results/delete", json={"result_ids": ids([4, 5]), "expected": {
        i: _token(coach, club, i) for i in ids([4, 5])}})
    assert r.status_code == 200 and r.json()["results"] == 2
    d.kayit_geri_al([5])
    assert coach.post("/api/v1/results/restore", json={"result_ids": ids([5, 3])}).json() == {
        "results": 1, "changes": 1}  # silinmemiş kayıt (3) atlanır

    load("kayit")._GECMIS_ONBELLEK.clear()
    names = world["names"]
    old = _old_path(world["folder"], names, monkeypatch)
    new = _new_path(CODE, names, monkeypatch)
    assert _compare(old, new) == []

    # Değişiklik kaydı: eski kaydın alanlarıyla aynı alanlar, aynı sırada (Satır yerine kayıt kimliği).
    legacy_log = d.degisiklik_kaydi_oku()
    legacy_fields = [(r["İşlem"], r["Alan"], r["Eski değer"], r["Yeni değer"]) for _, r in legacy_log.iterrows()
                     if r["Alan"] != "Silindi"]
    db = owner_session()
    try:
        entries = db.scalars(select(ChangeLogEntry).where(ChangeLogEntry.club_id == club.id,
                                                          ChangeLogEntry.action != "import")
                             .order_by(ChangeLogEntry.id)).all()
    finally:
        db.close()
    action = {"correct": "Düzeltme", "move": "Taşıma", "delete": "Silme", "restore": "Geri alma"}
    dm = load("kayit").deger_metni
    api_fields = [(action[e.action], e.field, e.old_value["name"] if isinstance(e.old_value, dict) else dm(e.old_value),
                   e.new_value["name"] if isinstance(e.new_value, dict) else dm(e.new_value))
                  for e in entries if e.field != "Silindi"]
    assert api_fields == legacy_fields
    assert [e.action for e in entries if e.field == "Silindi"] == ["delete", "delete", "restore"]
    assert {"results.correct", "results.move", "results.delete", "results.restore"} <= set(audit_actions())


def test_stale_token_permissions_and_listing(world):
    coach, club, rows, app = world["coach"], world["club"], world["rows"], world["app"]
    rid = rows[2]
    token = _token(coach, club, rid)
    body = {"variable": "Süre (sn)", "value": "4,5", "expected_updated_at": token}
    assert coach.post(f"/api/v1/results/{rid}/correct", json=body).status_code == 200
    r = coach.post(f"/api/v1/results/{rid}/correct", json={**body, "value": "4,6"})  # eski belirteç
    assert r.status_code == 409 and r.json()["error"]["code"] == "corrections.stale"

    parent = login(TestClient(app, base_url="http://testserver"), "parent@example.org")
    assert parent.post(f"/api/v1/results/{rid}/correct/preview", json={"variable": "Süre (sn)", "value": "1"}
                       ).status_code in (403, 404)
    assert parent.get(f"/api/v1/clubs/{club.id}/results").status_code == 403
    assert parent.get(f"/api/v1/clubs/{club.id}/change-log").status_code == 403
    other = make_user("other@example.org")
    assert login(TestClient(app, base_url="http://testserver"), other.email).post(
        "/api/v1/results/delete", json={"result_ids": [str(rid)], "expected": {}}).status_code == 404

    listed = coach.get(f"/api/v1/clubs/{club.id}/results", params={"no_session": True}).json()
    assert len(listed) == len(rows) and {"Süre (sn)"} == set(next(x for x in listed if x["id"] == str(rid))
                                                             ["entered_variables"])
    log = coach.get(f"/api/v1/clubs/{club.id}/change-log").json()
    # Düzeltme test yaşını da doğum tarihinden yeniden hesaplar (eski davranış: dosyadaki 10 → o günkü 9).
    assert {(e["action"], e["field"]) for e in log} == {("correct", "Süre (sn)"), ("correct", "Test Yaşı"),
                                                        ("import", "")}
    assert all(e["actor_name"] for e in log if e["action"] == "correct")
    # Eski kayıttaki Sporcu ve Test sütunları: düzeltilen kaydın sporcusu ve testi adıyla gelir.
    assert all(e["athlete_name"] and e["test_name"] for e in log if e["action"] == "correct")
    # Silinen kayıt düzeltilemez; önce geri alınır.
    tok = _token(coach, club, rows[3])
    assert coach.post("/api/v1/results/delete", json={"result_ids": [str(rows[3])], "expected": {str(rows[3]): tok}}
                      ).status_code == 200
    r = coach.post(f"/api/v1/results/{rows[3]}/correct/preview", json={"variable": "Süre (sn)", "value": "4"})
    assert r.json()["error"]["code"] == "corrections.deleted"
