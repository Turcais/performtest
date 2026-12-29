"""
Veli raporu ("Branş Keşif Raporu") — 7 dilde.

Eski `olcut.raporlar.veli_raporu_html`'in bölüm bölüm aynısıdır; yalnız metinler `packages/i18n/reports/<dil>.json`
dosyasından gelir, sayı/tarih/birim dile göre yazılır, Arapçada sayfa sağdan sola dizilir. Hesap yapılmaz:
hangi testin hangi kutuya girdiği, aralık (P10–P90), sapma derecesi, gelişim ve konum şartları eski
fonksiyonlardan gelir (`veli_test_ozeti`, `veli_aralik_konumu`, `veli_bolumleri`, `veli_konum_uygun` …).

Türkçe çıktı, eski raporla bayt bayt aynıdır (marka satırı hariç): tests/test_reports.py bunu 5 regresyon
sporcusu ve 17 sporculuk demo için denetler. Yeni platformda `curves=True` ile gelişim grafikleri yaş normu
bandının üstünde çizilir (eski raporda yoktu). Katalog içeriği (test ve değişken adları, gelişim kartlarının
başlıkları) Faz 2 kararı gereği Türkçe kalır; veli kutularındaki kısa test adları çevrilir.
"""
from __future__ import annotations

import html as _html
import math
import re
from functools import cache
from typing import Any

from ..engine import growth, load
from ..engine.catalog_text import TURKISH, Translator
from .messages import Messages, catalog

# Performetre işareti (apps/web/public/favicon.svg ile aynı çizim; renkler packages/tokens marka renkleri)
BRAND_MARK = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="44" height="44" aria-hidden="true">'
    '<rect width="32" height="32" rx="8" fill="#0D6B64"/><path d="M7 24.5h18M9 24.5v-2M13 24.5v-2M17 24.5v-2M21 '
    '24.5v-2" stroke="#fff" stroke-opacity=".35" stroke-width="1.5" stroke-linecap="round"/><path d="M7.5 19.5c3.2 '
    '0 4.3-1.6 6-5s3.4-6 9.5-6" fill="none" stroke="#fff" stroke-width="2.25" stroke-linecap="round"/><circle '
    'cx="23" cy="8.5" r="2.6" fill="#E8A83A" stroke="#fff" stroke-width="1.5"/></svg>')


BEST_TRIAL = "En iyi deneme"


def _e(x: Any) -> str:
    return _html.escape("" if x is None else str(x))


class _Engine:
    """Eski modüller (bir kez yüklenir)."""

    def __init__(self):
        self.R = load("raporlar")
        self.A = load("analiz")
        self.O = load("ortak")
        self.T = load("tema")


@cache
def _engine() -> _Engine:
    return _Engine()


@cache
def _reverse(prefix: str, suffix: str = "") -> dict[str, str]:
    """Türkçe kaynak metin → anahtar (ör. "Kuvvet" → "strength"): motorun Türkçe adlarını çeviri anahtarına bağlar."""
    out = {}
    for k, v in catalog("tr").items():
        if k.startswith(prefix + ".") and k.endswith(suffix):
            out[v] = k[len(prefix) + 1:len(k) - len(suffix)]
    return out


def rtl_css(css: str) -> str:
    """Yön bağımlı CSS'i aynalar (sol ↔ sağ, dört köşeli border-radius); grafikler soldan sağa kalır."""
    swapped = re.sub(r"\b(left|right)\b", lambda m: "right" if m.group(1) == "left" else "left", css)
    swapped = re.sub(r"border-radius:\s*(\S+) (\S+) (\S+) (\S+?)(;|\s*})",
                     lambda m: f"border-radius: {m.group(2)} {m.group(1)} {m.group(4)} {m.group(3)}{m.group(5)}",
                     swapped)
    return swapped.replace("</style>", "  svg { direction: ltr; }\n</style>")


class ParentReport:
    def __init__(self, v: dict, locale: str, brand_html: str | None = None, translator: Translator = TURKISH,
                 curves: bool = False):
        self.v = v
        self.curves = curves            # gelişim grafiği yaş normu bandının üstünde (eski rapor: bantsız)
        self.m = Messages(locale)
        self.E = _engine()
        self.brand_html = brand_html
        self.catalog_text = translator.text
        b = v.get("bilgi") or {}
        self.adult = bool(self.E.A.yetiskin_mi(b))
        self.sep = self.m.t("list.separator")

    # ── küçük yardımcılar ──
    def c(self, name: str) -> str:
        """Test ya da değişken adı, rapor dilinde. "En iyi deneme (…)" motorun etiketidir: ayraç içi "Deneme 1"den."""
        name = str(name)
        if name.startswith(BEST_TRIAL):
            detail = re.search(r"\s*\([^()]*\)$", self.catalog_text(f"Deneme 1{name[len(BEST_TRIAL):]}"))
            return self.m.t("tests.bestTrial") + (detail[0] if detail else "")
        return self.catalog_text(name)

    def t(self, key: str, **a) -> str:
        return self.m.t(key, adult=self.adult, **a) if "{adult" in self.m.raw(key) else self.m.t(key, **a)

    def h(self, key: str, **a) -> str:
        return self.m.h(key, adult=self.adult, **a) if "{adult" in self.m.raw(key) else self.m.h(key, **a)

    def join(self, items) -> str:
        return self.sep.join(items)

    def group_name(self, g: str) -> str:
        key = _reverse("sportGroups", ".name").get(g)
        return self.m.t(f"sportGroups.{key}.name") if key else g

    def group_examples(self, g: str) -> str:
        key = _reverse("sportGroups", ".name").get(g)
        return self.m.t(f"sportGroups.{key}.examples") if key else self.E.A._brans_ornekleri(g)

    def groups(self, gs) -> str:
        return self.join(self.group_name(g) for g in gs)

    def interest(self, p) -> str:
        label = self.E.A.ilgi_etiketi(p)
        key = {"Çok seviyor": "veryHigh", "Seviyor": "high", "Kararsız": "undecided", "Pek sevmiyor": "low",
               "Bilinmiyor": "unknown"}.get(label)
        return self.m.t(f"interest.{key}") if key else label.lower()

    def section(self, g: str) -> str:
        key = _reverse("sections").get(g)
        return self.m.t(f"sections.{key}") if key else g

    def unit(self, code: str) -> str:
        return self.m.unit(code)

    def range_num(self, x, birim: str) -> str:
        """Eski _aralik_sayi: cm/kg/sayım tam sayı, sn bir ondalık, öbürleri en çok bir ondalık."""
        if birim in ("cm", "kg") or birim in {b_ for _, b_ in self.E.A.SAYIM_BIRIMLERI} | {"adet"}:
            return str(int(round(float(x))))
        if birim == "sn":
            return self.m.fixed(x, 1)
        return self.m.num1(x)

    def who(self, sex: str | None) -> str:
        return {("Erkek", False): "boy", ("Kadın", False): "girl", ("Erkek", True): "man",
                ("Kadın", True): "woman"}.get((sex, self.adult), "adult" if self.adult else "other")

    def range_sentence(self, sex, low, high, birim, exact=True) -> str:
        return self.m.t("parent.rangeSentence", who=self.who(sex), approx=not exact,
                        low=self.range_num(low, birim), high=self.range_num(high, birim),
                        unit=self.unit(birim)).replace("  ", " ").replace(" .", ".")

    def title(self, test: str, variable: str) -> str:
        """Eski test_degisken_etiketi: değişken adı test adında geçiyorsa yalnız test."""
        whole = self.E.R.test_degisken_etiketi(test, variable)
        return self.c(test) if whole == str(test) else f"{self.c(test)} — {self.c(variable)}"

    def item_name(self, variable: str) -> str:
        """Cümle içindeki değişken adı: birimsiz, küçük harfle (Almancada ad büyük harfle kalır)."""
        name = re.sub(r"\s*\([^()]*\)\s*$", "", self.c(variable)).strip()
        if self.m.locale == "tr":
            return name.translate(self.E.O._TR_KUCULT)
        return name if self.m.locale == "de" or name[1:2].isupper() else name[:1].lower() + name[1:]

    def short_name(self, test_key: str, ad: str) -> str:
        """Veli kutusundaki kısa ad (eski veli_test_ozeti: kısa ad + "(en iyi deneme)" vb.)."""
        base = self.E.R.VELI_TEST_GRUBU.get(test_key, (None, ad))[1]
        tkey = _reverse("tests").get(base)
        name = self.m.t(f"tests.{tkey}") if tkey else self.c(base)
        rest = ad[len(base):] if ad.startswith(base) else ""
        if rest:
            skey = _reverse("parent.suffix").get(rest.strip()[1:-1])
            rest = f" ({self.m.t(f'parent.suffix.{skey}')})" if skey else rest
        return name + rest

    # ── iki pencere ──
    def windows(self) -> list[str]:
        v, A, R = self.v, self.E.A, self.E.R
        esl, pen, puan, b = v["esl"], v["pen"], v["puan"], v["bilgi"]
        p = [f'<h2>{_e(self.t("parent.windowsTitle"))}</h2><div class="iki">',
             f'<div class="kutu sev"><h3 class="veli-grup">{R.veli_grup_simgesi("sevdikleri")}'
             f'<span>{_e(self.t("parent.likesTitle"))}</span></h3>']
        if not v["ilgi"]:
            p.append(f'<p>{_e(self.t("parent.surveyMissingSentence"))}</p>')
        elif pen["seviyor"]:
            p.append("<ul>" + "".join(
                f'<li><b>{_e(self.group_name(g))}</b>{" <span class=yildiz>★</span>" if g in pen["kesisim"] else ""}'
                f' — {_e(self.interest(puan.get(g)))}<br><span class="kucuk">'
                f'{_e(self.t("parent.examples", list=self.group_examples(g)))}</span></li>'
                for g in pen["seviyor"]) + "</ul>")
        else:
            p.append(f'<p>{_e(self.t("parent.noPreference"))}</p>')
        p.append("</div>")
        p.append(f'<div class="kutu fiz"><h3 class="veli-grup">{R.veli_grup_simgesi("fiziksel")}'
                 f'<span>{_e(self.t("parent.physicalTitle"))}</span></h3>')
        if esl["uygun"] and esl.get("ayirt_edilemez"):
            p.append(f'<p>{_e(self.t("parent.physicalIndistinct"))}</p>')
        elif esl["uygun"]:
            p.append("<ul>" + "".join(
                f'<li><b>{_e(self.group_name(g))}</b>{" <span class=yildiz>★</span>" if pen and g in pen["kesisim"] else ""}'
                f'<br><span class="kucuk">{_e(self.t("parent.examples", list=self.group_examples(g)))}</span></li>'
                for g in v["fiziksel_uc"]) + "</ul>")
            p.append(f'<p class="kucuk">{_e(self.t("parent.noOrder", three=len(v["fiziksel_uc"]) == 3))}</p>')
        else:
            try:
                yas_i = int(float(b.get("Yaş")))
            except (TypeError, ValueError):
                yas_i = None
            lo, hi = A.ESLESTIRME_YAS_ARALIGI
            if yas_i is not None and not (lo <= yas_i <= hi):
                neden = self.t("parent.reasonAge", min=lo, max=hi)
            elif yas_i is None:
                neden = self.t("parent.reasonNoAge")
            else:
                neden = self.t("parent.reasonTooFew", min=A.ESLESTIRME_EN_AZ_DEGISKEN, count=len(esl["kullanilan"]))
            p.append(f"<p>{_e(neden)}</p>")
        p.append("</div></div>")

        if pen and pen["kesisim"]:
            p.append(f'<div class="kesisim"><span class="yildiz">★</span> '
                     f'{self.h("parent.overlap", groups=self.groups(pen["kesisim"]))}</div>')
        if pen and esl["uygun"] and esl.get("ayirt_edilemez"):
            text = (self.t("parent.indistinctLikes", groups=self.groups(pen["seviyor"])) if pen["seviyor"]
                    else self.t("parent.indistinct"))
            p.append(f'<div class="not">{_e(text)}</div>')
        elif pen and esl["uygun"]:
            if pen["yalniz_ilgi"]:
                p.append(f'<div class="not">{self.h("parent.onlyInterest", groups=self.groups(pen["yalniz_ilgi"]))}</div>')
            elif pen["yalniz_fiziksel"] and pen["seviyor"]:
                p.append(f'<div class="not">{self.h("parent.onlyPhysical", groups=self.groups(pen["yalniz_fiziksel"]))}</div>')
            elif pen["yalniz_fiziksel"]:
                p.append(f'<div class="not">{self.h("parent.noInterestPhysical")}</div>')
        if pen and pen["bilinmeyen"]:
            p.append(f'<p class="kucuk">{_e(self.t("parent.unknownGroups", groups=self.groups(pen["bilinmeyen"])))}</p>')
        return p

    # ── test sonuçları ──
    def strip_svg(self, k: dict, renk: dict) -> str:
        """Eski konum_seridi_veli_svg: yalnız P10–P90 bandı ve sporcunun yeri; başka çocuk çizilmez."""
        a, b, d = k["p10"], k["p90"], k["deger"]
        en, en_b = min(a, d), max(b, d)
        pay = ((en_b - en) or 1.0) * 0.15
        en, en_b = en - pay, en_b + pay
        x = lambda v_: 12 + (v_ - en) / (en_b - en) * 296  # noqa: E731
        xa, xb = x(a), x(b)
        ya, yb = ("end", "start") if xb - xa < 48 else ("middle", "middle")
        birim = k.get("birim", "")
        la, lb = self.range_num(a, birim), self.range_num(b, birim)
        label = self.m.t("parent.stripLabel", low=la, high=lb, unit=self.unit(birim))
        return (f'<svg viewBox="0 0 320 58" width="320" height="58" role="img" aria-label="{_e(label)}">'
                f'<line x1="12" y1="22" x2="308" y2="22" stroke="{renk["cizgi"]}" stroke-width="2"/>'
                f'<rect x="{xa:.1f}" y="14" width="{xb - xa:.1f}" height="16" rx="3" fill="{renk["cizgi"]}"/>'
                f'<circle cx="{x(d):.1f}" cy="22" r="6" fill="{renk["ana"]}"/>'
                f'<text x="{xa:.1f}" y="50" text-anchor="{ya}" font-size="14" fill="{renk["murekkep"]}">'
                f'{_e(la)}</text>'
                f'<text x="{xb:.1f}" y="50" text-anchor="{yb}" font-size="14" fill="{renk["murekkep"]}">'
                f'{_e(lb)}</text></svg>')

    def result_box(self, t: dict, ad: str, sex: str, renk: dict) -> str:
        R, m = self.E.R, self.m
        k = {"deger": t["deger"], "p10": t["p10"], "p90": t["p90"], "birim": t["birim"]}
        yer = R.veli_aralik_konumu(k)
        isaret = R.VELI_YER_ISARETI[yer][0]
        kelime = self.t(f"parent.place.{yer}")
        ipucu = (self.t("parent.hintTime") if t.get("dusuk_iyi") and t["birim"] in ("sn", "dk")
                 else self.t("parent.hintLower") if t.get("dusuk_iyi") else "")
        dogru_mu = (f'<p class="veli-dogru-mu"><b>⚠ {_e(self.t("parent.checkValueTitle"))}</b> '
                    f'{_e(self.t("parent.checkValue"))}</p>' if yer.endswith("_cok") else "")
        u = self.unit(t["birim"])
        return (f'<div class="veli-aralik"><h4>{_e(self.short_name(t["test"], t["ad"]))}</h4>'
                f'<p class="kucuk">{_e(self.t("parent.lastMeasured", date=m.date(t["tarih"])))}</p>'
                f'<p class="veli-deger"><b>{_e(m.num(t["deger"]))}{(" " + _e(u)) if u else ""}</b>'
                f' · <span>{isaret} {_e(kelime)}</span></p>'
                f'<p>{_e(self.range_sentence(sex, t["p10"], t["p90"], t["birim"], t["kesin"]))} '
                f'{_e(self.t(f"parent.placeSentence.{yer}", name=ad))}{(" " + _e(ipucu)) if ipucu else ""}</p>'
                f'{dogru_mu}{self.strip_svg(k, renk)}'
                + ("" if dogru_mu else f'<p class="kucuk">{_e(self.t("parent.outsideNote"))}</p>')
                + '</div>')

    def group_status(self, places: list[str]) -> str:
        if not places:
            return self.t("parent.groupNoTest")
        if len(places) == 1:
            return self.t("parent.groupOneTest")
        import collections

        s = collections.Counter(places)
        parts = [self.t("parent.groupPart", count=s[y], place=self.t(f"parent.place.{y}"))
                 for y in self.E.R.VELI_YER_SIRASI if s[y]]
        return self.t("parent.groupCount", count=len(places), parts=self.join(parts))

    def results(self) -> list[str]:
        R, O = self.E.R, self.E.O
        zp = self.v.get("zp") or {}
        bilgi = self.v.get("bilgi") or {}
        ad = O.ad_bicimi(str(bilgi.get("Ad", "") or "").strip()) or self.t("parent.fallbackName")
        cins = str(bilgi.get("Cinsiyet", "") or "").strip()
        renk = self.E.T.palet("acik")["renk"]
        ozet = R.veli_test_ozeti(zp)
        p = [f"<h2>{_e(self.t('parent.resultsTitle'))}</h2>"]
        shown = {g: [t for t in ozet[g]["testler"] if t.get("p10") is not None] for g in R.VELI_GRUPLARI}
        if not any(shown.values()):
            p.append(f"<p>{_e(self.t('parent.noResults'))}</p>")
        else:
            p.append(f'<p class="kucuk">{_e(self.t("parent.resultsIntro", name=ad))}</p>')
            for g in R.VELI_GRUPLARI:
                places = [R.veli_aralik_konumu({"deger": t["deger"], "p10": t["p10"], "p90": t["p90"]})
                          for t in shown[g]]
                p.append(f'<h3 class="veli-grup">{R.veli_grup_simgesi(g)}<span>{_e(self.section(g))}</span></h3>'
                         f'<p class="veli-durum">{_e(self.group_status(places))}</p>')
                for t in shown[g]:
                    p.append(self.result_box(t, ad, cins, renk))
            if any(not t["kesin"] for ts in shown.values() for t in ts):
                p.append(f'<p class="kucuk">{_e(self.t("parent.approxNote"))}</p>')
        if ozet["_disarida"]:
            p.append(f'<p class="kucuk">{_e(self.t("parent.enduranceNote"))}</p>')
        return p

    # ── kendi gelişimi ──
    def period(self, t0, t1) -> str:
        O = self.E.O
        g0, g1 = O._tarih_gunu(t0), O._tarih_gunu(t1)
        if g0 is None or g1 is None:
            return ""
        gun = (g1 - g0).days
        if gun < 31:
            return self.t("parent.progress.days", count=gun)
        ay = round(gun / 30.44)
        return (self.t("parent.progress.months", count=ay) if ay < 24
                else self.t("parent.progress.years", count=round(gun / 365.25)))

    def progress(self, o: dict) -> str:
        """Eski ilerleme_cumlesi: ilk → son ölçüm, aradaki süre; ters yönde olumsuz sözcük yok."""
        m = self.m
        olc = o.get("olcumler") or []
        if len(olc) < 2:
            return self.t("parent.progress.first")
        (t0, a), (t1, b_) = olc[0], olc[-1]
        birim = o.get("birim", "")
        u = self.unit(birim)
        period = self.period(t0, t1) or "none"
        ek = self.E.R.BIRIM_EKLERI.get(birim) if m.locale == "tr" else None   # Türkçe hâl ekleri ("cm'den")
        if ek:
            rng = f"{m.num(a)} {birim}{ek[0]} {m.num(b_)} {birim}{ek[1]}"
        else:
            rng = f"{m.num(a)} → {m.num(b_)}{(' ' + u) if u else ''}"
        fark = round(b_ - a, 2)
        if fark == 0:
            return self.t("parent.progress.same", period=period, value=f"{m.num(b_)}{(' ' + u) if u else ''}")
        yon = o.get("yon")
        iyi = None if yon is None else ((fark < 0) if yon else (fark > 0))
        if iyi is False:
            return self.t("parent.progress.changed", period=period, range=rng).replace("  ", " ")
        if iyi is True:
            direction = ("shorter" if birim in ("sn", "dk") else "decreased") if yon else "improved"
        else:
            direction = "increased" if fark > 0 else "decreased"
        amount = " ".join(x for x in (m.num(abs(fark)), u) if x)
        return self.t("parent.progress.moved", period=period, amount=amount, direction=direction,
                      suffixed=bool(ek), range=rng)

    def chart_svg(self, o: dict, renk: dict) -> str:
        R, m = self.E.R, self.m
        ys = [v for _, v in o["olcumler"]]
        if len(ys) < 2:
            return ""
        en, en_b = min(ys), max(ys)
        ar = (en_b - en) or 1.0
        gen, yuk = 260, 120
        nok = [(30 + x * 200, 92 - (y - en) / ar * 56) for x, y in zip(R._tarih_konumlari(o["olcumler"]), ys)]
        goster = R._etiket_secimi([a for a, _ in nok])
        p = [f'<svg viewBox="0 0 {gen} {yuk}" width="{gen}" height="{yuk}" role="img" '
             f'aria-label="{_e(self.t("parent.chartLabel", test=self.c(o["test"])))}" style="max-width:100%;height:auto">',
             f'<line x1="20" y1="100" x2="{gen - 20}" y2="100" stroke="{renk["cizgi"]}" stroke-width="1"/>',
             f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in nok)}" fill="none" stroke="{renk["ana"]}" '
             f'stroke-width="2.5"/>']
        goster_n = {nok[i] for i in goster}
        for (a, b), (t, y) in zip(nok, o["olcumler"]):
            p.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4" fill="{renk["ana"]}"/>')
            if (a, b) in goster_n:
                p.append(f'<text x="{a:.1f}" y="{b - 9:.1f}" text-anchor="middle" font-size="14" fill="{renk["murekkep"]}">'
                         f'{_e(m.num(y))}</text>'
                         f'<text x="{a:.1f}" y="116" text-anchor="middle" font-size="14" fill="{renk["ikincil"]}">'
                         f'{_e(m.month_label(t))}</text>')
        p.append("</svg>")
        return "".join(p)

    def curve_of(self, o: dict) -> dict | None:
        """Gelişim eğrisi (engine/growth.py); dayanıklılık normu veli raporunda gösterilmez (dört başlığın kuralı)."""
        if not self.curves or len(o["olcumler"]) < 2 or self.E.R.kanonik_test(o["test"]) in self.curve_hidden():
            return None
        c = growth.curve(self.v.get("bilgi") or {}, o)
        return c if c["available"] else None

    def curve_hidden(self) -> set[str]:
        return self.E.R.VELI_DISARIDA

    def curve_note(self, rows: list[dict]) -> str:
        return (f'<p class="kucuk">{_e(self.t("parent.curveNote"))}</p>'
                if self.curves and any(self.curve_of(o) for o in rows) else "")

    def curve_svg(self, o: dict, c: dict, renk: dict) -> str:
        """Ölçümler, basamaklı P10–P90 bandının üstünde; yatay eksen yaş, büyük değer yukarıda."""
        m, bands, pts = self.m, c["bands"], c["points"]
        W, H, L, R_, T, B = 460, 250, 52, 14, 26, 46
        x0 = min([b["from_age"] for b in bands] + [p["age"] - 0.25 for p in pts])
        x1 = max([b["to_age"] for b in bands] + [p["age"] + 0.25 for p in pts])
        vs = [v for b in bands for v in (b["low"], b["high"])] + [p["value"] for p in pts]
        pad = ((max(vs) - min(vs)) or 1.0) * 0.08
        y0, y1 = (max(0.0, min(vs) - pad) if min(vs) >= 0 else min(vs) - pad), max(vs) + pad
        x = lambda a: L + (a - x0) / (x1 - x0) * (W - L - R_)  # noqa: E731
        y = lambda v: T + (1 - (v - y0) / (y1 - y0)) * (H - T - B)  # noqa: E731
        p = [f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
             f'aria-label="{_e(self.t("parent.curveLabel", test=self.c(o["test"])))}" style="max-width:100%;height:auto">']
        # Tek şekil (bitişik basamaklar arasında baskıda saç teli çizgi kalmasın); normu olmayan yaşta bant kesilir.
        runs: list[list[dict]] = []
        for b in bands:
            if runs and abs(runs[-1][-1]["to_age"] - b["from_age"]) < 1e-6:
                runs[-1].append(b)
            else:
                runs.append([b])
        for run in runs:
            top, low = ([f"{x(b[e]):.1f} {y(b[k]):.1f}" for b in run for e in ("from_age", "to_age")] for k in ("high", "low"))
            p.append(f'<path class="norm-bandi" d="M{"L".join(top + low[::-1])}Z" fill="{renk["cizgi"]}"/>'
                     f'<path d="M{"L".join(top)}M{"L".join(low)}" fill="none" stroke="{renk["ikincil"]}" stroke-width="1"/>')
        for v in growth.nice_ticks(y0, y1, 4):
            p.append(f'<text x="{L - 8}" y="{y(v) + 5:.1f}" text-anchor="end" font-size="15" fill="{renk["ikincil"]}">{_e(m.num(v))}</text>')
        p.append(f'<line x1="{L}" y1="{H - B}" x2="{W - R_}" y2="{H - B}" stroke="{renk["ikincil"]}" stroke-width="1"/>')
        every = max(1, math.ceil(30 / (x(1) - x(0))))
        first = math.ceil(x0 - 1e-6)
        for a in range(first, math.floor(x1 + 1e-6) + 1, every):
            p.append(f'<text x="{x(a):.1f}" y="{H - B + 19}" text-anchor="middle" font-size="15" fill="{renk["ikincil"]}">{_e(m.num(a))}</text>')
        p.append(f'<text x="{(L + W - R_) / 2:.1f}" y="{H - 6}" text-anchor="middle" font-size="15" fill="{renk["ikincil"]}">'
                 f'{_e(self.t("parent.ageAxis"))}</text>')
        nok = [(x(q["age"]), y(q["value"])) for q in pts]
        p.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in nok)}" fill="none" stroke="{renk["ana"]}" stroke-width="2.5"/>')
        shown, prev = set(), math.inf
        for i in range(len(nok) - 1, -1, -1):
            if prev - nok[i][0] >= 52:
                shown.add(i)
                prev = nok[i][0]
        for i, ((a, b), q) in enumerate(zip(nok, pts, strict=True)):
            p.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="5" fill="{renk["ana"]}" stroke="{renk["yuzey"]}" stroke-width="1.5"/>')
            if i in shown:
                p.append(f'<text x="{a:.1f}" y="{b - 11:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="{renk["murekkep"]}" '
                         f'stroke="{renk["yuzey"]}" stroke-width="4" paint-order="stroke">{_e(m.num(q["value"]))}</text>')
        p.append("</svg>")
        return "".join(p)

    def dev_card(self, o: dict, renk: dict) -> str:
        R, m = self.E.R, self.m
        u = self.unit(o["birim"])
        curve = self.curve_of(o)
        chart = self.curve_svg(o, curve, renk) if curve else self.chart_svg(o, renk)
        rows = []
        for i, (t, y) in enumerate(o["olcumler"]):
            mark = (f' <span aria-label="{_e(self.t("parent.directionLabel"))}">{R._yon_isareti(o)}</span>'
                    if i == len(o["olcumler"]) - 1 else "")
            rows.append(f'<tr><td>{_e(m.date(t))}</td><td class="sayi">{_e(m.num(y))}{(" " + _e(u)) if u else ""}'
                        f'{mark}</td></tr>')
        return (f'<div class="gelisim-kart" style="border:1px solid {renk["cizgi"]};border-radius:10px;padding:12px 14px;'
                f'margin:10px 0"><h3 style="margin:0 0 8px">{_e(self.c(o["test"]))} — {_e(self.c(o["degisken"]))}</h3>'
                f'<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">'
                f'<table style="flex:1 1 200px;min-width:200px;font-size:14px"><tr><th>{_e(self.t("parent.colDate"))}</th>'
                f'<th>{_e(self.t("parent.colResult"))}</th></tr>'
                f'{"".join(rows)}</table><div style="flex:1 1 {340 if curve else 260}px">{chart}</div></div>'
                f'<p style="margin:8px 0 0;font-size:14px">{_e(self.progress(o))}</p></div>')

    def first_table(self, sat: list[dict]) -> str:
        if not sat:
            return ""
        R, m = self.E.R, self.m
        return (f'<h3>{_e(self.t("parent.firstMeasuredTitle"))}</h3><table class="ilk-olcum" style="font-size:14px">'
                f'<tr><th>{_e(self.t("parent.colTest"))}</th><th>{_e(self.t("parent.colResult"))}</th>'
                f'<th>{_e(self.t("parent.colDate"))}</th></tr>'
                + "".join(f'<tr><td>{_e(self.title(o["test"], o["degisken"]))}</td><td class="sayi">'
                          f'{_e(m.num(o["olcumler"][0][1]))}{(" " + _e(self.unit(o["birim"]))) if o["birim"] else ""}</td>'
                          f'<td>{_e(m.date(o["olcumler"][0][0]))}</td></tr>' for o in sat) + "</table>")

    def composite_line(self, s: dict) -> str:
        R = self.E.R
        if s["test"] in R.VELI_BILESIK_OZET:
            return self.t("parent.compositeNordic")
        names = [self.item_name(str(d))
                 for d in s["degiskenler"] if not str(d).startswith("Rölatif")]
        if 2 <= len(names) <= 3:
            return self.t("parent.compositeList", test=self.c(s["test"]), items=self.join(names[:-1]), last=names[-1])
        return self.t("parent.compositeCount", test=self.c(s["test"]), count=len(names))

    def development(self, haric) -> list[str]:
        R = self.E.R
        b_ = R.veli_bolumleri(self.v, haric)
        if not (b_["kart"] or b_["tek"] or b_["bilesik"]):
            return []
        renk = self.E.T.palet("acik")["renk"]
        liste = b_["kart"] + b_["tek"]
        coklu = [o for o in liste if len(o["olcumler"]) >= 2]
        tek = [o for o in liste if len(o["olcumler"]) == 1]
        p = [f"<h2>{_e(self.t('parent.devTitle'))}</h2>",
             f'<p class="kucuk">{_e(self.t("parent.devIntro"))}</p>', self.curve_note(coklu),
             "".join(self.dev_card(o, renk) for o in coklu) + self.first_table(tek)]
        if b_["bilesik"]:
            p.append(f'<h3>{_e(self.t("parent.compositeTitle"))}</h3><table class="bilesik" style="font-size:14px">'
                     f'<tr><th>{_e(self.t("parent.colTest"))}</th><th>{_e(self.t("parent.colLastMeasured"))}</th></tr>'
                     + "".join(f'<tr><td>{_e(self.composite_line(s))}</td><td>{_e(self.m.date(s["son_tarih"]))}</td></tr>'
                               for s in b_["bilesik"]) + "</table>"
                     f'<p class="kucuk">{_e(self.t("parent.compositeNote"))}</p>')
        return p

    # ── yaşıtlarına göre ──
    def peers(self, haric) -> list[str]:
        R, O = self.E.R, self.E.O
        haric = {R.kanonik_test(t) for t in haric}
        sat = [k for k in self.v.get("konum", []) if R.veli_konum_uygun(k) and R.kanonik_test(k["test"]) not in haric]
        if not sat:
            return []
        renk = self.E.T.palet("acik")["renk"]
        ad = O.ad_bicimi(str((self.v.get("bilgi") or {}).get("Ad", "") or "").strip()) or self.t("parent.fallbackName")
        p = [f"<h2>{_e(self.t('parent.peersTitle'))}</h2>"]
        for k in sat:
            yer = R.veli_aralik_konumu(k)
            text = (self.range_sentence(k.get("cinsiyet"), k["p10"], k["p90"], k["birim"])
                    + " " + self.t(f"parent.placeSentence.{yer}", name=ad)
                    + (f" {self.t('parent.checkValueTitle')} {self.t('parent.checkValue')}" if yer.endswith("_cok") else ""))
            p.append(f'<div class="veli-konum"><h3>{_e(self.title(k["test"], k["degisken"]))}</h3>'
                     f'<p>{_e(text)}</p>{self.strip_svg(k, renk)}'
                     f'<p>{_e(self.t("parent.outsideNote"))}</p>'
                     f'<p class="kucuk">{_e(self.t("parent.peersBasis", n=k["n"]))}</p></div>')
        return p

    # ── bütün rapor ──
    def brand(self) -> str:
        return self.brand_html if self.brand_html is not None else brand_html(self.m.locale)

    def render(self) -> str:
        v, m, A, O, R = self.v, self.m, self.E.A, self.E.O, self.E.R
        b = v["bilgi"]
        name = O.ad_bicimi(f"{b.get('Ad', '')} {b.get('Soyad', '')}".strip() or v["sporcu"])
        css = A.RAPOR_CSS if not m.rtl else rtl_css(A.RAPOR_CSS)
        dir_attr = f' dir="{m.dir}"' if m.locale != "tr" else ""
        p = [f'<!doctype html><html lang="{m.locale}"{dir_attr}><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<title>{self.h("parent.docTitle", name=name)}</title>{css}</head><body class="veli">'
             f'<div class="sayfa">{self.brand()}']
        p.append(f"<h1>{self.h('parent.title', name=name)}</h1>")
        olcum = (self.h("parent.measured", **{"from": m.date(v["tarih_araligi"][0]), "to": m.date(v["tarih_araligi"][1])})
                 if v["tarih_araligi"] else self.h("parent.noMeasurements"))
        anket = (self.h("parent.surveyDate", date=m.date(v["ilgi"].get("Tarih", ""))) if v["ilgi"]
                 else self.h("parent.surveyMissing"))
        p.append(f'<div class="alt">{self.h("parent.reportDate", date=m.date(v["rapor_tarihi"]))} · {olcum} · {anket}</div>')
        p.append(f"<p>{self.h('parent.intro')}</p>")
        p.extend(self.windows())

        kutuda = R.veli_kutu_testleri(v.get("zp") or {})
        p.extend(self.results())
        p.extend(self.development(kutuda))
        p.extend(self.peers(kutuda))

        p.append(f"<h2>{_e(self.t('parent.readingTitle'))}</h2>")
        p.append(f'<div class="uyari">{self.h("parent.notEliminating")}</div>')
        guven = (self.h("parent.trustHigh") if v["hacim"] == "Haftada 5 saat ve üzeri"
                 else self.h("parent.trustUnknown") if v["hacim"] == "Bilinmiyor" else self.h("parent.trustLow"))
        if v["esl"]["uygun"]:
            p.append(f'<div class="not">{guven}</div>')
        p.append(f'<div class="uyari">{self.h("parent.surveyNotValidated")}</div>')
        p.append(f"<p>{self.h('parent.tryMany')}</p>")
        p.append(f'<p class="kucuk">{self.h("parent.opstoel")}</p>')
        p.append(f'<div class="veli-son">{_e(self.t("parent.closing"))}</div>')
        p.append("</div></body></html>")
        return "".join(p)


def brand_html(locale: str = "tr", org_name: str = "", logo: str | None = None) -> str:
    """Rapor başlığındaki kimlik (işaret + ad + alt satır), raporun dilinde.

    Kurum adı ve logosu (Sistem → Marka) verilmişse Performetre'nin yerine onlar yazılır. `logo`: data: URI.
    """
    m = Messages(locale)
    mark = f'<img src="{_e(logo)}" alt="" style="height:44px;max-width:160px;object-fit:contain">' if logo else BRAND_MARK
    return (f'<div class="sp-kimlik">{mark}<div><b>{_e(org_name or m.t("brand.name"))}</b>'
            f'<span>{_e(m.t("brand.tagline"))}</span></div></div>')


def parent_report_html(v: dict, locale: str = "tr", brand_html: str | None = None,
                       translator: Translator = TURKISH, curves: bool = False) -> str:
    """`v`: motorun rapor verisi (`analiz.rapor_verisi` / engine.service.report_data)."""
    return ParentReport(v, locale, brand_html, translator, curves).render()
