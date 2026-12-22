"""
/api/v1/catalog — test kataloğu (Faz 2). Oturum açmış her kullanıcı okuyabilir; kulübe özgü veri yoktur.

Test adları "/" ve parantez içerdiği için yolda değil sorgu parametresinde taşınır. Sistem
yöneticisi yeni sürüm yayınlayabildiği için yanıtlar önbelleklenmez; yalnız görseller (koddan gelir) önbelleklenir.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Response

from ..auth import DB, CurrentPrincipal
from ..engine import catalog
from ..engine.overlay import EngineRoute
from ..errors import not_found
from ..schemas import (
    CatalogCardOut, CatalogCategoryOut, CatalogDetailOut, CatalogTestOut, CatalogVisualOut, OrderWarningOut,
    OrderWarningsIn,
)

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"], route_class=EngineRoute)

_CACHE = "private, no-cache"
_VISUAL_CACHE = "private, max-age=3600"
Card = Literal["max_strength", "power", "muscular_endurance", "speed", "agility", "aerobic", "flexibility", "balance",
               "body_size", "other"]


@router.get("/tests", response_model=list[CatalogTestOut])
def search_tests(
    response: Response,
    _: CurrentPrincipal,
    db: DB,
    q: str = Query(default="", max_length=100),
    card: Card | None = None,
    category: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=300, ge=1, le=1000),
    include_closed: bool = Query(default=False, description="Kullanıma kapatılmış testler de (eski taslak ve kayıtlar için)"),
) -> list[dict]:
    """Ad + eş anlamlı etiket araması (Türkçe karakter ve ek duyarsız), eski sıralamayla; nitelik/kategori süzgeci."""
    response.headers["Cache-Control"] = _CACHE
    return catalog.search(q, card, category, limit, include_closed)


@router.get("/categories", response_model=list[CatalogCategoryOut])
def categories(response: Response, _: CurrentPrincipal, db: DB) -> list[dict]:
    response.headers["Cache-Control"] = _CACHE
    return catalog.categories()


@router.get("/cards", response_model=list[CatalogCardOut])
def cards(response: Response, _: CurrentPrincipal, db: DB) -> list[dict]:
    """Niteliğe göre test bul: kartlar ve test sayıları."""
    response.headers["Cache-Control"] = _CACHE
    return catalog.cards()


@router.get("/test", response_model=CatalogDetailOut)
def test_detail(response: Response, _: CurrentPrincipal, db: DB, name: str = Query(min_length=1, max_length=300)) -> dict:
    """Protokol, saha adımları, kaynak, değişkenler, batarya künyesi. Takma ad asıl teste çözülür."""
    d = catalog.detail(name)
    if d is None:
        raise not_found("catalog.test_not_found")
    response.headers["Cache-Control"] = _CACHE
    return d


@router.get("/visual", response_model=CatalogVisualOut)
def test_visual(response: Response, _: CurrentPrincipal, db: DB, name: str = Query(min_length=1, max_length=300)) -> dict:
    """Temizlenmiş SVG: hareketli ve durağan (hareket azaltma tercihi için). Görseli olmayan test: 404."""
    v = catalog.visual(name)
    if v is None:
        raise not_found("catalog.visual_not_found")
    response.headers["Cache-Control"] = _VISUAL_CACHE
    return v


@router.post("/order-warnings", response_model=list[OrderWarningOut])
def order_warnings(body: OrderWarningsIn, _: CurrentPrincipal, db: DB) -> list[dict]:
    """Test sırası ExRx bileşen sırasını bozuyorsa uyarılar (engellemez). Önerilen sıra: component_order."""
    return catalog.order_warnings(body.tests)


@router.get("/component-order", response_model=list[str])
def component_order(_: CurrentPrincipal, db: DB) -> list[str]:
    return catalog.component_order()
