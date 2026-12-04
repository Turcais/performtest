"""
Bilimsel motor köprüsü: Ölçüt'ün `olcut/` çekirdeği (norm, Z, persentil, türetilen değerler, aykırı değer,
branş eşleştirmesi) değiştirilmeden API'den çağrılır.

Motor dosya okumaz: köprü veritabanındaki satırları eski xlsx biçimindeki tablolara çevirip verir
(`frames.py`). Bilimsel sonuçların eski uygulamayla AYNI olduğu regresyon testiyle denetlenir
(tests/test_engine_bridge.py, araclar/reg_veri.py'deki 5 örnek sporcu).

Motorun yeri: PERFORMETRE_ENGINE_ROOT (içinde `olcut/` ve `veri/` olan klasör); verilmezse depo kökü.
"""
from __future__ import annotations

import os
import sys
from functools import cache
from pathlib import Path
from types import ModuleType


@cache
def engine_root() -> Path:
    root = Path(os.environ.get("PERFORMETRE_ENGINE_ROOT") or Path(__file__).resolve().parents[4])
    if not (root / "olcut").is_dir() or not (root / "veri").is_dir():
        raise RuntimeError(f"Bilimsel motor bulunamadı: {root} (PERFORMETRE_ENGINE_ROOT)")
    return root


def _ensure_path() -> None:
    root = str(engine_root())
    if root not in sys.path:
        sys.path.append(root)  # sona: API paketlerini gölgelemesin


def load(name: str) -> ModuleType:
    """`olcut.<name>` modülünü yükler (ör. load("norm"))."""
    import importlib

    _ensure_path()
    return importlib.import_module(f"olcut.{name}")
