"""
Katalog ve norm editörü (Faz 4c): yerleşik içerik kendi denetiminden geçer, sürüm motora ulaşır ve geri alınır,
yayınlanmamış taslak kimseyi etkilemez, kullanılan test/değişken kaldırılamaz, kapalı test eski kayıtları bozmaz,
raporda sürüm yazar, sürümler değiştirilemez, iki yönetici birbirinin üstüne yazmaz.
"""
from __future__ import annotations

import base64
import io
import threading
import time
from datetime import date

import openpyxl
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from performetre_api import catalog_service as svc
from performetre_api.db import new_session
from performetre_api.engine import load, overlay
from performetre_api.engine.catalog import _all_items
from performetre_api.models import Athlete, AuditEvent, CatalogRelease, TestResult, TestSession

from .conftest import login, make_club, make_user, owner_session

A = "/api/v1/admin/catalog"
SPRINT = "20m Sürat (TSYT)"  # yerleşik, çeyrek tablolu norm
JUMP = "Standing Long Jump (Yatay Sıçrama)"
NEW = "Kaleci Reaksiyon Testi"
VAR = "Reaksiyon Süresi (sn)"
SHELF = {"category": "Çocuk ve Genç Fiziksel Uygunluk Bataryaları", "battery": "Kendi testlerimiz"}


@pytest.fixture
def root(app, client):
    make_user("root@example.org", superadmin=True)
    return login(client, "root@example.org")


def version(c) -> int:
    return c.get(f"{A}/draft").json()["version"]


def new_test(c, **kw):
    body = {"version": version(c), "name": NEW, **SHELF, "protocol": "## Uygulama\n1. Hazır ol.", "source": "Kulüp içi protokol, 2026",
            "variables": [VAR], "directions": {VAR: "low"}, "quality": "speed", **kw}
    return c.post(f"{A}/test", json=body)


def rows(ages=(9, 10), base=0.40):
    return [{"age": a, "sex": s, "bands": {p: round(base + i * 0.02, 3) for i, p in enumerate(("P5", "P25", "P50", "P75", "P95"))}}
            for a in ages for s in ("female", "male")]


def put_norm(c, test=NEW, variable=VAR, **kw):
    return c.put(f"{A}/norm", json={"version": version(c), "test": test, "variable": variable, "unit": "sn", "direction": "low",
                                    "source": "Örnek ve ark. (2020), açık erişim", "n": "420", "rows": rows(), **kw})


def publish(c, note="deneme sürümü"):
    r = c.post(f"{A}/publish", json={"version": version(c), "note": note})
    assert r.status_code == 201, r.text
    return r.json()


def codes(r) -> list[str]:
    assert r.status_code == 422, r.text
    return [p["code"] for p in r.json()["error"]["details"]["problems"]]


def world(results=(), birth=date(2016, 5, 1)):
    """Kulüp + antrenör + 1 sporcu; results: [(test, {değişken: değer})]."""
    club = make_club()
    make_user("coach@example.org", memberships=[(club, "coach")])
    db = owner_session()
    try:
        a = Athlete(club_id=club.id, first_name="Elif", last_name="Demo", sex="female", birth_date=birth,
                    height_cm=140, weight_kg=33)
        db.add(a)
        db.flush()
        s = TestSession(club_id=club.id, name="Ön", held_on=date(2026, 5, 10))
        db.add(s)
        db.flush()
        for test, measures in results:
            db.add(TestResult(club_id=club.id, athlete_id=a.id, session_id=s.id, test_name=test, measured_on=s.held_on,
                              measures=measures))
        db.commit()
        return club.id, a.id
    finally:
        db.close()


# ── Yerleşik içerik ────────────────────────────────────────────────────────


def test_builtin_content_passes_its_own_rules_and_roundtrips():
    """Yerleşik normların hepsi editörün kuralından geçer; hiçbir fark yokken kurulan içerik yerleşiğin aynısıdır."""
    base = overlay.builtin()
    built = overlay.build(overlay.EMPTY)
    assert built.catalog == base.catalog and built.norms == base.norms and list(built.norms) == list(base.norms)
    for key, norm in base.norms.items():
        ages = svc._rows_to_ages(svc.ages_out(norm))
        assert svc.check_ages(ages) == [], key
        o = {"ages": ages, "source": norm["kaynak"], "n": str(norm["n"]), "direction": overlay.norm_direction(norm)}
        rebuilt = overlay.build({"tests": {}, "norms": {key: o}}).norms[key]
        assert {a: {s: {p: v for p, v in b.items()} for s, b in x.items()} for a, x in rebuilt["yaslar"].items()} == norm["yaslar"], key
        assert svc.check_norm(key, o, built)[0] == []


def test_every_builtin_test_opens_in_editor_and_saving_unchanged_adds_nothing(root):
    listing = root.get(f"{A}/tests").json()
    assert {t["name"] for t in listing["tests"]} == {i["name"] for i in _all_items()}
    db = new_session()
    try:
        empty = svc._normal(overlay.EMPTY)
        for t in listing["tests"]:
            v = svc.test_view(db, empty, empty, t["name"])
            out = svc.set_test(db, empty, empty, {
                "name": v["name"], "protocol": v["protocol"], "source": v["source"], "quality": v["quality"],
                "variables": [x["name"] for x in v["variables"]], "directions": {}, "closed": False}, create=False)
            assert out == empty, t["name"]
        for n in svc.list_norms(empty, empty):
            v = svc.norm_view(db, empty, empty, n["test"], n["variable"])
            out = svc.set_norm(db, empty, empty, {**{k: v[k] for k in ("test", "variable", "unit", "direction", "source", "n")},
                                                  "rows": None if v["quarters"] else v["rows"], "removed": False})
            assert out == empty, n
    finally:
        db.close()


# ── Taslak → yayın → motor → geri dönüş ────────────────────────────────────


def test_new_test_with_norm_reaches_engine_only_after_publish_and_can_be_rolled_back(root, app):
    _, athlete = world()
    r = new_test(root)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "new"
    assert put_norm(root).status_code == 200
    assert root.get("/api/v1/catalog/test", params={"name": NEW}).status_code == 404  # taslak kimseye görünmez

    d = root.get(f"{A}/draft").json()
    assert [c["kind"] for c in d["changes"]] == ["test_added", "norm_added"] and not d["errors"] and d["release"] == 0
    assert publish(root)["id"] == 1

    t = root.get("/api/v1/catalog/test", params={"name": NEW}).json()
    assert t["norm"] == "norm" and t["quality"] == "speed" and t["variables"] == [VAR] and t["bulk_entry"]
    assert NEW in [x["name"] for x in root.get("/api/v1/catalog/tests", params={"q": "kaleci"}).json()]
    n = load("norm")
    assert n.degisken_yonu(NEW, VAR) is True
    z = n.yas_z_skoru(NEW, VAR, 10, "Kadın", 0.40)
    assert z is not None

    back = root.post(f"{A}/releases/0/restore", json={"version": version(root)})
    assert back.status_code == 200, back.text
    assert root.get("/api/v1/catalog/test", params={"name": NEW}).status_code == 200  # yayınlanana dek yürürlükte
    assert publish(root, "ilk hale dönüş")["id"] == 2
    assert root.get("/api/v1/catalog/test", params={"name": NEW}).status_code == 404
    assert n.NORMATIF_YAS == overlay.builtin().norms and load("katalog_islemleri").TEST_KATALOGU == overlay.builtin().catalog
    assert [r["id"] for r in root.get(f"{A}/releases").json()] == [2, 1, 0]


def test_edited_norm_changes_interpretation_and_report_carries_version(root, app):
    from fastapi.testclient import TestClient
    _, athlete = world([(JUMP, {"Deneme 1 (cm)": 150.0})])
    key = next(k for k in overlay.builtin().norms if "ceyrekler" not in overlay.builtin().norms[k] and " (cm)" in k)
    test, variable = key.split(overlay.SEP)
    before = load("norm").yas_z_skoru(test, variable, 10, "Kadın", 25)
    cur = root.get(f"{A}/norm", params={"test": test, "variable": variable}).json()
    shifted = [{**r, "bands": {p: v + 7 for p, v in r["bands"].items()}} for r in cur["rows"]]
    r = put_norm(root, test, variable, unit=cur["unit"], direction=cur["direction"], source=cur["source"], n=cur["n"], rows=shifted)
    assert r.status_code == 200, r.text
    assert r.json()["live_rows"] == cur["rows"] and r.json()["rows"] == shifted and r.json()["status"] == "modified"

    coach = login(TestClient(app), "coach@example.org")
    engine = load("ortak").SURUM.removeprefix("Paket ").strip()
    url = f"/api/v1/athletes/{athlete}/reports/parent"
    assert f"Norm ve katalog sürümü: {engine}.0" in coach.get(url, params={"lang": "tr"}).text
    publish(root)
    for lang in ("tr", "en", "de", "fr", "es", "ru", "ar"):
        assert f"{engine}.1</p></div></body></html>" in coach.get(url, params={"lang": lang}).text
    assert f"{engine}.1</p>" in coach.get(f"/api/v1/athletes/{athlete}/reports/coach").text
    assert load("norm").yas_z_skoru(test, variable, 10, "Kadın", 25) != before


def test_pdf_download_is_recorded_with_norm_version(root, app, monkeypatch):
    from fastapi.testclient import TestClient

    from performetre_api.reports import pdf
    club, athlete = world()
    monkeypatch.setattr(pdf, "html_to_pdf", lambda html: b"%PDF-")
    new_test(root)
    publish(root)
    coach = login(TestClient(app), "coach@example.org")
    for u in (f"/api/v1/athletes/{athlete}/reports/parent?lang=de&format=pdf", f"/api/v1/athletes/{athlete}/reports/coach?format=pdf",
              f"/api/v1/clubs/{club}/reports/club?format=pdf"):
        assert coach.get(u).status_code == 200
    db = owner_session()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "report.pdf").order_by(AuditEvent.id)).all()
    assert [(e.details["kind"], e.details["lang"], e.details["catalog_release"]) for e in ev] == [
        ("parent", "de", 1), ("coach", "tr", 1), ("club", "tr", 1)]
    assert "Elif" not in str([e.details for e in ev])
    db.close()


# ── Kapatma ve kullanımda olanı koruma ─────────────────────────────────────


def _payload(test, athlete, value=None):
    return {"tests": [test], "athletes": [str(athlete)], "info": {"held_on": "2026-05-12"},
            "values": {str(athlete): {test: {VAR: value}}} if value else {}}


def test_closed_test_blocks_new_drafts_but_open_draft_can_finish(root, app):
    from fastapi.testclient import TestClient
    club, athlete = world()
    new_test(root)
    publish(root)
    coach = login(TestClient(app), "coach@example.org")
    r = coach.post(f"/api/v1/clubs/{club}/session-drafts", json={"payload": _payload(NEW, athlete)})
    assert r.status_code == 201, r.text
    draft = r.json()

    cur = root.get(f"{A}/test", params={"name": NEW}).json()
    assert cur["usage"]["open_drafts"] == 1
    body = {"version": cur["version"], "name": NEW, "protocol": cur["protocol"], "source": cur["source"], "quality": "speed",
            "variables": [VAR], "directions": {VAR: "low"}, "closed": True}
    assert root.put(f"{A}/test", json=body).status_code == 200
    assert [c["kind"] for c in root.get(f"{A}/draft").json()["changes"]] == ["test_closed"]
    publish(root)

    assert NEW not in [t["name"] for t in coach.get("/api/v1/catalog/tests").json()]
    closed = [t for t in coach.get("/api/v1/catalog/tests", params={"include_closed": True}).json() if t["name"] == NEW]
    assert closed and closed[0]["closed"]
    assert coach.get("/api/v1/catalog/test", params={"name": NEW}).json()["closed"]
    r = coach.post(f"/api/v1/clubs/{club}/session-drafts", json={"payload": _payload(NEW, athlete)})
    assert r.status_code == 422 and "closed_test" in r.text
    r = coach.put(f"/api/v1/session-drafts/{draft['id']}", json={"version": draft["version"], "payload": _payload(NEW, athlete, "0,41")})
    assert r.status_code == 200, r.text
    r = coach.post(f"/api/v1/session-drafts/{draft['id']}/submit", json={"version": r.json()["version"], "confirm_warnings": True})
    assert r.status_code in (200, 201), r.text


def test_used_test_and_variable_cannot_be_removed_even_by_rollback(root):
    new_test(root, variables=[VAR, "Hata Sayısı"], directions={VAR: "low"})
    put_norm(root)
    publish(root)
    world([(NEW, {VAR: 0.5})])
    r = root.post(f"{A}/test/revert", json={"version": version(root), "name": NEW})
    assert codes(r) == ["test_in_use"]
    body = {"version": version(root), "name": NEW, "protocol": "x", "source": "Kulüp içi protokol", "quality": "auto",
            "directions": {}, "closed": False}
    assert "variable_in_use" in codes(root.put(f"{A}/test", json={**body, "variables": ["Hata Sayısı"]}))
    view = root.get(f"{A}/test", params={"name": NEW}).json()
    assert {v["name"]: v["locked"] for v in view["variables"]} == {VAR: True, "Hata Sayısı": False}
    back = root.post(f"{A}/releases/0/restore", json={"version": version(root)}).json()
    assert back["kept"] == [NEW]
    publish(root)
    t = root.get("/api/v1/catalog/test", params={"name": NEW}).json()  # kapalı ama tanımı ve normu duruyor
    assert t["closed"] and t["norm"] == "norm"


# ── Denetim kuralları ──────────────────────────────────────────────────────


@pytest.mark.parametrize("change,code", [
    ({"variables": [], "directions": {}}, "no_variables"),
    ({"protocol": "  "}, "no_protocol"),
    ({"source": "x"}, "no_source"),
    ({"variables": ["Kilo (kg)"], "directions": {}}, "bad_variable"),
    ({"variables": ["Tarih"], "directions": {}}, "bad_variable"),
    ({"variables": ["_gizli"], "directions": {}}, "bad_variable"),
    ({"variables": ["a › b"], "directions": {}}, "bad_variable"),
    ({"variables": ["Süre", "süre"], "directions": {}}, "duplicate_variable"),
    ({"variables": ["Deneme 1 (sn)"], "directions": {"Deneme 1 (sn)": "high"}}, "best_is_minimum"),
    ({"variables": ["Mesafe (cm)"], "directions": {"Mesafe (cm)": "low"}}, "best_is_maximum"),
    ({"name": "Test › A"}, "bad_name"),
    ({"category": "Yok"}, "unknown_shelf"),
])
def test_new_test_rules(root, change, code):
    before = version(root)
    assert code in codes(new_test(root, **change))
    assert version(root) == before


def test_existing_names_and_aliases_are_taken(root):
    alias = next(iter(load("katalog_islemleri").TEST_TAKMA_AD))
    for name in (SPRINT, SPRINT.upper(), alias):
        r = new_test(root, name=name)
        assert r.status_code == 409 and r.json()["error"]["code"] == "catalog_admin.name_taken", name


def test_norm_rules(root):
    new_test(root)
    r = rows()
    assert "missing_sex" in codes(put_norm(root, rows=r[:-1]))
    bad = rows()
    bad[0]["bands"]["P50"] = 9
    assert "not_increasing" in codes(put_norm(root, rows=bad))
    bad = rows()
    del bad[1]["bands"]["P95"]
    assert "missing_value" in codes(put_norm(root, rows=bad))
    assert "bad_percentiles" in codes(put_norm(root, rows=[{**x, "bands": {"P10": 1, "P50": 2}} for x in rows()]))
    assert "duplicate_row" in codes(put_norm(root, rows=[*rows(), rows()[0]]))
    assert "no_source" in codes(put_norm(root, source="kitap"))
    assert "no_sample" in codes(put_norm(root, n=""))
    assert "unknown_variable" in codes(put_norm(root, variable="Yok (sn)"))
    assert "unknown_test" in codes(put_norm(root, test="Yok Testi"))
    assert put_norm(root, rows=[{**rows()[0], "age": 200}]).status_code == 422
    # Çeyrek tablolu TSYT normunda tablo değişmez, künye değişir
    q = root.get(f"{A}/norms").json()["norms"]
    q = next(n for n in q if n["quarters"])
    r = put_norm(root, q["test"], q["variable"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "catalog_admin.quarter_table"
    r = put_norm(root, q["test"], q["variable"], rows=None, unit=q["unit"], direction=q["direction"], n=q["n"], source=q["source"] + " (ek not)")
    assert r.status_code == 200 and r.json()["status"] == "modified"


def test_builtin_norm_can_be_disabled_and_restored(root):
    q = root.get(f"{A}/norms").json()["norms"][0]
    r = put_norm(root, q["test"], q["variable"], removed=True)
    assert r.status_code == 200 and r.json()["status"] == "removed"
    publish(root)
    root.get("/api/v1/catalog/cards")
    assert overlay.norm_key(q["test"], q["variable"]) not in load("norm").NORMATIF_YAS
    d = root.post(f"{A}/norm/revert", json={"version": version(root), "test": q["test"], "variable": q["variable"]}).json()
    assert [c["kind"] for c in d["changes"]] == ["norm_reverted"]


# ── CSV / Excel ────────────────────────────────────────────────────────────


def parse(c, content: bytes, name="n.csv"):
    r = c.post(f"{A}/norm/parse", json={"filename": name, "content_base64": base64.b64encode(content).decode()})
    assert r.status_code == 200, r.text
    return r.json()


def test_table_download_uploads_back_unchanged(root):
    for n in root.get(f"{A}/norms").json()["norms"]:
        p = {"test": n["test"], "variable": n["variable"]}
        csv = root.get(f"{A}/norm/table", params=p)
        assert csv.headers["content-type"].startswith("text/csv")
        out = parse(root, csv.content)
        assert out["problems"] == [] and out["rows"] == root.get(f"{A}/norm", params=p).json()["rows"], n


def test_parse_ranges_languages_excel_and_problems(root):
    out = parse(root, "Age;Sex;P5;P25;P50;P75;P95\n20-22;girls;1,5;2;3;4;5\n20–22;M;1;2;3;4;5\n".encode())
    assert [(r["age"], r["sex"]) for r in out["rows"]] == [(a, s) for a in (20, 21, 22) for s in ("female", "male")]
    assert out["problems"] == [] and out["rows"][0]["bands"]["P5"] == 1.5
    wb = openpyxl.Workbook()
    wb.active.append(["Yaş", "Cinsiyet", "P20", "P40", "P60", "P80"])
    wb.active.append([9, "Kız", 1, 2, 3, 4])
    wb.active.append([9, "Erkek", 1, 2, 3, 4.5])
    buf = io.BytesIO()
    wb.save(buf)
    out = parse(root, buf.getvalue(), "n.xlsx")
    assert out["problems"] == [] and out["rows"][1]["bands"]["P80"] == 4.5
    out = parse(root, "Yaş;Cinsiyet;P5;P25;P50;P75;P95\nx;Kız;1;2;3;4;5\n9;?;1;2;3;4;5\n9;Kız;1;;3;4;5\n".encode())
    assert [(p["code"], p["line"]) for p in out["problems"]] == [("bad_age_cell", 2), ("bad_sex_cell", 3), ("bad_cell", 4)]
    out = parse(root, "a;b\n1;2\n".encode())
    assert [p["code"] for p in out["problems"]] == ["no_age_column", "no_sex_column", "no_percentile_column"]
    for cell in ("nan", "inf", "1e999"):
        assert parse(root, f"Yaş;Cinsiyet;P5\n9;Kız;{cell}\n".encode())["problems"][0]["code"] == "bad_cell"


# ── Eşzamanlılık, değiştirilemezlik ────────────────────────────────────────


def test_stale_version_conflicts_and_nothing_to_publish(root):
    v = version(root)
    assert root.post(f"{A}/publish", json={"version": v, "note": "boş sürüm"}).json()["error"]["code"] == "catalog_admin.nothing_to_publish"
    new_test(root)
    for path, body in (("/publish", {"note": "eski"}), ("/discard", {}), ("/releases/0/restore", {})):
        r = root.post(A + path, json={"version": v, **body})
        assert r.status_code == 409 and r.json()["error"]["code"] == "catalog_admin.draft_conflict"
    d = root.post(f"{A}/discard", json={"version": version(root)}).json()
    assert d["changes"] == []


def test_releases_are_immutable_and_unknown_release_404(root):
    new_test(root)
    publish(root)
    db = new_session()
    for sql in ("UPDATE catalog_releases SET note = 'x'", "DELETE FROM catalog_releases"):
        with pytest.raises(DBAPIError):
            db.execute(text(sql))
        db.rollback()
    db.close()
    db = owner_session()
    for sql in ("UPDATE catalog_releases SET note = 'x'", "DELETE FROM catalog_releases"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(sql))
        db.rollback()
    db.close()
    assert root.post(f"{A}/releases/99/restore", json={"version": version(root)}).status_code == 404


def test_release_waits_for_running_calculation_without_blocking_others():
    """Hesap sürerken yeni sürüm uygulanmaz ve istek eski sürümle sürer; hesap bitince sonraki istek uygular."""
    db = owner_session()
    db.add(CatalogRelease(payload={"tests": {}, "norms": {next(iter(overlay.builtin().norms)): {"removed": True}}}, changes=[], note="n"))
    db.commit()
    started, release = threading.Event(), threading.Event()

    def slow(db):
        started.set()
        release.wait(10)
        return overlay.applied_release()

    seen = []
    with overlay._gate.read():
        t0 = time.monotonic()
        overlay.ensure_current(db, timeout=0.1)
        assert time.monotonic() - t0 < 1 and overlay.applied_release() == 0
    th = threading.Thread(target=lambda: seen.append(overlay.with_engine(slow)(db=db)))
    th.start()
    assert started.wait(5)
    assert overlay.applied_release() == 1
    release.set()
    th.join(5)
    assert seen == [1]
    db.close()


def test_overlay_for_content_removed_from_code_is_skipped():
    c = overlay.build({"tests": {"Koddan Kalkan Test": {"protocol": "x"}}, "norms": {"Koddan Kalkan Test › a": {"n": "3"}}})
    assert c.catalog == overlay.builtin().catalog and c.norms == overlay.builtin().norms
