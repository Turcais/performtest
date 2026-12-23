"""
Veritabanı bağlantısı, oturum fabrikası ve satır düzeyi güvenlik (RLS) bağlamı.

RLS bağlamı (`RlsContext`) bir SQLAlchemy oturumunun `info` sözlüğünde durur ve her işlemin
başında `set_config(..., true)` ile (yalnız o işlem için) PostgreSQL'e yazılır. Bağlam yoksa
hiçbir ayar yazılmaz ve kulübe ait tablolar boş görünür (kapalı varsayılan).
"""
from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import MetaData, create_engine, event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import DeclarativeBase, Session, SessionTransaction, sessionmaker

from .config import get_settings

# Kısıt adları sabit: Alembic göçleri ortamdan bağımsız aynı adları üretir.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@dataclass(frozen=True)
class RlsContext:
    """Veritabanının satır süzgecine verilen kimlik: kim, hangi kulüplerde personel/veli, sistem yöneticisi mi."""

    user_id: uuid.UUID | None = None
    staff_club_ids: frozenset[uuid.UUID] = frozenset()
    parent_club_ids: frozenset[uuid.UUID] = frozenset()
    superadmin: bool = False
    # Kimliğe bürünme: işlem PostgreSQL'de salt okunur açılır; yazan uç unutulsa bile veritabanı reddeder.
    read_only: bool = False

    @classmethod
    def system(cls) -> RlsContext:
        """Göç/içe aktarma araçları için: bütün kulüpler. Yalnız sunucu tarafı araçlarda kullanılır."""
        return cls(superadmin=True)

    def settings(self) -> dict[str, str]:
        return {
            "app.user_id": str(self.user_id) if self.user_id else "",
            "app.staff_club_ids": _uuid_array(self.staff_club_ids),
            "app.parent_club_ids": _uuid_array(self.parent_club_ids),
            "app.superadmin": "on" if self.superadmin else "",
        }


def _uuid_array(ids: Iterable[uuid.UUID]) -> str:
    # uuid.UUID'nin str'i yalnız onaltılık ve tire içerir: dizi sözdizimini bozamaz.
    return "{" + ",".join(sorted(str(uuid.UUID(str(i))) for i in ids)) + "}"


_RLS_KEY = "rls"
_SET_CONTEXT = text(
    "SELECT set_config('app.user_id', :u, true), set_config('app.staff_club_ids', :s, true), "
    "set_config('app.parent_club_ids', :p, true), set_config('app.superadmin', :a, true)"
)


def _apply(connection: Connection, ctx: RlsContext) -> None:
    v = ctx.settings()
    connection.execute(_SET_CONTEXT, {"u": v["app.user_id"], "s": v["app.staff_club_ids"],
                                      "p": v["app.parent_club_ids"], "a": v["app.superadmin"]})
    if ctx.read_only:
        connection.execute(text("SET TRANSACTION READ ONLY"))


def set_rls_context(db: Session, ctx: RlsContext) -> None:
    """
    Oturumun RLS bağlamını kurar. Sonraki her işlemde otomatik uygulanır; işlem zaten açıksa
    (ör. kimlik çözülürken sorgu yapıldıysa) hemen de uygulanır.
    """
    db.info[_RLS_KEY] = ctx
    if db.in_transaction():
        _apply(db.connection(), ctx)


@event.listens_for(Session, "after_begin")
def _rls_after_begin(session: Session, transaction: SessionTransaction, connection: Connection) -> None:
    ctx = session.info.get(_RLS_KEY)
    if ctx is not None:
        _apply(connection, ctx)


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    # Bütün zamanlar UTC: sunucu saat diliminden bağımsız.
    connect_args: dict[str, object] = {"options": "-c timezone=UTC"}
    if settings.db_transaction_pooler:
        connect_args["prepare_threshold"] = None
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        future=True,
        connect_args=connect_args,
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def new_session() -> Session:
    return _session_factory()()


def get_db() -> Iterator[Session]:
    """
    İstek başına bir veritabanı oturumu.

    Yazan uç noktalar `db.commit()`'i AÇIKÇA, yanıtı döndürmeden önce çağırır;
    böylece istemci "başarılı" yanıtı aldığında veri kesin yazılmıştır.
    Kapanışta işlenmemiş ne varsa geri alınır.
    """
    db = new_session()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def database_role_problems(connection: Connection) -> list[str]:
    """
    API'nin bağlandığı rolün RLS'i aşıp aşamayacağını denetler. Boş liste = güvenli.
    Süper kullanıcı ve BYPASSRLS her politikayı aşar; tablo sahibi FORCE sayesinde aşamaz ama
    RLS'i kapatabilir (ALTER TABLE), bu yüzden o da reddedilir.
    """
    row = connection.execute(text(
        "SELECT r.rolsuper, r.rolbypassrls, "
        "       (SELECT count(*) FROM pg_tables t WHERE t.schemaname = 'public' AND t.tableowner = current_user) "
        "FROM pg_roles r WHERE r.rolname = current_user"
    )).one()
    problems = []
    if row[0]:
        problems.append("veritabanı rolü süper kullanıcı")
    if row[1]:
        problems.append("veritabanı rolü BYPASSRLS yetkili")
    if row[2]:
        problems.append("veritabanı rolü tabloların sahibi (göç rolüyle değil, uygulama rolüyle bağlanın)")
    return problems
