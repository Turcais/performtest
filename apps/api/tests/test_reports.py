"""
Raporlar (Faz 3):
- ICU biçimleyici (çoğul kuralları, select, kesme işareti, HTML kaçışı),
- 7 dilin rapor metinleri aynı anahtar ve aynı argümanlarla,
- Türkçe veli, antrenör ve kulüp raporu ESKİ motorun raporuyla bayt bayt aynı (marka satırı hariç): 17 demo + 5
  regresyon sporcusu; motorun cümle olarak ürettiği her not çevrilir (Türkçe kalıntı yok),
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
from performetre_api.engine import catalog_text, load
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, Club, Guardianship, Membership
from performetre_api.reports import icu, notes
from performetre_api.reports.club import club_report_html
from performetre_api.reports.coach import coach_report_html
from performetre_api.reports.messages import LOCALES, Messages, catalog, messages_root
from performetre_api.reports.parent import parent_report_html

from .conftest import login, make_user, owner_session

REPO = Path(__file__).resolve().parents[3]


# Türkçe harf ya da yalnız Türkçede geçen sözcük: çevrilmiş raporda kalıntı arar (özel ad ve kaynakça hariç)
_TURKISH = re.compile(r"[ığşİĞŞ]|\b(ve|yaş|için|daha|yok|[Dd]eneme|sporcu|normu)\b")


def _text_nodes(html: str) -> list[str]:
    html = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
    return re.findall(r">([^<]+)<", html) + re.findall(r'(?:aria-label|title|alt)="([^"]+)"', html)


def _club_frames(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    results = load("katalog_islemleri").test_tablosu_duzelt(pd.read_excel(folder / "test_sonuclari.xlsx"))
    results["Tarih_dt"] = pd.to_datetime(results["Tarih"], format="%d.%m.%Y", errors="coerce")
    return pd.read_excel(folder / "sporcular.xlsx"), results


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


# ── Antrenör ve kulüp raporu ─────────────────────────────────────────────────


def _assert_coach_identical(data: dict[str, dict]):
    legacy, mark = load("raporlar"), load("tema").kimlik_html()
    for name, v in data.items():
        assert coach_report_html(v, "tr", mark) == legacy.antrenor_raporu_html(v), name


def test_turkish_coach_report_identical_to_legacy_demo(demo_data):
    _assert_coach_identical(demo_data)


def test_turkish_coach_report_identical_to_legacy_regression(reg_data):
    _assert_coach_identical(reg_data)


@pytest.mark.parametrize("source", ["demo", "empty"])
def test_turkish_club_report_identical_to_legacy(source):
    legacy, mark = load("kulup_raporu"), load("tema").kimlik_html()
    frames = _club_frames(REPO / "tohum_veri") if source == "demo" else (pd.DataFrame(), pd.DataFrame())
    club = {"ad": "Kulüp <X>", "sehir": "Ankara"}
    for roster in (False, True):
        assert club_report_html(club, *frames, "tr", mark, roster=roster) == \
            legacy.kulup_raporu_html(club, *frames, sporcu_listesi=roster)


def _assert_no_turkish(html: str, locale: str, names: set[str]):
    assert f'lang="{locale}"' in html and (locale != "ar" or 'dir="rtl"' in html)
    for node in _text_nodes(html):
        assert "{" not in node and "}" not in node, (locale, node)
        text = node
        for n in sorted(names, key=len, reverse=True):  # önce uzunlar: "B" "Barış"ı bozmasın
            text = text.replace(n, "")
        # Kaynakça ve serbest yazılmış branş çevrilmez
        if not re.search(r"\(\d{4}\)|Güreş \(Serbest\)", text):
            assert not _TURKISH.search(text), (locale, node)


@pytest.mark.parametrize("locale", [x for x in LOCALES if x != "tr"])
def test_coach_and_club_reports_leave_no_turkish(demo_data, reg_data, locale):
    tr = catalog_text.Translator(locale, catalog_text.builtin(locale))
    people = {**demo_data, **reg_data}
    names = {n for full in people for n in (full, *full.split())}
    for v in people.values():
        _assert_no_turkish(coach_report_html(v, locale, translator=tr), locale, names)
    athletes, results = _club_frames(REPO / "tohum_veri")
    html = club_report_html({"ad": "X"}, athletes, results, locale, translator=tr, roster=True)
    _assert_no_turkish(html, locale, names | {"Ön Test", "Son Test"})


def test_engine_notes_translate_with_their_values():
    en, de = Messages("en"), Messages("de")
    note = "9 yaş için norm satırı yok — en yakın 10 yaş normu kullanıldı · Kadın normu yok — erkek normu kullanıldı"
    assert notes.translate(en, note) == en.t("coach.note.ageNearest", age="9", used="10") + " · " + en.t("coach.note.maleNorm")
    z = "Kadın normu yok — erkek normu kullanıldı (Z +1.64)"
    assert notes.translate(de, z).endswith("(Z +1,64)")
    assert notes.translate(en, "Bilinmeyen not") == "Bilinmeyen not"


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
    from performetre_api.engine import catalog_text, load
    from performetre_api.reports.parent import brand_html
    for page in (r.text, club.text):
        assert brand_html("tr") in page and load("tema").kimlik_html() not in page


# ── PDF (sunucuda başsız Chromium) ──────────────────────────────────────────


def test_coach_and_club_reports_language(reg_club):
    ids, client_for = reg_club
    coach = client_for("coach@example.org")
    coach_url, club_url = f"/api/v1/athletes/{ids['child']}/reports/coach", f"/api/v1/clubs/{ids['club']}/reports/club"
    r = coach.get(coach_url, params={"lang": "en"})
    assert r.headers["content-language"] == "en" and "Can B — Coach report" in r.text and "Performetre" in r.text
    assert "Regresyon — Vereinsbericht" in coach.get(club_url, params={"lang": "de"}).text
    assert "Rapport du club" in coach.get(club_url, headers={"accept-language": "fr"}).text
    assert 'dir="rtl"' in coach.get(coach_url, params={"lang": "ar"}).text
    assert coach.get(club_url, params={"lang": "xx"}).status_code == 422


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
