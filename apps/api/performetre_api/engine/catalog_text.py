"""
Katalog içeriğinin çevirisi: test adı, raf, değişken, protokol, görsel yazısı.

Türkçe metin hem kaynak hem KİMLİKTİR (ölçümler test ve değişken adıyla saklanır); bu yüzden hiçbir kayıt çevrilmez,
çeviri yalnız gösterirken ve dosyaya yazarken uygulanır. Anahtar, Türkçe metnin özetidir ("step.3f0a…"): katalog
editöründe bir satır değişirse yalnız o satırın çevirisi eksiğe düşer ve Türkçesi gösterilir; eski metnin çevirisi
yeni metnin altında kalamaz. Kaynakça çevrilmez (künye özgün dilinde verilir).

Yerleşik çeviriler: `packages/i18n/catalog/<dil>.json` = {bölüm: {özet: çeviri}}; `tr.json` aynı anahtarların
yerleşik Türkçesi (çevirmen ve test için; `python -m performetre_api.cli catalog-texts` yazar).
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from collections.abc import Iterable, Mapping
from functools import cache, lru_cache

from . import load

SECTIONS = ("test", "shelf", "variable", "label", "protocol", "step", "note", "battery", "visual")
# Ekranda kimlik olarak dolaşan metinler: web bunları sözlükten çevirir (`GET /catalog/labels`).
LABEL_SECTIONS = ("test", "shelf", "variable")

# Motorun hesapladığı sütunlar ve sözcük değerleri (norm.turetilmis_degerler, ktk3_toplamlari, swft_turetilmis).
DERIVED = (
    "En İyi Süre (sn)", "Hız (m/s)", "En İyi Değer (cm)", "Sıçrama Yüksekliği — En İyi (cm)",
    "Rölatif Bench Press (kg/kg)", "Rölatif Squat (kg/kg)", "Rölatif Leg Press (kg/kg)", "Pik Güç (W/kg)",
    "Ortalama Güç (W/kg)", "Yorgunluk İndeksi (%)", "VO2max Tahmini (ml/kg/min)", "VKİ (kg/m²)",
    "Toplam CAMSA Puanı (1-28)", "T-30 Hızı (m/sn)", "En İyi Kaldırma (cm)", "Toplam Süre (dk)",
    "Toplam Deri Kıvrımı (mm)", "Vücut Yağ % (Tahmini)", "Yağsız Kütle (kg)", "CMJ En İyi (cm)", "SJ En İyi (cm)",
    "DJ En İyi (cm)", "Elastik Enerji Katkısı (cm)", "Asimetri İndeksi (%)", "Güçlü Taraf", "Klinik Yorum",
    "Asimetri İndeksi N/kg (%)", "H:K Oranı Dom. (%)", "H:K Dom. Yorum", "H:K Oranı N-Dom. (%)", "H:K N-Dom. Yorum",
    "Kuadriseps Asimetri (%)", "Hamstring Asimetri (%)", "Toplam Puan (maks 78)", "Bacak Asimetrisi (%)",
    "Güçlü Bacak", "Asimetri Yorumu", "En İyi Sektirme (maks 10)", "Tavan Notu", "Net Omuz Rotasyon Skoru (cm)",
    "Bacak Uzunluğu (cm)", "Oturma Yüksekliği / Boy Oranı", "Toplam Atış (TnThrows)", "TnThrows/BM", "SWFT Index",
    "✅ Simetrik (< %10)", "⚠️ Dikkat: Takip önerilir (%10-15)", "🔴 Yüksek Risk: Müdahale gerekli (> %15)",
    "✅ Normal", "🔴 Risk: < %60", "⚠️ Takip önerilir (%10-15)", "🔴 Belirgin fark (> %15)",
    "Üst sınıra ulaştı (10/10)", "Sağ", "Sol", "Eşit", "Geçti", "Kalmadı", "SAĞ", "SOL",
    "Toplam Adım (maks 72)", "Toplam Sıçrama (2 deneme)", "Toplam Puan (2 deneme)", "Toplam Yakalama (2 deneme)",
)

_LINE = re.compile(r"^(\s*(?:(?:\d+[.)]|[-•])\s+)?)(\*\*[^*]{1,80}\*\*)?(\s*)(.*)$", re.S)
_LETTER = re.compile(r"[^\W\d_]{2}")
_SVG_TEXT = re.compile(r"<(?:text|tspan|title|desc)\b[^>]*>([^<]+)<")


def split_line(line: str) -> tuple[str, str, str, str]:
    """"1. **Not:** metin" → (önek, etiket, boşluk, gövde)."""
    m = _LINE.match(line)
    assert m
    return m[1], m[2] or "", m[3], m[4]


def _translatable(s: str) -> bool:
    return bool(_LETTER.search(s))


def _norm(s: str) -> str:
    return " ".join(s.split())


def key_of(section: str, source: str) -> str:
    return f"{section}.{hashlib.sha256(source.encode()).hexdigest()[:12]}"


def _parts() -> Iterable[tuple[str, str]]:
    """(bölüm, Türkçe metin), katalog sırasıyla."""
    from . import catalog as view

    details = [d for i in view._all_items() if (d := view.detail(i["name"]))]
    for d in details:
        yield "test", d["name"]
    for d in details:
        for s in d["shelves"]:
            yield from (("shelf", x) for x in (s["category"], s["battery"], s["branch"]) if x)
    for d in details:
        yield from (("variable", v) for v in d["variables"])
    yield from (("variable", v) for v in DERIVED)
    yield from (("variable", v) for v in load("norm").BILESIK_Z)
    for d in details:
        for field, section in (("protocol", "protocol"), ("steps", "step")):
            for line in d[field].split("\n"):
                _, label, _, body = split_line(line)
                yield "label", label
                yield section, body
        yield "note", d["visual_note"] or ""
        yield "note", d["no_visual_reason"] or ""
        yield from (("battery", v) for v in d["battery_info"].values())
    for d in details:
        yield from (("visual", v) for v in _visual_texts(d["name"]))


@cache
def _visual_texts(name: str) -> tuple[str, ...]:
    """Görselin üstündeki yazılar. Görseller koddadır, yayınla değişmez: süreç boyunca bir kez okunur."""
    from . import catalog as view

    scene = view.scene(name)
    if scene is None:
        return ()
    return tuple(html.unescape(t) for moving in (True, False) for t in _SVG_TEXT.findall(scene.svg(moving, name, "tg-svg")))


@lru_cache(maxsize=1)
def sources() -> Mapping[str, str]:
    """anahtar → Türkçe metin (yürürlükteki katalog). Aynı metin iki bölümdeyse ilk bölümdedir."""
    out: dict[str, str] = {}
    seen: set[str] = set()
    for section, raw in _parts():
        s = _norm(raw)
        if s in seen or not _translatable(s):
            continue
        seen.add(s)
        out[key_of(section, s)] = s
    return out


@cache
def _file(locale: str) -> dict[str, str]:
    from ..reports.messages import flatten, messages_root

    with open(messages_root().parent / "catalog" / f"{locale}.json", encoding="utf-8") as fh:
        return flatten(json.load(fh))


@lru_cache(maxsize=8)
def builtin(locale: str) -> Mapping[str, str]:
    """anahtar → yerleşik çeviri; yalnız yürürlükteki katalogda geçen metinler (Türkçede kaynağın kendisi)."""
    if locale == "tr":
        return sources()
    file = _file(locale)
    return {k: file[k] for k in sources() if k in file}


def write_source_file() -> tuple[str, int, dict[str, int]]:
    """Yerleşik Türkçe metinleri `tr.json`'a yazar → (dosya, metin sayısı, dil başına eksik çeviri)."""
    from ..reports.messages import DEFAULT_LOCALE, LOCALES, messages_root

    tree: dict[str, dict[str, str]] = {s: {} for s in SECTIONS}
    for key, text in sources().items():
        section, _, digest = key.partition(".")
        tree[section][digest] = text
    path = messages_root().parent / "catalog" / f"{DEFAULT_LOCALE}.json"
    path.write_text(json.dumps(tree, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    missing = {o: sum(1 for k in sources() if k not in _file(o)) for o in LOCALES if o != DEFAULT_LOCALE}
    return str(path), len(sources()), missing


class Translator:
    """Türkçe metin → bir dildeki karşılığı; çevirisi olmayan metin Türkçe kalır."""

    def __init__(self, locale: str, values: Mapping[str, str]):
        """`values`: anahtar → yürürlükteki çeviri (yerleşik + yöneticinin düzeltmesi)."""
        self.locale = locale
        self._by_source = {} if locale == "tr" else {src: values[k] for k, src in sources().items() if k in values}

    def text(self, s: str) -> str:
        return self._by_source.get(_norm(s), s) if self._by_source else s

    def opt(self, s: str | None) -> str | None:
        return None if s is None else self.text(s)

    def rich(self, s: str) -> str:
        """Çok satırlı protokol metni: satır düzeni, numara ve kalın etiketler korunur."""
        if not self._by_source:
            return s
        out = []
        for line in s.split("\n"):
            prefix, label, gap, body = split_line(line)
            out.append(prefix + (self.text(label) if label else "") + gap + self.text(body))
        return "\n".join(out)

    def labels(self) -> dict[str, str]:
        wanted = tuple(f"{s}." for s in LABEL_SECTIONS)
        return {src: v for k, src in sources().items()
                if k.startswith(wanted) and (v := self._by_source.get(src)) is not None and v != src}

    def detail(self, d: dict) -> dict:
        """Test ayrıntısı. `name` ve `variables` kimliktir, web sözlükten çevirir; burada yalnız metinler."""
        return {**d, "protocol": self.rich(d["protocol"]), "steps": self.rich(d["steps"]),
                "battery_info": {k: self.text(v) for k, v in d["battery_info"].items()},
                "visual_note": self.opt(d["visual_note"]), "no_visual_reason": self.opt(d["no_visual_reason"])}


TURKISH = Translator("tr", {})
