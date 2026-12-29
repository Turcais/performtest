"""
Gelişim eğrisi: sporcunun bütün ölçümleri, yaşına ve cinsiyetine göre yayımlanmış normun bandı üstünde.

Yeni norm ya da eşik yoktur; her yaşın hücresi motorun kendi işleviyle okunur (`norm.yas_persentil_bul`), aralık
veli raporundaki P10–P90 aralığıdır (`raporlar.norm_araligi`), yer sözcüğü de aynı işlevden gelir
(`raporlar.veli_aralik_konumu`). Kurallar:
- bant BASAMAKLIDIR: her yaşın kendi hücresi çizilir, yaşlar arasında ara değer üretilmez — grafikteki yer ile
  yazılan yer bu yüzden hiç çelişmez,
- normu olmayan yaşta bant yoktur (motorun "en yakın yaş" kullanımı grafiğe taşınmaz), o ölçümün yeri yazılmaz,
- TSYT normları doğum yılına göre yaşla kurulmuştur: basamak doğum gününde değil yılbaşında değişir,
- doğum tarihi yoksa eğri yoktur (tam yaşla ölçümler üst üste düşer).
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from . import load

BEST_TRIAL = "En iyi deneme"      # motorun ana sonuç etiketi (`analiz.test_sonuc_serisi`)
YEARS_BEFORE, YEARS_AFTER = 1, 1  # ölçümlerin öncesinde ve sonrasında gösterilen yaş


def norm_key(test: str, variable: str) -> str | None:
    """
    Değişkenin yaş normu anahtarı. "En İyi Süre (sn)" / "En iyi deneme (cm)" denemelerin en iyisidir: normu
    denemelerinkidir (veli raporundaki en iyi deneme gibi); denemelerin normları ve birimi aynı değilse yok.
    """
    norm = load("norm")
    katalog = load("katalog_islemleri")
    test = katalog.kanonik_test(test)
    key = f"{test} › {variable}"
    if key in norm.NORMATIF_YAS:
        return key
    if not str(variable).startswith(("En İyi", BEST_TRIAL)):
        return None
    trials = [k for k in norm.NORMATIF_YAS if k.startswith(f"{test} › Deneme ")]
    unit = load("analiz")._birim(variable, test)
    if not trials or any(norm.NORMATIF_YAS[k]["yaslar"] != norm.NORMATIF_YAS[trials[0]]["yaslar"]
                         or norm.NORMATIF_YAS[k].get("birim") != unit for k in trials):
        return None
    return trials[0]


def _birthday(born: date, year: int) -> date:
    try:
        return born.replace(year=year)
    except ValueError:                       # 29 Şubat
        return date(year, 3, 1)


def decimal_age(born: date, on: date) -> float:
    """Ondalık yaş; tam sayılar doğum günlerine düşer (grafikte basamak kenarı)."""
    last = _birthday(born, on.year)
    if last > on:
        last = _birthday(born, on.year - 1)
    following = _birthday(born, last.year + 1)
    return last.year - born.year + (on - last).days / (following - last).days


def _cell(key: str, age: int, sex: str, born: date, on: date) -> dict[str, Any] | None:
    norm = load("norm")
    test, variable = key.split(" › ", 1)
    ages = norm.NORMATIF_YAS[key]["yaslar"]
    found = norm.yas_persentil_bul(test, variable, age, sex, 0, born, on)
    # Yaş normun dışında ya da bu cinsiyetin tablosu yok: başka yaşın/cinsiyetin normu çizilmez.
    if not found or found.get("yas_notu") or sex not in ages.get(found["kullanilan_yas"], {}):
        return None
    rng = load("raporlar").norm_araligi(found["bantlar"])
    if not rng:
        return None
    low, high, exact = rng
    mid = found["bantlar"].get("P50")
    return {"norm_age": int(found["kullanilan_yas"]), "low": float(low), "high": float(high),
            "mid": None if mid is None else float(mid), "exact": bool(exact)}


def curve(profile: dict[str, Any], series: dict[str, Any]) -> dict[str, Any]:
    """profile: motorun sporcu satırı · series: motorun ölçüm serisi (`gelisim_ozeti` / `test_sonuc_serisi`)."""
    ortak = load("ortak")
    norm = load("norm")
    raporlar = load("raporlar")
    key = norm_key(series["test"], series["degisken"])
    if key is None:
        return {"available": False, "reason": "no_norm"}
    born = ortak.tarih_coz(profile.get(ortak.DOGUM_KOLON))
    sex = str(profile.get("Cinsiyet") or "").strip()
    if born is None or sex not in ("Erkek", "Kadın"):
        return {"available": False, "reason": "no_birth_date"}
    dated = [(d, float(v)) for d, v in ((ortak.tarih_coz(t), v) for t, v in series["olcumler"])
             if d is not None and d >= born]
    if not dated:
        return {"available": False, "reason": "no_dated_measurement"}

    by_year = "ceyrekler" in norm.NORMATIF_YAS[key]

    def norm_step(on: date) -> int:          # motorun hücre yaşı
        return on.year - born.year if by_year else math.floor(decimal_age(born, on))

    def step_start(step: int) -> date:
        return date(born.year + step, 1, 1) if by_year else _birthday(born, born.year + step)

    steps = [norm_step(d) for d, _ in dated]
    cells = {}
    for step in range(max(1, min(steps) - YEARS_BEFORE), max(steps) + YEARS_AFTER + 1):
        cell = _cell(key, step, sex, born, step_start(step))
        if cell:
            cells[step] = {**cell, "from_age": decimal_age(born, step_start(step)),
                           "to_age": decimal_age(born, step_start(step + 1))}
    if not any(s in cells for s in steps):
        return {"available": False, "reason": "outside_norm_ages"}

    points = []
    for (d, v), step in zip(dated, steps, strict=True):
        cell = cells.get(step)
        points.append({
            "date": d.isoformat(), "age": decimal_age(born, d), "value": v,
            "low": cell and cell["low"], "high": cell and cell["high"],
            "position": cell and raporlar.veli_aralik_konumu({"deger": v, "p10": cell["low"], "p90": cell["high"]}),
        })
    return {
        "available": True, "by_birth_year": by_year, "exact": all(c["exact"] for c in cells.values()),
        "bands": [{k: c[k] for k in ("from_age", "to_age", "norm_age", "low", "mid", "high")}
                  for _, c in sorted(cells.items())],
        "points": points,
        "source": str(norm.NORMATIF_YAS[key].get("kaynak") or "").split("\n")[0].strip() or None,
    }


def nice_ticks(lo: float, hi: float, count: int) -> list[float]:
    """Rapor grafiğinin ekseni: 1, 2, 2,5 ya da 5 × 10ⁿ aralıkla (`packages/field` `niceTicks` ile aynı)."""
    raw = ((hi - lo) or abs(hi) or 1) / max(1, count)
    base = 10 ** math.floor(math.log10(raw))
    step = next((m for m in (1, 2, 2.5, 5, 10) if m * base >= raw * 0.999), 10) * base
    first = math.ceil(lo / step - 1e-9)
    return [float(f"{i * step:.12g}") for i in range(first, math.floor(hi / step + 1e-9) + 1)]
