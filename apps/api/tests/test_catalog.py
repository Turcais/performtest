"""Katalog uçları: eski arama sıralaması, takma ad, protokol, görsel temizliği, sıra uyarısı."""
from __future__ import annotations

import re

import pytest

from performetre_api.engine import catalog, load

from .conftest import login, make_user


@pytest.fixture
def user(client):
    make_user("coach@example.org")
    return login(client, "coach@example.org")


def test_requires_login(client):
    assert client.get("/api/v1/catalog/tests").status_code == 401
    assert client.get("/api/v1/catalog/visual", params={"name": "20m Sürat (TSYT)"}).status_code == 401


def test_search_follows_legacy_ranking_and_collapses_aliases(user):
    k = load("katalog_islemleri")
    everything = user.get("/api/v1/catalog/tests").json()
    names = [t["name"] for t in everything]
    assert len(names) == len(set(names)) and len(names) > 150
    assert not set(names) & set(k.TEST_TAKMA_AD)  # takma ad rafları ayrı test değil

    r = user.get("/api/v1/catalog/tests", params={"q": "surat"})  # Türkçe karakter duyarsız
    assert r.status_code == 200 and r.headers["Cache-Control"].startswith("private")
    got = [t["name"] for t in r.json()]
    legacy = list(dict.fromkeys(k.kanonik_test(t["ad"]) for t in k.test_ara("surat")))
    assert got == legacy and got
    # Takma adla arama asıl teste toplanır.
    assert "Yo-Yo IR1 (Genel)" in [t["name"] for t in user.get("/api/v1/catalog/tests", params={"q": "yo-yo güreş"}).json()]


def test_card_and_category_filters(user):
    cards = {c["code"]: c["count"] for c in user.get("/api/v1/catalog/cards").json()}
    assert cards["speed"] > 0 and sum(cards.values()) == len(user.get("/api/v1/catalog/tests").json())
    speed = user.get("/api/v1/catalog/tests", params={"card": "speed"}).json()
    assert len(speed) == cards["speed"] and all(t["card"] == "speed" for t in speed)
    assert user.get("/api/v1/catalog/tests", params={"card": "yok"}).status_code == 422
    cat = user.get("/api/v1/catalog/categories").json()[0]["name"]
    assert all(t["category"] == cat for t in user.get("/api/v1/catalog/tests", params={"category": cat}).json())


def test_detail_resolves_alias_and_404(user):
    d = user.get("/api/v1/catalog/test", params={"name": "20m Sürat (TSYT)"}).json()
    assert d["variables"] and d["protocol"] and d["steps"] and d["norm"] == "norm" and d["age_range"] == [7, 11]
    assert d["has_visual"] and d["visual_note"] and d["battery_info"]["gelistiren"]
    alias = user.get("/api/v1/catalog/test", params={"name": "Tenis Çeviklik T-Testi"}).json()
    assert alias["name"] == "T-Testi (Çeviklik)"
    r = user.get("/api/v1/catalog/test", params={"name": "Böyle bir test yok"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "catalog.test_not_found"
    swft = user.get("/api/v1/catalog/test", params={"name": "Special Wrestling Fitness Test (SWFT)"}).json()
    assert swft["bulk_entry"] is True and swft["entry"] == "swft" and d["entry"] == "standard"


def test_visual_endpoint(user):
    v = user.get("/api/v1/catalog/visual", params={"name": "20m Sürat (TSYT)"}).json()
    assert v["animated"].startswith("<svg") and "<animate" in v["animated"] and "<animate" not in v["static"]
    assert user.get("/api/v1/catalog/visual", params={"name": "DEXA (Dual-Energy X-ray Absorptiometry)"}).status_code == 404


def test_every_scene_survives_sanitizer_unchanged_in_shape():
    """Bütün kendi görsellerimiz temizlikten geçer ve çizim kaybolmaz (öğe sayısı aynı)."""
    g = load("gorseller.sahneler")
    for name in g.TEST_GORSELLERI:
        raw = g.tg_sahne(name).svg(True, name, "tg-svg")
        clean = catalog.sanitize_svg(raw)
        assert len(re.findall(r"<[a-zA-Z]", clean)) == len(re.findall(r"<[a-zA-Z]", raw)), name
        assert "data-" not in clean and "script" not in clean.lower()


@pytest.mark.parametrize("markup", [
    '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="url(javascript:alert(1))"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="url(#x)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><animate attributeName="href" values="javascript:alert(1)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect stroke="data:text/html,x"/></svg>',
    "<html><body/></html>",
    "<svg",
])
def test_sanitizer_rejects_dangerous_values(markup):
    with pytest.raises(catalog.UnsafeSvg):
        catalog.sanitize_svg(markup)


def test_sanitizer_drops_unknown_elements_and_attributes():
    out = catalog.sanitize_svg(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink" onload="alert(1)">'
        '<script>alert(1)</script><foreignObject><div/></foreignObject>'
        '<a x:href="javascript:alert(1)"><rect/></a><rect onclick="x()" style="fill:red" x="1"/>'
        '<rect fill="var(--tg-ana, #1D4E89)"/></svg>')
    assert "script" not in out and "foreignObject" not in out and "onload" not in out and "onclick" not in out
    assert "href" not in out and "style" not in out and "<a" not in out
    assert 'x="1"' in out and "var(--tg-ana, #1D4E89)" in out


def test_order_warnings_match_legacy(user):
    k = load("katalog_islemleri")
    tests = ["Mekik Koşusu (TSYT)", "20m Sürat (TSYT)", "Otur-Uzan (TSYT)", "Boy ve Vücut Ağırlığı (TSYT)"]
    r = user.post("/api/v1/catalog/order-warnings", json={"tests": tests})
    assert r.status_code == 200
    got = r.json()
    assert len(got) == len(k.sira_uyarilari(tests)) >= 2
    assert got[0] == {"earlier": "Mekik Koşusu (TSYT)", "earlier_component": "cardio",
                      "later": "20m Sürat (TSYT)", "later_component": "speed_agility"}
    assert user.post("/api/v1/catalog/order-warnings", json={"tests": list(reversed(tests))}).json() == []
    assert user.get("/api/v1/catalog/component-order").json()[0] == "anthropometry"
