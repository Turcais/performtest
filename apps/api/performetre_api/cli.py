"""
Yönetim komutları.

    python -m performetre_api.cli create-superadmin --email admin@kurum.org --name "Ad Soyad"
        Parola terminalde sorulur (ekranda görünmez) ya da PERFORMETRE_INITIAL_ADMIN_PASSWORD'dan okunur.

    python -m performetre_api.cli seed-dev
        YALNIZ geliştirme: örnek kulüpler ve rol başına birer kullanıcı. Üretimde çalışmaz.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from .config import get_settings
from .db import new_session
from .models import Club, Membership, User
from .security.passwords import hash_password, password_problems


def create_superadmin(email: str, name: str, password: str | None) -> int:
    email = email.strip().lower()
    password = password or os.environ.get("PERFORMETRE_INITIAL_ADMIN_PASSWORD") or getpass.getpass("Parola: ")
    problems = password_problems(password, email=email, full_name=name)
    if problems:
        print("Parola politikaya uymuyor: " + ", ".join(problems), file=sys.stderr)
        return 2
    db = new_session()
    try:
        if db.scalar(select(User.id).where(User.email == email)):
            print(f"Bu e-posta zaten kayıtlı: {email}", file=sys.stderr)
            return 1
        db.add(User(email=email, full_name=name, password_hash=hash_password(password), is_superadmin=True))
        db.commit()
        print(f"super_admin oluşturuldu: {email}")
        return 0
    finally:
        db.close()


DEV_PASSWORD = "Performetre-Dev-2026"
DEV_USERS = [
    ("admin@performetre.dev", "Deniz Aksoy", True, []),
    ("kulup@performetre.dev", "Selin Kara", False, [("ankara-genclik", "club_admin")]),
    ("antrenor@performetre.dev", "Murat Yılmaz", False, [("ankara-genclik", "coach"), ("istanbul-atletik", "coach")]),
    ("veli@performetre.dev", "Ayşe Demir", False, [("ankara-genclik", "parent")]),
]
DEV_CLUBS = [
    ("ankara-genclik", "Ankara Gençlik Spor Kulübü", "Ankara", True),
    ("istanbul-atletik", "İstanbul Atletik SK", "İstanbul", True),
    ("izmir-yuzme", "İzmir Yüzme Akademisi", "İzmir", False),
]


def seed_dev() -> int:
    if get_settings().is_production:
        print("seed-dev üretimde çalıştırılamaz.", file=sys.stderr)
        return 2
    db = new_session()
    try:
        clubs: dict[str, Club] = {}
        for code, name, city, consent in DEV_CLUBS:
            club = db.scalars(select(Club).where(Club.code == code)).one_or_none()
            if club is None:
                club = Club(code=code, name=name, city=city, comparison_consent=consent)
                db.add(club)
                db.flush()
            clubs[code] = club
        pw = hash_password(DEV_PASSWORD)
        for email, name, superadmin, memberships in DEV_USERS:
            user = db.scalars(select(User).where(User.email == email)).one_or_none()
            if user is None:
                user = User(email=email, full_name=name, password_hash=pw, is_superadmin=superadmin)
                db.add(user)
                db.flush()
                for code, role in memberships:
                    db.add(Membership(user_id=user.id, club_id=clubs[code].id, role=role))
        db.commit()
        print(f"Geliştirme verisi hazır. Parola (hepsi): {DEV_PASSWORD}")
        for email, *_ in DEV_USERS:
            print(f"  {email}")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="performetre_api.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-superadmin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    sub.add_parser("seed-dev")
    args = parser.parse_args(argv)
    if args.cmd == "create-superadmin":
        return create_superadmin(args.email, args.name, None)
    return seed_dev()


if __name__ == "__main__":
    raise SystemExit(main())
