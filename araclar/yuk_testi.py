"""
Yük testi (Faz 6): N antrenör aynı anda saha modunda ölçüm girer.

Her antrenör ayrı kulüpte: giriş → taslak → her saniye bir değer kaydı (saha modunun gerçek trafiği) → denetim → oturumu
kaydet → sporcu sonuçları → karşılaştırma → antrenör raporu. Uç başına p50/p95/en çok süre ve hata sayısı yazılır.

YALNIZ deneme veritabanında çalıştırın: kulüp, kullanıcı ve sporcu üretir (veriyi silmez).
    PERFORMETRE_MIGRATION_DATABASE_URL=<deneme veritabanı, sahip rol> \\
    python araclar/yuk_testi.py --url http://127.0.0.1:8001 --kisi 50 --sure 25
"""
from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import sys
import time
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))

PAROLA = "Yuk-Testi-Parolasi-91"
TESTLER = {"20m Sürat (TSYT)": "Süre (sn)", "Flamingo Denge Testi": "Düşme Sayısı (1 dk)"}
SPORCU = 15


def hazirla(kisi: int, damga: str) -> list[tuple[str, str]]:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from performetre_api.config import get_settings
    from performetre_api.db import RlsContext, set_rls_context
    from performetre_api.models import Athlete, Club, Membership, User
    from performetre_api.security.passwords import hash_password

    ozet, out = hash_password(PAROLA), []
    with Session(create_engine(get_settings().migration_database_url)) as db:
        set_rls_context(db, RlsContext.system())
        for i in range(kisi):
            c = Club(code=f"yuk-{damga}-{i}", name=f"Yük {damga} {i}")
            u = User(email=f"yuk-{damga}-{i}@example.org", full_name="Yük Antrenör", password_hash=ozet)
            db.add_all([c, u])
            db.flush()
            db.add(Membership(user_id=u.id, club_id=c.id, role="coach"))
            db.add_all(Athlete(club_id=c.id, first_name=f"Sporcu{n}", last_name="Yük", sex="male" if n % 2 else "female",
                               birth_date=date(2015, 1 + n % 12, 5), height_cm=140, weight_kg=34) for n in range(SPORCU))
            out.append((u.email, str(c.id)))
        db.commit()
    return out


async def antrenor(url: str, eposta: str, kulup: str, sure: float, olcum: dict, hatalar: list) -> None:
    async with httpx.AsyncClient(base_url=url + "/api/v1", timeout=60) as c:
        async def iste(ad: str, yontem: str, yol: str, **kw):
            t = time.perf_counter()
            r = await c.request(yontem, yol, **kw)
            olcum[ad].append(time.perf_counter() - t)
            if r.status_code >= 400:
                hatalar.append((ad, r.status_code, r.text[:160]))
            return r

        r = await iste("giriş", "POST", "/auth/login", json={"email": eposta, "password": PAROLA, "client": "mobile"})
        if r.status_code != 200:
            return
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        ids = [a["id"] for a in (await iste("sporcu listesi", "GET", f"/clubs/{kulup}/athletes")).json()["items"]]
        payload = {"tests": list(TESTLER), "athletes": ids, "info": {"name": "Yük", "held_on": "2026-12-01"}, "values": {}}
        d = (await iste("taslak aç", "POST", f"/clubs/{kulup}/session-drafts", json={"payload": payload})).json()
        surum, bitis = d["version"], time.monotonic() + sure
        sira = [(t, a) for t in TESTLER for a in ids]
        n = 0
        while time.monotonic() < bitis:
            t, a = sira[n % len(sira)]
            n += 1
            payload["values"].setdefault(a, {})[t] = {TESTLER[t]: str(random.randint(5, 8))}
            r = await iste("değer kaydet", "PUT", f"/session-drafts/{d['id']}", json={"version": surum, "payload": payload})
            surum = r.json().get("version", surum)
            await asyncio.sleep(random.uniform(0.7, 1.3))
        await iste("denetle", "POST", f"/session-drafts/{d['id']}/check")
        r = await iste("oturumu kaydet", "POST", f"/session-drafts/{d['id']}/submit",
                       json={"version": surum, "confirm_warnings": True})
        await iste("sonuçlar", "GET", f"/athletes/{ids[0]}/results-overview")
        await iste("karşılaştırma", "POST", f"/clubs/{kulup}/comparison/athletes",
                   json={"group_a": ids, "test": "20m Sürat (TSYT)", "variable": "Süre (sn)"})
        await iste("antrenör raporu", "GET", f"/athletes/{ids[0]}/reports/coach")


async def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", required=True)
    p.add_argument("--kisi", type=int, default=50)
    p.add_argument("--sure", type=float, default=25, help="ölçüm girme süresi (sn)")
    a = p.parse_args()
    kisiler = hazirla(a.kisi, uuid.uuid4().hex[:6])
    olcum, hatalar, t = defaultdict(list), [], time.perf_counter()
    await asyncio.gather(*(antrenor(a.url, e, k, a.sure, olcum, hatalar) for e, k in kisiler))
    gecen = time.perf_counter() - t
    print(f"{a.kisi} antrenör, {gecen:.0f} sn, {sum(map(len, olcum.values()))} istek, {len(hatalar)} hata")
    print(f"{'uç':<18}{'istek':>6}{'p50 ms':>9}{'p95 ms':>9}{'en çok':>9}")
    for ad, xs in olcum.items():
        xs = sorted(xs)
        print(f"{ad:<18}{len(xs):>6}{statistics.median(xs) * 1000:>9.0f}{xs[min(len(xs) - 1, int(len(xs) * .95))] * 1000:>9.0f}{xs[-1] * 1000:>9.0f}")
    for h in hatalar[:10]:
        print("HATA", *h)
    return 1 if hatalar else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
