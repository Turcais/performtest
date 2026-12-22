"""
Yönetim komutları.

    python -m performetre_api.cli create-superadmin --email admin@kurum.org --name "Ad Soyad"
        Parola terminalde sorulur (ekranda görünmez) ya da PERFORMETRE_INITIAL_ADMIN_PASSWORD'dan okunur.

    python -m performetre_api.cli reset-mfa --email admin@kurum.org
        İki adımlı doğrulamayı kaldırır ve oturumlarını kapatır (telefon ve kurtarma kodları kaybolduysa).

    python -m performetre_api.cli seed-dev
        YALNIZ geliştirme: örnek kulüpler ve rol başına birer kullanıcı. Üretimde çalışmaz.

    python -m performetre_api.cli import-xlsx --path <klasör> --club <kod> [--club-name "Ad"] [--apply]
        Eski Ölçüt çalışma klasörünü (Genel ya da kulupler/<kod>/) bir kulübe aktarır.
    python -m performetre_api.cli import-sqlite --path <olcut_yerli.db> [--apply]
        Eski Flask API'nin SQLite veritabanını aktarır (kulüp başına).
        İkisi de varsayılan olarak KURU çalışır: rapor + yazma denemesi, sonra geri alma.
        --apply ile yazar. Raporda hata varsa hiç yazmaz. --report dosya.json ayrıntılı rapor yazar.
        Tablo sahibi rolle (PERFORMETRE_MIGRATION_DATABASE_URL) bağlanır.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

from sqlalchemy import select

from .config import get_settings
from .db import RlsContext, new_session, set_rls_context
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


def reset_mfa(email: str) -> int:
    from sqlalchemy import delete

    from .mfa import disable_mfa
    from .models import AuditEvent, AuthSession

    db = new_session()
    try:
        user = db.scalars(select(User).where(User.email == email.strip().lower())).one_or_none()
        if user is None:
            print(f"Kullanıcı bulunamadı: {email}", file=sys.stderr)
            return 1
        disable_mfa(db, user)
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        db.add(AuditEvent(action="cli.user_reset_mfa", outcome="success", target_type="user", target_id=str(user.id)))
        db.commit()
        print(f"İki adımlı doğrulama sıfırlandı: {user.email}")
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


def _owner_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine(get_settings().migration_database_url, connect_args={"options": "-c timezone=UTC"})
    db = Session(bind=engine, autoflush=False, expire_on_commit=False)
    set_rls_context(db, RlsContext.system())
    return db


def _print_report(plan, label: str) -> None:
    rep = plan.report
    print(f"\n== {label} → kulüp '{plan.club.code}'" + (f" ({plan.club.name})" if plan.club.name else ""))
    for k, v in plan.counts().items():
        print(f"   {k:<16} {v}")
    for title, items in (("HATA", rep.errors), ("UYARI", rep.warnings), ("BİLGİ", rep.info)):
        for m in items:
            print(f"   [{title}] {m}")


def run_import(plans, *, apply: bool, club_name: str | None = None, report_path: str | None = None,
               notes: list[str] | None = None) -> int:
    """Planları yazar (ya da kuru çalıştırır). Dönüş: 0 başarılı, 1 hata."""
    from .legacy.writer import ImportRefused, write_plan

    for n in notes or []:
        print(f"[BİLGİ] {n}")
    failed = False
    summary = []
    for plan in plans:
        _print_report(plan, plan.source)
        entry = {"club": plan.club.code, "counts": plan.counts(), "errors": plan.report.errors,
                 "warnings": plan.report.warnings, "info": plan.report.info, "written": False}
        summary.append(entry)
        if plan.report.errors:
            failed = True
            continue
        db = _owner_session()
        try:
            result = write_plan(db, plan, club_name=club_name)
            if apply:
                db.commit()
                entry["written"] = True
                print(f"   ✓ yazıldı (kulüp {'oluşturuldu' if result.club_created else 'mevcuttu'})")
            else:
                db.rollback()
                print("   ✓ kuru çalıştırma: veritabanı kısıtlarıyla denendi, geri alındı (yazmak için --apply)")
        except ImportRefused as e:
            db.rollback()
            failed = True
            entry["errors"].append(str(e))
            print(f"   [HATA] {e}")
        except Exception as e:  # kısıt ihlali vb.: ayrıntıyı göster, hiçbir şey yazılmadı
            db.rollback()
            failed = True
            entry["errors"].append(f"Veritabanı reddetti: {e.__class__.__name__}: {str(e).splitlines()[0]}")
            print(f"   [HATA] {entry['errors'][-1]}")
        finally:
            db.close()
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({"apply": apply, "notes": notes or [], "clubs": summary}, f, ensure_ascii=False, indent=2)
    if failed:
        print("\nHata var: hiçbir şey yazılmadı (hatalı kulüpler)." if apply else "\nHata var: düzeltip yeniden deneyin.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="performetre_api.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-superadmin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p = sub.add_parser("reset-mfa")
    p.add_argument("--email", required=True)
    sub.add_parser("seed-dev")
    sub.add_parser("catalog-texts", help="yerleşik katalogun Türkçe metinlerini packages/i18n/catalog/tr.json'a yazar")
    p = sub.add_parser("import-xlsx")
    p.add_argument("--path", required=True)
    p.add_argument("--club", required=True, help="hedef kulüp kodu (ör. arslan-sk)")
    p.add_argument("--club-name")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--report")
    p = sub.add_parser("import-sqlite")
    p.add_argument("--path", required=True)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--report")
    args = parser.parse_args(argv)
    if args.cmd == "create-superadmin":
        return create_superadmin(args.email, args.name, None)
    if args.cmd == "reset-mfa":
        return reset_mfa(args.email)
    if args.cmd == "catalog-texts":
        from .engine.catalog_text import write_source_file

        path, count, missing = write_source_file()
        print(f"{path}: {count} metin; çevirisi eksik: " + ", ".join(f"{k} {n}" for k, n in missing.items()))
        return 0
    if args.cmd == "import-xlsx":
        from .legacy.xlsx_source import read_folder

        return run_import([read_folder(args.path, args.club)], apply=args.apply, club_name=args.club_name,
                          report_path=args.report)
    if args.cmd == "import-sqlite":
        from .legacy.sqlite_source import read_sqlite

        plans, notes = read_sqlite(args.path)
        return run_import(plans, apply=args.apply, report_path=args.report, notes=notes)
    return seed_dev()


if __name__ == "__main__":
    raise SystemExit(main())
