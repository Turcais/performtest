"""
Raporlar (Faz 3):
- ICU biçimleyici (çoğul kuralları, select, kesme işareti, HTML kaçışı),
- 7 dilin rapor metinleri aynı anahtar ve aynı argümanlarla,
- Türkçe veli raporu ESKİ `veli_raporu_html` ile bayt bayt aynı (marka satırı hariç): 17 demo + 5 regresyon sporcusu,
- her dilde eksiksiz çıktı, Arapçada sağdan sola,
- uçlar: yetki matrisi, güvenlik başlıkları, velinin raporu personelin gördüğüyle aynı (kulüp havuzu).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api.cli import run_import
from performetre_api.engine import load
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, Club, Guardianship, Membership
from performetre_api.reports import icu
from performetre_api.reports.messages import LOCALES, Messages, catalog, messages_root
from performetre_api.reports.parent import parent_report_html

from .conftest import login, make_user, owner_session

REPO = Path(__file__).resolve().parents[3]


# ── ICU ──────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("locale", "n", "cat"), [
    ("tr", 1, "one"), ("tr", 2, "other"), ("en", 0, "other"), ("fr", 0, "one"), ("fr", 2, "other"),
    ("ru", 1, "one"), ("ru", 21, "one"), ("ru", 11, "many"), ("ru", 3, "few"), ("ru", 14, "many"),
    ("ru", 25, "many"), ("ar", 0, "zero"), ("ar", 2, "two"), ("ar", 5, "few"), ("ar", 11, "many"),
    ("ar", 100, "other"), ("es", 1_000_000, "many"),
])
def test_plural_rules(locale, n, cat):
    assert icu.plural_category(locale, n) == cat


def test_icu_formatting():
    msg = "{n, plural, one {# test} other {# tests}} {x, select, a {A} other {B}}: {v}"
    assert icu.format_message(msg, {"n": 1, "x": "a", "v": "<b>"}, "en") == "1 test A: <b>"
    assert icu.format_message(msg, {"n": 3, "x": "z", "v": "<b>"}, "en", html=True) == "3 tests B: &lt;b&gt;"
    # Kesme işareti: Türkçe ekler bozulmaz; '' tek kesme; '{' alıntı
    assert icu.format_message("{u}'den '{x}' ''a''", {"u": "cm"}, "tr") == "cm'den {x} 'a'"
    assert icu.format_message("{ok, select, true {evet} other {hayır}}", {"ok": True}, "tr") == "evet"
    with pytest.raises(KeyError):
        icu.format_message("{eksik}", {}, "tr")
    with pytest.raises(icu.MessageSyntaxError):
        icu.parse("{a, select, x {y}}")  # other yok


def test_all_locales_share_keys_and_arguments():
    source = catalog("tr")
    for locale in LOCALES:
        cat = catalog(locale)
        assert set(cat) == set(source), locale
        for key, text in cat.items():
            assert text.strip(), (locale, key)
            assert icu.arguments(text) == icu.arguments(source[key]), (locale, key)


def test_plural_blocks_have_all_categories():
    for locale in ("ru", "ar"):
        need = set(icu.PLURAL_CATEGORIES[locale])
        for key, text in catalog(locale).items():
            for node in _choices(icu.parse(text)):
                if node.kind == "plural":
                    assert need <= {k for k, _ in node.options}, (locale, key)


def _choices(nodes):
    for n in nodes:
        if isinstance(n, icu.Choice):
            yield n
            for _, body in n.options:
                yield from _choices(body)


def test_report_messages_live_with_web_messages():
    assert messages_root() == REPO / "packages" / "i18n" / "reports"
    json.loads((messages_root() / "tr.json").read_text(encoding="utf-8"))


def test_number_and_date_formats():
    assert Messages("tr").num(4.1) == "4,1" and Messages("en").num(4.1) == "4.1"
    assert Messages("tr").date("05.09.2026") == "05.09.2026"
    assert Messages("en").date("05.09.2026") == "Sep 5, 2026"
    assert Messages("de").date("05.09.2026") == "05.09.2026"
    assert Messages("ru").date("05.09.2026") == "5 сент. 2026 г."
    assert Messages("tr").month_label("05.09.2026") == "Eyl 26"


# ── Türkçe: eski raporla bayt bayt aynı ─────────────────────────────────────


def _legacy_reports(folder: Path, names: list[str], monkeypatch) -> dict[str, dict]:
    analiz = load("analiz")
    monkeypatch.chdir(folder)
    return {n: analiz.rapor_verisi(n) for n in names}


@pytest.fixture
def demo_data(monkeypatch):
    seed = REPO / "tohum_veri"
    names = [f"{a} {s}" for a, s in pd.read_excel(seed / "sporcular.xlsx")[["Ad", "Soyad"]].itertuples(index=False)]
    return _legacy_reports(seed, names, monkeypatch)


@pytest.fixture
def reg_data(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ORNEK_SPORCULAR, ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    pd.DataFrame(sp).to_excel(tmp_path / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(tmp_path / "test_sonuclari.xlsx", index=False)
    return _legacy_reports(tmp_path, ORNEK_SPORCULAR, monkeypatch)


def _assert_identical(data: dict[str, dict]):
    raporlar, tema = load("raporlar"), load("tema")
    for name, v in data.items():
        old = raporlar.veli_raporu_html(v)
        new = parent_report_html(v, "tr", brand_html=tema.kimlik_html())
        assert new == old, name


def test_turkish_parent_report_identical_to_legacy_demo(demo_data):
    _assert_identical(demo_data)
    # Kapsam: çocuk ve yetişkin, ilgi anketi olan ve olmayan, ayırt edilemez branş profili
    bilgiler = [v["bilgi"] for v in demo_data.values()]
    assert any(float(b["Yaş"]) >= 18 for b in bilgiler) and any(float(b["Yaş"]) < 11 for b in bilgiler)
    assert any(v["pen"] for v in demo_data.values()) and any(v["esl"].get("ayirt_edilemez") for v in demo_data.values())


def test_turkish_parent_report_identical_to_legacy_regression(reg_data):
    _assert_identical(reg_data)


def test_every_locale_renders_completely(demo_data):
    for name, v in demo_data.items():
        for locale in LOCALES:
            out = parent_report_html(v, locale)
            body = re.sub(r"<style>.*?</style>", "", out, flags=re.S)
            assert "{" not in body and "}" not in body, (name, locale)
            assert f'<html lang="{locale}"' in out
            assert "Performetre" in out and "Ölçüt" not in out
            if locale == "ar":
                assert 'dir="rtl"' in out and "padding-right: 18px" in out
            if locale != "tr":
                # Rapor metni çevrildi: Türkçe arayüz cümleleri kalmadı (katalog adları Türkçe kalabilir)
                for phrase in ("Branş Keşif Raporu", "Bu bilgiyi okurken", "İki pencere", "Rapor tarihi"):
                    assert phrase not in out, (name, locale, phrase)


def test_adult_wording_in_every_locale(demo_data):
    adult = next(v for v in demo_data.values() if float(v["bilgi"]["Yaş"]) >= 18)
    child = next(v for v in demo_data.values() if float(v["bilgi"]["Yaş"]) < 11)
    for locale, word in {"en": "your child", "de": "Ihr Kind", "fr": "votre enfant", "es": "su hijo/a",
                         "ru": "вашего ребёнка", "ar": "طفلك"}.items():
        assert word.lower() in parent_report_html(child, locale).lower(), locale
        assert word.lower() not in parent_report_html(adult, locale).lower(), locale


# ── Uçlar ────────────────────────────────────────────────────────────────────


@pytest.fixture
def reg_club(app, tmp_path):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    pd.DataFrame(sp).to_excel(tmp_path / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(tmp_path / "test_sonuclari.xlsx", index=False)
    assert run_import([read_folder(tmp_path, "reg-kulup")], apply=True, club_name="Regresyon") == 0
    coach = make_user("coach@example.org", memberships=[])
    parent = make_user("parent@example.org", memberships=[])
    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == "reg-kulup")).one()
        athletes = {f"{a.first_name} {a.last_name}": a for a in db.scalars(select(Athlete).where(Athlete.club_id == club.id))}
        child, other = athletes["Can B"], athletes["Ece K"]
        db.add_all([Membership(user_id=coach.id, club_id=club.id, role="coach"),
                    Membership(user_id=parent.id, club_id=club.id, role="parent"),
                    Guardianship(club_id=club.id, user_id=parent.id, athlete_id=child.id)])
        db.commit()
        ids = {"club": club.id, "child": child.id, "other": other.id}
    finally:
        db.close()

    def client_for(email: str) -> TestClient:
        return login(TestClient(app, base_url="http://testserver"), email)

    return ids, client_for


def test_parent_report_endpoint_staff_and_guardian(reg_club):
    ids, client_for = reg_club
    coach, parent = client_for("coach@example.org"), client_for("parent@example.org")
    url = f"/api/v1/athletes/{ids['child']}/reports/parent"

    r = coach.get(url, params={"lang": "de"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in r.headers["content-security-policy"] and "sandbox" in r.headers["content-security-policy"]
    assert r.headers["content-language"] == "de" and r.headers["cache-control"] == "no-store"
    assert '<html lang="de"' in r.text

    # Dil: Accept-Language, yoksa Türkçe
    assert parent.get(url, headers={"Accept-Language": "ar-SA,ar;q=0.9"}).headers["content-language"] == "ar"
    assert parent.get(url).headers["content-language"] == "tr"
    assert coach.get(url, params={"lang": "xx"}).status_code == 422

    # Velinin raporu personelin gördüğüyle aynı: yaşıt konumu kulüp havuzuyla hesaplandı
    for lang in ("tr", "en"):
        assert parent.get(url, params={"lang": lang}).text == coach.get(url, params={"lang": lang}).text


def test_parent_cannot_get_other_children_or_staff_reports(reg_club):
    ids, client_for = reg_club
    parent = client_for("parent@example.org")
    # Bağlı olmadığı çocuk: RLS görmez → 404 (varlık sızmaz)
    assert parent.get(f"/api/v1/athletes/{ids['other']}/reports/parent").status_code == 404
    # Antrenör ve kulüp raporu personele
    assert parent.get(f"/api/v1/athletes/{ids['child']}/reports/coach").status_code == 403
    assert parent.get(f"/api/v1/clubs/{ids['club']}/reports/club").status_code == 403
    # Başka kullanıcı (üyeliksiz)
    make_user("stranger@example.org", memberships=[])
    stranger = client_for("stranger@example.org")
    assert stranger.get(f"/api/v1/athletes/{ids['child']}/reports/parent").status_code == 404


def test_coach_and_club_reports(reg_club):
    ids, client_for = reg_club
    coach = client_for("coach@example.org")
    r = coach.get(f"/api/v1/athletes/{ids['child']}/reports/coach")
    assert r.status_code == 200 and "Can B" in r.text and r.headers["content-language"] == "tr"
    club = coach.get(f"/api/v1/clubs/{ids['club']}/reports/club")
    assert club.status_code == 200 and "Regresyon — Kulüp raporu" in club.text
    assert "Can B" not in club.text  # sporcu adı yalnız ekte
    assert "Can B" in coach.get(f"/api/v1/clubs/{ids['club']}/reports/club", params={"roster": True}).text
    # Başlıkta eski "Ölçüt" kimliği yerine Performetre kimliği (içerik eski motorun aynısı)
    from performetre_api.engine import load
    from performetre_api.reports.parent import brand_html
    for page in (r.text, club.text):
        assert brand_html("tr") in page and load("tema").kimlik_html() not in page


# ── PDF (sunucuda başsız Chromium) ──────────────────────────────────────────


def test_pdf_reports(reg_club, monkeypatch):
    from performetre_api.reports import pdf

    if not pdf.browser_path():
        pytest.skip("Chromium yok")
    ids, client_for = reg_club
    coach = client_for("coach@example.org")
    for lang in ("tr", "ar"):
        r = coach.get(f"/api/v1/athletes/{ids['child']}/reports/parent", params={"lang": lang, "format": "pdf"})
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content[:4] == b"%PDF"
        box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", r.content)
        assert box and abs(float(box[1]) - 595) < 1 and abs(float(box[2]) - 842) < 1  # A4 (595 × 842 pt)
        disp = r.headers["content-disposition"]
        assert disp.startswith('attachment; filename="') and "Can_B_" in disp
    assert 'filename="Veli_raporu_Can_B_' in coach.get(
        f"/api/v1/athletes/{ids['child']}/reports/parent", params={"lang": "tr", "format": "pdf"}).headers["content-disposition"]
    club = coach.get(f"/api/v1/clubs/{ids['club']}/reports/club", params={"format": "pdf"})
    assert club.status_code == 200 and 'filename="Kulup_raporu_Regresyon_' in club.headers["content-disposition"]


def test_pdf_unavailable_is_503_and_print_csp(reg_club, monkeypatch):
    from performetre_api.reports import pdf

    ids, client_for = reg_club
    monkeypatch.setattr(pdf, "browser_path", lambda: None)
    r = client_for("coach@example.org").get(f"/api/v1/athletes/{ids['child']}/reports/coach", params={"format": "pdf"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "pdf.unavailable"
    # Yazdırılan belgeye betik ve ağ yasağı eklenir
    assert pdf.with_print_csp("<html><head><title>x</title>").startswith('<html><head><meta http-equiv="Content-Security-Policy"')
