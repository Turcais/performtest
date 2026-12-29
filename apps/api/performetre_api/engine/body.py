"""Test görsellerinde gerçekçi vücut ve hareket.

Sahnelerin kendisi (`olcut/gorseller`) eklem açılarıyla yazılmış iskelet figürlerdir ve öyle kalır: protokol, ölçü okları
ve denetimler o iskelete bağlıdır. Burada aynı pozların üstüne deri, saç, forma, şort ve ayakkabıyla bir vücut giydirilir ve
pozlar arası hareket insan hareketine yaklaştırılır:

- Parçalar eklemlerinden DÖNER (iç içe `animateTransform`): kemik boyu hiçbir karede değişmez.
- Pozlar arası geçiş durup kalkmaz (monoton kübik); yerde duran ayak ve tutunan el yerinde kalır (ters kinematik).
- Koşu gerçek adım döngüsüyle kurulur: basış, topuktan parmağa yuvarlanma, itiş, uçuş; adım fazı kat edilen yola bağlıdır,
  bu yüzden basan ayak zeminde kaymaz.
- Diz yalnız insan dizi gibi bükülür; ayak ileri-geri sallanırken bilek de bükülür.

Birim: gövde birimi (ayakta boy ≈ 92). Açı: aşağıdan ölçülür, + ileri. Figür +x'e bakar; sola bakış aynalamadır.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from typing import Any

# Renkler packages/tokens `testVisual`'da; buradaki değerler yalnız değişken tanımsızken kullanılan açık yedek (eşitlik testli).
COLORS = {
    "ten": "#E3AE88", "tengolge": "#C98F69", "sac": "#3A2A22", "forma": "#0F8A7E", "formagolge": "#0B6B62",
    "sort": "#26344A", "sortgolge": "#1A2536", "ayakkabi": "#E8EBEF", "taban": "#D9660F",
    "rakip": "#B4552D", "rakipgolge": "#8E4020", "murekkep": "#1B2430", "su": "#3E8FB8",
}

THIGH, SHANK, UPPER, FORE = 21.1, 20.8, 16.0, 15.0
TRUNK, NECK = 30.0, 9.0
ANKLE = 3.2                      # ayak bileğinin tabandan yüksekliği (iskelette bilek zeminin üstündedir)
FPS = 20
LEG = 45.0
_RUN_A, _RUN_B = (38, -2), (-32, -80)


def _c(name: str) -> str:
    return f"var(--tg-{name}, {COLORS[name]})"


# ── Biçimler ──────────────────────────────────────────────────────────────

def _closed(points: list[tuple[float, float]]) -> str:
    """Noktalardan geçen kapalı, yumuşak eğri (Catmull–Rom → kübik Bézier)."""
    n = len(points)
    d = [f"M{points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k) % n] for k in (-1, 0, 1, 2))
        d.append(f"C{p1[0] + (p2[0] - p0[0]) / 6:.2f} {p1[1] + (p2[1] - p0[1]) / 6:.2f} "
                 f"{p2[0] - (p3[0] - p1[0]) / 6:.2f} {p2[1] - (p3[1] - p1[1]) / 6:.2f} {p2[0]:.2f} {p2[1]:.2f}")
    return "".join(d) + "Z"


def _limb(profile: list[tuple[float, float, float]]) -> str:
    """profile: (y, arkaya kalınlık, öne kalınlık)."""
    return _closed([(f, y) for y, _, f in profile] + [(-b, y) for y, b, _ in reversed(profile)])


def _shade(profile: list[tuple[float, float, float]], inner: float = 0.25) -> str:
    """Arka kenar boyunca gölge şeridi (hacim)."""
    return _closed([(-b * inner, y) for y, b, _ in profile[1:-1]] + [(-b, y) for y, b, _ in reversed(profile[1:-1])])


_P: dict[str, list[tuple[float, float, float]]] = {
    "thigh": [(-2.5, 3.6, 3.4), (2, 5.1, 4.6), (8, 4.5, 4.7), (14, 3.4, 3.9), (19, 2.7, 3.2), (21.6, 2.6, 3.0), (23.6, 1.7, 1.9)],
    "shorts": [(-4, 4.6, 3.8), (0, 5.7, 5.0), (6, 5.4, 5.5), (12.4, 4.7, 5.3), (12.8, 4.4, 5.0)],
    "shank": [(-2.4, 1.7, 1.9), (0, 2.6, 2.9), (3, 3.3, 2.7), (7, 3.9, 2.3), (11, 3.1, 1.9), (16, 1.9, 1.6), (20, 1.6, 1.5), (22.4, 1.3, 1.2)],
    "upper": [(-2.6, 1.6, 1.5), (0, 2.7, 2.6), (5, 2.4, 2.6), (10, 2.1, 2.3), (15, 1.9, 1.9), (17.4, 1.1, 1.1)],
    "sleeve": [(-3.4, 1.8, 1.7), (-0.6, 3.4, 3.3), (4, 3.2, 3.3), (8.4, 2.9, 3.0), (8.7, 2.6, 2.7)],
    "fore": [(-1.7, 1.1, 1.1), (0.4, 1.9, 1.9), (3.4, 2.1, 2.0), (8, 1.5, 1.45), (11.6, 1.15, 1.15), (12.8, 0.9, 0.9)],
    "neck": [(-9, 1.7, 1.5), (-5, 2.1, 1.7), (-1, 2.6, 2.2), (2.5, 2.6, 2.4)],
    # gövdenin üstü omuzdan aşağı, altı kalçadan yukarı çizilir: bel bükülürken ikisi üst üste biner
    "chest": [(-2.7, 2.2, 1.6), (0, 4.3, 3.2), (5, 5.1, 4.9), (10, 4.6, 5.1), (15, 3.9, 4.4), (19, 3.5, 4.0)],
    "waist": [(-19, 3.4, 3.9), (-13, 3.7, 4.2), (-7, 4.1, 4.3), (-2.4, 4.8, 4.4), (-1.8, 4.6, 4.2)],
    "pelvis": [(-5.4, 4.2, 4.2), (-2, 5.1, 4.5), (1.6, 5.4, 4.5), (4.4, 4.2, 3.6)],
}
_HEAD = [(-0.6, -7.2), (3.2, -6.4), (5.3, -3.9), (5.6, -1.5), (6.0, 0.0), (7.1, 1.5), (5.9, 2.3), (6.2, 3.4), (5.6, 4.3), (5.2, 6.0),
         (3.0, 6.8), (0.2, 5.4), (-2.2, 4.6), (-5.0, 3.2), (-6.1, -0.4), (-5.0, -4.6)]
_HAIR = [(-0.4, -7.9), (3.6, -7.1), (5.9, -4.4), (4.2, -4.2), (2.0, -3.5), (0.8, -1.2), (0.3, 0.6), (-1.2, 0.4), (-2.0, 2.8), (-3.6, 4.2),
         (-5.7, 3.0), (-6.9, -0.6), (-5.6, -5.2)]
_SHOE = [(-2.5, -2.4), (-1.7, -3.9), (1.6, -3.9), (2.9, -2.2), (5.6, -1.2), (8.2, 0.3), (8.6, 2.2), (7.6, 2.9), (0.5, 2.9), (-2.9, 2.9), (-3.4, 1.4)]
_SOLE = [(-3.3, 2.0), (3.0, 2.2), (8.7, 1.9), (8.4, 3.2), (3.0, 3.2), (-3.0, 3.2)]
_FOOT = [(-2.0, -2.4), (-1.5, -3.6), (1.4, -3.6), (2.4, -2.2), (5.0, -0.6), (7.6, 1.0), (7.9, 2.2), (6.8, 2.7), (0.5, 2.5), (-2.3, 2.6), (-2.9, 1.2)]
_CAP = [(-0.6, -7.8), (3.5, -6.9), (5.6, -4.2), (3.6, -3.4), (1.6, -1.6), (-1.2, 0.6), (-3.4, 2.6), (-5.6, 2.2), (-6.7, -0.6), (-5.5, -5.1)]
_HAND = [(0.2, 11.4), (1.6, 12.6), (2.6, 14.0), (1.9, 14.6), (1.6, 16.4), (0.2, 17.0), (-1.2, 16.2), (-1.5, 13.6), (-1.0, 11.6)]

# önden görünüş
_F = {
    "chest": [(-2.6, 3.0, 3.0), (0.2, 7.6, 7.6), (3, 8.2, 8.2), (8, 7.2, 7.2), (15, 6.0, 6.0), (19, 5.8, 5.8)],
    "waist": [(-19, 5.8, 5.8), (-13, 5.9, 5.9), (-7, 6.4, 6.4), (-2.4, 7.0, 7.0), (-1.8, 6.6, 6.6)],
    "pelvis": [(-5.4, 6.4, 6.4), (-2, 7.4, 7.4), (2, 8.0, 8.0), (5, 6.6, 6.6)],
}
_F_HEAD = [(0, -7.3), (3.8, -6.2), (5.4, -2.8), (5.2, 1.2), (3.8, 4.8), (1.4, 6.8), (-1.4, 6.8), (-3.8, 4.8), (-5.2, 1.2), (-5.4, -2.8), (-3.8, -6.2)]
_F_HAIR = [(0, -8.1), (4.4, -6.9), (6.2, -3.0), (5.4, 0.2), (4.7, -2.6), (2.2, -4.3), (-1.8, -3.9), (-4.7, -2.4), (-5.4, 0.2), (-6.2, -3.0), (-4.4, -6.9)]
_F_BACK_HAIR = [(0, -8.1), (4.4, -6.9), (6.2, -3.0), (5.8, 1.0), (4.2, 4.2), (0, 5.2), (-4.2, 4.2), (-5.8, 1.0), (-6.2, -3.0), (-4.4, -6.9)]
_F_SHOE = [(-1.9, -2.8), (1.9, -2.8), (3.1, 0.2), (4.6, 2.2), (3.8, 2.9), (-1.8, 2.9), (-2.7, 1.2)]
_F_SHOULDER, _F_HIP = 7.0, 3.7


def _path(d: str, color: str) -> str:
    return f'<path d="{d}" fill="{_c(color)}"/>'


def _part(name: str, color: str, shade: str | None = None, table: dict[str, list[tuple[float, float, float]]] = _P) -> str:
    return _path(_limb(table[name]), color) + (_path(_shade(table[name]), shade) if shade else "")


# ── Matematik ─────────────────────────────────────────────────────────────

def _dir(angle: float) -> tuple[float, float]:
    r = math.radians(angle)
    return math.sin(r), math.cos(r)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _smooth(v: float) -> float:
    v = _clamp(v, 0.0, 1.0)
    return v * v * (3 - 2 * v)


class _Curve:
    """Monoton kübik (Fritsch–Carlson): tepeyi aşmaz, ara pozda durmaz."""

    def __init__(self, xs: list[float], ys: list[float]) -> None:
        self.x, self.y = xs, ys
        n = len(xs)
        d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
        m = [0.0] * n
        for i in range(1, n - 1):
            if d[i - 1] * d[i] > 0:
                w1, w2 = 2 * (xs[i + 1] - xs[i]) + xs[i] - xs[i - 1], xs[i + 1] - xs[i] + 2 * (xs[i] - xs[i - 1])
                m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
        self.m = m

    def __call__(self, t: float) -> float:
        x, y, m = self.x, self.y, self.m
        if len(x) == 1 or t <= x[0]:
            return y[0]
        if t >= x[-1]:
            return y[-1]
        i = bisect_right(x, t) - 1
        h = x[i + 1] - x[i]
        f = (t - x[i]) / h
        return ((1 + 2 * f) * (1 - f) ** 2 * y[i] + f * (1 - f) ** 2 * h * m[i]
                + f * f * (3 - 2 * f) * y[i + 1] + f * f * (f - 1) * h * m[i + 1])


def _ik(dx: float, dy: float, l1: float, l2: float, bend: int) -> tuple[float, float]:
    """İki kemik kökten (dx, dy)'ye: (üst açı, alt açı). bend=+1: orta eklem öne (diz), −1: arkaya (dirsek)."""
    dist = math.hypot(dx, dy) or 1e-6
    d = _clamp(dist, abs(l1 - l2) + 0.5, (l1 + l2) * 0.9995)
    theta = math.degrees(math.atan2(dx, dy))
    alpha = math.degrees(math.acos(_clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)))
    beta = math.degrees(math.acos(_clamp((l2 * l2 + d * d - l1 * l1) / (2 * l2 * d), -1, 1)))
    return theta + bend * alpha, theta - bend * beta


# ── Koşu döngüsü (bacak boyu biriminde; kalçaya göre ileri, zeminden yükseklik, ayak açısı) ──
_STANCE, _STEP = 0.32, 1.08
_CADENCE = 2.6                    # saniyede en çok çift adım (sürat koşusunda 2,2–2,6)
_TOE = 7.4 / LEG
_SWING = [(0.32, -0.36, 0.185, 38.0), (0.44, -0.52, 0.42, 14.0), (0.57, -0.36, 0.60, 6.0), (0.70, 0.02, 0.52, 32.0),
          (0.82, 0.36, 0.38, 74.0), (0.92, 0.45, 0.20, 96.0), (1.0, 0.30, 0.072, 97.0)]
_SWING_CURVES = [_Curve([p[0] for p in _SWING], [p[i] for p in _SWING]) for i in (1, 2, 3)]


def _gait_foot(phase: float) -> tuple[float, float, float]:
    p = phase % 1.0
    if p >= _STANCE:
        return _SWING_CURVES[0](p), _SWING_CURVES[1](p), _SWING_CURVES[2](p)
    base = 0.30 - 2 * _STEP * p
    if p < 0.05:
        return base, 0.072, 97 - 7 * p / 0.05
    roll = 52 * _smooth((p - 0.14) / (_STANCE - 0.14))        # topuk kalkar, parmak ucu yerinde
    r = math.radians(roll)
    return base + _TOE * (1 - math.cos(r)), 0.072 + _TOE * math.sin(r) * 0.86, 90 - roll


def _is_run(p: dict[str, Any]) -> bool:
    legs = {(p.get("u1"), p.get("b1")), (p.get("u2"), p.get("b2"))}
    return legs == {_RUN_A, _RUN_B} and not p.get("cephe")


def _run_pose(p: dict[str, Any], phase: float, ground: float) -> dict[str, Any]:
    """Koşu fazındaki poz (iskelet dilinde: açılar 22/23 uzunluklarıyla, bilek zeminde)."""
    s = p.get("s", 1.0)
    height = 0.905 + 0.028 * math.cos(4 * math.pi * (phase - 0.41))      # uçuşta yüksek, basış ortasında alçak
    q = dict(p, hy=ground - height * LEG * s, a_given=True)
    for i, ph in (("1", phase), ("2", phase + 0.5)):
        x, h, a = _gait_foot(ph)
        nx, ny = _dir(a)[1], -_dir(a)[0]
        ax, ay = x * LEG - nx * ANKLE, (height - h) * LEG - ny * ANKLE
        q["u" + i], q["b" + i] = _ik(ax, ay, 22, 23, 1)
        q["a" + i] = a
        swing = math.cos(2 * math.pi * (ph - 0.03))
        q["k" + i] = -6 - 40 * swing
        q["o" + i] = q["k" + i] + 88 - 14 * swing
    q["g"] = p.get("g", 10) + 1.5 * math.cos(4 * math.pi * phase)
    return q


# ── Pozlardan kareler ─────────────────────────────────────────────────────

_CHANNELS = ("hx", "hy", "g", "u1", "b1", "u2", "b2", "k1", "o1", "k2", "o2", "a1", "a2")


def _fk(p: dict[str, Any], limb: str) -> tuple[float, float]:
    """İskeletin el/bilek noktası (mutlak)."""
    s, yon = p.get("s", 1.0), p.get("yon", 1)
    x, y = p["hx"], p["hy"]
    if limb[0] == "h":
        gx, gy = math.sin(math.radians(p.get("g", 0))), -math.cos(math.radians(p.get("g", 0)))
        x, y = x + yon * gx * TRUNK * s, y + gy * TRUNK * s
        a, b, la, lb = p.get("k" + limb[1], 0), p.get("o" + limb[1], 0), 16, 15
    else:
        a, b, la, lb = p.get("u" + limb[1], 0), p.get("b" + limb[1], 0), 22, 23
    for ang, length in ((a, la), (b, lb)):
        dx, dy = _dir(ang)
        x, y = x + yon * dx * length * s, y + dy * length * s
    return x, y


def _low(p: dict[str, Any]) -> float:
    """En alttaki ayak noktası (bilek ya da parmak)."""
    out = []
    for i in "12":
        _, y = _fk(p, "f" + i)
        out += [y, y + _dir(p.get("a" + i, 90))[1] * 6 * p.get("s", 1.0)]
    return max(out)


def _frames(keys: list[tuple[float, dict[str, Any]]], duration: float, world: list[tuple[float, float]] | None,
            ) -> list[tuple[float, dict[str, Any]]]:
    """Anahtar pozlar → sık kareler; koşu bölümleri adım döngüsüyle."""
    keys = [(t, dict(p)) for i, (t, p) in enumerate(keys) if i == 0 or t > keys[i - 1][0] + 1e-6]
    n = len(keys)
    shift = _Curve([t for t, _ in world], [x for _, x in world]) if world and len(world) > 1 else (lambda _t: 0.0)
    run = [_is_run(p) for _, p in keys]
    between = [i + 1 < n and run[i] and run[i + 1] for i in range(n)]
    ground = [_low(p) for _, p in keys]
    # adım fazı: koşu bölümünde kat edilen yol; bölüm itişte (φ = 0,40) biter
    phase = [0.0] * n
    i = 0
    while i < n:
        if not run[i]:
            i += 1
            continue
        j, dist = i, [0.0]
        while j + 1 < n and run[j + 1]:
            (ta, a), (tb, b) = keys[j], keys[j + 1]
            step = math.hypot((b["hx"] - shift(tb)) - (a["hx"] - shift(ta)), ground[j + 1] - ground[j])
            unit = 2 * _STEP * LEG * a.get("s", 1.0)
            dist.append(dist[-1] + (step / unit if step > 1.0 * a.get("s", 1.0) else 0.25))      # yerinde koşu
            j += 1
        # sahne gerçek testten hızlı oynar (50 m birkaç saniyede): adım sıklığı insanınkini aşmaz, adım uzar
        fastest = _CADENCE * (keys[j][0] - keys[i][0]) * duration
        cycles = max(0.5, round(min(dist[-1], fastest) * 2) / 2) if dist[-1] else 0.0
        for k in range(i, j + 1):
            phase[k] = 0.40 - (cycles if dist[-1] else 0) + (dist[k - i] * cycles / dist[-1] if dist[-1] else 0)
        i = j + 1
    for i in range(n):
        if run[i]:
            keys[i] = (keys[i][0], _run_pose(keys[i][1], phase[i], ground[i]))
        else:
            p = keys[i][1]
            if p.get("cephe"):
                continue
            for limb in "12":                       # iskeletin tersine bükülen dizini düzelt (bilek yeri aynı)
                u, b = p.get("u" + limb, 0), p.get("b" + limb, 0)
                if b > u + 3:
                    ux, uy = _dir(u)
                    bx, by = _dir(b)
                    p["u" + limb], p["b" + limb] = _ik(22 * ux + 23 * bx, 22 * uy + 23 * by, 22, 23, 1)
    ts = [t for t, _ in keys]
    for _, p in keys:
        for c in _CHANNELS:                         # açı yönü sahnenin yazdığı gibi (eldeki eşya aynı yolu izler)
            p[c] = float(p.get(c, 90 if c[0] == "a" else 0))
    curves = {c: _Curve(ts, [p[c] for _, p in keys]) for c in _CHANNELS}
    phases, floors = _Curve(ts, phase), _Curve(ts, ground)

    times = set(ts)
    count = max(2, int(duration * FPS * (ts[-1] - ts[0])))
    times |= {ts[0] + (ts[-1] - ts[0]) * k / count for k in range(count + 1)}
    out: list[tuple[float, dict[str, Any]]] = []
    ordered: list[float] = []
    for t in sorted(times):
        if not ordered or t - ordered[-1] > 2e-3 or t in (ts[-1],):
            ordered.append(t)
    for t in ordered:
        i = min(max(bisect_right(ts, t) - 1, 0), max(n - 2, 0))
        a, b = keys[i][1], keys[min(i + 1, n - 1)][1]
        f = _clamp((t - ts[i]) / (ts[i + 1] - ts[i]), 0, 1) if n > 1 else 1.0
        q = dict(b if f >= 1 else a)
        q.update({c: curves[c](t) for c in _CHANNELS})
        q["pin"], q["key"] = {}, any(abs(t - x) < 1e-9 for x in ts)
        ya, yb = a.get("yon", 1), b.get("yon", 1)
        q["turn"] = ya + (yb - ya) * _smooth(f)
        q["yon"] = ya if f < 0.5 else yb
        if between[i] and ya == yb:
            q = {**q, **_run_pose(dict(a, hx=q["hx"], g=(a["g0"] if "g0" in a else 11)), phases(t), floors(t)), "pin": {}}
            q["turn"], q["yon"] = ya, ya
        elif ya == yb and not (run[i] or run[min(i + 1, n - 1)]):
            for limb in ("f1", "f2", "h1", "h2"):    # iki pozda da aynı yerdeki ayak/el arada da orada
                pa, pb = _fk(a, limb), _fk(b, limb)
                if math.dist(pa, pb) < 1.3 * a.get("s", 1.0):
                    q["pin"][limb] = (pa[0] + (pb[0] - pa[0]) * f, pa[1] + (pb[1] - pa[1]) * f)
            if not ({"f1", "f2"} & q["pin"].keys()):
                z0, z1 = ground[i], ground[min(i + 1, n - 1)]
                low = _low(q)
                if abs(z0 - z1) < 0.5:
                    q["hy"] += z0 - low
                elif low > max(z0, z1):
                    q["hy"] += max(z0, z1) - low
        elif ya == yb:
            low, limit = _low(q), max(ground[i], ground[min(i + 1, n - 1)])
            if low > limit:
                q["hy"] += limit - low
        out.append((t, q))
    return out


# ── Kareden eklem açıları ─────────────────────────────────────────────────

GROUND = 116.0                    # sahnenin zemin çizgisi (olcut/gorseller/cizim.py TG_ZEMIN)


def _above_ground(rows: list[dict[str, Any]]) -> None:
    """Zemine giren el zeminin üstüne alınır (atılan, yerde yatan sporcu); dirsek aynı yana bükülür."""
    for r in rows:
        g, s = math.radians(r["g"]), r["s"]
        shoulder = r["y"] - TRUNK * s * math.cos(g)
        room = (GROUND - 1.2 - shoulder) / s                   # omuzdan zemine
        for i in "12":
            k, o = r["k" + i], r["o" + i]
            (kx, ky), (ox, oy) = _dir(k), _dir(o)
            tx, ty = UPPER * kx + FORE * ox, UPPER * ky + FORE * oy
            if ty > room:
                nk, no = _ik(tx, max(room, 1.0), UPPER, FORE, 1 if _wrap(k - o) > 0 else -1)
                r["k" + i], r["o" + i] = k + _wrap(nk - k), o + _wrap(no - o)


def _solve(frames: list[tuple[float, dict[str, Any]]], front: bool) -> list[dict[str, Any]]:
    floor = max(_low(p) for _, p in frames)
    out = []
    fixes: dict[str, list[tuple[float, float, float, float]]] = {"1": [], "2": []}
    for at, p in frames:
        s = p.get("s", 1.0)
        g = p["g"]
        yon = p["yon"]
        lean = _dir(180 - g)                         # gövde doğrultusu: (sin g, −cos g)
        shoulder = (lean[0] * TRUNK, lean[1] * TRUNK)
        r: dict[str, Any] = {"x": p["hx"], "y": p["hy"], "s": s, "turn": p["turn"], "g": g}
        both_up = min(floor - _fk(p, "f1")[1], floor - _fk(p, "f2")[1]) > 2.5 * s
        for i, side in (("1", 1), ("2", -1)):
            u, b, a = p["u" + i], p["b" + i], p["a" + i]
            pin = p["pin"].get("f" + i)
            ax, ay = pin if pin else _fk(p, "f" + i)
            local = ((ax - p["hx"]) * yon / s, (ay - p["hy"]) / s)
            if front:
                outward = 1 if side > 0 else -1
                target = (local[0] - outward * _F_HIP, local[1] - ANKLE)
                size = _straight(abs(u - b), math.hypot(*target) / (THIGH + SHANK))
                uu, bb = _ik(target[0], target[1], THIGH * size, SHANK * size, outward)
                r["u" + i], r["b" + i], r["a" + i], r["leg" + i] = uu, bb, 0.0, size
            else:
                if abs(a - 90) < 1 and not p.get("a_given"):       # sallanan ayak: bilek baldırı izler
                    up = _clamp((floor - ay) / (9 * s) - 0.15, 0, 1)
                    seated = u > 55 and abs(b) < 25                   # ayak dizin altında: oturuyor
                    free = 0.0 if seated else 1.0 if both_up else _clamp((u - b - 20) / 25, 0, 1)
                    a = 90 + up * free * _clamp(b + 72 - 90, -48, 75)
                if -160 < (a - b + 180) % 360 - 180 < -20:         # ayak geriye bakamaz: parmak ucu uzatılır (yüzme)
                    a = b + 24
                nx, ny = _dir(a)[1], -_dir(a)[0]
                r["u" + i], r["b" + i] = _ik(local[0] + nx * ANKLE, local[1] + ny * ANKLE, THIGH, SHANK, 1)
                r["a" + i] = a
            k, o = p["k" + i], p["o" + i]
            hand = p["pin"].get("h" + i)
            if front:
                if p["key"]:                              # omuz ortadan yanda: fark anahtar pozda ölçülür, arada akar
                    tx, ty = _front_target(p, "h" + i)
                    bend = 1 if _wrap(k - o) > 0 or abs(_wrap(k - o)) < 3 and side > 0 else -1
                    size = _straight(abs(_wrap(o - k)), math.hypot(tx, ty) / (UPPER + FORE))
                    kk, oo = _ik(tx, ty, UPPER * size, FORE * size, bend)
                    if math.hypot(tx, ty) < 0.5 * (UPPER + FORE):   # el omzun yakınında: dirsek iskeletin gösterdiği yerde
                        ex, ey = _dir(k)
                        kk, oo = k, math.degrees(math.atan2(tx - ex * UPPER, ty - ey * UPPER))
                    fixes[i].append((at, _wrap(kk - k), _wrap(oo - o), size))
            elif hand:
                hx = (hand[0] - p["hx"]) * yon / s - shoulder[0]
                hy = (hand[1] - p["hy"]) / s - shoulder[1]
                k, o = _ik(hx, hy, UPPER, FORE, _clamp(_wrap(k - o) / 12, -1, 1))
            r["k" + i], r["o" + i] = k, o
        flexion = g + (p["u1"] + p["u2"]) / 2          # kalça bükülmesi; diz düzken sırt yuvarlanır (uzanma, dokunma)
        knee = ((p["u1"] - p["b1"]) + (p["u2"] - p["b2"])) / 2
        r["curl"] = 0.0 if front else _clamp(0.42 * (flexion - 45), 0, 44) * _clamp(1 - knee / 80, 0, 1)
        r["head"] = 0.3 * g if front else g - _clamp(0.55 * g, -24, 38)
        r["shoulder"] = shoulder
        r["bas"] = (lean[0] * (TRUNK + NECK), lean[1] * (TRUNK + NECK))
        out.append(r)
    for i, rows in fixes.items():
        if rows:
            ts = [x[0] for x in rows]
            dk, do, size = (_Curve(ts, [x[n] for x in rows]) for n in (1, 2, 3))
            for (at, _), r in zip(frames, out, strict=True):
                r["k" + i], r["o" + i], r["arm" + i] = r["k" + i] + dk(at), r["o" + i] + do(at), size(at)
    for c in ("u1", "b1", "a1", "u2", "b2", "a2", "k1", "o1", "k2", "o2"):
        for prev, cur in zip(out, out[1:], strict=False):
            while cur[c] - prev[c] > 180:
                cur[c] -= 360
            while cur[c] - prev[c] < -180:
                cur[c] += 360
    for c in ("k1", "o1", "k2", "o2"):              # sahnenin çok sıkışık yazdığı kol geçişi birkaç kareye yayılır
        for _ in range(12):
            soft = {j for n in range(1, len(out)) if abs(out[n][c] - out[n - 1][c]) > 60 for j in range(n - 3, n + 3)
                    if 0 < j < len(out) - 1 and not frames[j][1]["pin"].get("h" + c[1])}
            if not soft:
                break
            eased = {j: (out[j - 1][c] + 2 * out[j][c] + out[j + 1][c]) / 4 for j in soft}
            for j, v in eased.items():
                out[j][c] = v
    return out


def _wrap(angle: float) -> float:
    return (angle + 180) % 360 - 180


def _straight(bend: float, ratio: float) -> float:
    """Önden bakışta düz uzuv düz kalır: boyu, kökü ortadan yana aldığımız kadar kısalır. Bükük uzuvda boy aynı."""
    return 1 + (_clamp(ratio * 1.001, 0.78, 1.08) - 1) * _clamp((24 - bend) / 12, 0, 1)


def _front_target(p: dict[str, Any], limb: str) -> tuple[float, float]:
    s, side = p.get("s", 1.0), 1 if limb[1] == "1" else -1
    x, y = p["pin"].get(limb) or _fk(p, limb)
    g = math.radians(p["g"])
    ox, oy = side * 2.0 * math.cos(g), side * 2.0 * math.sin(g)            # iskelette omuz/kalça çizgisi ±2
    sx, sy = math.sin(g) * TRUNK + side * _F_SHOULDER * math.cos(g), -math.cos(g) * TRUNK + side * _F_SHOULDER * math.sin(g)
    return (x - p["hx"]) * p["yon"] / s + ox - sx, (y - p["hy"]) / s + oy - sy


# ── SVG ───────────────────────────────────────────────────────────────────

def _num(v: float) -> str:
    text = f"{v:.1f}"
    return text[:-2] if text.endswith(".0") else text


class _Writer:
    def __init__(self, times: list[float], duration: float, moving: bool) -> None:
        self.times, self.duration, self.moving = times, duration, moving

    def group(self, kind: str, values: list[tuple[float, ...]], content: str) -> str:
        """Dönüşümü karelerle değişen grup; değişmeyen değer yazılmaz, doğrusal ara kareler atlanır."""
        last = " ".join(_num(v) for v in values[-1])
        if not self.moving or all(max(abs(a - b) for a, b in zip(v, values[0], strict=True)) < 0.06 for v in values):
            return f'<g transform="{kind}({last})">{content}</g>'
        keep = _simplify(self.times, values, 0.12 if kind == "translate" else (0.02 if kind == "scale" else 0.45))
        vs = ";".join((" ".join(f"{x:.3g}" for x in values[i]) if kind == "scale" else " ".join(_num(x) for x in values[i])) for i in keep)
        ks = ";".join(f"{self.times[i]:.4f}".rstrip("0").rstrip(".") or "0" for i in keep)
        return (f'<g transform="{kind}({last})"><animateTransform attributeName="transform" type="{kind}" values="{vs}" '
                f'keyTimes="{ks}" dur="{self.duration}s" begin="0s" fill="freeze"/>{content}</g>')


def _simplify(ts: list[float], vs: list[tuple[float, ...]], tol: float) -> list[int]:
    """Douglas–Peucker (zaman ekseninde): göz fark etmeyecek ara kareler atılır, dosya küçülür."""
    keep = {0, len(ts) - 1}
    stack = [(0, len(ts) - 1)]
    while stack:
        a, b = stack.pop()
        worst, at = tol, -1
        for i in range(a + 1, b):
            f = (ts[i] - ts[a]) / (ts[b] - ts[a])
            e = max(abs(vs[i][k] - (vs[a][k] + (vs[b][k] - vs[a][k]) * f)) for k in range(len(vs[0])))
            if e > worst:
                worst, at = e, i
        if at > 0:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return sorted(keep)


def _markup(w: _Writer, fr: list[dict[str, Any]], role: str, front: bool, back: bool = False, water: bool = False) -> str:
    shirt = "rakip" if role == "partner" else "forma"

    def rot(values: list[float], content: str) -> str:
        return w.group("rotate", [(v,) for v in values], content)

    def leg(i: str, far: bool) -> str:
        skin, shade = ("tengolge", None) if far else ("ten", "tengolge")
        short, short_shade = ("sortgolge", None) if far else ("sort", "sortgolge")
        if front:
            shoe = _path(_closed(_F_SHOE if i == "1" else [(-x, y) for x, y in reversed(_F_SHOE)]), "ayakkabi")
        elif water:                                      # suda: çıplak ayak
            shoe = _path(_closed(_FOOT), skin)
        else:
            shoe = _path(_closed(_SHOE), "ayakkabi") + _path(_closed(_SOLE), "taban")
        foot = f'<g transform="translate(0 {SHANK})">' + rot([-(f["a" + i] - (0 if front else 90)) + f["b" + i] for f in fr], shoe) + "</g>"
        shank = (f'<g transform="translate(0 {THIGH})">'
                 + rot([f["u" + i] - f["b" + i] for f in fr], _part("shank", skin, shade) + foot) + "</g>")
        cover = "" if water else _part("shorts", short, short_shade)
        body = rot([-f["u" + i] for f in fr], _part("thigh", skin, shade) + shank + cover)
        if not front:
            return body
        body = w.group("scale", [(f["leg" + i], f["leg" + i]) for f in fr], body)
        return f'<g transform="translate({_F_HIP if i == "1" else -_F_HIP} 0)">{body}</g>'

    def arm(i: str, far: bool) -> str:
        skin, shade = ("tengolge", None) if far else ("ten", "tengolge")
        cloth, cloth_shade = (skin, shade) if water else (shirt + "golge", None) if far else (shirt, shirt + "golge")
        fore = (f'<g transform="translate(0 {UPPER})">'
                + rot([f["k" + i] - f["o" + i] for f in fr], _part("fore", skin, shade) + _path(_closed(_HAND), skin)) + "</g>")
        body = rot([-f["k" + i] for f in fr], _part("upper", skin, shade) + fore + _part("sleeve", cloth, cloth_shade))
        if front:
            body = w.group("scale", [(f["arm" + i], f["arm" + i]) for f in fr], body)
            side = _F_SHOULDER if i == "1" else -_F_SHOULDER
            pos = [(f["shoulder"][0] + side * math.cos(math.radians(f["g"])), f["shoulder"][1] + side * math.sin(math.radians(f["g"]))) for f in fr]
        else:
            pos = [f["shoulder"] for f in fr]
        return w.group("translate", pos, body)

    shapes = _F if front else _P
    top, top_shade = ("ten", "tengolge") if water else (shirt, shirt + "golge")     # suda: tişört yok, mayo
    lower = rot([f["g"] - f["curl"] / 2 for f in fr],
                _part("waist", top, None if front else top_shade, shapes) + _part("pelvis", "sort", None if front else "sortgolge", shapes))
    upper = w.group("translate", [f["shoulder"] for f in fr],
                    rot([f["g"] + f["curl"] / 2 for f in fr], _part("neck", "ten", "tengolge") + _part("chest", top, None if front else top_shade, shapes)))
    if back:
        face = _path(_closed(_F_HEAD), "ten") + _path(_closed(_F_BACK_HAIR), "sac")
    elif front:
        face = (_path(_closed(_F_HEAD), "ten") + _path(_closed(_F_HAIR), "sac")
                + "".join(f'<circle cx="{x}" cy="-0.4" r="0.7" fill="{_c("murekkep")}"/>' for x in (-2.2, 2.2))
                + f'<path d="M-1.6 3.7Q0 4.8 1.6 3.7" fill="none" stroke="{_c("tengolge")}" stroke-width="0.7" stroke-linecap="round"/>')
    else:
        face = (_path(_closed(_HEAD), "ten") + _path(_closed(_CAP if water else _HAIR), "taban" if water else "sac")
                + f'<ellipse cx="-0.7" cy="1.3" rx="1.1" ry="1.6" fill="{_c("tengolge")}"/>'
                + f'<circle cx="3.9" cy="-0.5" r="0.7" fill="{_c("murekkep")}"/>'
                + f'<path d="M2.7 -2.2L4.9 -2.4" fill="none" stroke="{_c("sac")}" stroke-width="0.7" stroke-linecap="round"/>'
                + f'<path d="M4.3 3.9L5.9 3.6" fill="none" stroke="{_c("tengolge")}" stroke-width="0.6" stroke-linecap="round"/>')
    head = w.group("translate", [f["bas"] for f in fr], rot([f["head"] for f in fr], face))

    order = ([leg("2", False), leg("1", False), lower, upper, head, arm("2", False), arm("1", False)] if front
             else [arm("2", True), leg("2", True), lower, leg("1", False), upper, head, arm("1", False)])
    body = "".join(order)
    if role == "iz":                                 # aynı sporcunun önceki pozu: tek renk, soluk
        for name, hexa in COLORS.items():
            body = body.replace(f"var(--tg-{name}, {hexa})", _c("murekkep"))
        body = f'<g opacity="0.2">{body}</g>'
    turned = w.group("scale", [(_turn(f["turn"]) * f["s"], f["s"]) for f in fr], body)
    return w.group("translate", [(f["x"], f["y"]) for f in fr], turned)


def _hands_on_back(p: dict[str, Any]) -> bool:
    """İki el omurganın üstünde buluşuyor (omuz esneklik testi): figür arkadan gösterilir."""
    s = p.get("s", 1.0)
    return all(abs(x - p["hx"]) < 4.5 * s and p["hy"] - 32 * s < y < p["hy"] - 6 * s for x, y in (_fk(p, "h1"), _fk(p, "h2")))


def _hold(fig: dict[str, Any], other: dict[str, Any]) -> None:
    """Karşı karşıya iki kişi: rakibin gövdesini delip geçen el, sırtında/omzunda durur."""
    theirs = other["anahtarlar"]
    keys = []
    for t, p in fig["anahtarlar"]:
        q = min(theirs, key=lambda k: abs(k[0] - t))[1]
        yon, s = p.get("yon", 1), p.get("s", 1.0)
        if q.get("yon", 1) == -yon and abs(p.get("g", 0)) < 60 and abs(q.get("g", 0)) < 60:
            p = dict(p)
            g, h = math.radians(p.get("g", 0)), math.radians(q.get("g", 0))
            sx, sy = p["hx"] + yon * math.sin(g) * TRUNK * s, p["hy"] - math.cos(g) * TRUNK * s
            for i, down in (("1", 6.0), ("2", 1.0)):
                x, _ = _fk(p, "h" + i)
                along = TRUNK * s - down * s
                tx = q["hx"] - yon * math.sin(h) * along + yon * 3.5 * s
                ty = q["hy"] - math.cos(h) * along
                if (x - tx) * yon > 0 and (tx - sx) * yon > 0:
                    p["k" + i], p["o" + i] = _ik((tx - sx) * yon, ty - sy, UPPER * s, FORE * s, -1)
        keys.append((t, p))
    fig["anahtarlar"] = keys


def _turn(v: float) -> float:
    """Dönen kişinin gövdesi incelip çizgiye dönmez: önden genişliği yandakine yakındır, en çok üçte bir daralır."""
    return math.copysign(max(abs(v), 0.66), v)


def _figure(fig: dict[str, Any], duration: float, world: list[tuple[float, float]] | None) -> tuple[str, str]:
    keys = fig["anahtarlar"]
    front = all(p.get("cephe") for _, p in keys)
    if not front:                                    # başlangıç duruşu önden, gerisi yandan: tek vücut, yandan
        keys = [(t, dict(p, cephe=False, a1=90, a2=90) if p.get("cephe") else p) for t, p in keys]
    frames = _frames(keys, duration, world)
    solved = _solve(frames, front)
    if not (front or fig.get("su") or fig.get("donus")):
        _above_ground(solved)
    times = [t for t, _ in frames]
    if times[0] > 0:
        times, solved = [0.0, *times], [solved[0], *solved]
    if times[-1] < 1:
        times, solved = [*times, 1.0], [*solved, solved[-1]]
    back = front and _hands_on_back(keys[-1][1])
    held = [p["pin"] for _, p in frames]
    held = [held[0]] * (len(times) - len(held) - (1 if frames[-1][0] < 1 else 0)) + held + ([held[-1]] if frames[-1][0] < 1 else [])
    fig["cozum"] = {"t": times, "kare": solved, "tutunan": held, "yon": "back" if back else "front" if front else "side"}
    moving = _markup(_Writer(times, duration, True), solved, fig["rol"], front, back, bool(fig.get("su")))
    still = _markup(_Writer(times, duration, False), solved, fig["rol"], front, back, bool(fig.get("su")))
    if fig.get("donus"):
        t0, t1, cx, cy = fig["donus"]
        m = f"{cx:.1f} {cy:.1f}"
        moving = (f'<g><animateTransform attributeName="transform" type="rotate" values="0 {m};0 {m};360 {m};360 {m}" '
                  f'keyTimes="0;{t0:.4f};{t1:.4f};1" dur="{duration}s" begin="0s" fill="freeze"/>{moving}</g>')
    return moving, still


def _pose_of(e: dict[str, tuple[float, float]], s: float, front: bool) -> dict[str, Any]:
    """Yalnız eklemleri bilinen durağan figür (CAMSA'da topu atan uygulayıcı) → poz."""
    yon = 1 if e["parmak1"][0] >= e["ayak1"][0] else -1

    def angle(a: str, b: str) -> float:
        return math.degrees(math.atan2((e[b][0] - e[a][0]) * yon, e[b][1] - e[a][1]))
    p: dict[str, Any] = {"hx": e["kalca"][0], "hy": e["kalca"][1], "s": s, "yon": yon, "cephe": front,
                         "g": math.degrees(math.atan2((e["boyun"][0] - e["kalca"][0]) * yon, e["kalca"][1] - e["boyun"][1]))}
    for i in "12":
        p.update({"u" + i: angle("kok_b" + i, "diz" + i), "b" + i: angle("diz" + i, "ayak" + i), "a" + i: angle("ayak" + i, "parmak" + i),
                  "k" + i: angle("kok_k" + i, "dirsek" + i), "o" + i: angle("dirsek" + i, "el" + i)})
    return p


def dress(scene: Any) -> Any:
    """Sahnedeki bütün figürleri gerçekçi vücutla değiştirir (sahne tek kullanımlıktır; yerinde değişir)."""
    world = list(scene.parkur_kaymasi) if scene.parkur_kaymasi else None
    if world:
        ts = [t for t, _ in world]
        world = [w for i, w in enumerate(world) if i == 0 or w[0] > ts[i - 1] + 1e-6]
    pair = [f for f in scene.figurler if f["rol"] in ("olculen", "partner")]
    if len(pair) == 2:
        first = dict(pair[0])
        _hold(pair[0], pair[1])
        _hold(pair[1], first)
    for fig in scene.figurler:
        scene.ogeler[fig["oge"]] = _figure(fig, scene.sure, world if fig["rol"] == "olculen" else None)
    for fixed in scene.sabit_figurler:
        pose = _pose_of(fixed["eklemler"], fixed["s"], fixed["cephe"])
        fixed["anahtarlar"] = [(1.0, pose)]
        _, still = _figure(fixed, scene.sure, None)
        fixed["cizim"] = still
        scene.ogeler = [(a.replace(fixed["xml"], still), b.replace(fixed["xml"], still)) for a, b in scene.ogeler]
    if scene.duragan is not None:
        dress(scene.duragan)
    return scene
