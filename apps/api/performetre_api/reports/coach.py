"""
Antrenör raporu — 7 dilde (Faz 4f).

Eski `olcut.raporlar.antrenor_raporu_html`'in bölüm bölüm aynısı; hesap yapılmaz, yalnız metin, sayı, tarih ve
birim rapor dilinde yazılır. Türkçe çıktı eski raporla bayt bayt aynıdır (tests/test_reports.py). Motorun
hesapla birlikte ürettiği cümleler `notes.py` ile çevrilir. Kaynakça özgün dilinde kalır.
"""
from __future__ import annotations

import re

from ..engine.catalog_text import TURKISH, Translator
from . import notes
from .parent import ParentReport, _e, _reverse, rtl_css

VOLUME = {"Haftada 5 saat ve üzeri": "high", "Haftada 1-5 saat": "mid", "Haftada 1 saat veya daha az": "low",
          "Bilinmiyor": "unknown"}
SEX = {"Erkek": "male", "Kadın": "female"}
SIDE = {"üstü": "above", "altı": "below", "ortası": "mean"}
QUARTER = {"grubun alt çeyreği": "low", "grubun üst çeyreği": "high", "grubun orta yarısı": "middle"}
PROFILE_FIELDS = ("Yaş", "Boy (cm)", "Kilo (kg)")


class CoachReport(ParentReport):
    def __init__(self, v: dict, locale: str, brand_html: str | None = None, translator: Translator = TURKISH,
                 sport: str | None = None, curves: bool = False):
        super().__init__(v, locale, brand_html, translator, curves)
        self.sport = sport  # branşın rapor dilindeki adı; verilmezse kayıttaki ad

    # ── küçük yardımcılar ──
    def x(self, key: str, **a) -> str:
        """Kaçırılmış düz metin."""
        return _e(self.m.t(f"coach.{key}", **a))

    def note(self, text: str) -> str:
        return notes.translate(self.m, str(text))

    def dotted(self, value, digits: int = 2, sign: bool = False) -> str:
        """Eski _sayi: Türkçede noktalı ondalık, öbür dillerde dilin ayırıcısı."""
        return self.m.localized(self.E.O._sayi(value, digits, sign))

    def raw(self, value) -> str:
        """Profil ya da grup değeri: olduğu gibi, ondalık ayırıcı dile göre."""
        text = "" if value is None else str(value)
        if self.m.locale == "tr" or not re.fullmatch(r"-?\d+\.\d+", text):
            return text
        return self.m.num(text)

    def sex(self, value) -> str:
        return self.m.t(f"comparison.sex.{SEX[value]}") if value in SEX else str(value)

    def names(self, tests) -> str:
        return self.join(self.c(t) for t in tests)

    def measure(self, name: str) -> str:
        """Branş profilindeki değişkenin kısa adı ("20 m mekik koşusu")."""
        key = _reverse("coach.measure").get(name)
        return self.m.t(f"coach.measure.{key}") if key else name

    def category(self, name: str) -> str:
        key = _reverse("coach.category").get(name)
        return self.m.t(f"coach.category.{key}") if key else name

    def limit_label(self, label: str) -> str:
        """Sınır durumları tablosunun ilk sütunu: "test — değişken", bileşik adı ya da eşleştirme değişkeni."""
        for test, variable in self.v["zp"]["z_sozlugu"]:
            if label == f"{test} — {variable}":
                return f"{self.c(test)} — {self.c(variable)}"
        if label == "Eski kayıtlar":
            return self.m.t("coach.oldRecords")
        return self.measure(self.c(label))

    # ── gelişim kartının cümlesi: son iki ölçümün farkı (eski gelisim_metni) ──
    def progress(self, o: dict) -> str:
        m = self.m
        if o["ilk"]:
            return m.t("parent.progress.first")
        if o["fark"] is None:
            return ""
        if o["fark"] == 0:
            return m.t("coach.changeNone")
        time = o["birim"] in ("sn", "dk")
        verb = (("shorter" if time else "decreased") if o["fark"] < 0 else ("longer" if time else "increased"))
        amount = " ".join(x for x in (m.num(abs(o["fark"])), self.unit(o["birim"])) if x)
        verdict = {True: "better", False: "lower", None: "none"}[o["iyi_yonde"]]
        return m.t("coach.change", amount=amount, verb=verb, verdict=verdict)

    # ── 1 ──
    def confidence(self) -> list[str]:
        v, m = self.v, self.m
        volume = VOLUME.get(v["hacim"])
        name = m.t(f"coach.volume.{volume}") if volume else str(v["hacim"])
        recorded = m.date(v["hacim_tarih"]) if v["hacim_tarih"] else "none"
        p = [f"<h2>{self.x('s1')}</h2>", f"<p>{m.h('coach.training', volume=name, recorded=recorded)}</p>"]
        levels = self.E.R.GUVEN_DUZEYLERI
        if v["hacim"] in levels:
            css = "not" if levels[v["hacim"]]["anlamli"] else "uyari"
            p.append(f'<div class="{css}">{self.x(f"trust.{volume}")}</div>')
        else:
            p.append(f'<div class="uyari">{self.x("trustUnknown")}</div>')
        s = self.E.A.ESLESTIRME_SIMULASYON
        p.append(f'<p class="kucuk">{self.x("basis", first=s["ilk_sira"], top=s["ilk_uc"], chanceFirst=s["sans_ilk"], chanceTop=s["sans_ilk_uc"])}</p>')
        return p

    # ── 2 ──
    def card(self, r: dict, zb: dict, note: str) -> str:
        """Eski z_satiri_karti(teknik=True) + sonuc_karti_html."""
        T, A, m = self.E.T, self.E.A, self.m
        norm = A.NORMATIF_YAS.get(f"{r['Test']} › {r['Değişken']}", {})
        neutral = r["Tür"] != "Performans"
        source = A._kisa_kaynak(zb.get("kaynak", ""))
        if zb.get("tablo"):
            source += f" · {self.table_no(zb['tablo'])}"
        source += " · " + m.t("coach.cardSource", age=r["Norm yaşı"], date=m.date(r["Tarih"]))
        extra = (f"Z {m.localized(format(r['Z'], '+.2f'))}" + (f" ({m.t('coach.neutral')})" if neutral else "")
                 if r.get("Z") is not None else "Z —")
        if zb.get("persentil") is not None:
            extra += " · " + m.t("coach.rawPercentile", p=f"{zb['persentil']:.0f}")
        note = re.sub(r" \(Z [+\-−]?\d+\.\d+\)", "", note)

        category = r.get("Kategori") or None
        k = T.kategori_bilgisi(category, neutral) if category else None
        stripe = k["zemin"] if k and k["seviye"] else T.renk_css("cizgi")
        if k and not neutral and k["seviye"] == 1:
            stripe = k["yazi"]
        gauge = ""
        if category:
            gauge = T.seviye_olcer(category, neutral)
            if k["seviye"] is not None:
                old = f"{'konum' if k['notr'] else 'seviye'} {k['seviye']}/6"
                new = _e(m.t("coach.gaugePosition" if k["notr"] else "coach.gaugeLevel", level=k["seviye"]))
                gauge = gauge.replace(f'aria-label="{old}" title="{old}"', f'aria-label="{new}" title="{new}"')
        unit = self.unit(norm.get("birim", ""))
        p = [f'<div class="sp-kart" style="border-left-color:{stripe}">'
             f'<div class="sp-kart-ust"><span class="sp-etiket">{_e(self.c(r["Test"]))} — {_e(self.c(r["Değişken"]))}</span>'
             f'{gauge}</div>',
             f'<div class="sp-deger">{m.localized(T._sayi_goster(r["Değer"]))}'
             f'{f"<span class=sp-birim>{_e(unit)}</span>" if unit else ""}</div>']
        sub = []
        if category:
            sub.append(f'<span class="sp-rozet" style="background:{k["zemin"]};color:{k["yazi"]}">'
                       f'{_e(self.category(str(category)))}</span>')
        if r.get("Performans persentili") is not None:
            pi = int(round(float(r["Performans persentili"])))
            pct = T.yuzde_ayrilma(pi) if m.locale == "tr" else m.percent(str(pi))   # Türkçe ek: %38'inden
            # Eski kart burada kaçırma yapmaz (kesme işareti düz yazılır); yüzde sayıdır, metin bizimdir.
            text = m.h("coach.peersHigher" if neutral else "coach.peersBetter", pct="§").replace("§", pct)
            sub.append(f'<span class="sp-pers" title="{self.x("performancePercentile")}">P{pi} · {text}</span>')
        if sub:
            p.append(f'<div class="sp-kart-alt">{"".join(sub)}</div>')
        if note:
            p.append(f'<div class="sp-not">{_e(note)}</div>')
        p.append(f'<div class="sp-ek">{_e(extra)}</div><div class="sp-kaynak">{_e(source)}</div></div>')
        return "".join(p)

    def table_no(self, text: str) -> str:
        found = re.fullmatch(r"Tablo (.+)", str(text))
        return self.m.t("coach.table", no=found[1]) if found else str(text)

    def test_results(self) -> list[str]:
        v, m, zp = self.v, self.m, self.v["zp"]
        p = [f"<h2>{self.x('s2')}</h2>"]
        if zp["hata"]:
            return [*p, f'<div class="uyari">{_e(self.note(zp["hata"]))}</div>']
        if not zp["satirlar"]:
            return [*p, f"<p>{self.x('noNormResults')}</p>"]
        cards = []
        for r in sorted(zp["satirlar"], key=lambda r: (r["Tür"] != "Performans", r["Test"], r["Değişken"])):
            zb = zp["z_sozlugu"].get((r["Test"], r["Değişken"]), {})
            label = f"{r['Test']} — {r['Değişken']}"
            note = " · ".join(self.note(n) for a, n in v["sinirlar"] if a == label) or self.note(r["Not"])
            if zb.get("yas") is not None and int(zb["yas"]) != int(r["Norm yaşı"]):
                note = (note + " · " if note else "") + m.t("coach.testAge", age=int(zb["yas"]))
            cards.append(self.card(r, zb, note))
        p.append(self.E.T.kart_izgarasi_html(cards))
        p.append(f'<p class="kucuk">{self.x("zNote")}</p>')
        for name, bz in v["bilesikler"].items():
            if bz["deger"] is None:
                p.append(f"<p>{m.h('coach.compositeMissing', name=self.c(name), tests=self.names(bz['eksik']))}</p>")
            else:
                count = f" ({_e(m.t('coach.testCount', count=bz['bilesen_sayisi']))})" if bz["dislanan"] else ""
                p.append(f"<p><b>{_e(self.c(name))}{count}:</b> {self.dotted(bz['deger'], 2, True)}. "
                         f"<span class=kucuk>{self.composite_about(name)}</span></p>")
        return p

    def composite_about(self, name: str) -> str:
        text = self.E.A.BILESIK_Z[name]["aciklama"]
        key = _reverse("coach.compositeAbout").get(text)
        return self.x(f"compositeAbout.{key}") if key else _e(text)

    # ── 3 ──
    def limits(self) -> list[str]:
        p = [f"<h2>{self.x('s3')}</h2>"]
        if not self.v["sinirlar"]:
            return [*p, f"<p>{self.x('noLimits')}</p>"]
        rows = "".join(f"<tr><td>{_e(self.limit_label(a))}</td><td>{_e(self.note(n))}</td></tr>"
                       for a, n in self.v["sinirlar"])
        return [*p, f"<table><tr><th>{self.x('colMeasurement')}</th><th>{self.x('colStatus')}</th></tr>{rows}</table>"]

    # ── 4 ──
    def radar_svg(self, axes, layers) -> str:
        svg = self.E.A.radar_svg(axes, layers)
        return (svg.replace('aria-label="Z profili radarı"', f'aria-label="{self.x("radarLabel")}"', 1)
                   .replace(">0 = akran ort.<", f">{self.x('radarZero')}<", 1))

    def radar(self) -> list[str]:
        v, A, m, zp, esl = self.v, self.E.A, self.m, self.v["zp"], self.v["esl"]
        main = A._RAPOR_RENK["ana"]
        p = [f"<h2>{self.x('s4')}</h2>"]
        perf = [r for r in zp["satirlar"] if r["Tür"] == "Performans"] if not zp["hata"] else []
        if len(perf) >= 3:
            axes = [f"{self.c(r['Test']).split(' (')[0]} — {self.c(r['Değişken'])}" for r in perf]
            p.append(f'<div class="radar">{self.radar_svg(axes, [(v["sporcu"], [r["Z"] for r in perf], main, False)])}</div>')
            p.append(f'<p class="kucuk">{self.x("radarNote")}</p>')
        else:
            p.append(f"<p>{self.x('radarTooFew', count=len(perf))}</p>")
        k, groups = v["katman"], v["fiziksel_uc"]
        if k and k["uygun"]:
            p.append(f"<h3>{self.x('layerTitle', three=len(groups) == 3)}</h3>")
            layers = [(v["sporcu"], [e["z"] for e in k["eksenler"]], main, False)]
            for i, g in enumerate(groups):
                layers.append((self.group_name(g), [e["gruplar"][g]["z"] for e in k["eksenler"]],
                               A.GRUP_RENKLERI[i % 3], True))
            p.append(f'<div class="radar">{self.radar_svg([self.measure(e["ad"]) for e in k["eksenler"]], layers)}</div>')
            p.append(f"<table><tr><th>{self.x('colVariable')}</th><th>{self.x('colAthleteZ')}</th>"
                     + "".join(f"<th>{self.x('colGroupZ', group=self.group_name(g))}</th>" for g in groups) + "</tr>")
            for e in k["eksenler"]:
                p.append(f"<tr><td>{_e(self.measure(e['ad']))}</td><td class=sayi>{_e(self.raw(e['deger']))} / "
                         f"{self.dotted(e['z'], 2, True)}</td>"
                         + "".join(f"<td class=sayi>{_e(self.raw(e['gruplar'][g]['ort']))} / "
                                   f"{self.dotted(e['gruplar'][g]['z'], 2, True)}</td>" for g in groups) + "</tr>")
            removed = "; ".join(f"{self.measure(a)} ({self.note(n)})" for a, n in k["cikarilan"])
            p.append(f'</table><p class="kucuk">{self.x("layerNote")} {self.x("layerRemoved", list=removed)}</p>')
        elif k:
            p.append(f'<p class="kucuk">{self.x("layerNotDrawn", reason=self.note(k["neden"]))}</p>')
        elif esl["uygun"] and esl.get("ayirt_edilemez"):
            p.append(f'<p class="kucuk">{self.x("layerIndistinct")}</p>')
        return p

    # ── 5 ──
    def simulation(self) -> str:
        sim, m = self.E.R.ESLESTIRME_YAYILIM_SIMULASYONU, self.m
        rows = "".join(f"<tr><td>{_e(m._dec(band))}</td><td class=sayi>{m.percent(m.fixed(share, 1))}</td>"
                       f"<td class=sayi>{m.percent(m.fixed(sim['pay'][band], 1))}</td></tr>"
                       for band, share in sim["dilimler"].items() if share is not None)
        return (f"<table><tr><th>{self.x('simSpread')}</th><th>{self.x('simCorrect')}</th><th>{self.x('simShare')}</th></tr>"
                f'{rows}</table><p class="kucuk">'
                f'{m.h("coach.simNote", chance=m.fixed(sim["sans"], 1), below=m.fixed(sim["esik_alti"], 1))}</p>')

    def direction(self) -> list[str]:
        v, m, A, R = self.v, self.m, self.E.A, self.E.R
        esl, pen, puan = v["esl"], v["pen"], v["puan"]
        p = [f"<h2>{self.x('s5')}</h2>", f'<div class="iki"><div class="kutu sev"><h3>{self.x("interestTitle")}</h3>']
        if v["ilgi"]:
            p.append(f'<p class="kucuk">{self.x("surveyName")} · {_e(m.date(v["ilgi"].get("Tarih", "")))}</p><table>'
                     f"<tr><th>{self.x('colGroup')}</th><th>{self.x('colMean')}</th><th>{self.x('colLabel')}</th></tr>")
            for g in A.BRANS_GRUBU_PROFILLERI["gruplar"]:
                star = " <span class=yildiz>★</span>" if pen and g in pen["kesisim"] else ""
                mean = self.dotted(puan.get(g), 1) if puan.get(g) is not None else "—"
                p.append(f"<tr><td>{_e(self.group_name(g))}{star}</td><td class=sayi>{mean}</td>"
                         f"<td>{_e(self.interest_label(puan.get(g)))}</td></tr>")
            p.append("</table>")
            chosen = [str(v["ilgi"].get(code)) for code, _, _ in A.ILGI_TERCIHLERI
                      if R._girildi(v["ilgi"].get(code)) and v["ilgi"].get(code) != "İkisi de / fark etmez"]
            if chosen:
                keys = _reverse("coach.preference")
                text = " · ".join(m.t(f"coach.preference.{keys[c]}") if c in keys else c for c in chosen)
                p.append(f'<p class="kucuk">{self.x("preferences", list=text)}</p>')
        else:
            p.append(f"<p>{self.x('noSurvey')}</p>")
        p.append(f'</div><div class="kutu fiz"><h3>{self.x("physicalTitle")}</h3>')
        if esl["uygun"]:
            if not esl.get("ayirt_edilemez"):
                p.append("<p>" + " · ".join(f"<b>{_e(self.group_name(g))}</b>" for g in v["fiziksel_uc"]) + "</p>")
            p.append(f"<table><tr><th>{self.x('colGroup')}</th><th>{self.x('colDistance')}</th></tr>" + "".join(
                f"<tr><td>{_e(self.group_name(g))}</td><td class=sayi>{m.localized(format(float(u), '.2f'))}</td></tr>"
                for g, u in esl["siralama"]) + "</table>")
            p.append(f'<p class="kucuk">{self.x("distanceNote", count=len(esl["kullanilan"]))}</p>')
            if esl.get("yayilim") is not None:
                p.append(f"<p>{self.x('spread', value=m.fixed(esl['yayilim'], 2), limit=m.fixed(A.ESLESTIRME_AYIRT_ESIGI, 2))}</p>")
            if esl.get("ayirt_edilemez"):
                p.append(f"<p><b>{self.x('indistinct')}</b></p>")
                p.append(f'<p class="kucuk">{self.x("spreadMethod")}</p>{self.simulation()}')
        else:
            p.append(f"<p>{_e(self.note(esl['neden']))}</p>")
        p.append("</div></div>")
        if pen and pen["kesisim"]:
            p.append(f'<div class="kesisim"><span class="yildiz">★</span> '
                     f'{self.x("overlap", groups=self.groups(pen["kesisim"]))}</div>')
        p.append(f'<p class="kucuk">{self.x("directionNote")}</p>')
        return p

    def interest_label(self, value) -> str:
        label = self.E.A.ilgi_etiketi(value)
        key = _reverse("coach.interest").get(label)
        return self.m.t(f"coach.interest.{key}") if key else label

    # ── 6 ──
    def missing(self) -> list[str]:
        v, m = self.v, self.m
        known, fsc = self.E.A.BRANS_GRUBU_PROFILLERI["degiskenler"], v["fsc"]
        none = m.t("coach.none")
        rows = [(m.t("coach.matchRow"), self.join(self.measure(known[k]["ad"]) for k in fsc["eksik"]
                                                  if k in self.E.A.ESLESTIRME_DEGISKENLERI) or none)]
        rows += [(self.c(name), self.names(bz["eksik"]) or none) for name, bz in v["bilesikler"].items()]
        rows.append((m.t("coach.unmatchedRow"), self.join(self.measure(known[k]["ad"]) for k in fsc["eslesmeyen"])))
        rows.append((m.t("coach.noNormRow"), self.names(v["normsuz"]) or none))
        p = [f"<h2>{self.x('s6')}</h2>", f"<table><tr><th>{self.x('colFor')}</th><th>{self.x('colMissing')}</th></tr>"
             + "".join(f"<tr><td>{_e(a)}</td><td>{_e(b)}</td></tr>" for a, b in rows) + "</table>"]
        if v["testler"]:
            p.append(f"<table><tr><th>{self.x('colRecorded')}</th><th>{self.x('colCount')}</th><th>{self.x('colLast')}</th></tr>"
                     + "".join(f"<tr><td>{_e(self.c(t['Test']))}</td><td class=sayi>{t['Ölçüm sayısı']}</td>"
                               f"<td>{_e(m.date(t['Son ölçüm']))}</td></tr>"
                               for t in sorted(v["testler"], key=lambda t: t["Test"])) + "</table>")
        else:
            p.append(f"<p>{self.x('noTests')}</p>")
        return p

    # ── kendi gelişimi ve grup içi konum ──
    def position(self, k: dict, colors: dict) -> str:
        """Eski konum_metinleri + konum_seridi_svg; n < 20 iken yüzdelik yok, başka sporcunun adı yok."""
        m = self.m
        lines = [f"n = {k.get('n', 0)}"]
        if k.get("durum") != "tamam":
            lines.append(m.t("coach.poolTooSmall"))
        else:
            u = self.unit(k["birim"])
            sex = m.t("coach.sexInline", sex=SEX.get(k["cinsiyet"], "male"))
            lines.append(m.t("coach.pool", sex=sex, min=k["bant"][0], max=k["bant"][1],
                             variable=f"{self.c(k['test'])} — {self.c(k['degisken'])}"))
            lines.append(m.t("coach.poolValue", value=m.num(k["deger"]), mean=m.num(k["ortalama"]), unit=u,
                             side=SIDE[k["taraf"]]))
            if k["yon"] is True:
                lines.append(m.t("coach.lowerBetter"))
            elif k["yon"] is None:
                lines.append(m.t("coach.noDirection"))
            if k.get("yuzdelik") is not None:
                lines.append(m.t("coach.poolPercentile", p=k["yuzdelik"], quarter=QUARTER[k["ceyrek"]]))
        strip = self.E.A.konum_seridi_svg(k, colors).replace(
            'aria-label="Konum şeridi"', f'aria-label="{self.x("stripLabel")}"', 1)
        return (f'<p class=kucuk><b>{_e(self.c(k["test"]))} — {_e(self.c(k["degisken"]))}:</b> '
                + " · ".join(_e(s) for s in lines) + "</p>" + strip)

    def curve_hidden(self) -> set[str]:
        return set()

    def own_development(self) -> list[str]:
        v, R = self.v, self.E.R
        if not v.get("gelisim"):
            return []
        colors = self.E.T.palet("acik")["renk"]
        per_test = v.get("gelisim_test", [])
        composite = {s["test"] for s in per_test if s["tur"] == "bilesik"}
        rows = ([s for s in per_test if s["tur"] != "bilesik"]
                + [o for o in v["gelisim"] if R.kanonik_test(o["test"]) in composite])
        return [f"<h2>{self.x('devTitle')}</h2>", self.curve_note(rows),
                "".join(self.dev_card(o, colors) for o in rows if len(o["olcumler"]) >= 2)
                + self.first_table([o for o in rows if len(o["olcumler"]) == 1]),
                f"<h3>{self.x('positionTitle')}</h3>", *(self.position(k, colors) for k in v.get("konum", []))]

    # ── bütün rapor ──
    def render(self) -> str:
        v, m, A, R = self.v, self.m, self.E.A, self.E.R
        b = v["bilgi"]
        name = self.E.O.ad_bicimi(f"{b.get('Ad', '')} {b.get('Soyad', '')}".strip() or v["sporcu"])
        css = A.RAPOR_CSS if not m.rtl else rtl_css(A.RAPOR_CSS)
        dir_attr = f' dir="{m.dir}"' if m.locale != "tr" else ""
        age, height, weight = (self.raw(b.get(f, "—" if f == "Yaş" else None)) for f in PROFILE_FIELDS)
        p = [f'<!doctype html><html lang="{m.locale}"{dir_attr}><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<title>{m.h("coach.docTitle", name=name)}</title>{css}</head><body><div class="sayfa">{self.brand()}',
             f"<h1>{m.h('coach.title', name=name)}</h1>",
             f'<div class="alt">{m.h("parent.reportDate", date=m.date(v["rapor_tarihi"]))} · '
             + m.h("coach.profile", age=age, sex=self.sex(b.get("Cinsiyet", "—")),
                   sport=self.sport or b.get("Spor Dalı", "—"), height=height, weight=weight) + "</div>",
             *self.confidence(), *self.test_results(), *self.limits(), *self.radar(), *self.direction(),
             *self.missing(), *self.own_development()]
        p.append(f"<h2>{self.x('s7')}</h2><ul>")
        p += [f"<li class=kucuk>{_e(s)}</li>" for s in [*v["kaynaklar"], A.BRANS_GRUBU_PROFILLERI["kaynak"]]]
        p.append(f"</ul><h2>{self.x('s8')}</h2>")
        for key in TERMS:
            p.append(f"<p class=kucuk><b>{self.x(f'term.{key}.name')}:</b> {self.x(f'term.{key}.text')}</p>")
        p.append("</div></body></html>")
        return R._tablolari_sar("".join(p))


# Eski RAPOR_TERIMLERI sırasıyla
TERMS = ("zScore", "performancePercentile", "percentile", "p5p95", "limit", "norm", "lowerBetter", "neutral",
         "floorCeiling", "birthQuarter", "meanZ", "trust", "meanDistance", "pooledSd", "groupLayer")


def coach_report_html(v: dict, locale: str = "tr", brand_html: str | None = None,
                      translator: Translator = TURKISH, sport: str | None = None,
                      curves: bool = False) -> str:
    return CoachReport(v, locale, brand_html, translator, sport, curves).render()
