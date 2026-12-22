"""
Katalog ve norm editörü (Faz 4c): taslak → denetim → sürüm. Yalnız sistem yöneticisi.

Buradaki her şey taslağın ve yayınlanmış sürümün FARK sözlükleri üzerinde saf hesaptır; çalışan motora
dokunulmaz (onu `engine/overlay.py` uygular). Kurallar:
- Yerleşik testin adı ve yerleşik değişkenleri değişmez, test silinmez; yalnız kapatılır. Eski ölçümler ada bağlıdır.
- Ölçümü ya da açık taslağı olan eklenmiş test ve değişkeni kaldırılamaz (kapatılır).
- Norm: kaynak zorunlu; iki cinsiyet zorunlu (motor eksik cinsiyette erkek normuna düşer — sessiz hata olurdu);
  persentiller artan sırada; yalnız motorun tanıdığı persentil kümeleri.
"""
from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .engine import load, overlay
from .engine.catalog import QUALITY_CODES
from .engine.overlay import SEP, SEX, SEX_BACK, Content, Payload, norm_key
from .errors import ApiError, conflict, not_found
from .models import CatalogDraft, CatalogRelease, SessionDraft, TestResult
from .tabular import Table, fold

FIVE = {"P5", "P25", "P50", "P75", "P95"}
FOUR = {"P20", "P40", "P60", "P80"}
MIN_AGE, MAX_AGE = 3, 100
Problem = dict[str, Any]


# ── Taslak ve sürüm satırları ──────────────────────────────────────────────


def live_release(db: Session) -> CatalogRelease | None:
    return db.scalar(select(CatalogRelease).order_by(CatalogRelease.id.desc()).limit(1))


def live_payload(db: Session) -> Payload:
    r = live_release(db)
    return _normal(r.payload if r else overlay.EMPTY)


def _normal(p: Payload) -> Payload:
    return {"tests": dict(p.get("tests") or {}), "norms": dict(p.get("norms") or {})}


def get_draft(db: Session, lock: bool = False) -> CatalogDraft:
    """Tek satır; yoksa yayındaki içerikle oluşur (eşzamanlı iki istek tek satır üretir)."""
    stmt = select(CatalogDraft).where(CatalogDraft.id == 1)
    if lock:
        stmt = stmt.with_for_update()
    draft = db.scalar(stmt)
    if draft is None:
        db.execute(insert(CatalogDraft).values(id=1, payload=live_payload(db)).on_conflict_do_nothing())
        draft = db.scalars(stmt).one()
    return draft


def locked_draft(db: Session, version: int) -> CatalogDraft:
    draft = get_draft(db, lock=True)
    if draft.version != version:
        raise conflict("catalog_admin.draft_conflict", {"version": draft.version})
    return draft


def save_draft(draft: CatalogDraft, payload: Payload, user_id: Any) -> None:
    draft.payload = payload
    draft.version += 1
    draft.updated_by = user_id


# ── Kullanım: ölçümler ve açık taslaklar ───────────────────────────────────


def usage(db: Session, test: str) -> dict[str, Any]:
    results, athletes = db.execute(
        select(func.count(), func.count(func.distinct(TestResult.athlete_id))).where(TestResult.test_name == test)).one()
    drafts = db.scalar(select(func.count()).select_from(SessionDraft).where(
        SessionDraft.status == "open", SessionDraft.payload["tests"].contains([test]))) or 0
    return {"results": results, "athletes": athletes, "open_drafts": drafts}


def used_variables(db: Session, test: str) -> set[str]:
    measured = db.scalars(text("SELECT DISTINCT json_object_keys(measures::json) FROM test_results WHERE test_name = :t"),
                          {"t": test}).all()
    typed = db.scalars(text(
        "SELECT DISTINCT v.key FROM session_drafts d, jsonb_each(d.payload->'values') a, jsonb_each(a.value->:t) v "
        "WHERE d.status = 'open' AND jsonb_typeof(a.value->:t) = 'object'"), {"t": test}).all()
    return {*measured, *typed}


def norm_impact(db: Session, test: str, variable: str) -> dict[str, int]:
    """Bu normla yorumlanan, silinmemiş ölçüm ve sporcu sayısı (bütün kulüpler; yalnız sayı)."""
    results, athletes = db.execute(text(
        "SELECT count(*), count(DISTINCT athlete_id) FROM test_results "
        "WHERE deleted_at IS NULL AND test_name = :t AND measures::json->>:v IS NOT NULL"),
        {"t": test, "v": variable}).one()
    return {"results": results, "athletes": athletes}


# ── Görünümler ─────────────────────────────────────────────────────────────


def quality_code(content: Content, name: str) -> str | None:
    """Motorun `test_niteligi`'si, verilen içerikle."""
    k = load("katalog_islemleri")
    for quality, pattern in [*content.quality_rules, *overlay._builtin_scalars()["rules"]]:
        if re.search(pattern, k.kanonik_test(name)):
            return QUALITY_CODES[quality] if quality else None
    return None


def _norm_variables(content: Content, test: str) -> list[str]:
    return [key.split(SEP, 1)[1] for key in content.norms if key.split(SEP, 1)[0] == test]


def _test_rows(content: Content) -> Iterable[tuple[str, tuple[str, str | None, str | None]]]:
    k = load("katalog_islemleri")
    seen = set()
    for t in k.katalog_testleri(content.catalog):
        if t["ad"] not in seen and k.kanonik_test(t["ad"]) == t["ad"]:  # takma ad rafları asıl testte düzenlenir
            seen.add(t["ad"])
            yield t["ad"], t["yol"]


def _status(o: dict[str, Any] | None, is_new: bool) -> str:
    return "new" if is_new else "modified" if o else "builtin"


def list_tests(draft: Payload, live: Payload) -> list[dict[str, Any]]:
    content = overlay.build(draft)
    norms = Counter(key.split(SEP, 1)[0] for key in content.norms)
    out = []
    for name, (cat, battery, branch) in _test_rows(content):
        o = draft["tests"].get(name)
        out.append({"name": name, "category": cat, "battery": battery, "branch": branch,
                    "variables": len(overlay.test_leaf(content, name)["degiskenler"]), "norms": norms[name],
                    "status": _status(o, bool(o and o.get("new"))), "closed": name in content.closed,
                    "pending": o != live["tests"].get(name)})
    return out


def shelves(draft: Payload) -> list[dict[str, Any]]:
    """Yeni testin konabileceği raflar (içinde doğrudan test duran kaplar), katalog sırasıyla."""
    content = overlay.build(draft)
    seen: dict[tuple, None] = {}
    for t in load("katalog_islemleri").katalog_testleri(content.catalog):
        seen[t["yol"]] = None
    return [{"category": c, "battery": b, "branch": br} for c, b, br in seen]


def test_view(db: Session, draft: Payload, live: Payload, name: str) -> dict[str, Any]:
    content = overlay.build(draft)
    leaf = overlay.test_leaf(content, name)
    if leaf is None or load("katalog_islemleri").kanonik_test(name) != name:
        raise not_found("catalog.test_not_found")
    base = overlay.test_leaf(overlay.builtin(), name)
    o = draft["tests"].get(name) or {}
    cat, battery, branch = load("katalog_islemleri").test_yolu(name, content.catalog)
    fixed = list(base["degiskenler"]) if base else []
    use = usage(db, name)
    live_added = set((live["tests"].get(name) or {}).get("variables") or [])
    used = used_variables(db, name) if use["results"] or use["open_drafts"] else set()
    normed = {v: overlay.norm_direction(content.norms[norm_key(name, v)]) for v in _norm_variables(content, name)}
    return {
        "name": name, "category": cat, "battery": battery if battery != cat else None, "branch": branch,
        "status": _status(o or None, bool(o.get("new"))), "pending": draft["tests"].get(name) != live["tests"].get(name),
        "closed": name in content.closed, "protocol": str(leaf.get("protokol", "")).strip("\n"),
        "source": str(leaf.get("kaynak", "") or ""), "quality": o.get("quality") or "auto",
        "automatic_quality": quality_code(overlay.builtin(), name),
        "variables": [{"name": v, "fixed": v in fixed, "locked": v in used and v in live_added,
                       "direction": (o.get("directions") or {}).get(v), "norm_direction": normed.get(v)}
                      for v in leaf["degiskenler"]],
        "norm_variables": list(normed), "usage": use,
        "builtin": {"protocol": str(base.get("protokol", "")).strip("\n"), "source": str(base.get("kaynak", "") or "")}
        if base else None,
    }


def ages_out(norm: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not norm:
        return []
    return [{"age": age, "sex": SEX_BACK[c], "bands": {k: v for k, v in bands.items() if re.fullmatch(r"P\d+", k)}}
            for age, by_sex in sorted(norm["yaslar"].items()) for c, bands in sorted(by_sex.items(), reverse=True)
            if c in SEX_BACK]


def _norm_status(draft: Payload, key: str) -> str:
    o = draft["norms"].get(key)
    if o is None:
        return "builtin"
    if o.get("removed"):
        return "removed"
    return "modified" if key in overlay.builtin().norms else "new"


def list_norms(draft: Payload, live: Payload) -> list[dict[str, Any]]:
    content, base = overlay.build(draft), overlay.builtin()
    out = []
    for key in dict.fromkeys([*base.norms, *content.norms]):
        norm = content.norms.get(key) or base.norms[key]
        test, variable = key.split(SEP, 1)
        out.append({"test": test, "variable": variable, "unit": norm.get("birim", ""),
                    "direction": overlay.norm_direction(norm), "n": str(norm.get("n", "")),
                    "source": str(norm.get("kaynak", "")), "age_min": min(norm["yaslar"]), "age_max": max(norm["yaslar"]),
                    "quarters": "ceyrekler" in norm, "status": _norm_status(draft, key),
                    "pending": draft["norms"].get(key) != live["norms"].get(key)})
    return sorted(out, key=lambda n: (fold(n["test"]), n["variable"]))


def norm_view(db: Session, draft: Payload, live: Payload, test: str, variable: str) -> dict[str, Any]:
    key = norm_key(test, variable)
    content, live_content = overlay.build(draft), overlay.build(live)
    leaf = overlay.test_leaf(content, test)
    if leaf is None:
        raise not_found("catalog.test_not_found")
    norm = content.norms.get(key) or overlay.builtin().norms.get(key)
    return {
        "test": test, "variable": variable, "exists": norm is not None,
        "status": _norm_status(draft, key) if norm else "new",
        "pending": draft["norms"].get(key) != live["norms"].get(key),
        "unit": (norm or {}).get("birim", load("kayit")._degisken_birimi(variable)),
        "direction": overlay.norm_direction(norm) if norm else (
            (draft["tests"].get(test) or {}).get("directions") or {}).get(variable) or "high",
        "source": str((norm or {}).get("kaynak", "")), "n": str((norm or {}).get("n", "")),
        "quarters": bool(norm and "ceyrekler" in norm), "rows": ages_out(norm),
        "live_rows": ages_out(live_content.norms.get(key)), "impact": norm_impact(db, test, variable),
    }


# ── Taslağa yazma (yalnız fark saklanır) ───────────────────────────────────


def _clean_text(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\r", "\n")


def set_test(db: Session, draft: Payload, live: Payload, body: dict[str, Any], create: bool) -> Payload:
    name = body["name"]
    base = overlay.test_leaf(overlay.builtin(), name)
    exists = base is not None or name in draft["tests"]
    if create and (exists or _name_taken(draft, name)):
        raise conflict("catalog_admin.name_taken")
    if not create and not exists:
        raise not_found("catalog.test_not_found")
    protocol, source = _clean_text(body["protocol"]).strip("\n"), _clean_text(body["source"]).strip()
    fixed = list(base["degiskenler"]) if base else []
    added = [v for v in body["variables"] if v not in fixed]
    directions = {v: d for v, d in body["directions"].items() if v in {*fixed, *added}}
    o: dict[str, Any] = {}
    if base is None:
        old = draft["tests"].get(name) or {}
        place = body if create else old
        o = {"new": True, "category": place["category"], "battery": place.get("battery"), "branch": place.get("branch")}
    if base is None or protocol != str(base.get("protokol", "")).strip("\n"):
        o["protocol"] = protocol
    if base is None or source != str(base.get("kaynak", "") or "").strip():
        o["source"] = source
    if added:
        o["variables"] = added
    if directions:
        o["directions"] = directions
    if body["quality"] != "auto":
        o["quality"] = body["quality"]
    if body["closed"]:
        o["closed"] = True
    out = _normal(draft)
    if o:
        out["tests"][name] = o
    else:
        out["tests"].pop(name, None)
    _raise_problems(db, out, live, tests={name})
    return out


def revert_test(db: Session, draft: Payload, live: Payload, name: str) -> Payload:
    """Yerleşik teste dön; eklenmiş testte taslaktan kaldır (normlarıyla birlikte)."""
    o = draft["tests"].get(name)
    if o is None:
        raise not_found("catalog.test_not_found")
    out = _normal(draft)
    del out["tests"][name]
    if o.get("new"):
        for key in [k for k in out["norms"] if k.split(SEP, 1)[0] == name]:
            del out["norms"][key]
    _raise_problems(db, out, live, tests={name})
    return out


def set_norm(db: Session, draft: Payload, live: Payload, body: dict[str, Any]) -> Payload:
    test, variable = body["test"], body["variable"]
    key = norm_key(test, variable)
    base = overlay.builtin().norms.get(key)
    old = draft["norms"].get(key) or {}
    out = _normal(draft)
    if body["removed"]:
        if base is None:
            out["norms"].pop(key, None)
        else:
            out["norms"][key] = {"removed": True}
        _raise_problems(db, out, live, norms={key})
        return out
    if base is not None and "ceyrekler" in base and body["rows"] is not None:
        raise conflict("catalog_admin.quarter_table")
    o: dict[str, Any] = {}
    for field, engine_value, value in (
        ("unit", (base or {}).get("birim", ""), body["unit"]),
        ("source", str((base or {}).get("kaynak", "")), _clean_text(body["source"]).strip()),
        ("n", str((base or {}).get("n", "")), body["n"]),
        ("direction", overlay.norm_direction(base) if base else None, body["direction"]),
    ):
        if base is None or value != engine_value:
            o[field] = value
    ages = _rows_to_ages(body["rows"]) if body["rows"] is not None else old.get("ages")
    if ages is not None and (base is None or ages != _rows_to_ages(ages_out(base))):
        o["ages"] = ages
    if o:
        out["norms"][key] = o
    else:
        out["norms"].pop(key, None)
    _raise_problems(db, out, live, norms={key})
    return out


def revert_norm(db: Session, draft: Payload, live: Payload, test: str, variable: str) -> Payload:
    key = norm_key(test, variable)
    if key not in draft["norms"]:
        raise not_found("catalog_admin.norm_not_found")
    out = _normal(draft)
    del out["norms"][key]
    return out


def _rows_to_ages(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ages: dict[str, Any] = {}
    for r in sorted(rows, key=lambda r: (int(r["age"]), r["sex"])):
        by_sex = ages.setdefault(str(int(r["age"])), {})
        if r["sex"] in by_sex:
            raise ApiError(422, "catalog_admin.invalid", "Duplicate row", {"problems": [
                {"code": "duplicate_row", "age": r["age"], "sex": r["sex"]}]})
        by_sex[r["sex"]] = {p: float(v) for p, v in sorted(r["bands"].items(), key=lambda x: int(x[0][1:]))}
    return ages


# ── Denetim ────────────────────────────────────────────────────────────────


def _name_taken(draft: Payload, name: str) -> bool:
    k = load("katalog_islemleri")
    wanted = fold(name)
    names = {t["ad"] for t in k.katalog_testleri(overlay.build(draft).catalog)} | set(k.TEST_TAKMA_AD)
    return any(fold(n) == wanted for n in names)


def _reserved_columns() -> set[str]:
    """Sonuç tablosunun kendi sütunları: aynı adlı değişken onları ezerdi."""
    from .engine.frames import _ATHLETE_COLUMNS

    return {fold(c) for c in [*load("norm").META_KOLONLAR, *_ATHLETE_COLUMNS, "Silindi", "Tarih_dt"]}


def _bad_label(s: str) -> bool:
    return not s or s != s.strip() or s.startswith("_") or SEP.strip() in s or any(ord(c) < 32 for c in s)


def check_test(name: str, o: dict[str, Any]) -> tuple[list[Problem], list[Problem]]:
    errors: list[Problem] = []
    warnings: list[Problem] = []

    def err(code: str, **kw: Any) -> None:
        errors.append({"code": code, "test": name, **kw})

    def warn(code: str, **kw: Any) -> None:
        warnings.append({"code": code, "test": name, **kw})

    base = overlay.test_leaf(overlay.builtin(), name)
    added = o.get("variables") or []
    variables = [*(base["degiskenler"] if base else []), *added]
    directions = o.get("directions") or {}
    if o.get("new"):
        if _bad_label(name):
            err("bad_name")
        builtin = overlay.builtin().catalog
        if o.get("category") not in builtin:
            err("unknown_shelf")
        elif any(_bad_label(x) for x in (o.get("battery"), o.get("branch")) if x is not None) or not o.get("battery"):
            err("unknown_shelf")
        elif (o["battery"] in builtin[o["category"]]
              and overlay.shelf_of(builtin, o["category"], o["battery"], o.get("branch")) is None):
            err("unknown_shelf")
        if not variables:
            err("no_variables")
    if "protocol" in o and not o["protocol"].strip():
        err("no_protocol")
    if "source" in o and len(o["source"].strip()) < 5:
        err("no_source")
    reserved = _reserved_columns()
    seen: set[str] = set()
    for v in variables:
        if v in added and (_bad_label(v) or fold(v) in reserved):
            err("bad_variable", variable=v)
        if fold(v) in seen:
            err("duplicate_variable", variable=v)
        seen.add(fold(v))
    # Motor değişken ADINA bakarak "en iyi" değeri kendisi türetir; yönü ters olan ad yanlış sonuç üretirdi.
    if added or directions:
        for v in variables:
            if v.startswith("Deneme") and "(sn)" in v and directions.get(v) == "high":
                err("best_is_minimum", variable=v)
            if "(cm)" in v and directions.get(v) == "low":
                err("best_is_maximum", variable=v)
    if added:
        cm = [v for v in variables if "(cm)" in v]
        if len(cm) > 1 and any(not v.startswith("Deneme") for v in cm):
            warn("cm_best_derived")
        n = load("norm")
        for v in added:
            scope = n.NORMATIF_KAPSAM.get(v)
            if v in n.NORMATIF and (scope is None or scope(name)):
                warn("general_norm_applies", variable=v)
    return errors, warnings


def check_norm(key: str, o: dict[str, Any], content: Content) -> tuple[list[Problem], list[Problem]]:
    test, variable = key.split(SEP, 1)
    errors: list[Problem] = []
    warnings: list[Problem] = []

    def err(code: str, **kw: Any) -> None:
        errors.append({"code": code, "test": test, "variable": variable, **kw})

    if o.get("removed"):
        n = load("norm")
        for name, definition in n.BILESIK_Z.items():
            if (test, variable) in definition["bilesenler"]:
                warnings.append({"code": "composite_lost", "test": test, "variable": variable, "composite": name})
        return errors, warnings
    leaf = overlay.test_leaf(content, test)
    if leaf is None:
        err("unknown_test")
        return errors, warnings
    if key not in overlay.builtin().norms and variable not in leaf["degiskenler"]:
        err("unknown_variable")
    norm = content.norms.get(key)
    if norm is None or not norm.get("yaslar"):
        err("no_rows")
        return errors, warnings
    if len(str(norm.get("kaynak", "")).strip()) < 10:
        err("no_source")
    if not str(norm.get("n", "")).strip():
        err("no_sample")
    if "ages" in o:
        errors += [{"test": test, "variable": variable, **p} for p in check_ages(o["ages"])]
        ages = sorted(int(a) for a in o["ages"])
        gaps = [[a + 1, b - 1] for a, b in zip(ages, ages[1:], strict=False) if b - a > 1]
        if gaps:
            warnings.append({"code": "age_gap", "test": test, "variable": variable,
                             "ranges": ", ".join(f"{a}–{b}" if a != b else str(a) for a, b in gaps[:6])})
    return errors, warnings


def check_ages(ages: dict[str, Any]) -> list[Problem]:
    out: list[Problem] = []
    columns: set[str] | None = None
    for age, by_sex in ages.items():
        if not MIN_AGE <= int(age) <= MAX_AGE:
            out.append({"code": "bad_age", "age": int(age)})
        for sex in SEX:
            if sex not in by_sex:
                out.append({"code": "missing_sex", "age": int(age), "sex": sex})
        for sex, bands in by_sex.items():
            names = set(bands)
            if columns is None:
                columns = names
                if not (names >= FIVE or names == FOUR):
                    out.append({"code": "bad_percentiles"})
            elif names != columns:
                out.append({"code": "missing_value", "age": int(age), "sex": sex})
            values = [bands[p] for p in sorted(bands, key=lambda p: int(p[1:]))]
            if any(not math.isfinite(v) or abs(v) > 1_000_000 for v in values):
                out.append({"code": "bad_number", "age": int(age), "sex": sex})
            elif any(a > b for a, b in zip(values, values[1:], strict=False)):
                out.append({"code": "not_increasing", "age": int(age), "sex": sex})
    return out[:50]


def _check_removed_in_use(db: Session, new: Payload, live: Payload, tests: Iterable[str]) -> list[Problem]:
    out: list[Problem] = []
    for name in tests:
        before, after = live["tests"].get(name), new["tests"].get(name)
        if not before:
            continue
        if before.get("new") and after is None:
            use = usage(db, name)
            if use["results"] or use["open_drafts"]:
                out.append({"code": "test_in_use", "test": name, "count": use["results"] or use["open_drafts"]})
            continue
        gone = set(before.get("variables") or []) - set((after or {}).get("variables") or [])
        if gone:
            out += [{"code": "variable_in_use", "test": name, "variable": v} for v in sorted(gone & used_variables(db, name))]
    return out


def validate(db: Session, new: Payload, live: Payload, tests: Iterable[str] | None = None,
             norms: Iterable[str] | None = None) -> tuple[list[Problem], list[Problem]]:
    """tests/norms verilmezse taslağın tamamı."""
    everything = tests is None and norms is None
    names = list({**new["tests"], **live["tests"]}) if everything else list(tests or [])
    keys = list(new["norms"]) if everything else list(norms or [])
    errors: list[Problem] = _check_removed_in_use(db, new, live, names)
    warnings: list[Problem] = []
    for name in names:
        if name in new["tests"]:
            e, w = check_test(name, new["tests"][name])
            errors += e
            warnings += w
    if any(e["code"] == "unknown_shelf" for e in errors):
        return errors, warnings  # içerik kurulamaz
    content = overlay.build(new)
    # Eklenen testin değişkeni kalkarsa ona bağlı norm da denetlenir.
    if not everything:
        keys += [k for k in new["norms"] if k.split(SEP, 1)[0] in names and k not in keys]
    for key in keys:
        if key in new["norms"]:
            e, w = check_norm(key, new["norms"][key], content)
            errors += e
            warnings += w
    return errors, warnings


def _raise_problems(db: Session, new: Payload, live: Payload, tests: set[str] | None = None,
                    norms: set[str] | None = None) -> None:
    errors, _ = validate(db, new, live, tests or set(), norms or set())
    if errors:
        raise ApiError(422, "catalog_admin.invalid", "Invalid catalogue change", {"problems": errors[:50]})


# ── Fark, yayın, eski sürüme dönüş ─────────────────────────────────────────


def diff(old: Payload, new: Payload) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name in dict.fromkeys([*new["tests"], *old["tests"]]):
        a, b = old["tests"].get(name), new["tests"].get(name)
        if a == b:
            continue
        fields = sorted(f for f in {*(a or {}), *(b or {})} if (a or {}).get(f) != (b or {}).get(f))
        if b is None:
            kind = "test_removed" if a.get("new") else "test_reverted"
        elif a is None and b.get("new"):
            kind, fields = "test_added", []
        else:
            kind = "test_changed"
            if fields == ["closed"]:
                kind, fields = ("test_closed" if b.get("closed") else "test_reopened"), []
        out.append({"kind": kind, "test": name, "variable": None, "fields": [] if b is None else fields})
    builtin = overlay.builtin().norms
    for key in dict.fromkeys([*new["norms"], *old["norms"]]):
        a, b = old["norms"].get(key), new["norms"].get(key)
        if a == b:
            continue
        test, variable = key.split(SEP, 1)
        fields = sorted(f for f in {*(a or {}), *(b or {})} if (a or {}).get(f) != (b or {}).get(f))
        if b is None:
            kind, fields = ("norm_reverted" if key in builtin else "norm_removed"), []
        elif b.get("removed"):
            kind, fields = "norm_removed", []
        elif a is None and key not in builtin:
            kind, fields = "norm_added", []
        else:
            kind = "norm_changed"
            fields = [f for f in fields if f != "removed"]
        out.append({"kind": kind, "test": test, "variable": variable, "fields": fields})
    return out


def draft_view(db: Session, draft: CatalogDraft) -> dict[str, Any]:
    live = live_release(db)
    live_p, p = _normal(live.payload if live else overlay.EMPTY), _normal(draft.payload)
    changes = diff(live_p, p)
    errors, warnings = validate(db, p, live_p) if changes else ([], [])
    for c in changes:
        c["impact"] = norm_impact(db, c["test"], c["variable"]) if c["variable"] else None
    return {"version": draft.version, "release": live.id if live else 0,
            "published_at": live.published_at if live else None, "engine": load("ortak").SURUM.removeprefix("Paket ").strip(),
            "changes": changes, "errors": errors, "warnings": warnings}


def publish(db: Session, draft: CatalogDraft, note: str, user_id: Any) -> CatalogRelease:
    live, new = live_payload(db), _normal(draft.payload)
    changes = diff(live, new)
    if not changes:
        raise conflict("catalog_admin.nothing_to_publish")
    errors, _ = validate(db, new, live)
    if errors:
        raise ApiError(422, "catalog_admin.invalid", "Invalid catalogue change", {"problems": errors[:50]})
    release = CatalogRelease(payload=new, changes=changes, note=note, published_by=user_id)
    db.add(release)
    save_draft(draft, new, user_id)
    db.flush()
    return release


def restored_payload(db: Session, target: Payload, live: Payload) -> tuple[Payload, list[str]]:
    """
    Eski sürümün içeriği. O sürümde olmayan ama artık ölçümü bulunan eklenmiş testler silinmez: kapalı olarak kalır
    (yoksa kayıtlı ölçümler tanımsız kalırdı); ölçülmüş ek değişkenler de korunur. Döner: (içerik, korunanlar).
    """
    out, kept = _normal(target), []
    for name, o in live["tests"].items():
        after = out["tests"].get(name)
        if o.get("new") and after is None:
            use = usage(db, name)
            if use["results"] or use["open_drafts"]:
                out["tests"][name] = {**o, "closed": True}
                out["norms"].update({k: v for k, v in live["norms"].items() if k.split(SEP, 1)[0] == name})
                kept.append(name)
            continue
        gone = [v for v in o.get("variables") or [] if v not in ((after or {}).get("variables") or [])]
        if gone:
            keep = [v for v in gone if v in used_variables(db, name)]
            if keep:
                out["tests"][name] = {**(after or {}), "variables": [*((after or {}).get("variables") or []), *keep]}
                kept.append(name)
    return out, kept


# ── Norm tablosu: CSV / Excel ──────────────────────────────────────────────

_AGE = {"yas", "age", "alter", "edad", "возраст", "العمر"}
_SEX = {"cinsiyet", "sex", "gender", "geschlecht", "sexe", "sexo", "пол", "الجنس"}
_SEX_VALUES = {
    "male": {"erkek", "e", "male", "m", "boy", "boys", "men", "mannlich", "garcon", "homme", "masculino", "hombre", "мужской", "ذكر"},
    "female": {"kadin", "k", "kiz", "female", "f", "w", "girl", "girls", "women", "weiblich", "fille", "femme", "femenino", "mujer",
               "женский", "أنثى"},
}
_AGE_CELL = re.compile(r"(\d{1,3})(?:[.,]0+)?(?:\s*[-–—]\s*(\d{1,3}))?")


def parse_table(table: Table) -> tuple[list[dict[str, Any]], list[Problem]]:
    """Başlıklar: yaş, cinsiyet, P5…P95. Yaş hücresi aralık olabilir ("20-29" → her yaş). Hesap yapılmaz."""
    problems: list[Problem] = []
    age_col = sex_col = None
    bands: dict[int, str] = {}
    for i, c in enumerate(table.columns):
        f = fold(c)
        if f in _AGE and age_col is None:
            age_col = i
        elif f in _SEX and sex_col is None:
            sex_col = i
        elif m := re.fullmatch(r"p\s*\.?\s*(\d{1,2})(?:[.,]0+)?", f):
            bands[i] = f"P{int(m.group(1))}"
    if age_col is None:
        problems.append({"code": "no_age_column"})
    if sex_col is None:
        problems.append({"code": "no_sex_column"})
    if not bands:
        problems.append({"code": "no_percentile_column"})
    if len(set(bands.values())) != len(bands):
        problems.append({"code": "duplicate_column"})
    if problems:
        return [], problems
    rows: dict[tuple[int, str], dict[str, Any]] = {}
    for line, cells in enumerate(table.rows, start=2):
        if not any(c.strip() for c in cells):
            continue
        m = _AGE_CELL.fullmatch(cells[age_col].strip())
        sex = next((s for s, names in _SEX_VALUES.items() if fold(cells[sex_col]) in names), None)
        if m is None or (m.group(2) and int(m.group(2)) < int(m.group(1))):
            problems.append({"code": "bad_age_cell", "line": line, "value": cells[age_col][:40]})
            continue
        if sex is None:
            problems.append({"code": "bad_sex_cell", "line": line, "value": cells[sex_col][:40]})
            continue
        values: dict[str, float] = {}
        for i, p in bands.items():
            try:
                values[p] = float(cells[i].strip().replace(",", "."))
                if not math.isfinite(values[p]):
                    raise ValueError
            except ValueError:
                problems.append({"code": "bad_cell", "line": line, "column": p, "value": cells[i][:40]})
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        if last > MAX_AGE:
            problems.append({"code": "bad_age_cell", "line": line, "value": cells[age_col][:40]})
            continue
        for age in range(first, last + 1):
            if (age, sex) in rows:
                problems.append({"code": "duplicate_row", "line": line, "age": age, "sex": sex})
            rows[(age, sex)] = {"age": age, "sex": sex, "bands": values}
    out = [rows[k] for k in sorted(rows)]
    if not problems:
        problems = check_ages(_rows_to_ages(out)) if out else [{"code": "no_rows"}]
    return out, problems[:50]


def table_csv(rows: list[dict[str, Any]]) -> str:
    """Norm tablosu → Türkçe Excel'in açtığı CSV (BOM, ";", ondalık virgül); boşsa başlıklı şablon."""
    columns = sorted({p for r in rows for p in r["bands"]} or FIVE, key=lambda p: int(p[1:]))
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["Yaş", "Cinsiyet", *columns])
    for r in rows:
        w.writerow([r["age"], SEX[r["sex"]], *(str(r["bands"].get(p, "")).replace(".", ",") for p in columns)])
    return "\ufeff" + buf.getvalue()


