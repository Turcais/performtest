"""Test görsellerindeki insan figürü (engine/body.py): vücut gerçekçi, güvenli ve sahneye bağlı kalır."""

import json
import math
import re

import pytest

from performetre_api.engine import body, catalog, engine_root, load


def _scenes():
    g = load("gorseller.sahneler")
    seen = set()
    for name, (fn, _) in g.TEST_GORSELLERI.items():
        key = (getattr(getattr(fn, "func", fn), "__name__", ""), repr(getattr(fn, "args", "")), repr(getattr(fn, "keywords", "")))
        if key not in seen:
            seen.add(key)
            yield name, g.tg_sahne(name)


@pytest.fixture(scope="module")
def scenes():
    out = dict(_scenes())
    assert len(out) > 100
    return out


def _solved(scene):
    """Sahnedeki her figürün çözülmüş kareleri: [(zaman, eklem açıları)]."""
    for fig in scene.figurler:
        keys = fig["anahtarlar"]
        front = all(p.get("cephe") for _, p in keys)
        world = list(scene.parkur_kaymasi) if scene.parkur_kaymasi else None
        frames = body._frames(keys, scene.sure, world if fig["rol"] == "olculen" else None)
        yield fig, front, frames, body._solve(frames, front)


def test_every_scene_is_dressed_and_safe(scenes):
    for name in scenes:
        v = catalog.visual(name)
        for svg in (v["animated"], v["static"]):
            assert "--tg-ten" in svg, name
            assert ("--tg-forma" in svg) == (not any(f["su"] for f in scenes[name].figurler)), name     # suda tişört yok
            assert not re.search(r"[\s;\"(](nan|inf)\b", svg, re.I), name
        assert "<animate" not in v["static"], name
        assert len(v["animated"]) < 160_000, (name, len(v["animated"]))


def test_knee_bends_only_forward_side_view(scenes):
    """Yandan bakışta diz geriye kırılmaz (baldır uyluğun önüne geçmez)."""
    for name, scene in scenes.items():
        for _, front, _, solved in _solved(scene):
            if front:
                continue
            for r in solved:
                for i in "12":
                    bend = (r["u" + i] - r["b" + i] + 180) % 360 - 180
                    assert bend > -12, (name, round(bend, 1))


def test_joints_do_not_jump(scenes):
    """Ardışık iki karede hiçbir eklem sıçramaz: hareket kesintisizdir."""
    for name, scene in scenes.items():
        for _, front, frames, solved in _solved(scene):
            for (ta, a), (tb, b), ra, rb in zip(frames, frames[1:], solved, solved[1:]):
                if a["yon"] != b["yon"] or (tb - ta) * scene.sure > 0.08:
                    continue
                for c in ("g", "u1", "u2", "b1", "b2", "k1", "k2", "o1", "o2"):
                    d = abs((rb[c] - ra[c] + 180) % 360 - 180)
                    # kol 75°, koşan bacak daha hızlı; çok beceriyi saniyelere sığdıran iki parkur turu ayrı
                    limit = 75 if c[0] in "ko" else 100
                    assert d < limit or scene.parkur_kaymasi, (name, c, round(ta, 3), round(d, 1))


def test_stance_foot_does_not_slide():
    """Koşuda yerdeki ayak kaymaz: gövde ilerlerken basan ayak yerinde kalır."""
    scene = load("gorseller.sahneler").tg_sahne("20m Sürat (TSYT)")
    _, _, frames, _ = next(_solved(scene))
    floor = max(body._low(p) for _, p in frames)
    planted = slid = 0
    for (ta, a), (tb, b) in zip(frames, frames[1:]):
        if ta < 0.25 or b["hx"] - a["hx"] < 1:
            continue
        for f in ("f1", "f2"):
            (xa, ya), (xb, yb) = body._fk(a, f), body._fk(b, f)
            if floor - ya < 1.2 and floor - yb < 1.2:
                planted += 1
                slid += abs(xb - xa) > 0.35 * (b["hx"] - a["hx"])
    assert planted >= 4 and slid <= planted // 4, (planted, slid)


def test_turning_body_never_becomes_a_line():
    assert min(abs(body._turn(v / 50)) for v in range(-50, 51)) >= 0.6


def test_barbell_passes_in_front_of_the_lifter():
    """Koparma ve silkmede bar gövdenin arkasından dolanmaz."""
    m = load("gorseller.hareketler")
    for h in (m.hk_koparma(78, s=0.6), m.hk_silkme(182, s=0.6)):
        poses = load("gorseller.cizim")._tg_kareler(h.anahtarlar)
        for (_, x, y), (_, p) in zip(h.olay["bar"], poses):
            e = load("gorseller.cizim").tg_eklemler(p)
            if e["boyun"][1] < y < e["kalca"][1]:
                assert x > min(e["boyun"][0], e["kalca"][0]) - 1


def test_colors_match_design_tokens():
    """Yedek renkler tasarım paketindeki açık tema değerleriyle aynı (tek kaynak: packages/tokens)."""
    css = (engine_root() / "packages/tokens/generated/tokens.css").read_text(encoding="utf-8")
    light = css.split("--tg-murekkep", 1)[1].split("}", 1)[0]
    found = dict(re.findall(r"--tg-(\w+): (#[0-9A-F]{6})", "--tg-murekkep" + light))
    assert {k: found.get(k) for k in body.COLORS} == body.COLORS


def test_hands_stay_above_ground(scenes):
    """Yerdeki ya da atılan sporcunun eli zeminin altına inmez."""
    for name, scene in scenes.items():
        body.dress(scene)
        for fig in scene.figurler:
            if fig["cozum"]["yon"] != "side" or fig["su"] or fig.get("donus"):
                continue
            for r in fig["cozum"]["kare"]:
                for i in "12":
                    down = body.UPPER * math.cos(math.radians(r["k" + i])) + body.FORE * math.cos(math.radians(r["o" + i]))
                    y = r["y"] + r["s"] * (down - body.TRUNK * math.cos(math.radians(r["g"])))
                    assert y < body.GROUND + 1, (name, fig["rol"], round(y, 1))


def test_stage_for_three_dimensional_figure(scenes):
    """Üç boyutlu gösterim: her figürün eksiksiz hareketi, figürsüz iki katman; yüz binlerce karaktere çıkmaz."""
    for name, scene in scenes.items():
        s = catalog.visual(name)["stage"]
        assert len(json.dumps(s)) < 120_000, name
        for part, moving in (("moving", True), ("still", False)):
            p = s[part]
            assert len(p["figures"]) >= 1 and any(f["role"] == "olculen" for f in p["figures"]), name
            assert "--tg-ten" not in p["back"] + p["front"], (name, part)              # düz çizimden vücut kalmaz
            assert ("<animate" in p["back"] + p["front"]) <= moving, name
            for f in p["figures"]:
                n = len(f["t"])
                assert f["t"] == sorted(f["t"]) and (n == 1) == (not moving) and f["t"][-1] == 1.0, name
                for k, v in f["ch"].items():
                    assert not isinstance(v, list) or len(v) == n, (name, k)
        if scene.duragan is None:                                                     # durağan görünüş = hareketin son anı
            last = [{k: v[-1] if isinstance(v, list) else v for k, v in f["ch"].items()} for f in s["moving"]["figures"]]
            assert last == [f["ch"] for f in s["still"]["figures"]], name


def test_wingspan_arrow_reaches_real_fingertips():
    v = catalog.visual("Kulaç Uzunluğu (TSYT)")["stage"]["moving"]["front"]
    assert 'x1="83.4"' in v and 'x1="97.0"' not in v                                   # ok, gerçek parmak ucunda
