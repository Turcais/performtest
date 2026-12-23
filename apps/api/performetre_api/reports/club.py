"""
Kulüp raporu — 7 dilde (Faz 4f).

Sayım ve dağılım eski `olcut.kulup_raporu` işlevlerinden gelir; burada yalnız metin, sayı ve tarih rapor dilinde
yazılır. Türkçe çıktı eski raporla bayt bayt aynıdır (tests/test_reports.py). Sporcu adı yalnız istenirse ekte;
değer ve sıra hiç yok.
"""
from __future__ import annotations

import re
from datetime import date

from ..engine import load
from ..engine.catalog_text import TURKISH, Translator
from .parent import ParentReport, _e, rtl_css

SEX = {"Erkek": "male", "Kadın": "female"}
VERDICT = {"daha iyi": "better", "daha kötü": "worse", "arttı": "increased", "azaldı": "decreased", "değişmedi": "same"}
EFFECT = {"ihmal edilebilir": "negligible", "küçük": "small", "orta": "medium", "büyük": "large"}


class ClubReport(ParentReport):
    def __init__(self, club: dict, athletes, results, locale: str, brand_html: str | None = None,
                 translator: Translator = TURKISH, roster: bool = False, today: date | None = None):
        super().__init__({}, locale, brand_html, translator)
        self.K = load("kulup_raporu")
        self.club, self.athletes, self.results_table = club, athletes, results
        self.roster, self.today = roster, today or date.today()

    def x(self, key: str, **a) -> str:
        return self.m.t(f"club.{key}", **a)

    def table(self, headers: list[str], rows) -> str:
        return self.K._tablo([self.x(h) for h in headers], rows)

    def date_range(self, text: str) -> str:
        return "–".join(self.m.date(d) for d in str(text).split("–"))

    def number_text(self, text: str) -> str:
        """Motorun virgüllü yazdığı sayı ("-0,27", "p = 0,020") → rapor dilinin ayırıcısı."""
        return self.m._dec(re.sub(r"(\d),(\d)", r"\1.\2", text))

    def directions(self, text: str) -> str:
        """"✓ daha iyi 6 · ▲ arttı 2" """
        out = []
        for part in text.split(" · "):
            sign, _, rest = part.partition(" ")
            word, _, count = rest.rpartition(" ")
            out.append(f"{sign} {self.m.t(f'comparison.verdict.{VERDICT[word]}')} {count}")
        return " · ".join(out)

    def mean_diff(self, text: str) -> str:
        number, _, unit = text.partition(" ")
        return f"{self.number_text(number)} {self.unit(unit)}".strip()

    def statistic(self, text: str) -> str:
        if text == self.K.KULUP_RAPOR_VUCUT:
            return self.x("bodyMeasure")
        if m := re.fullmatch(r"(p .+, r = .+) \((.+)\)", text):
            return f"{self.number_text(m[1])} ({self.m.t(f'comparison.effect.{EFFECT[m[2]]}')})"
        m = re.fullmatch(r"değişen sporcu (\d+) < (\d+): .+", text)
        if m is None:
            raise ValueError(f"beklenmeyen istatistik metni: {text}")
        return self.x("tooFewChanged", k=m[1], min=m[2])

    def render(self) -> str:
        K, m, A = self.K, self.m, self.E.A
        name, df = self.club.get("ad", ""), self.results_table
        names = K._sporcu_adlari(self.athletes)
        css = A.RAPOR_CSS if not m.rtl else rtl_css(A.RAPOR_CSS)
        dir_attr = f' dir="{m.dir}"' if m.locale != "tr" else ""
        about = [m.t("parent.reportDate", date=m.date(self.today.strftime("%d.%m.%Y"))),
                 self.x("registered", count=len(names))]
        if self.club.get("sehir"):
            about.append(str(self.club["sehir"]))
        p = [f'<!doctype html><html lang="{m.locale}"{dir_attr}><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<title>{m.h("club.docTitle", name=name)}</title>{css}</head><body><div class="sayfa">{self.brand()}',
             f"<h1>{m.h('club.title', name=name)}</h1>",
             f'<div class="alt">{" · ".join(_e(s) for s in about)}</div>', f"<p>{_e(self.x('intro'))}</p>"]

        def heading(key: str) -> None:
            p.append(f"<h2>{_e(self.x(key))}</h2>")

        def para(key: str, css_class: str = "", **a) -> None:
            p.append(f'<p{f" class={chr(34)}{css_class}{chr(34)}" if css_class else ""}>{_e(self.x(key, **a))}</p>')

        heading("athletesTitle")
        rows, total = K.yas_cinsiyet_dagilimi(self.athletes, self.today)
        if rows:
            band = {"Bilinmiyor": self.x("ageUnknown")}
            p.append(self.table(["colBand", "colFemale", "colMale", "colUnspecified", "colTotal"],
                                [(band.get(r[0], r[0]), *r[1:]) for r in rows] + [(self.x("colTotal"), *total[1:])]))
        else:
            para("noAthletes")

        heading("sessionsTitle")
        sessions = K.oturum_ozeti(df)
        if sessions:
            p.append(self.table(["colSession", "colDate", "colAthletes"],
                                [(o[0], self.date_range(o[1]), o[2]) for o in sessions]))
        else:
            para("noSessions")

        heading("testsTitle")
        places = K.test_konum_dagilimi(df)
        if places:
            p.append(self.table(["colTest", "colMeasured", "colBelow", "colWithin", "colAbove", "colNoPosition"],
                                [(self.c(t), d["n"], d["altinda"], d["icinde"], d["ustunde"],
                                  d["konumsuz"] if d["normlu"] else self.x("noNorm", count=d["konumsuz"]))
                                 for t, d in sorted(places.items())]))
            para("positionNote", "kucuk")
        else:
            para("noResults")

        heading("changeTitle")
        pair, change, multi = K.oturumlar_arasi_ozeti(df, sessions)
        if pair and change:
            first, last = pair
            p.append(f"<p>{_e(first[0])} ({_e(self.date_range(first[1]))}) → "
                     f"{_e(last[0])} ({_e(self.date_range(last[1]))})</p>")
            p.append(self.table(["colTest", "colVariable", "colN", "colDirection", "colMeanDiff", "colStatistic"],
                                [(self.c(t), self.c(label), n, self.directions(way), self.mean_diff(diff),
                                  self.statistic(stat)) for t, label, n, way, diff, stat in change]))
            if multi:
                para("multiComponent", "kucuk", list=self.join(self.c(t) for t in multi[:3]))
            para("changeNote", "kucuk")
        else:
            para("noChange")

        if self.roster and names:
            p.append(self.roster_table(names, sessions))
        p.append("</div></body></html>")
        return "".join(p)

    def roster_table(self, names: list[str], sessions) -> str:
        """Ek: yalnız ad, yaş, cinsiyet ve ölçüldüğü oturumlar."""
        K, df = self.K, self.results_table
        info = K.sporcu_ozellikleri(names, self.athletes)
        measured: dict[str, list[str]] = {}
        if df is not None and not df.empty and "Oturum" in df.columns:
            for athlete, g in df.groupby("Sporcu"):
                ids = set(g["Oturum"].astype(str))
                measured[athlete] = [o[0] for o in sessions if o[4] in ids]
        rows = []
        for s in names:
            age, sex = K.bugunku_yas(info[s], self.today), info[s]["cinsiyet"]
            rows.append((K.ad_bicimi(s), "" if age is None else int(age),
                         self.m.t(f"comparison.sex.{SEX[sex]}") if sex in SEX else sex,
                         ", ".join(measured.get(s, [])) or "—"))
        return (f'<h2>{_e(self.x("rosterTitle"))}</h2><p class="kucuk">{_e(self.x("rosterNote"))}</p>'
                + self.table(["colName", "colAge", "colSex", "colSessionsMeasured"], rows))


def club_report_html(club: dict, athletes, results, locale: str = "tr", brand_html: str | None = None,
                     translator: Translator = TURKISH, roster: bool = False, today: date | None = None) -> str:
    return ClubReport(club, athletes, results, locale, brand_html, translator, roster, today).render()
