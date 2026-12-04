"""
Motor köprüsü regresyonu: ESKİ YOL (Ölçüt, xlsx dosyaları) == YENİ YOL (içe aktarma → PostgreSQL → köprü).

Veri: araclar/reg_veri.py'deki 5 örnek sporcu + 24 sporculuk havuz (eski regresyon aracıyla aynı) ve
tohum_veri'deki 17 sporculuk demo (ilgi anketi ve branş eşleştirmesi için). Her sporcunun bütün rapor
verisi (Z profili, branş eşleştirmesi, bileşikler, gelişim, grup içi konum, sınır notları…) karşılaştırılır.
Yeni yolda dosya okuması yasaktır (pd.read_excel çağrılırsa test düşer).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import select

from performetre_api.cli import run_import
from performetre_api.engine import load
from performetre_api.engine.service import PROFILE_FIELDS, load_club_data, report_data
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, Club

from .conftest import owner_session

REPO = Path(__file__).resolve().parents[3]


def _norm(x):
    """Karşılaştırma için: NaN → None, float 9 haneye, numpy → Python, demet/küme → liste (eski reg.py'deki temiz)."""
    if isinstance(x, float):
        return None if math.isnan(x) else round(x, 9)
    if isinstance(x, dict):
        return {str(k): _norm(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_norm(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        return _norm(x.item())
    if x is None or isinstance(x, (int, str, bool)):
        return x
    if pd.isna(x):
        return None
    return repr(x)


def _old_path(folder: Path, names: list[str], monkeypatch) -> dict[str, dict]:
    analiz = load("analiz")
    monkeypatch.chdir(folder)  # eski uygulama Genel çalışma alanında dosyaları çalışma klasöründen okur
    return {n: analiz.rapor_verisi(n) for n in names}


def _new_path(club_code: str, names: list[str], monkeypatch) -> dict[str, dict]:
    def forbidden(*a, **k):
        raise AssertionError("yeni yolda dosya okundu")

    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == club_code)).one()
        data = load_club_data(db, club.id)
        by_key = {v: k for k, v in data.keys.items()}
        with monkeypatch.context() as m:
            m.setattr(pd, "read_excel", forbidden)
            return {n: report_data(data, by_key[n]) for n in names}
    finally:
        db.close()


def _compare(old: dict, new: dict) -> list[str]:
    problems = []
    for name in old:
        for field in PROFILE_FIELDS:
            o, n = _norm(old[name][field]), _norm(new[name][field])
            if field == "ilgi" and o and n:
                # Eski tabloda yanıtlanmamış maddeler (başka anket sürümünün sütunları) NaN olarak durur;
                # yeni kayıtta hiç yoktur. Boş yanıt = yanıt yok; dolu her madde aynı olmalı.
                o, n = ({k: v for k, v in d.items() if v is not None} for d in (o, n))
            if o != n:
                problems.append(f"{name} · {field}")
        # Profil satırı: eski dosyada olan ve dolu her alan aynı olmalı (yeni tabloda boş sütunlar fazladan durur).
        ob, nb = old[name]["bilgi"], new[name]["bilgi"]
        for k, v in ob.items():
            if _norm(v) is not None and _norm(v) != _norm(nb.get(k)):
                problems.append(f"{name} · bilgi[{k}]")
    return problems


@pytest.fixture
def reg_folder(tmp_path):
    sys.path.insert(0, str(REPO / "araclar"))
    try:
        from reg_veri import ORNEK_SPORCULAR, ornek_veri
    finally:
        sys.path.remove(str(REPO / "araclar"))
    sp, ts = ornek_veri()
    pd.DataFrame(sp).to_excel(tmp_path / "sporcular.xlsx", index=False)
    pd.DataFrame(ts).to_excel(tmp_path / "test_sonuclari.xlsx", index=False)
    return tmp_path, ORNEK_SPORCULAR


def test_five_sample_athletes_old_path_equals_new_path(reg_folder, monkeypatch):
    folder, names = reg_folder
    old = _old_path(folder, names, monkeypatch)
    assert run_import([read_folder(folder, "reg-kulup")], apply=True, club_name="Regresyon") == 0
    new = _new_path("reg-kulup", names, monkeypatch)
    assert _compare(old, new) == []
    # Anlamlı bir karşılaştırma olduğundan emin ol: normlu Z satırları ve grup içi konum gerçekten hesaplandı.
    assert any(old[n]["zp"]["satirlar"] for n in names)
    assert any(k.get("n", 0) >= 20 for k in old["Can B"]["konum"] if isinstance(k, dict))


def test_demo_club_old_path_equals_new_path(monkeypatch):
    seed = REPO / "tohum_veri"
    names = [f"{a} {s}" for a, s in pd.read_excel(seed / "sporcular.xlsx")[["Ad", "Soyad"]].itertuples(index=False)]
    old = _old_path(seed, names, monkeypatch)
    assert run_import([read_folder(seed, "demo-genel")], apply=True, club_name="Demo") == 0
    new = _new_path("demo-genel", names, monkeypatch)
    assert _compare(old, new) == []
    # İlgi anketi ve iki pencere (ilgi × fiziksel) de yeni yoldan geliyor.
    assert sum(1 for n in names if new[n]["pen"] is not None) == 11
    assert {n for n in names if new[n]["esl"].get("ayirt_edilemez")} >= {"Mert Demo", "Zeynep Demo"}


def test_duplicate_names_get_distinct_engine_keys():
    from performetre_api.engine.frames import athlete_keys

    db = owner_session()
    try:
        club = Club(code="cift", name="Çift")
        db.add(club)
        db.flush()
        a1 = Athlete(club_id=club.id, first_name="Ali", last_name="Demo", sex="male")
        a2 = Athlete(club_id=club.id, first_name="Ali", last_name="Demo", sex="male")
        db.add_all([a1, a2])
        db.flush()
        keys = athlete_keys([a1, a2])
        assert keys[a1.id] == ("Ali", "Demo") and keys[a2.id] == ("Ali", "Demo (2)")
        db.rollback()
    finally:
        db.close()
