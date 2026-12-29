"""
Kamerayla ölçüm: hangi test ve değişkende açık olduğu katalogla uyuşur; ölçüm bilgisi taslaktan kayda geçer, düzeltmede
düşer; özellik kapalıyken yeni kamera ölçümü yazılamaz. Görüntü sunucuya hiç gelmez (öyle bir uç yok).
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from performetre_api.engine import catalog
from performetre_api.models import SystemSetting, TestResult

from .conftest import owner_session
from .test_sessions import _payload, world  # noqa: F401

FIELD = Path(__file__).resolve().parents[3] / "packages/field/src/camera/tests.ts"
JUMP = "Dikey Sıçrama (TSYT, kollar serbest)"
V1, V2 = "Deneme 1 (cm)", "Deneme 2 (cm)"
METHOD = {"by": "camera", "version": "1", "fps": 240.0, "error": 0.9, "adjusted": False}


def _rows() -> list[list]:
    lines = [x.strip().rstrip(",") for x in FIELD.read_text(encoding="utf-8").splitlines()]
    return [json.loads(x) for x in lines if x.startswith('["')]


def test_camera_tests_exist_in_catalog():
    rows, tests = _rows(), catalog.bulk_entry_tests()
    assert len(rows) >= 30
    for test, variable, mode, seconds in rows:
        assert variable in tests[test]["variables"], (test, variable)
        assert "(cm)" in variable if mode == "jump" else "(cm)" not in variable
        if seconds:
            assert {30: "30", 60: "1 D"}[seconds].lower() in f"{test} {variable}".lower()
        # Yöntemi farklı testler: uzanma farkı, su içi, düşerek sıçrama.
        assert not any(w in f"{test} {variable}".lower() for w in ("sargent", "su içi", "dj "))


def _draft(client, club, ids, values, methods, **kw):
    body = _payload(ids, values, "2026-12-01", tests=[JUMP], athletes=("Mert", "Can"), **kw)
    body["methods"] = {str(ids[n]): m for n, m in methods.items()}
    return client.post(f"/api/v1/clubs/{club.id}/session-drafts", json={"payload": body})


@pytest.fixture
def coach(world):  # noqa: F811
    a, _, ids, client_for = world
    return a, ids, client_for("coach@example.org")


def test_method_is_kept_with_the_value_and_dropped_when_corrected(coach):
    club, ids, c = coach
    r = _draft(c, club, ids, {"Mert": {JUMP: {V1: "22,4", V2: "21"}}, "Can": {JUMP: {V1: "25"}}},
               {"Mert": {JUMP: {V1: METHOD}}, "Can": {JUMP: {V2: METHOD}}})  # Can'ın değeri silinmiş: bilgi kayda geçmez
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["payload"]["methods"][str(ids["Mert"])][JUMP][V1] == METHOD
    r = c.post(f"/api/v1/session-drafts/{d['id']}/submit", json={"version": d["version"], "confirm_warnings": True})
    assert r.status_code == 200, r.text
    rows = {x["athlete_id"]: x for x in c.get(f"/api/v1/sessions/{r.json()['session_id']}").json()["results"]}
    mert, can = rows[str(ids["Mert"])], rows[str(ids["Can"])]
    assert mert["measures"][V1] == 22.4 and mert["methods"] == {V1: METHOD} and can["methods"] is None
    assert c.get(f"/api/v1/athletes/{ids['Mert']}/results").json()[0]["methods"] == {V1: METHOD}
    url = f"/api/v1/results/{mert['id']}/correct"
    for variable, left in ((V2, {V1: METHOD}), (V1, None)):  # öbür deneme düzelince kalır, kendisi düzelince düşer
        stamp = c.get(f"/api/v1/clubs/{club.id}/results?athlete_id={ids['Mert']}").json()[0]
        assert stamp["methods"]
        p = c.post(f"{url}/preview", json={"variable": variable, "value": "23,5"})
        assert p.status_code == 200, p.text
        body = {"variable": variable, "value": "23,5", "expected_updated_at": stamp["updated_at"]}
        r = c.post(url, json=body)
        assert r.status_code == 200, r.text
        assert c.get(f"/api/v1/athletes/{ids['Mert']}/results").json()[0]["methods"] == left


@pytest.mark.parametrize("bad", [
    {"by": "robot", "version": "1"}, {"by": "camera"}, {"by": "camera", "version": "<b>"}, {"by": "camera", "version": "1", "fps": -1},
    {"by": "camera", "version": "1", "video": "data:"},
])
def test_method_shape_is_strict(coach, bad):
    club, ids, c = coach
    assert _draft(c, club, ids, {"Mert": {JUMP: {V1: "22"}}}, {"Mert": {JUMP: {V1: bad}}}).status_code == 422


def test_method_keys_must_belong_to_the_draft(coach):
    club, ids, c = coach
    for methods in ({"Mert": {JUMP: {"Yok": METHOD}}}, {"Mert": {"Başka test": {V1: METHOD}}}, {"Elif": {JUMP: {V1: METHOD}}}):
        r = _draft(c, club, ids, {}, methods)
        assert r.status_code == 422 and r.json()["error"]["code"] == "sessions.invalid_draft", r.text


def test_feature_off_blocks_only_new_camera_values(coach):
    club, ids, c = coach
    d = _draft(c, club, ids, {"Mert": {JUMP: {V1: "22"}}}, {"Mert": {JUMP: {V1: METHOD}}}).json()
    db = owner_session()
    try:
        db.merge(SystemSetting(key="features", value={"camera_measurement": False}))
        db.commit()
    finally:
        db.close()
    r = _draft(c, club, ids, {"Mert": {JUMP: {V1: "22"}}}, {"Mert": {JUMP: {V1: METHOD}}})
    assert r.status_code == 403 and r.json()["error"]["code"] == "features.disabled"
    p = d["payload"]
    p["values"][str(ids["Can"])] = {JUMP: {V1: "24"}}  # süren taslak: eski ölçüm kalır, elle giriş sürer
    r = c.put(f"/api/v1/session-drafts/{d['id']}", json={"version": d["version"], "payload": p})
    assert r.status_code == 200, r.text
    p["methods"][str(ids["Can"])] = {JUMP: {V1: METHOD}}
    r = c.put(f"/api/v1/session-drafts/{d['id']}", json={"version": d["version"] + 1, "payload": p})
    assert r.status_code == 403


def test_manual_values_have_no_method(coach):
    club, ids, c = coach
    d = _draft(c, club, ids, {"Mert": {JUMP: {V1: "22"}}}, {}).json()
    r = c.post(f"/api/v1/session-drafts/{d['id']}/submit", json={"version": d["version"], "confirm_warnings": True})
    db = owner_session()
    try:
        assert db.scalars(select(TestResult.methods).where(TestResult.session_id == uuid.UUID(r.json()["session_id"]))).all() == [None]
    finally:
        db.close()
