"""
Katalog ve norm sürümü (Faz 4c): yerleşik içeriğin (`veri/`, `olcut/`) üstüne yönetim ekranından yayınlanan farklar.

Yerleşik içerik hiç değişmez; yayınlanan her sürüm (`catalog_releases.payload`) yalnız FARKLARI taşır:

    {"tests": {ad: {...}}, "norms": {"Test › Değişken": {...}}}

Test farkı (yalnız değişen alanlar): protocol, source, quality ("none" = nitelik yok), closed, directions
{değişken: low|high|neutral}, variables (yerleşik testte EK değişkenler; yeni testte bütün değişkenler);
yeni testte ayrıca new=True, category, battery, branch.
Norm farkı: unit, direction, source, n, ages {"9": {"female": {"P5": ..}, "male": {..}}} ya da removed=True.

Motor bu sözlükleri süreç içinde paylaşılan değişkenlerden okur (her modül aynı nesneyi içe aktarır), bu yüzden
sürüm YERİNDE uygulanır. Hesabın ortasında norm değişmesin diye motoru çağıran uçlar `EngineRoute` ile okuma
kilidi altında çalışır. Yeni sürüm görülünce, o an çalışan hesap yoksa uygulanır; varsa istek eski sürümle
(tutarlı biçimde) yanıtlanır ve sonraki istek yeniden dener — kimse beklemez. Birden çok işçi süreci olduğunda her
biri veritabanındaki son sürüme kendisi bakar.
"""
from __future__ import annotations

import functools
import inspect
import logging
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from fastapi.routing import APIRoute
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CatalogRelease
from . import load

log = logging.getLogger("performetre.catalog")

SEP = " › "
SEX = {"male": "Erkek", "female": "Kadın"}
SEX_BACK = {v: k for k, v in SEX.items()}
Payload = dict[str, Any]
EMPTY: Payload = {"tests": {}, "norms": {}}


def norm_key(test: str, variable: str) -> str:
    return f"{test}{SEP}{variable}"


@dataclass
class Content:
    """Motorun okuduğu içeriğin bir hali (yerleşik ya da bir sürüm uygulanmış)."""

    catalog: dict[str, Any]
    norms: dict[str, dict[str, Any]]
    directions: dict[str, bool | None] = field(default_factory=dict)      # yalnız eklenenler
    quality_rules: list[tuple[str | None, str]] = field(default_factory=list)  # yalnız eklenenler (başa gelir)
    closed: frozenset[str] = frozenset()


@cache
def builtin() -> Content:
    """Yerleşik içerik: motor ilk yüklendiğindeki kaplar. Yapraklar paylaşılır, hiçbir zaman yerinde değişmez."""
    k, n = load("katalog_islemleri"), load("norm")
    return Content(catalog=_copy_shelves(k.TEST_KATALOGU), norms=dict(n.NORMATIF_YAS))


@cache
def _builtin_scalars() -> dict[str, Any]:
    k, n = load("katalog_islemleri"), load("norm")
    return {"rules": list(k.TEST_NITELIK_KURALLARI), "directions": dict(n.DEGISKEN_YONU)}


def _is_test(node: Any) -> bool:
    return isinstance(node, dict) and "protokol" in node


def _copy_shelves(node: dict[str, Any]) -> dict[str, Any]:
    return {k: (_copy_shelves(v) if isinstance(v, dict) and not k.startswith("_") and not _is_test(v) else v)
            for k, v in node.items()}


def shelf_of(catalog: dict[str, Any], category: str, battery: str | None, branch: str | None,
             create: bool = False) -> dict[str, Any] | None:
    """Testlerin durduğu kap; yoksa None. `create`: eksik raf açılır (kategori her zaman var olmalı)."""
    node = catalog.get(category)
    for name in (battery, branch):
        if node is None or name is None:
            continue
        child = node.get(name)
        if child is None and create:
            child = node[name] = {}
        node = child
    return node if isinstance(node, dict) and not _is_test(node) else None


def test_leaf(content: Content, name: str) -> dict[str, Any] | None:
    return load("katalog_islemleri").test_bilgisi(name, content.catalog)


def _replace_leaf(catalog: dict[str, Any], name: str, leaf: dict[str, Any]) -> bool:
    """Aynı ad birden çok rafta olabilir: hepsi değişir."""
    found = False
    for key, node in catalog.items():
        if key.startswith("_") or not isinstance(node, dict):
            continue
        if _is_test(node):
            if key == name:
                catalog[key] = leaf
                found = True
        elif _replace_leaf(node, name, leaf):
            found = True
    return found


def apply_direction(value: str) -> bool | None:
    return {"low": True, "high": False, "neutral": None}[value]


def norm_direction(norm: dict[str, Any]) -> str:
    return "neutral" if norm.get("notr") else "low" if norm.get("dusuk_iyi") else "high"


def _band_number(v: Any) -> int | float:
    f = float(v)
    return int(f) if f.is_integer() else f


def _engine_norm(base: dict[str, Any] | None, o: dict[str, Any]) -> dict[str, Any]:
    norm = dict(base or {"birim": "", "dusuk_iyi": False, "kaynak": "", "n": ""})
    if "unit" in o:
        norm["birim"] = o["unit"]
    if "source" in o:
        norm["kaynak"] = o["source"]
    if "n" in o:
        norm["n"] = o["n"]
    if "direction" in o:
        norm["dusuk_iyi"] = o["direction"] == "low"
        norm.pop("notr", None)
        if o["direction"] == "neutral":
            norm["notr"] = True
    if "ages" in o:
        norm["yaslar"] = {int(y): {SEX[s]: {p: _band_number(v) for p, v in bands.items()} for s, bands in by_sex.items()}
                          for y, by_sex in sorted(o["ages"].items(), key=lambda x: int(x[0]))}
        norm["yas_araligi"] = (min(norm["yaslar"]), max(norm["yaslar"]))
    return norm


def build(payload: Payload) -> Content:
    """Yerleşik içerik + farklar → yeni içerik. Saf: motoru ve yerleşik içeriği değiştirmez."""
    from .catalog import QUALITY_CODES  # döngüsel içe aktarma olmasın

    quality_tr = {v: k for k, v in QUALITY_CODES.items()}
    base = builtin()
    out = Content(catalog=_copy_shelves(base.catalog), norms=dict(base.norms))
    closed = set()
    for name, o in (payload.get("tests") or {}).items():
        leaf = test_leaf(base, name)
        if leaf is None and not o.get("new"):
            log.warning("Sürümdeki test yerleşik katalogda yok, atlandı: %s", name)  # koddan kaldırılmış
            continue
        new_leaf = dict(leaf or {"protokol": "", "kaynak": "", "degiskenler": []})
        if "protocol" in o:
            new_leaf["protokol"] = o["protocol"]
        if "source" in o:
            new_leaf["kaynak"] = o["source"]
        if o.get("variables"):
            new_leaf["degiskenler"] = [*new_leaf["degiskenler"],
                                       *(v for v in o["variables"] if v not in new_leaf["degiskenler"])]
        if leaf is None:
            shelf = shelf_of(out.catalog, o["category"], o.get("battery"), o.get("branch"), create=True)
            if shelf is None:
                raise ValueError(f"Raf bulunamadı: {name}")
            shelf[name] = new_leaf
        else:
            _replace_leaf(out.catalog, name, new_leaf)
        for variable, d in (o.get("directions") or {}).items():
            out.directions[norm_key(name, variable)] = apply_direction(d)
        if o.get("quality"):
            out.quality_rules.append((None if o["quality"] == "none" else quality_tr[o["quality"]],
                                      rf"^{re.escape(name)}$"))
        if o.get("closed"):
            closed.add(name)
    for key, o in (payload.get("norms") or {}).items():
        if o.get("removed"):
            out.norms.pop(key, None)
        elif key not in base.norms and "ages" not in o:
            log.warning("Sürümdeki norm yerleşik tablolarda yok, atlandı: %s", key)
        else:
            out.norms[key] = _engine_norm(base.norms.get(key), o)
    out.closed = frozenset(closed)
    return out


# ── Uygulama: süreç içindeki motor ─────────────────────────────────────────


class _Gate:
    """Çok okuyuculu kapı. Yazan yalnız kısa süre bekler; okuyanlar yazanı beklemez (yalnız uygulama anını bekler)."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._readers = 0

    @contextmanager
    def read(self) -> Iterator[None]:
        with self._cond:
            self._readers += 1
        try:
            yield
        finally:
            with self._cond:
                self._readers -= 1
                self._cond.notify_all()

    @contextmanager
    def write(self, timeout: float) -> Iterator[bool]:
        """Okuyan kalmadıysa True ve blok boyunca yeni okuyan giremez; süre dolarsa False."""
        with self._cond:
            yield self._cond.wait_for(lambda: self._readers == 0, timeout)


_gate = _Gate()
_applied: int = 0  # 0: yerleşik içerik
_closed: frozenset[str] = frozenset()


def applied_release() -> int:
    return _applied


def closed_tests() -> frozenset[str]:
    return _closed


def _swap(content: Content, release_id: int) -> None:
    global _applied, _closed
    from . import catalog as catalog_view
    from . import catalog_text

    k, n = load("katalog_islemleri"), load("norm")
    scalars = _builtin_scalars()
    k.TEST_KATALOGU.clear()
    k.TEST_KATALOGU.update(content.catalog)
    k.TEST_NITELIK_KURALLARI[:] = [*content.quality_rules, *scalars["rules"]]
    n.NORMATIF_YAS.clear()
    n.NORMATIF_YAS.update(content.norms)
    n.DEGISKEN_YONU.clear()
    n.DEGISKEN_YONU.update({**scalars["directions"], **content.directions})
    # Tek türetilmiş sabit: çocuk bataryalarının testleri (yetişkin VO2max bandı onlara uygulanmaz).
    n._COCUK_BATARYA_TESTLERI = frozenset(
        n._yaprak_testler(content.catalog["Çocuk ve Genç Fiziksel Uygunluk Bataryaları"]))
    catalog_view._all_items.cache_clear()
    catalog_text.sources.cache_clear()
    catalog_text.builtin.cache_clear()
    _applied, _closed = release_id, content.closed


def ensure_current(db: Session, timeout: float = 0.5) -> None:
    """Veritabanındaki son sürüm bu süreçte uygulanmamışsa uygular. İsteğin kendi bağlantısını kullanır (ikinci
    bağlantı istemek, havuz doluyken istekleri birbirine kilitlerdi)."""
    builtin(), _builtin_scalars()  # ilk uygulamadan ÖNCE yerleşik hali sakla
    latest = db.scalar(select(func.max(CatalogRelease.id))) or 0
    if latest == _applied:
        return
    payload = db.scalar(select(CatalogRelease.payload).where(CatalogRelease.id == latest)) if latest else EMPTY
    content = build(payload)
    with _gate.write(timeout) as ok:
        # Beklerken başka bir istek daha yenisini uygulamış olabilir (0: testte sıfırlanmış veritabanı).
        if ok and (latest > _applied or latest == 0):
            _swap(content, latest)
            log.info("Katalog ve norm sürümü %s uygulandı", latest)


def reset() -> None:
    """Yerleşik içeriğe döner (testler: her test boş veritabanıyla başlar ve sürüm numarası baştan verilir)."""
    if _applied:
        with _gate.write(5):
            _swap(build(EMPTY), 0)


def with_engine(fn: Callable[..., Any]) -> Callable[..., Any]:
    if "db" not in inspect.signature(fn).parameters:
        raise TypeError(f"{fn.__qualname__}: motoru çağıran uç `db: DB` almalı (EngineRoute)")

    @functools.wraps(fn)
    def run(*args: Any, **kwargs: Any) -> Any:
        ensure_current(kwargs["db"])
        with _gate.read():
            return fn(*args, **kwargs)

    return run


class EngineRoute(APIRoute):
    """Motoru çağıran (eşzamanlı, `def`) uçlar: son sürümü uygular ve hesap boyunca içeriği sabit tutar."""

    def __init__(self, path: str, endpoint: Callable[..., Any], **kwargs: Any) -> None:
        super().__init__(path, with_engine(endpoint), **kwargs)


def version_label() -> str:
    """Raporlara yazılan sürüm: "38t.3" = motor paketi . yayınlanmış katalog sürümü (0: yerleşik)."""
    return f"{load('ortak').SURUM.removeprefix('Paket ').strip()}.{_applied}"
