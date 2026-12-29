"""Test görselinin üç boyutlu gösterimi için veri.

Web ve mobil uygulama, sahnedeki sporcuyu gerçek bir insan modeliyle çizer (apps/web `components/figure`). Buradan giden:
figürlerin çözülmüş hareketi (`body.py`; SVG gövdesiyle aynı kareler) ve sahnenin figürsüz çizimi — sporcunun arkasında
kalan eşya (`back`) ile önünde kalan eşya ve yazılar (`front`). Üç boyutlu çizim yapılamazsa eski SVG (`animated`) gösterilir.
"""
from __future__ import annotations

import re
from typing import Any

from . import body

_CHANNELS = ("x", "y", "s", "turn", "g", "curl", "head", "u1", "b1", "a1", "u2", "b2", "a2", "k1", "o1", "k2", "o2")
_FRONT = ("leg1", "leg2", "arm1", "arm2")


def _track(fig: dict[str, Any], moving: bool, shift: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    c = fig["cozum"]
    times, frames, held = list(c["t"]), list(c["kare"]), list(c["tutunan"])
    channels: dict[str, list[float]] = {k: [f[k] for f in frames] for k in _CHANNELS}
    if c["yon"] != "side":
        channels |= {k: [f.get(k, 1.0) for f in frames] for k in _FRONT}
    channels |= {f"h{i}": [1.0 if p.get(f"h{i}") else 0.0 for p in held] for i in "12"}
    if shift:                                        # parkurla birlikte kayan durağan kişi
        times = [t for t, _ in shift]
        channels = {k: [v[-1]] * len(times) for k, v in channels.items()}
        channels["x"] = [x + dx for x, (_, dx) in zip(channels["x"], shift, strict=True)]
    if not moving:
        times, channels = [1.0], {k: v[-1:] for k, v in channels.items()}
    fine = {"s": 3, "turn": 3, "leg1": 3, "leg2": 3, "arm1": 3, "arm2": 3}
    packed: dict[str, float | list[float]] = {}
    for k, v in channels.items():
        rounded = [round(x, fine.get(k, 1)) for x in v]
        packed[k] = rounded[0] if min(rounded) == max(rounded) else rounded
    return {"role": fig["rol"], "view": c["yon"], "water": bool(fig.get("su")), "spin": list(fig["donus"]) if fig.get("donus") else None,
            "t": [round(t, 4) for t in times], "ch": packed}


def _layer(scene: Any, items: list[tuple[str, str]], moving: bool, ground: bool) -> str:
    kept, scene.ogeler = scene.ogeler, items
    still, scene.duragan = scene.duragan, None
    try:
        svg = scene.svg(moving, "", "tg-svg")
    finally:
        scene.ogeler, scene.duragan = kept, still
    if not ground:                                   # zemin çizgisi yalnız arka katmanda
        head, rest = svg.split("</title>", 1)
        svg = f"{head}</title>{rest[rest.index('/>') + 2:]}"
    return svg


def _stage(scene: Any, moving: bool) -> dict[str, Any]:
    at = {fig["oge"] for fig in scene.figurler}
    first = min(at)
    items = list(scene.ogeler)
    world = list(scene.parkur_kaymasi) if scene.parkur_kaymasi else None
    figures = [_track(fig, moving) for fig in scene.figurler]
    for fixed in scene.sabit_figurler:
        items = [(a.replace(fixed["cizim"], ""), b.replace(fixed["cizim"], "")) for a, b in items]
        figures.insert(0, _track(fixed, moving, world))
    return {"back": _layer(scene, items[:first], moving, True),
            "front": _layer(scene, [o for i, o in enumerate(items) if i > first and i not in at], moving, False),
            "figures": figures}


def _wingspan(svg: str) -> str:
    """Kulaç: iskeletin kolu kısa çizilir (parmak uçları ±33); gerçek bedende kulaç boya yakındır (±46,6). Ölçü okları oraya gider."""
    def move(m: re.Match[str]) -> str:
        x = float(m[2])
        return f"{m[1]}{x - 13.6 if 96 <= x <= 103 else x + 13.6 if 157 <= x <= 175 else x:.1f}"
    return re.sub(r'(\bx[12]?="|[ML])(\d+\.\d)(?=[",])', move, svg)


# Elin yumruk olduğu (dövüş) ya da bir şeyi kavradığı testler; öbürlerinde parmaklar gevşektir.
_GRIP = re.compile(r"Boks|Muay|Kickboks|Taekwondo Spesifik|Karate Spesifik|Barfiks|Asılı|Pull-Up|Kavrama|Koparma|Silkme|Bench|Squat|"
                   r"Kürek|Ergometre|Wingate|Servis|Omuz Rotasyon")


def _water(svg: str) -> str:
    """Suyun önü: sporcunun yüzeyin altında kalan bölümü suyun içinden görünür."""
    m = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)
    return "" if not m else (f'<rect x="{m[1]}" y="{m[2]}" width="{m[3]}" height="{m[4]}" fill="{body._c("su")}" fill-opacity="0.24"/>'
                             f'<rect x="{m[1]}" y="{m[2]}" width="{m[3]}" height="1.4" fill="{body._c("su")}"/>')


_ADJUST = {"Kulaç Uzunluğu (TSYT)": _wingspan}


def stage(scene: Any, name: str) -> dict[str, Any] | None:
    """Giydirilmiş (`body.dress`) sahne → oynatıcı verisi. Durağan görünüş ayrı kompozisyonsa o da gelir."""
    if not scene.figurler:
        return None
    still = scene.duragan if scene.duragan is not None else scene
    out = {"duration": scene.sure, "moving": _stage(scene, True), "still": _stage(still, False)}
    if change := _ADJUST.get(name):
        for part in (out["moving"], out["still"]):
            part["front"] = change(part["front"])
    for part in (out["moving"], out["still"]):
        for f in part["figures"]:
            f["ch"]["hips"] = 1.0 if "eller kalçada" in part["front"].lower() else 0.0
            f["ch"]["grip"] = 1.0 if f["role"] == "olculen" and _GRIP.search(name) else 0.0
        if any(f["water"] for f in part["figures"]):
            part["front"] = part["front"].replace("</title>", "</title>" + _water(part["back"]), 1)
    return out
