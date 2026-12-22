"""
Metin ve çeviri editörü (Faz 4d): yerleşik metinlerin hepsi kendi denetiminden geçer; kod için tehlikeli metin
kaydedilemez; düzeltme web'e ve raporlara ulaşır; durum kaynak değişince eskir; dosya gidiş-dönüşü; geçmiş silinemez.
"""
from __future__ import annotations

import base64
import json
from xml.etree import ElementTree as ET

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from performetre_api import text_service as svc
from performetre_api.db import new_session
from performetre_api.models import TextOverride
from performetre_api.reports.messages import LOCALES, Messages, catalog

from .conftest import audit_actions, login, make_user, owner_session

A = "/api/v1/admin/texts"
SAVE = "common.save"
NS = "{urn:oasis:names:tc:xliff:document:1.2}"


@pytest.fixture
def root(client):
    make_user("root@example.org", superadmin=True)
    return login(client, "root@example.org")


def entry(c, key=SAVE, locale="de", area="messages"):
    r = c.get(f"{A}/entry", params={"area": area, "key": key, "locale": locale})
    assert r.status_code == 200, r.text
    return r.json()


def put(c, value, key=SAVE, locale="de", area="messages", reviewed=True, seen=None):
    return c.put(f"{A}/entry", json={"area": area, "key": key, "locale": locale, "value": value, "reviewed": reviewed,
                                     "fingerprint": seen or entry(c, key, locale, area)["fingerprint"]})


def codes(r) -> list[str]:
    assert r.status_code == 422, r.text
    return [p["code"] for p in r.json()["error"]["details"]["problems"]]


def public(c, locale="de") -> dict:
    return c.get(f"/api/v1/texts/{locale}").json()["messages"]


def upload(c, data: bytes, locale="de", **kw):
    return c.post(f"{A}/import", json={"filename": "x", "content_base64": base64.b64encode(data).decode(),
                                       "locale": locale, **kw})


@pytest.mark.parametrize("area,locale", [(a, o) for o in LOCALES for a in svc.areas(o)])
def test_builtin_texts_pass_their_own_check(area, locale):
    bad = {k: p for k, v in svc.builtin(area, locale).items() if (p := svc.check(area, k, locale, v))}
    assert bad == {}


@pytest.mark.parametrize("area,key,locale,value,code", [
    ("messages", SAVE, "de", "   ", "empty"),
    ("messages", SAVE, "de", "x" * 2001, "too_long"),
    ("messages", SAVE, "de", "a\x07b", "control_char"),
    ("messages", "common.phase", "de", "Phase", "missing_placeholder"),
    ("messages", "common.phase", "de", "Phase {nummer} {number}", "unknown_placeholder"),
    ("messages", "common.phase", "de", "Phase {number", "syntax"),
    ("messages", "common.phase", "de", "Phase {number, plural, one {x} other {y}}", "wrong_kind"),
    ("messages", "common.phase", "de", "Phase {number, number}", "syntax"),
    ("messages", SAVE, "de", "Speichern <script>alert(1)</script>", "tags"),
    ("messages", SAVE, "de", "Speichern <img src=x onerror=alert(1)>", "markup"),
    ("reports", "parent.notEliminating", "de", '<b onclick="x">Hinweis</b>', "tags"),
    ("reports", "parent.notEliminating", "de", "</b>Hinweis<b>", "tags"),
    ("reports", "comparison.sheets.stats", "de", "a/b", "sheet_name"),
])
def test_dangerous_text_is_rejected(area, key, locale, value, code):
    assert code in [p["code"] for p in svc.check(area, key, locale, value)]


def test_plural_forms_are_required_where_grammar_needs_them():
    key = next(k for k, v in svc.builtin("messages", "ru").items() if ", plural," in v and v.count("plural") == 1)
    ru = svc.builtin("messages", "ru")[key]
    assert "plural_forms" in [p["code"] for p in svc.check("messages", key, "ru", ru.replace(" few {", " =3 {"))]


def test_edit_is_live_and_can_be_reverted(root, app):
    before = entry(root)
    assert (before["status"], before["edited"]) == ("unreviewed", False) and "tr" not in before["others"]
    r = put(root, "  Sichern ")
    assert r.status_code == 200 and r.json()["value"] == "Sichern"
    assert (r.json()["status"], r.json()["edited"]) == ("reviewed", True)
    assert public(root) == {SAVE: "Sichern"} and public(root, "fr") == {}
    r = put(root, None, reviewed=False)
    assert (r.json()["value"], r.json()["edited"], r.json()["status"]) == (before["builtin"], False, "unreviewed")
    assert public(root) == {}
    assert [(h["action"], h["new_value"]) for h in r.json()["history"]] == [("revert", before["builtin"]), ("edit", "Sichern")]
    assert audit_actions().count("texts.save") == 2
    with owner_session() as db:
        assert db.query(TextOverride).count() == 0


def test_public_texts_need_no_login_and_validate_locale(client):
    assert client.get("/api/v1/texts/ar").json() == {"revision": 0, "messages": {}}
    assert client.get("/api/v1/texts/xx").status_code == 422


def test_saving_same_value_changes_nothing(root):
    put(root, "Sichern")
    rev = root.get("/api/v1/texts/de").json()["revision"]
    assert put(root, "Sichern").status_code == 200
    assert root.get("/api/v1/texts/de").json()["revision"] == rev


def test_review_goes_stale_when_source_changes(root):
    put(root, entry(root)["value"])  # değiştirmeden onay
    assert entry(root)["status"] == "reviewed" and public(root) == {}
    assert put(root, "Kayıt et", locale="tr").json()["status"] == "source"
    e = entry(root)
    assert (e["status"], e["source"]) == ("outdated", "Kayıt et")
    assert entry(root, locale="fr")["status"] == "unreviewed"
    put(root, None, locale="tr")
    assert entry(root)["status"] == "reviewed"


def test_two_admins_do_not_overwrite_each_other(root):
    seen = entry(root)["fingerprint"]
    assert put(root, "Sichern", seen=seen).status_code == 200
    r = put(root, "Ablegen", seen=seen)
    assert r.status_code == 409 and r.json()["error"]["code"] == "texts.conflict"


def test_problems_and_unknown_key(root):
    assert codes(put(root, "Phase", key="common.phase")) == ["missing_placeholder"]
    assert put(root, "x", key="common.yok", seen="0" * 32).status_code == 404
    columns = {k: v for k, v in svc.builtin("reports", "de").items() if k.startswith("comparison.columns.")}
    a, b = list(columns)[:2]
    assert codes(put(root, columns[b], key=a, area="reports")) == ["duplicate_name"]
    assert public(root) == {}


def test_separator_keeps_its_space(root):
    assert put(root, "; ", key="results.listSeparator").json()["value"] == "; "


def test_report_texts_reach_reports_and_engine_names_stay_bound(root):
    key = "parent.reportDate"
    old = catalog("de")[key]
    assert put(root, old + " !", key=key, area="reports").status_code == 200
    with new_session() as db:
        svc.ensure_reports_current(db)
        assert Messages("de").raw(key) == old + " !" and Messages("fr").raw(key) == catalog("fr")[key]
        assert catalog("de")[key] == old  # yerleşik değişmez
    put(root, None, key=key, area="reports")
    with new_session() as db:
        svc.ensure_reports_current(db)
        assert Messages("de").raw(key) == old


def test_override_that_no_longer_fits_the_code_is_ignored(root):
    """Uygulama güncellenip yer tutucu değişirse: sayfa bozulmaz, yerleşik metin görünür, editör bunu söyler."""
    with owner_session() as db:
        db.add_all([TextOverride(area="messages", key="common.phase", locale="de", value="Phase {eski}"),
                    TextOverride(area="messages", key="silinen.anahtar", locale="de", value="x")])
        db.commit()
    assert public(root) == {}
    e = entry(root, "common.phase")
    assert (e["ignored"], e["edited"], e["value"]) == ("Phase {eski}", False, e["builtin"])


def test_list_filters_and_overview(root):
    put(root, "Sichern")
    get = lambda **p: root.get(A, params={"area": "messages", "locale": "de", **p}).json()  # noqa: E731
    assert [i["key"] for i in get(status="edited")["items"]] == [SAVE]
    assert get(status="open")["total"] == get()["total"] - 1
    assert {i["key"].split(".")[0] for i in get(section="nav", limit=100)["items"]} == {"nav"}
    assert SAVE in [i["key"] for i in get(q="SICHERN")["items"]]
    assert root.get(A, params={"area": "messages", "locale": "tr", "q": "KAYDET", "section": "common"}).json()["total"] >= 1
    o = root.get(f"{A}/overview").json()
    de = next(r for r in o["locales"] if r["locale"] == "de")
    assert (de["edited"], de["reviewed"]) == (1, 1)
    assert de["total"] == de["reviewed"] + de["unreviewed"] + de["outdated"] + de["missing"]
    assert o["sections"]["reports"][0] == "brand"


def test_bulk_review_skips_changed(root):
    items = root.get(A, params={"area": "messages", "locale": "de", "section": "nav"}).json()["items"][:3]
    put(root, "Anders", key=items[0]["key"])
    body = {"area": "messages", "locale": "de", "items": [{"key": i["key"], "fingerprint": i["fingerprint"]} for i in items]}
    assert root.post(f"{A}/review", json=body).json() == {"reviewed": 2, "skipped": 1}
    assert root.post(f"{A}/review", json=body).json() == {"reviewed": 0, "skipped": 1}


@pytest.mark.parametrize("fmt", ["xliff", "json"])
def test_file_round_trip(root, fmt):
    put(root, "Sichern")
    data = root.get(f"{A}/export", params={"locale": "de", "format": fmt}).content
    r = upload(root, data).json()
    assert (r["applied"], r["changes"], r["problems"], r["unknown"], r["reviewed"]) == (False, [], [], 0, 0)
    assert r["unchanged"] == sum(len(svc.builtin(a, "de")) for a in svc.AREAS)


def test_import_preview_then_apply(root):
    tree = ET.fromstring(root.get(f"{A}/export", params={"locale": "de", "only_open": True}).content)
    units = {u.get("id"): u for u in tree.iter(f"{NS}trans-unit")}
    units[SAVE].find(f"{NS}target").text = "Sichern"
    units["common.phase"].find(f"{NS}target").text = "Phase"
    units["common.cancel"].find(f"{NS}target").text = "Zurück"
    units["common.cancel"].find(f"{NS}source").text = "eski kaynak"
    units["common.close"].set("id", "yok.boyle")
    data = ET.tostring(tree)
    p = upload(root, data, reviewed=True).json()
    assert {c["key"]: (c["new"], c["source_changed"]) for c in p["changes"]} == {
        SAVE: ("Sichern", False), "common.cancel": ("Zurück", True)}
    assert [(x["key"], x["code"]) for x in p["problems"]] == [("common.phase", "missing_placeholder")]
    assert (p["unknown"], p["source_changed"]) == (1, 1) and public(root) == {}
    r = upload(root, data, reviewed=True, apply_revision=p["revision"])
    assert r.status_code == 200 and r.json()["applied"]
    assert public(root) == {SAVE: "Sichern", "common.cancel": "Zurück"}
    assert (entry(root)["status"], entry(root, "common.cancel")["status"]) == ("reviewed", "unreviewed")
    assert upload(root, data, apply_revision=p["revision"]).status_code == 409
    assert upload(root, data, locale="fr").json()["error"]["code"] == "texts.other_locale"


@pytest.mark.parametrize("data", [
    b"", b"{", b'{"format": "x"}', b"<a/>", b"\xff\xfe<\0a\0/\0>\0",
    b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]><x>&a;</x>',
    json.dumps({"format": "performetre-texts", "locale": "de", "messages": {"common.save": 3}}).encode(),
    json.dumps({"format": "performetre-texts", "locale": "xx"}).encode(),
], ids=range(8))
def test_bad_files(root, data):
    r = upload(root, data) if len(data) > 2 else upload(root, data + b"   ")
    assert r.status_code == 422 and r.json()["error"]["code"] == "texts.unreadable", r.text


def test_turkish_has_no_xliff(root):
    assert root.get(f"{A}/export", params={"locale": "tr"}).status_code == 422
    assert root.get(f"{A}/export", params={"locale": "tr", "format": "json"}).status_code == 200


def test_history_cannot_be_changed_by_the_app(root):
    put(root, "Sichern")
    for sql in ("UPDATE text_revisions SET new_value = 'x'", "DELETE FROM text_revisions"):
        with new_session() as db, pytest.raises(DBAPIError):
            db.execute(text(sql))
