"""
Test kataloğu (Faz 2): arama, nitelik süzgeci, protokol, test görseli ve sıra uyarısı.

İçerik `veri/katalog.py` ve `olcut/katalog_islemleri.py`'den gelir (tek kaynak). Katalog metni (test adı,
protokol, kaynak) bilimsel kaynağın dilindedir — Türkçe; arayüz metinleri ve nitelik adları kod olarak döner,
web istemcisi kullanıcının diline çevirir.

Görseller sunucuda üretilir ve izin listesiyle temizlenir: yalnız bilinen SVG öğeleri ve öznitelikleri kalır,
bağlantı, betik, olay özniteliği ve `url(...)` geçemez. Kendi ürettiğimiz içerik olsa da tarayıcıya satır içi
konduğu için temizlik zorunludur (derinlemesine savunma).
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from typing import Any

from . import load
from .overlay import closed_tests

# Eski nitelik adı → kararlı kod (çeviri anahtarı).
QUALITY_CODES = {
    "maksimal kuvvet": "max_strength",
    "çabuk kuvvet": "power",
    "kuvvette devamlılık": "strength_endurance",
    "anaerobik": "anaerobic",
    "aerobik": "aerobic",
    "sürat": "speed",
    "çeviklik": "agility",
    "esneklik": "flexibility",
    "denge-koordinasyon": "balance_coordination",
    "antropometri": "anthropometry",
}
# Nitelik kartı (Niteliğe göre test bul) → kod.
CARD_CODES = {
    "Maksimal kuvvet": "max_strength",
    "Çabuk kuvvet (güç)": "power",
    "Kas dayanıklılığı": "muscular_endurance",
    "Sürat": "speed",
    "Çeviklik": "agility",
    "Aerobik": "aerobic",
    "Esneklik": "flexibility",
    "Denge": "balance",
    "Vücut ölçüleri": "body_size",
    "Diğer": "other",
}
COMPONENT_CODES = {
    "antropometri": "anthropometry",
    "esneklik": "flexibility",
    "sürat ve çeviklik": "speed_agility",
    "güç": "power",
    "kuvvet": "strength",
    "kas dayanıklılığı": "muscular_endurance",
    "kardiyo": "cardio",
}
NORM_CODES = {"norm": "norm", "orneklem": "sample", None: "none"}


def _k():
    return load("katalog_islemleri")


def _canonical(name: str) -> str:
    return _k().kanonik_test(name)


def _item(entry: dict[str, Any]) -> dict[str, Any]:
    k = _k()
    norm = load("norm")
    kayit = load("kayit")
    g = load("gorseller.sahneler")
    name = entry["ad"]
    kat, alt, brans = entry["yol"]
    info = k.test_bilgisi(name) or {}
    quality = k.test_niteligi(name)
    component = k.test_bileseni(name)
    age = k.batarya_yas_araligi(kat, alt) if alt else None
    return {
        "name": name,
        "category": kat,
        "battery": alt,
        "branch": brans,
        "quality": QUALITY_CODES.get(quality) if quality else None,
        "card": CARD_CODES.get(k.nitelik_karti(name), "other"),
        "component": COMPONENT_CODES.get(component) if component else None,
        "variables": list(info.get("degiskenler", [])),
        "norm": NORM_CODES[norm.test_norm_var_mi(name)],
        "has_visual": _canonical(name) in g.TEST_GORSELLERI or name in g.TEST_GORSELLERI,
        "age_range": list(age) if age else None,
        "bulk_entry": name not in kayit.TOPLU_GIRIS_DISI,
        "closed": name in closed_tests(),
    }


@lru_cache(maxsize=1)
def _all_items() -> tuple[dict[str, Any], ...]:
    """Katalog sırasıyla bütün testler (takma ad rafları hariç: veri asıl teste yazılır; iki raftaki test bir kez, ilk rafı)."""
    seen: set[str] = set()
    out = []
    for t in _k().test_ara(""):
        if t["ad"] not in seen:
            seen.add(t["ad"])
            out.append(_item(t))
    return tuple(out)


def _open_items() -> list[dict[str, Any]]:
    return [i for i in _all_items() if not i["closed"]]


def bulk_entry_tests() -> dict[str, dict[str, Any]]:
    """Toplu girişte (Test Oturumu) kullanılabilen testler: ad → katalog öğesi (değişkeni olan, TOPLU_GIRIS_DISI dışı).
    Kapatılmış testler de vardır (yarım kalan taslak gönderilebilsin); yeni seçimi `closed` engeller."""
    return {i["name"]: i for i in _all_items() if i["bulk_entry"] and i["variables"]}


def search(q: str = "", card: str | None = None, category: str | None = None, limit: int = 300,
           include_closed: bool = False) -> list[dict]:
    """Eski "Test ara" sıralaması (Türkçe karakter ve ek duyarsız) + nitelik/kategori süzgeci."""
    by_name = {i["name"]: i for i in _all_items() if include_closed or not i["closed"]}
    names: list[str] = []
    for t in _k().test_ara(q or ""):
        n = _canonical(t["ad"])
        if n in by_name and n not in names:
            names.append(n)
    out = [by_name[n] for n in names
           if (not card or by_name[n]["card"] == card) and (not category or by_name[n]["category"] == category)]
    return out[:limit]


def categories() -> list[dict[str, Any]]:
    seen: dict[str, int] = {}
    for i in _open_items():
        seen[i["category"]] = seen.get(i["category"], 0) + 1
    return [{"name": k, "count": v} for k, v in seen.items()]


def cards() -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for i in _open_items():
        counts[i["card"]] = counts.get(i["card"], 0) + 1
    return [{"code": c, "count": counts.get(c, 0)} for c in CARD_CODES.values()]


def detail(name: str) -> dict[str, Any] | None:
    k = _k()
    canon = _canonical(name)
    info = k.test_bilgisi(canon)
    if not info:
        return None
    item = next((i for i in _all_items() if i["name"] == canon), None)
    if item is None:
        return None
    kat, alt, _ = k.test_yolu(canon)
    kunye = {}
    if alt and alt != kat:
        raw = (k.TEST_KATALOGU.get(kat, {}).get(alt, {}) or {}).get("_kunye") or {}
        kunye = {key: raw[key] for key in ("gelistiren", "ulke", "yil", "hedef_yas", "yayginlik")
                 if isinstance(raw.get(key), str)}
    g = load("gorseller.sahneler")
    protokol = str(info.get("protokol", ""))
    return {
        **item,
        "protocol": k.protokol_formatla(protokol).strip(),
        "steps": k.protokol_ozet_cikar(protokol).strip(),
        "source": str(info.get("kaynak", "") or "").strip(),
        "battery_info": kunye,
        "visual_note": g.TEST_GORSELLERI[canon][1] if canon in g.TEST_GORSELLERI else None,
        "no_visual_reason": g.TEST_GORSELSIZ.get(canon),
        "shelves": [{"category": c, "battery": a, "branch": b} for c, a, b in k.test_raflari(canon)],
    }


def order_warnings(tests: list[str]) -> list[dict[str, Any]]:
    """
    Eski `sira_uyarilari`'nın aynısı, yapısal: her uyarı (önce gelen, sonra gelen) test ve bileşenleri.
    Metin istemcide kullanıcının dilinde kurulur. ENGELLEMEZ.
    """
    k = _k()
    canon = [_canonical(t) for t in tests]
    order = {b: i for i, b in enumerate(k.TEST_BILESENLERI)}
    out = []
    for j, b in enumerate(canon):
        bb = k.test_bileseni(b)
        if bb is None:
            continue
        earlier = [(order[k.test_bileseni(a)], a) for a in canon[:j]
                   if k.test_bileseni(a) is not None and order[k.test_bileseni(a)] > order[bb]]
        if earlier:
            _, a = max(earlier, key=lambda x: x[0])
            out.append({"earlier": a, "earlier_component": COMPONENT_CODES[k.test_bileseni(a)],
                        "later": b, "later_component": COMPONENT_CODES[bb]})
    return out


def component_order() -> list[str]:
    return [COMPONENT_CODES[b] for b in _k().TEST_BILESENLERI]


# ── Görsel: izin listesiyle temizlenmiş SVG ────────────────────────────────

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ALLOWED_ELEMENTS = {"svg", "g", "line", "path", "rect", "circle", "ellipse", "polyline", "polygon", "text", "tspan",
                    "title", "desc", "animate", "animateTransform"}
ALLOWED_ATTRIBUTES = {
    "viewBox", "class", "role", "aria-label", "aria-hidden", "font-family", "font-size", "font-weight",
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "d", "points", "transform",
    "fill", "fill-opacity", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-opacity",
    "stroke-dasharray", "opacity", "text-anchor", "dominant-baseline",
    # SMIL hareketi (yalnız öznitelik değerini değiştirir; betik çalıştırmaz)
    "attributeName", "type", "values", "keyTimes", "keySplines", "calcMode", "dur", "begin", "repeatCount", "fill",
}
# Hareketin değiştirebileceği öznitelikler: href gibi bir şeyi "animate" ile değiştirmek de engellenir.
ANIMATABLE = {"transform", "opacity", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "d", "fill-opacity",
              "stroke-opacity", "stroke-dashoffset", "width", "height", "points"}
_BAD_VALUE = re.compile(r"url\s*\(|javascript:|data:|expression\s*\(|<|>|@import", re.I)
_SAFE_VAR = re.compile(r"var\(--tg-[a-z]+(?:,\s*#[0-9A-Fa-f]{3,8})?\)")


class UnsafeSvg(ValueError):
    pass


def sanitize_svg(markup: str) -> str:
    """İzin listesi dışındaki her öğe ve öznitelik atılır; tehlikeli değer görülürse görsel reddedilir."""
    try:
        root = ET.fromstring(markup)
    except ET.ParseError as e:  # kendi ürettiğimiz SVG ayrıştırılamıyorsa göstermeyiz
        raise UnsafeSvg(str(e)) from e

    def local(tag: str) -> str:
        return tag.split("}", 1)[1] if tag.startswith("{") else tag

    def clean(el: ET.Element) -> None:
        for child in list(el):
            tag = local(child.tag) if isinstance(child.tag, str) else ""
            if tag not in ALLOWED_ELEMENTS or (isinstance(child.tag, str) and child.tag.startswith("{")
                                                and not child.tag.startswith("{" + SVG_NS + "}")):
                el.remove(child)
                continue
            clean(child)
        for name in list(el.attrib):
            value = el.attrib[name]
            if name not in ALLOWED_ATTRIBUTES or name.startswith("on"):
                del el.attrib[name]
                continue
            if _BAD_VALUE.search(_SAFE_VAR.sub("", value)):
                raise UnsafeSvg(f"{name}={value[:40]!r}")
        if local(el.tag) in {"animate", "animateTransform"} and el.attrib.get("attributeName") not in ANIMATABLE:
            raise UnsafeSvg(f"attributeName={el.attrib.get('attributeName')!r}")

    if local(root.tag) != "svg":
        raise UnsafeSvg("kök svg değil")
    clean(root)
    return ET.tostring(root, encoding="unicode", short_empty_elements=True)


@lru_cache(maxsize=48)
def visual(name: str) -> dict[str, Any] | None:
    """Hareketli ve durağan (hareket azaltma tercihi, "Durdur") SVG. Görseli olmayan test: None."""
    g = load("gorseller.sahneler")
    canon = _canonical(name)
    if canon not in g.TEST_GORSELLERI:
        return None
    scene = g.tg_sahne(canon)
    return {
        "name": canon,
        "animated": sanitize_svg(scene.svg(True, canon, "tg-svg")),
        "static": sanitize_svg(scene.svg(False, canon, "tg-svg")),
        "note": g.TEST_GORSELLERI[canon][1],
    }
