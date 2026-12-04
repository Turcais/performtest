"""
Toplu içe aktarma için tablo okuma (.xlsx, .csv) — güvenli sınırlarla.

Dosya kullanıcıdan gelir, güvenilmez:
- Boyut ≤ 2 MB; satır ≤ 2000, sütun ≤ 60, hücre ≤ 200 karakter.
- .xlsx bir zip'tir: açmadan önce zip içindeki toplam açılmış boyut (≤ 40 MB) ve sıkıştırma oranı denetlenir
  (zip bombası). openpyxl salt okunur kipte, formül değil kayıtlı değer okunur; makro çalıştırılmaz.
- .csv: UTF-8 (BOM'lu ya da değil), olmazsa Windows-1254 (Türkçe Excel), ayraç ; , ya da sekme.
Sonuç: başlıklar ve metin hücreleri (tarih hücresi ISO metni). Yorumlama (sayı, tarih, cinsiyet) eşleme adımında.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, datetime

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
MAX_COLS = 60
MAX_CELL = 200
MAX_UNZIPPED = 40 * 1024 * 1024
MAX_RATIO = 120


class TableError(ValueError):
    """code: import.too_large / import.unsupported / import.unreadable / import.too_many_rows / import.empty"""

    def __init__(self, code: str, **details: object) -> None:
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass
class Table:
    columns: list[str]
    rows: list[list[str]]


def _cell(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(timespec="minutes")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    s = str(v).strip()
    return s[:MAX_CELL]


def _finish(raw: list[list[str]]) -> Table:
    raw = [r for r in raw if any(c.strip() for c in r)]
    if not raw:
        raise TableError("import.empty")
    header = raw[0]
    width = max(len(r) for r in raw)
    if width > MAX_COLS:
        raise TableError("import.too_many_columns", limit=MAX_COLS)
    header = header + [""] * (width - len(header))
    columns, seen = [], {}
    for i, h in enumerate(header):
        name = h.strip() or f"#{i + 1}"
        n = seen.get(name, 0) + 1
        seen[name] = n
        columns.append(name if n == 1 else f"{name} ({n})")
    rows = [r + [""] * (width - len(r)) for r in raw[1:]]
    if len(rows) > MAX_ROWS:
        raise TableError("import.too_many_rows", limit=MAX_ROWS)
    if not rows:
        raise TableError("import.empty")
    return Table(columns=columns, rows=rows)


def _read_xlsx(data: bytes) -> Table:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        total = 0
        for info in zf.infolist():
            total += info.file_size
            if info.compress_size and info.file_size / max(info.compress_size, 1) > MAX_RATIO and info.file_size > 1 << 20:
                raise TableError("import.unreadable")
        if total > MAX_UNZIPPED:
            raise TableError("import.unreadable")
        if any(n.startswith("xl/vbaProject") for n in zf.namelist()):
            raise TableError("import.unsupported")
    except zipfile.BadZipFile as e:
        raise TableError("import.unreadable") from e
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # bozuk ya da xlsx olmayan dosya
        raise TableError("import.unreadable") from e
    try:
        ws = wb.worksheets[0]
        raw: list[list[str]] = []
        for row in ws.iter_rows(values_only=True):
            if len(raw) > MAX_ROWS + 1:
                raise TableError("import.too_many_rows", limit=MAX_ROWS)
            cells = [_cell(v) for v in row[: MAX_COLS + 1]]
            while cells and cells[-1] == "":
                cells.pop()
            raw.append(cells)
    finally:
        wb.close()
    return _finish(raw)


def _read_csv(data: bytes) -> Table:
    for enc in ("utf-8-sig", "cp1254"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1254 her baytı çözer
        raise TableError("import.unreadable")
    sample = text[:4096]
    delim = max((";", ",", "\t"), key=lambda d: sample.count(d))
    raw = []
    for row in csv.reader(io.StringIO(text), delimiter=delim):
        if len(raw) > MAX_ROWS + 1:
            raise TableError("import.too_many_rows", limit=MAX_ROWS)
        raw.append([c.strip()[:MAX_CELL] for c in row[: MAX_COLS + 1]])
    return _finish(raw)


def read_table(filename: str, data: bytes) -> Table:
    if len(data) > MAX_BYTES:
        raise TableError("import.too_large", limit=MAX_BYTES)
    name = filename.lower()
    if name.endswith(".xlsx") or data[:4] == b"PK\x03\x04":
        return _read_xlsx(data)
    if name.endswith((".csv", ".txt")):
        return _read_csv(data)
    raise TableError("import.unsupported")


# ── Sütun eşleme önerisi ────────────────────────────────────────────────────

FIELDS = ("full_name", "first_name", "last_name", "sex", "birth_date", "age", "height_cm", "weight_kg", "sport",
          "level", "group_name", "weekly_training")

# Başlık eş anlamlıları (7 dil + eski Ölçüt sütunları). Karşılaştırma aksansız ve küçük harfle.
_SYNONYMS = {
    "full_name": ["ad soyad", "adi soyadi", "isim soyisim", "sporcu", "full name", "name surname", "nom complet",
                  "nombre completo", "vollstandiger name", "фио", "полное имя", "الاسم الكامل"],
    "first_name": ["ad", "adi", "isim", "first name", "given name", "name", "vorname", "prenom", "nombre", "имя",
                   "الاسم", "الاسم الأول"],
    "last_name": ["soyad", "soyadi", "soyisim", "last name", "surname", "family name", "nachname", "nom",
                  "apellido", "apellidos", "фамилия", "اسم العائلة", "الكنية"],
    "sex": ["cinsiyet", "sex", "gender", "geschlecht", "sexe", "genre", "sexo", "genero", "пол", "الجنس"],
    "birth_date": ["dogum tarihi", "d tarihi", "birth date", "date of birth", "dob", "birthday", "geburtsdatum",
                   "date de naissance", "fecha de nacimiento", "дата рождения", "تاريخ الميلاد"],
    "age": ["yas", "age", "alter", "edad", "возраст", "العمر"],
    "height_cm": ["boy", "boy cm", "boy (cm)", "height", "height cm", "grosse", "korpergrosse", "taille", "altura",
                  "estatura", "рост", "الطول"],
    "weight_kg": ["kilo", "kilo kg", "kilo (kg)", "agirlik", "vucut agirligi", "weight", "weight kg", "body mass",
                  "gewicht", "poids", "peso", "вес", "масса", "الوزن"],
    "sport": ["spor dali", "brans", "sport", "sportart", "deporte", "вид спорта", "الرياضة"],
    "level": ["derece", "seviye", "level", "niveau", "nivel", "уровень", "المستوى"],
    "group_name": ["grup", "grup sinif", "grup/sinif", "sinif", "takim", "group", "class", "team", "gruppe",
                   "klasse", "groupe", "classe", "grupo", "clase", "группа", "класс", "المجموعة", "الفصل"],
    "weekly_training": ["haftalik antrenman", "antrenman", "weekly training", "training", "training hours",
                        "trainingsumfang", "entrainement", "entrenamiento", "тренировки", "التدريب"],
}


def fold(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^\w/()]+", " ", s).strip()


_FOLDED = {f: {fold(x) for x in xs} for f, xs in _SYNONYMS.items()}


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    """Alan → sütun. Tam eş anlamlı eşleşme; ad soyad tek sütundaysa ayrı ad/soyad önerilmez."""
    out: dict[str, str | None] = {f: None for f in FIELDS}
    used: set[str] = set()
    for f in FIELDS:
        for c in columns:
            if c not in used and fold(re.sub(r"\(\d+\)$", "", c)) in _FOLDED[f]:
                out[f] = c
                used.add(c)
                break
    if out["first_name"] and out["last_name"]:
        out["full_name"] = None
    elif out["full_name"]:
        out["first_name"] = out["last_name"] = None
    return out
