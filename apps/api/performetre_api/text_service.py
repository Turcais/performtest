"""
Arayüz ve rapor metinleri (Faz 4d): depodaki çeviri dosyaları + veritabanındaki düzeltmeler.

- Yerleşik metin (`packages/i18n/{messages,reports}/<dil>.json`) değişmez; düzeltme `text_overrides` satırıdır ve
  kaydedilince hemen geçerli olur. Her değişiklik `text_revisions`'a eklenir (yalnız ekleme) ve geri alınabilir.
- Kod, metnin yer tutucularına güvenir: düzeltme YERLEŞİK Türkçe kaynakla aynı yer tutucu ve etiketleri taşımalı.
  Aynı denetim okurken de yapılır; uygulama güncellenip yer tutucular değişirse eski düzeltme yok sayılır, sayfa bozulmaz.
- `catalog` alanı (test adları, protokoller; `engine/catalog_text.py`) düz metindir, ICU iletisi değildir. Türkçesi
  buradan değil katalog editöründen düzeltilir; anahtar Türkçe metne bağlıdır. Bu alanı okuyan uç `EngineRoute` olmalı.
- Durum: `reviewed` sütunu, bir insanın baktığı "kaynak + çeviri" çiftinin parmak izidir. İkisinden biri sonradan
  değişirse durum kendiliğinden "yeniden bakılmalı" olur.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Any
from xml.etree import ElementTree as ET

from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .engine import catalog_text, overlay
from .errors import ApiError, conflict, not_found
from .models import TextOverride, TextRevision
from .reports import icu
from .reports import messages as report_messages
from .reports.messages import DEFAULT_LOCALE, LOCALES

log = logging.getLogger("performetre.texts")

AREAS = ("messages", "reports", "catalog")
STATUSES = ("missing", "unreviewed", "outdated", "reviewed")
MAX_LENGTH = 2_000
_WRITE_LOCK = 0x7065_7274  # pg_advisory_xact_lock: yazanlar sırayla (revizyon numarası işlem sırasıyla aynı kalsın)

Ref = tuple[str, str, str]  # alan, anahtar, dil
Problem = dict[str, Any]


# ── Yerleşik metinler ──────────────────────────────────────────────────────


def builtin(area: str, locale: str) -> Mapping[str, str]:
    return catalog_text.builtin(locale) if area == "catalog" else _static(area, locale)


def areas(locale: str) -> tuple[str, ...]:
    """Bu dilde düzenlenebilen alanlar: katalogun Türkçesi katalog editöründedir."""
    return tuple(a for a in AREAS if locale != DEFAULT_LOCALE or a != "catalog")


@cache
def _static(area: str, locale: str) -> dict[str, str]:
    if area == "reports":
        return report_messages.catalog(locale)
    path = report_messages.messages_root().parent / "messages" / f"{locale}.json"
    with open(path, encoding="utf-8") as fh:
        return report_messages.flatten(json.load(fh))


def sections(area: str) -> list[str]:
    return list(dict.fromkeys(k.split(".", 1)[0] for k in builtin(area, DEFAULT_LOCALE)))


# ── Denetim ────────────────────────────────────────────────────────────────

_TAG = re.compile(r"</?([A-Za-z]\w*)>")
_MARKUP = re.compile(r"<[A-Za-z/!?]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]")
_SHEET_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")


@dataclass(frozen=True)
class _Shape:
    """Bir iletinin koda verdiği söz: hangi yer tutucu, hangi türde; hangi etiket kaç kez."""

    args: dict[str, frozenset[str]]                # ad → {"arg", "plural", "select"}
    options: dict[str, frozenset[str]]             # select adı → seçenekler
    plurals: tuple[tuple[str, frozenset[str]], ...]  # her plural bloğu


def _shape(message: str) -> _Shape:
    args: dict[str, set[str]] = {}
    options: dict[str, set[str]] = {}
    plurals: list[tuple[str, frozenset[str]]] = []

    def walk(nodes: Iterable[icu.Node]) -> None:
        for n in nodes:
            if isinstance(n, icu.Arg):
                args.setdefault(n.name, set()).add("arg")
            elif isinstance(n, icu.Choice):
                args.setdefault(n.name, set()).add(n.kind)
                keys = frozenset(k for k, _ in n.options)
                if n.kind == "select":
                    options.setdefault(n.name, set()).update(keys)
                else:
                    plurals.append((n.name, keys))
                for _, body in n.options:
                    walk(body)

    walk(icu.parse(message))
    return _Shape({k: frozenset(v) for k, v in args.items()}, {k: frozenset(v) for k, v in options.items()}, tuple(plurals))


@cache
def _contract(area: str, key: str) -> _Shape:
    """Yer tutucu adları Türkçe kaynaktan; tür ve seçenekler bütün yerleşik dillerin birleşiminden (ör. çoğul yalnız
    Arapçada yazılmış olabilir)."""
    args: dict[str, set[str]] = {}
    options: dict[str, set[str]] = {}
    for locale in LOCALES:
        message = builtin(area, locale).get(key)
        if message is None:
            continue
        s = _shape(message)
        for name, kinds in s.args.items():
            args.setdefault(name, set()).update(kinds)
        for name, keys in s.options.items():
            options.setdefault(name, set()).update(keys)
    return _Shape({k: frozenset(v) for k, v in args.items()}, {k: frozenset(v) for k, v in options.items()}, ())


def normalize(area: str, key: str, value: str) -> str:
    """Baştaki/sondaki boşluk yalnız yerleşik metinde de varsa korunur (ör. liste ayırıcısı ", ")."""
    if area == "catalog":
        return re.sub(r"[ \t\r\n]+", " ", value).strip()
    value = value.replace("\r\n", "\n")
    source = builtin(area, DEFAULT_LOCALE)[key]
    return value if source != source.strip() else value.strip()


def check(area: str, key: str, locale: str, value: str) -> list[Problem]:
    """Metin güvenle yayınlanabilir mi. Boş liste = sorun yok."""
    source = builtin(area, DEFAULT_LOCALE)[key]
    if not value.strip():
        return [{"code": "empty"}]
    if len(value) > MAX_LENGTH:
        return [{"code": "too_long", "count": MAX_LENGTH}]
    if _CONTROL.search(value):
        return [{"code": "control_char"}]
    if area == "catalog":
        if locale == DEFAULT_LOCALE:
            return [{"code": "catalog_source"}]
        return [] if value.count("**") == source.count("**") else [{"code": "tags", "names": ["**"]}]
    out: list[Problem] = []
    # İletideki işaretleme rapor HTML'ine olduğu gibi girer: yalnız kaynaktaki etiketler, özniteliksiz.
    if Counter(m.group(0) for m in _TAG.finditer(value)) != Counter(m.group(0) for m in _TAG.finditer(source)) \
            or not _balanced(value):
        out.append({"code": "tags", "names": sorted({m.group(0) for m in _TAG.finditer(source)})})
    if _MARKUP.search(_TAG.sub("", value)):
        out.append({"code": "markup"})
    if re.search(r"'[<>]", value):
        out.append({"code": "quote_before_tag"})  # web'de ' + < alıntı başlatır; tipografik ’ kullanılmalı
    try:
        shape = _shape(value)
    except (icu.MessageSyntaxError, IndexError, RecursionError):
        return [*out, {"code": "syntax"}]
    want = _shape(source)
    known = _contract(area, key)
    if missing := sorted(set(want.args) - set(shape.args)):
        out.append({"code": "missing_placeholder", "names": [f"{{{n}}}" for n in missing]})
    if extra := sorted(set(shape.args) - set(want.args)):
        out.append({"code": "unknown_placeholder", "names": [f"{{{n}}}" for n in extra]})
    for name, kinds in shape.args.items():
        if name in known.args and (bad := kinds - known.args[name] - {"arg"}):
            out.append({"code": "wrong_kind", "names": [f"{{{name}, {k}}}" for k in sorted(bad)]})
    for name, keys in shape.options.items():
        allowed = known.options.get(name)
        if allowed is not None and keys != allowed:
            out.append({"code": "select_options", "names": sorted(allowed)})
    required = set(icu.PLURAL_CATEGORIES[locale]) if locale in ("ru", "ar") else {"other"}
    for _, keys in shape.plurals:
        if lacking := sorted(required - keys):
            out.append({"code": "plural_forms", "names": lacking})
        if unknown := sorted(k for k in keys - {"zero", "one", "two", "few", "many", "other"} if not re.fullmatch(r"=\d+", k)):
            out.append({"code": "plural_unknown", "names": unknown})
    if area == "reports" and key.startswith("comparison.sheets.") and (len(value) > 31 or _SHEET_FORBIDDEN.search(value)):
        out.append({"code": "sheet_name"})
    return out


def _balanced(value: str) -> bool:
    stack: list[str] = []
    for m in _TAG.finditer(value):
        if not m.group(0).startswith("</"):
            stack.append(m.group(1))
        elif not stack or stack.pop() != m.group(1):
            return False
    return not stack


# Excel'de sütun ve sayfa adları birbirinden farklı olmalı.
_UNIQUE_GROUPS = ("comparison.columns.", "comparison.sheets.")


def check_unique(area: str, key: str, value: str, effective: dict[str, str]) -> list[Problem]:
    if area == "catalog":  # iki test aynı adla görünürse seçilen test ayırt edilemez
        return [{"code": "duplicate_test"}] if key.startswith("test.") and any(
            k != key and k.startswith("test.") and v.casefold() == value.casefold() for k, v in effective.items()) else []
    if area != "reports":
        return []
    for prefix in _UNIQUE_GROUPS:
        if key.startswith(prefix) and any(
                k != key and k.startswith(prefix) and v.casefold() == value.casefold() for k, v in effective.items()):
            return [{"code": "duplicate_name"}]
    return []


# ── Okuma ──────────────────────────────────────────────────────────────────


def fingerprint(source: str, value: str | None) -> str:
    return hashlib.sha256(f"{source}\0{value if value is not None else ''}".encode()).hexdigest()[:32]


def revision(db: Session) -> int:
    return db.scalar(select(func.max(TextRevision.id))) or 0


def usable_overrides(db: Session, area: str, locale: str | None = None) -> dict[str, dict[str, str]]:
    """dil → {anahtar: metin}; kodda artık olmayan ya da bu sürüme uymayan düzeltmeler atlanır."""
    stmt = select(TextOverride).where(TextOverride.area == area, TextOverride.value.is_not(None))
    if locale:
        stmt = stmt.where(TextOverride.locale == locale)
    out: dict[str, dict[str, str]] = {}
    for row in db.scalars(stmt):
        if _usable(row):
            out.setdefault(row.locale, {})[row.key] = row.value
    return out


def _usable(row: TextOverride) -> bool:
    if row.key not in builtin(row.area, DEFAULT_LOCALE) or row.locale not in LOCALES:
        return False
    return row.value is not None and not check(row.area, row.key, row.locale, row.value)


class Book:
    """Bir alanın bir dildeki (ve Türkçe kaynağın) yürürlükteki metinleri."""

    def __init__(self, db: Session, area: str, locale: str):
        self.area, self.locale = area, locale
        rows = list(db.scalars(select(TextOverride).where(TextOverride.area == area,
                                                          TextOverride.locale.in_({locale, DEFAULT_LOCALE}))))
        self.rows = {r.key: r for r in rows if r.locale == locale}
        self.builtin = builtin(area, locale)
        self.overrides = {k: r.value for k, r in self.rows.items() if _usable(r)}
        self.values: dict[str, str] = {**self.builtin, **self.overrides}
        self.source = self.values if locale == DEFAULT_LOCALE else {
            **builtin(area, DEFAULT_LOCALE),
            **{r.key: r.value for r in rows if r.locale == DEFAULT_LOCALE and _usable(r)}}

    def print_of(self, key: str) -> str:
        return fingerprint(self.source[key], self.values.get(key))

    def status(self, key: str) -> str:
        if self.locale == DEFAULT_LOCALE:
            return "source"
        if key not in self.values:
            return "missing"
        row = self.rows.get(key)
        if row is None or row.reviewed is None:
            return "unreviewed"
        return "reviewed" if row.reviewed == self.print_of(key) else "outdated"

    def item(self, key: str) -> dict[str, Any]:
        row = self.rows.get(key)
        return {"area": self.area, "key": key, "source": self.source[key], "value": self.values.get(key),
                "builtin": self.builtin.get(key), "edited": key in self.overrides, "status": self.status(key),
                # Uygulama güncellendi ve düzeltme artık uymuyor: yerleşik metin gösteriliyor.
                "ignored": row.value if row and row.value is not None and key not in self.overrides else None,
                "fingerprint": self.print_of(key)}


def require_key(area: str, key: str) -> None:
    if key not in builtin(area, DEFAULT_LOCALE):
        raise not_found("texts.not_found")


# ── Yazma ──────────────────────────────────────────────────────────────────


def lock(db: Session) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": _WRITE_LOCK})


def _stage(book: Book, key: str, value: str | None, reviewed: bool, action: str, user_id: uuid.UUID,
           ) -> tuple[dict | None, dict] | None:
    """(yeni satır ya da None = satır silinir, geçmiş kaydı); hiçbir şey değişmiyorsa None. Kitabı da günceller."""
    old = book.values.get(key)
    old_row = book.rows.get(key)
    if value == book.builtin.get(key):
        value = None  # yerleşik metnin aynısı: düzeltme değil
    book.overrides.pop(key, None)
    if value is None:
        book.values.pop(key, None)
        if key in book.builtin:
            book.values[key] = book.builtin[key]
    else:
        book.overrides[key] = book.values[key] = value
    mark = book.print_of(key) if reviewed and book.locale != DEFAULT_LOCALE and key in book.values else None
    before = (old_row.value, old_row.reviewed) if old_row else (None, None)
    if before == (value, mark):
        return None
    new = book.values.get(key)
    history = {"area": book.area, "key": key, "locale": book.locale, "action": "review" if new == old else action,
               "old_value": old, "new_value": new, "reviewed": mark is not None, "changed_by": user_id}
    if value is None and mark is None:
        return None, history
    return {"area": book.area, "key": key, "locale": book.locale, "value": value, "reviewed": mark,
            "updated_by": user_id}, history


def _write(db: Session, staged: list[tuple[dict | None, dict]]) -> None:
    gone = [h for row, h in staged if row is None]
    rows = [row for row, _ in staged if row is not None]
    for h in gone:
        db.execute(delete(TextOverride).where(TextOverride.area == h["area"], TextOverride.key == h["key"],
                                              TextOverride.locale == h["locale"]))
    if rows:
        stmt = pg_insert(TextOverride)
        db.execute(stmt.on_conflict_do_update(
            index_elements=["area", "key", "locale"],
            set_={"value": stmt.excluded.value, "reviewed": stmt.excluded.reviewed,
                  "updated_by": stmt.excluded.updated_by, "updated_at": func.now()}), rows)
    if staged:
        db.execute(insert(TextRevision), [h for _, h in staged])
    db.expire_all()


def save(db: Session, area: str, key: str, locale: str, value: str | None, reviewed: bool, seen: str,
         user_id: uuid.UUID) -> bool:
    """Tek metin. `value` None: yerleşik metne dönüş. `seen`: ekranda görülen kaynak + çevirinin parmak izi."""
    require_key(area, key)
    lock(db)
    book = Book(db, area, locale)
    if book.print_of(key) != seen:
        raise conflict("texts.conflict")
    if value is not None:
        value = normalize(area, key, value)
        if value != book.builtin.get(key):
            problems = check(area, key, locale, value) or check_unique(area, key, value, book.values)
            if problems:
                raise ApiError(422, "texts.invalid", "Invalid text", {"problems": problems})
    staged = _stage(book, key, value, reviewed, "revert" if value is None else "edit", user_id)
    if staged:
        _write(db, [staged])
    return staged is not None


def mark_reviewed(db: Session, area: str, locale: str, seen: dict[str, str], user_id: uuid.UUID) -> tuple[int, int]:
    """Görülen metinleri değiştirmeden onaylar → (onaylanan, bu arada değiştiği için atlanan)."""
    lock(db)
    book = Book(db, area, locale)
    staged, skipped = [], 0
    for key, mark in seen.items():
        require_key(area, key)
        if key not in book.values or book.print_of(key) != mark:
            skipped += 1
        elif s := _stage(book, key, book.values[key], True, "review", user_id):
            staged.append(s)
    _write(db, staged)
    return len(staged), skipped


# ── Dosya: dışa / içe aktarma ──────────────────────────────────────────────

_XLIFF = "urn:oasis:names:tc:xliff:document:1.2"
_TARGET_STATE = {"missing": "needs-translation", "unreviewed": "needs-review-translation",
                 "outdated": "needs-review-translation", "reviewed": "final"}
JSON_FORMAT = "performetre-texts"


def _selected(book: Book, only_open: bool) -> list[str]:
    return [k for k in book.source if not only_open or book.status(k) not in ("reviewed", "source")]


def export_xliff(books: list[Book], only_open: bool) -> bytes:
    # Ad alanı elle: ET.register_namespace süreç genelidir ve katalog görsellerinin (SVG) çıktısını bozardı.
    root = ET.Element("xliff", {"xmlns": _XLIFF, "version": "1.2"})
    for book in books:
        file = ET.SubElement(root, "file", {
            "original": book.area, "datatype": "plaintext", "source-language": DEFAULT_LOCALE,
            "target-language": book.locale})
        body = ET.SubElement(file, "body")
        for key in _selected(book, only_open):
            unit = ET.SubElement(body, "trans-unit", {
                "id": key, "resname": key, "{http://www.w3.org/XML/1998/namespace}space": "preserve"})
            ET.SubElement(unit, "source").text = book.source[key]
            target = ET.SubElement(unit, "target", state=_TARGET_STATE[book.status(key)])
            target.text = book.values.get(key, "")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def export_json(books: list[Book], only_open: bool) -> bytes:
    data: dict[str, Any] = {"format": JSON_FORMAT, "locale": books[0].locale}
    for book in books:
        data[book.area] = {k: {"source": book.source[k], "text": book.values.get(k, "")}
                           for k in _selected(book, only_open)}
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


@dataclass
class Unit:
    area: str
    key: str
    source: str | None
    text: str
    approved: bool = False
    inline: bool = False


def _bad_file(reason: str) -> ApiError:
    return ApiError(422, "texts.unreadable", reason)


def parse_file(data: bytes) -> tuple[str, list[Unit]]:
    """(dil, metinler). XML'de DOCTYPE kabul edilmez (dış varlık ve varlık genişletme saldırıları)."""
    head = data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1]
    locale, units = _parse_json(data) if head == b"{" else _parse_xliff(data)
    if locale not in LOCALES:
        raise _bad_file("unknown locale")
    if len(units) > 10_000:
        raise _bad_file("too many units")
    return locale, units


def _parse_json(data: bytes) -> tuple[str, list[Unit]]:
    try:
        tree = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as e:
        raise _bad_file("bad json") from e
    if not isinstance(tree, dict) or tree.get("format") != JSON_FORMAT or not isinstance(tree.get("locale"), str):
        raise _bad_file("not a performetre-texts file")
    units = []
    for area in AREAS:
        entries = tree.get(area, {})
        if not isinstance(entries, dict):
            raise _bad_file("bad area")
        for key, entry in entries.items():
            if not isinstance(entry, dict) or not isinstance(entry.get("text"), str) \
                    or not isinstance(entry.get("source", ""), str):
                raise _bad_file("bad entry")
            units.append(Unit(area, key, entry.get("source"), entry["text"]))
    return tree["locale"], units


def _parse_xliff(data: bytes) -> tuple[str, list[Unit]]:
    if b"\0" in data:  # UTF-16/32: DOCTYPE denetimini atlatmasın
        raise _bad_file("not utf-8")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise _bad_file("doctype not allowed")
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError, LookupError) as e:
        raise _bad_file("bad xml") from e
    if root.tag != f"{{{_XLIFF}}}xliff":
        raise _bad_file("not xliff 1.2")
    ns = {"x": _XLIFF}
    units, locales = [], set()
    for file in root.findall("x:file", ns):
        area = file.get("original", "")
        if area not in AREAS:
            raise _bad_file("unknown file/@original")
        locales.add((file.get("target-language") or "").split("-")[0].lower())
        for unit in file.iterfind(".//x:trans-unit", ns):
            source, target = unit.find("x:source", ns), unit.find("x:target", ns)
            if target is None:
                continue
            units.append(Unit(area, unit.get("id", ""), None if source is None else "".join(source.itertext()),
                              "".join(target.itertext()), approved=target.get("state") in ("final", "signed-off"),
                              inline=len(target) > 0))
    if len(locales) != 1:
        raise _bad_file("one target language expected")
    return locales.pop(), units


def import_units(db: Session, locale: str, units: list[Unit], reviewed: bool, user_id: uuid.UUID,
                 apply: bool) -> dict[str, Any]:
    """Önizleme ya da uygulama (aynı hesap). Sorunlu metin alınmaz, ötekiler alınır. Kaynağı bu arada değişmiş çeviri
    alınır ama gözden geçirilmiş sayılmaz. Çağıran kilidi almış olmalı."""
    books = {area: Book(db, area, locale) for area in AREAS}
    changes, problems, staged = [], [], []
    unchanged = unknown = stale = 0
    seen: set[tuple[str, str]] = set()
    for u in units:
        book = books[u.area]
        if u.key not in book.source or (u.area, u.key) in seen:
            unknown += 1
            continue
        seen.add((u.area, u.key))
        if not u.text.strip():
            continue  # çevrilmemiş satır
        value, old = normalize(u.area, u.key, u.text), book.values.get(u.key)
        moved = u.source is not None and normalize(u.area, u.key, u.source) != book.source[u.key] \
            and locale != DEFAULT_LOCALE
        found = [{"code": "inline"}] if u.inline else [] if value == book.builtin.get(u.key) else (
            check(u.area, u.key, locale, value) or check_unique(u.area, u.key, value, book.values))
        if found:
            problems += [{"area": u.area, "key": u.key, **p} for p in found]
            continue
        approve = (reviewed or u.approved) and not moved
        if value == old and not approve:
            unchanged += 1
            continue
        was_reviewed = book.status(u.key) == "reviewed"
        s = _stage(book, u.key, value, approve, "import", user_id)
        if s is None or (value == old and was_reviewed):
            unchanged += 1
            continue
        staged.append(s)
        if value != old:
            stale += moved
            changes.append({"area": u.area, "key": u.key, "old": old, "new": value, "source_changed": moved})
    if apply:
        _write(db, staged)
    return {"locale": locale, "changes": changes, "reviewed": sum(1 for _, h in staged if h["reviewed"]),
            "unchanged": unchanged, "unknown": unknown, "source_changed": stale, "problems": problems}


# ── Katalog çevirisi ───────────────────────────────────────────────────────

_translators: dict[str, tuple[tuple[int, str], catalog_text.Translator]] = {}


def catalog_translator(db: Session, locale: str) -> catalog_text.Translator:
    """Yerleşik çeviri + düzeltmeler. Yalnız `EngineRoute` içinden (katalog içeriği hesap boyunca sabit)."""
    if locale == DEFAULT_LOCALE:
        return catalog_text.TURKISH
    stamp = (revision(db), overlay.version_label())
    cached = _translators.get(locale)
    if cached is None or cached[0] != stamp:
        values = {**builtin("catalog", locale), **usable_overrides(db, "catalog", locale).get(locale, {})}
        cached = _translators[locale] = (stamp, catalog_text.Translator(locale, values))
    return cached[1]


# ── Rapor metinleri: süreç içindeki görünüm ────────────────────────────────

_applied = 0


def interface_text(db: Session, locale: str, key: str) -> str | None:
    """Arayüz metni (düzeltme uygulanmış): raporda da kullanılan seçenek adları için (ör. branş)."""
    return usable_overrides(db, "messages", locale).get(locale, {}).get(key) or builtin("messages", locale).get(key)


def ensure_reports_current(db: Session) -> None:
    """Rapor üreten uçlardan önce: son düzeltmeler bu süreçte değilse yükler. Sözlük tek atamayla değişir; başlamış
    rapor eski sözlüğüyle biter."""
    global _applied
    latest = revision(db)
    if latest != _applied:
        report_messages.set_overrides(usable_overrides(db, "reports"))
        _applied = latest


def reset() -> None:
    """Testler: her test boş veritabanıyla başlar."""
    global _applied
    report_messages.set_overrides({})
    _translators.clear()
    _applied = 0
