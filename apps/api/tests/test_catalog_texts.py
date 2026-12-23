"""
Katalog çevirisi: her dil eksiksiz, sayılar kaynakla aynı, kayıtlar Türkçe adla kalır, çeviri yalnız gösterirken
uygulanır; Türkçe satır değişince eski çeviri yeni metnin altında kalmaz; düzeltme hemen görünür.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from performetre_api.engine import catalog, catalog_text
from performetre_api.reports.messages import LOCALES, flatten, messages_root

from .test_catalog_admin import SPRINT, publish
from .test_texts import codes, entry, put, root, upload  # noqa: F401  (root: fixture)

T = "/api/v1/admin/texts"
C = "/api/v1/catalog"
FOREIGN = [o for o in LOCALES if o != "tr"]
KEY = catalog_text.key_of("test", SPRINT)
JUMP = "Dikey Sıçrama (TSYT, kollar serbest)"


def tr(locale: str) -> catalog_text.Translator:
    return catalog_text.Translator(locale, catalog_text.builtin(locale))


@pytest.mark.parametrize("locale", LOCALES)
def test_files_match_the_built_in_catalogue(locale):
    """Başarısızsa: `cli catalog-texts` ile tr.json'ı yenileyin, eksik anahtarları 6 dile çevirin."""
    file = flatten(json.loads((messages_root().parent / "catalog" / f"{locale}.json").read_text("utf-8")))
    assert set(file) == set(catalog_text.sources())
    assert all(v.strip() for v in file.values())
    if locale == "tr":
        assert file == dict(catalog_text.sources())


@pytest.mark.parametrize("locale", FOREIGN)
def test_names_stay_distinct(locale):
    t = tr(locale)
    names = Counter(t.text(i["name"]).casefold() for i in catalog._all_items())
    assert [n for n, k in names.items() if k > 1] == []
    for i in catalog._all_items():
        assert len({t.text(v) for v in i["variables"]}) == len(i["variables"]), i["name"]


@pytest.mark.parametrize("locale", FOREIGN)
def test_protocol_keeps_lines_numbers_and_bold(locale):
    t = tr(locale)
    for i in catalog._all_items():
        d = catalog.detail(i["name"])
        for field in ("protocol", "steps"):
            before, after = d[field].split("\n"), t.rich(d[field]).split("\n")
            assert len(before) == len(after)
            for a, b in zip(before, after):
                assert catalog_text.split_line(a)[0] == catalog_text.split_line(b)[0]
                assert a.count("**") == b.count("**")


def test_every_computed_column_is_translatable():
    src = (Path(__file__).resolve().parents[3] / "olcut" / "norm.py").read_text("utf-8")
    # Sütun adları büyük harfle başlar; küçük harfli anahtarlar ("eski_yas") iç yapıdır.
    computed = {s for s in re.findall(r'(?:hesaplanan|sonuc)\[\s*"([^"]+)"\s*\]', src) if s[0].isupper()}
    known = set(catalog_text.sources().values())
    assert computed and sorted(c for c in computed if catalog_text._norm(c) not in known) == []


@pytest.mark.parametrize("locale", FOREIGN)
def test_visual_text_is_translated_and_stays_inside_the_drawing(locale):
    t = tr(locale)
    turkish = catalog.visual(JUMP)
    seen = catalog.localized_visual(JUMP, t)
    assert seen["name"] == JUMP and seen["static"] != turkish["static"]
    assert ET.fromstring(seen["static"]).get("direction") == "ltr"
    for i in catalog._all_items():
        if not i["has_visual"]:
            continue
        svg = ET.fromstring(catalog.localize_svg(catalog.visual(i["name"])["static"], t))
        sizes = [float(e.get("font-size")) for e in svg.iter() if e.tag.endswith("}text")]
        assert min(sizes) >= catalog._MIN_FONT


def test_svg_translation_cannot_inject_markup():
    svg = catalog.visual(JUMP)["static"]
    label = ET.fromstring(svg).get("aria-label")
    evil = catalog_text.Translator("en", {catalog_text.key_of("test", label): "<script>alert(1)</script>"})
    assert "<script" not in catalog.localize_svg(svg, evil)


def test_api_translates_text_but_not_identity(root):
    labels = root.get(f"{C}/labels", params={"lang": "en"}).json()["labels"]
    assert root.get(f"{C}/labels", params={"lang": "en"}).json()["units"]["sn"] == "s"
    assert labels[SPRINT] == catalog_text.builtin("en")[KEY] != SPRINT
    assert root.get(f"{C}/labels", params={"lang": "tr"}).json() == {"labels": {}, "units": {}}
    assert root.get(f"{C}/labels", params={"lang": "xx"}).status_code == 422
    turkish = root.get(f"{C}/test", params={"name": SPRINT}).json()
    english = root.get(f"{C}/test", params={"name": SPRINT, "lang": "en"}).json()
    assert english["protocol"] != turkish["protocol"]
    for same in ("name", "variables", "source", "category"):
        assert english[same] == turkish[same]
    ar = root.get(f"{C}/visual", params={"name": SPRINT, "lang": "ar"})
    assert re.search(r"[\u0600-\u06ff]", ar.json()["static"]) and ar.headers["cache-control"] == "private, no-cache"


def test_search_in_the_users_language(root):
    def names(q, lang):
        return [t["name"] for t in root.get(f"{C}/tests", params={"q": q, "lang": lang}).json()]

    assert JUMP in names("Vertikalsprung", "de") and names("Vertikalsprung", "tr") == []
    assert JUMP in names("salto vertical", "es") and SPRINT in names("20 m", "ru")
    assert SPRINT in names("sürat", "de")  # Türkçe adla da bulunur
    assert names("", "en") == names("", "tr")


def test_edit_is_live_everywhere_and_turkish_is_not_edited_here(root):
    r = put(root, "20 m dash", KEY, "en", "catalog")
    assert r.status_code == 200 and (r.json()["status"], r.json()["placeholders"]) == ("reviewed", [])
    assert root.get(f"{C}/labels", params={"lang": "en"}).json()["labels"][SPRINT] == "20 m dash"
    assert put(root, None, KEY, "en", "catalog").status_code == 200
    assert root.get(f"{C}/labels", params={"lang": "en"}).json()["labels"][SPRINT] == catalog_text.builtin("en")[KEY]
    assert codes(put(root, "Başka", KEY, "tr", "catalog", reviewed=False)) == ["catalog_source"]
    other = catalog_text.builtin("en")[catalog_text.key_of("test", JUMP)]
    assert codes(put(root, other, KEY, "en", "catalog")) == ["duplicate_test"]


def test_changed_turkish_line_falls_back_to_turkish(root):
    """Katalog editöründe değişen satır: eski çeviri görünmez, metin editöründe "eksik" olur; ötekiler çevrili kalır."""
    a = "/api/v1/admin/catalog"
    before = root.get(f"{C}/test", params={"name": SPRINT, "lang": "en"}).json()["protocol"]
    e = root.get(f"{a}/test", params={"name": SPRINT}).json()
    body = {k: e[k] for k in ("name", "source", "quality")}
    body |= {"variables": [v["name"] for v in e["variables"]], "directions": {v["name"]: v["direction"] for v in e["variables"] if v["direction"]}}
    new = "Sporcu işaretle birlikte yeni kurala göre koşar."
    draft = root.get(f"{a}/draft").json()["version"]
    r = root.put(f"{a}/test", json={**body, "protocol": e["protocol"] + "\n" + new, "version": draft})
    assert r.status_code == 200, r.text
    publish(root)
    after = root.get(f"{C}/test", params={"name": SPRINT, "lang": "en"}).json()["protocol"]
    assert new in after and before.split("\n")[0] in after
    r = root.get(T, params={"area": "catalog", "locale": "en", "status": "missing"}).json()
    assert [i["source"] for i in r["items"]] == [new]
    key = r["items"][0]["key"]
    assert put(root, "The athlete runs by the new rule.", key, "en", "catalog").status_code == 200
    assert new not in root.get(f"{C}/test", params={"name": SPRINT, "lang": "en"}).json()["protocol"]


@pytest.mark.parametrize("fmt", ["xliff", "json"])
def test_file_with_catalogue_round_trips(root, fmt):
    data = root.get(f"{T}/export", params={"locale": "ru", "format": fmt}).content
    assert KEY.encode() in data
    assert catalog.sanitize_svg('<svg xmlns="http://www.w3.org/2000/svg"/>').startswith("<svg")  # süreç geneli ad alanı
    r = upload(root, data, "ru")
    assert r.status_code == 200, r.text
    assert (r.json()["changes"], r.json()["problems"], r.json()["unknown"]) == ([], [], 0)
    assert KEY.encode() not in root.get(f"{T}/export", params={"locale": "tr", "format": "json"}).content
    assert entry(root, KEY, "ru", "catalog")["status"] == "unreviewed"


def test_landing_norm_copy_matches_engine():
    """Tanıtım sayfasındaki örnek (web, jump-norm.json) motordaki yayımlanmış normun birebir kopyasıdır."""
    import json
    from pathlib import Path

    from veri.normlar_yas import NORMATIF_YAS

    path = Path(__file__).resolve().parents[3] / "apps/web/src/components/landing/jump-norm.json"
    ages = NORMATIF_YAS["Durarak Uzun Atlama › Deneme 1 (cm)"]["yaslar"]
    assert json.loads(path.read_text("utf-8")) == [
        {"age": a, "girl": [ages[a]["Kadın"][p] for p in ("P5", "P50", "P95")],
         "boy": [ages[a]["Erkek"][p] for p in ("P5", "P50", "P95")]} for a in sorted(ages)]
