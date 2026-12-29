"""
Veri modeli.

Faz 0: kimlik, kulüp, üyelik, oturum, giriş denemesi, denetim kaydı.
Faz 1: sporcu, veli bağı, ölçüm oturumu, test sonucu, ilgi anketi, çalışma (tez deseni),
değişiklik kaydı. Bu tablolar kulübe aittir ve PostgreSQL satır düzeyi güvenliğiyle
(RLS, `migrations/versions/0002_*`) yalıtılır: uygulama katmanında bir süzgeç unutulsa
bile başka kulübün satırı dönmez.

İlkeler
- Birincil anahtarlar UUID (sporcu adına bağlı eski kimlik hatası tekrarlanmaz).
- Zamanlar `timestamptz` (UTC).
- Kurallar veritabanında: benzersizlik, CHECK, yabancı anahtar. Uygulama hatası
  veriyi bozamaz.
"""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSON, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class ClubRole(str, enum.Enum):
    """Kulüp içi roller. Genel yetki (`is_superadmin`) kullanıcı üzerindedir."""

    CLUB_ADMIN = "club_admin"
    COACH = "coach"
    PARENT = "parent"


CLUB_ROLES = tuple(r.value for r in ClubRole)
LOCALES = ("tr", "en", "de", "fr", "es", "ru", "ar")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    preferred_locale: Mapped[str] = mapped_column(String(5), nullable=False, server_default=text("'tr'"))
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # İki adımlı doğrulama (Faz 4): anahtar şifreli; `totp_enabled_at` doluysa etkin (kurulum bitmeden boş).
    totp_secret: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)  # aynı kod ikinci kez kullanılamaz
    # KVKK: hesap anonimleştirildi (satır denetim kaydı için kalır; giriş yapılamaz).
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        # E-posta büyük/küçük harf duyarsız benzersiz.
        Index("uq_users_email_lower", func.lower(email), unique=True),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("length(trim(full_name)) > 0", name="full_name_not_blank"),
        CheckConstraint("totp_enabled_at IS NULL OR totp_secret IS NOT NULL", name="totp_enabled_has_secret"),
        CheckConstraint("anonymized_at IS NULL OR NOT is_active", name="anonymized_is_inactive"),
        CheckConstraint(f"preferred_locale IN {LOCALES!r}", name="preferred_locale_valid"),
    )


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    country: Mapped[str] = mapped_column(String(2), nullable=False, server_default=text("'TR'"))
    # Kulüpler arası karşılaştırmaya katılım (karşılıklılık ilkesi; varsayılan kapalı).
    comparison_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # KVKK saklama süresi (yıl): son ölçümü bundan eski sporcular "Veri gizliliği" ekranında listelenir. Boş = süre yok.
    retention_years: Mapped[int | None] = mapped_column(SmallInteger)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()

    memberships: Mapped[list[Membership]] = relationship(back_populates="club", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="code_slug"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="country_iso2"),
        CheckConstraint("retention_years IS NULL OR retention_years BETWEEN 1 AND 50", name="retention_sane"),
    )


class Membership(Base):
    __tablename__ = "memberships"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(back_populates="memberships")
    club: Mapped[Club] = relationship(back_populates="memberships")

    __table_args__ = (
        UniqueConstraint("user_id", "club_id", name="uq_memberships_user_club"),
        CheckConstraint(f"role IN {CLUB_ROLES!r}", name="role_valid"),
    )


class AuthSession(Base):
    """
    Sunucu tarafı oturum. Token'ın kendisi saklanmaz; yalnız SHA-256 özeti.
    Çıkış ya da iptal = satır silinir (token anında geçersiz).
    """

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False, unique=True)
    client: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str] = mapped_column(String(400), nullable=False, server_default=text("''"))
    # Denetimli kimliğe bürünme (Faz 4e): oturum yöneticinindir; süre dolana kadar bu kullanıcının gözünden, salt okunur.
    impersonated_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    impersonation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    impersonation_reason: Mapped[str | None] = mapped_column(String(300))

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    impersonated_user: Mapped[User | None] = relationship(foreign_keys=[impersonated_user_id])

    __table_args__ = (
        CheckConstraint("client IN ('web', 'mobile')", name="client_valid"),
        CheckConstraint("num_nonnulls(impersonated_user_id, impersonation_expires_at, impersonation_reason) IN (0, 3)",
                        name="impersonation_complete"),
    )


class RecoveryCode(Base):
    """İki adımlı doğrulamanın tek kullanımlık kurtarma kodu (yalnız özet; kullanılınca satır silinir)."""

    __tablename__ = "recovery_codes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (UniqueConstraint("user_id", "code_hash", name="uq_recovery_codes_user_hash"),)


class Invitation(Base):
    """
    Kulübe davet. Bağlantıdaki token'ın yalnız SHA-256 özeti saklanır; tek kullanımlık ve süreli.
    Üyelik tablosu gibi RLS dışıdır: daveti açan kişinin henüz oturumu yoktur, satır token özetiyle bulunur;
    kulüp yöneticisi uçları kulüp kimliğiyle süzer.
    """

    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    # Veli davetinde bağlanacak sporcular; kabul anında kulüpte olup olmadıkları yeniden denetlenir.
    athlete_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False,
                                                         server_default=text("'{}'::uuid[]"))
    locale: Mapped[str] = mapped_column(String(5), nullable=False, server_default=text("'tr'"))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False, unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(f"role IN {CLUB_ROLES!r}", name="role_valid"),
        CheckConstraint(f"locale IN {LOCALES!r}", name="locale_valid"),
        CheckConstraint("role = 'parent' OR cardinality(athlete_ids) = 0", name="athletes_only_parent"),
        CheckConstraint("accepted_at IS NULL OR revoked_at IS NULL", name="single_outcome"),
        Index("uq_invitations_pending", "club_id", "email", unique=True,
              postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL")),
    )


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    ip: Mapped[str | None] = mapped_column(INET)
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        Index("ix_login_attempts_email_created", "email", "created_at"),
        Index("ix_login_attempts_ip_created", "ip", "created_at"),
    )


class AuditEvent(Base):
    """Değiştirilemez denetim kaydı: kim, ne yaptı, sonuç, nerede."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_email: Mapped[str] = mapped_column(String(320), nullable=False, server_default=text("''"))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)
    club_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clubs.id", ondelete="SET NULL"))
    target_type: Mapped[str] = mapped_column(String(40), nullable=False, server_default=text("''"))
    target_id: Mapped[str] = mapped_column(String(80), nullable=False, server_default=text("''"))
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str] = mapped_column(String(400), nullable=False, server_default=text("''"))
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("''"))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        CheckConstraint("outcome IN ('success', 'denied', 'failure')", name="outcome_valid"),
        Index("ix_audit_events_occurred", "occurred_at"),
        Index("ix_audit_events_actor", "actor_user_id", "occurred_at"),
        Index("ix_audit_events_club", "club_id", "occurred_at"),
        Index("ix_audit_events_action", "action", "occurred_at"),
    )


# ── Faz 1: kulübe ait veriler ──────────────────────────────────────────────

SEXES = ("female", "male")


def _club_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("clubs.id", ondelete="RESTRICT"), nullable=False)


def _created_in_order() -> Mapped[datetime]:
    """
    Satır başına ilerleyen zaman (clock_timestamp): aynı işlemde yazılan satırların sırası korunur
    (now() işlem boyunca sabittir). Motor satırları kayıt sırasıyla okur.
    """
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=text("clock_timestamp()"))


def _updated_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class Athlete(Base):
    """
    Sporcu. Kimlik UUID'dir; ad yalnız gösterim içindir (eski sistemde ad kimlikti — O1).
    `profile_age` eski kayıttaki sabit "Yaş"tır: ölçüm yaşı için tek başına kullanılmaz (38p),
    önce ölçüm satırındaki yaş, sonra doğum tarihi.
    """

    __tablename__ = "athletes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default=text("''"))
    sex: Mapped[str] = mapped_column(String(6), nullable=False)
    birth_date: Mapped[date | None] = mapped_column(Date)
    profile_age: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    sport: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    level: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    weekly_training: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    training_info_date: Mapped[date | None] = mapped_column(Date)
    group_name: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    # Eski kaynaktaki tam ad ("Ad Soyad"): göçte eşleştirme ve iz sürme için.
    legacy_name: Mapped[str] = mapped_column(String(220), nullable=False, server_default=text("''"))
    # Tanınmayan kaynak sütunları kaybolmasın diye.
    extra: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # KVKK: kimliği silindi, ölçümler kimliksiz kaldı (geri alınamaz; düzenlenmez, arşivden çıkmaz).
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_in_order()
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (
        UniqueConstraint("id", "club_id", name="uq_athletes_id_club"),
        CheckConstraint(f"sex IN {SEXES!r}", name="sex_valid"),
        CheckConstraint("length(trim(first_name)) > 0", name="first_name_not_blank"),
        CheckConstraint("birth_date IS NULL OR birth_date BETWEEN DATE '1900-01-01' AND DATE '2100-01-01'", name="birth_date_sane"),
        CheckConstraint("height_cm IS NULL OR height_cm BETWEEN 30 AND 260", name="height_sane"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 5 AND 300", name="weight_sane"),
        CheckConstraint("profile_age IS NULL OR profile_age BETWEEN 2 AND 110", name="profile_age_sane"),
        CheckConstraint("jsonb_typeof(extra) = 'object'", name="extra_object"),
        CheckConstraint("anonymized_at IS NULL OR (birth_date IS NULL AND legacy_name = '' AND archived_at IS NOT NULL)",
                        name="anonymized_has_no_identity"),
        Index("ix_athletes_club_name", "club_id", func.lower(last_name), func.lower(first_name)),
    )


class Guardianship(Base):
    """Veli ↔ sporcu bağı. Veli yalnız bağlı olduğu sporcuyu görür (RLS de uygular)."""

    __tablename__ = "guardianships"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    athlete_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        ForeignKeyConstraint(["athlete_id", "club_id"], ["athletes.id", "athletes.club_id"],
                             name="fk_guardianships_athlete_club", ondelete="CASCADE", deferrable=True, initially="IMMEDIATE"),
        UniqueConstraint("user_id", "athlete_id", name="uq_guardianships_user_athlete"),
        Index("ix_guardianships_athlete", "athlete_id"),
    )


class Study(Base):
    """Çalışma (tez deseni): gruplar, ölçüm zamanları, sıralı testler — `design` içinde."""

    __tablename__ = "studies"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    design: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (
        UniqueConstraint("id", "club_id", name="uq_studies_id_club"),
        Index("uq_studies_club_name", "club_id", func.lower(name), unique=True),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("jsonb_typeof(design) = 'object'", name="design_object"),
    )


class TestSession(Base):
    """Ölçüm oturumu (test günü). Eski sistemde yalnız addı ("çalışma · zaman")."""

    __test__ = False  # pytest bunu test sınıfı sanmasın
    __tablename__ = "test_sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    held_on: Mapped[date | None] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    administrator: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    study_id: Mapped[uuid.UUID | None] = mapped_column()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        UniqueConstraint("id", "club_id", name="uq_test_sessions_id_club"),
        Index("uq_test_sessions_club_name", "club_id", func.lower(name), unique=True),
        ForeignKeyConstraint(["study_id", "club_id"], ["studies.id", "studies.club_id"],
                             name="fk_test_sessions_study_club", ondelete="RESTRICT"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
    )


class TestResult(Base):
    """
    Bir sporcuya bir testin bir kez uygulanışı (eski tablodaki bir satır).

    `methods`: kamerayla ölçülen değişkenler → ölçüm bilgisi (schemas.MeasureMethod); elle girişte boş. Motor okumaz.
    `measures`: değişken adı → sayı ya da metin (ör. {"Deneme 1 (cm)": 24, "En İyi Değer (cm)": 26}).
    Türü JSONB değil JSON: anahtar SIRASI korunur (JSONB yeniden sıralar). Bilimsel motor değişkenleri
    sütun sırasıyla dolaşır; sıra eski tablodaki gibi kalmalı (motor regresyon testi denetler).
    Değişken adları test kataloğundakiyle aynıdır; bilimsel motor bu satırı olduğu gibi okur.
    Silme yumuşaktır (`deleted_at`): değişiklik kaydı ve geri alma için satır kalır.
    """

    __test__ = False
    __tablename__ = "test_results"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    athlete_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    session_id: Mapped[uuid.UUID | None] = mapped_column()
    test_name: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    battery: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    branch: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    measured_on: Mapped[date] = mapped_column(Date, nullable=False)
    age_at_test: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    location: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    administrator: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    measures: Mapped[dict] = mapped_column(JSON, nullable=False)
    methods: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    source: Mapped[str] = mapped_column(String(80), nullable=False, server_default=text("'api'"))
    source_row: Mapped[int | None] = mapped_column()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_in_order()
    updated_at: Mapped[datetime] = _updated_at()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        ForeignKeyConstraint(["athlete_id", "club_id"], ["athletes.id", "athletes.club_id"],
                             name="fk_test_results_athlete_club", ondelete="RESTRICT", deferrable=True, initially="IMMEDIATE"),
        ForeignKeyConstraint(["session_id", "club_id"], ["test_sessions.id", "test_sessions.club_id"],
                             name="fk_test_results_session_club", ondelete="RESTRICT"),
        CheckConstraint("json_typeof(measures) = 'object'", name="measures_object"),
        CheckConstraint("methods IS NULL OR json_typeof(methods) = 'object'", name="methods_object"),
        CheckConstraint("length(trim(test_name)) > 0", name="test_name_not_blank"),
        CheckConstraint("age_at_test IS NULL OR age_at_test BETWEEN 2 AND 110", name="age_sane"),
        CheckConstraint("deleted_by IS NULL OR deleted_at IS NOT NULL", name="deleted_by_needs_deleted_at"),
        Index("ix_test_results_athlete", "athlete_id", "measured_on"),
        Index("ix_test_results_club_test", "club_id", "test_name", "measured_on"),
        Index("ix_test_results_session", "session_id"),
    )


class InterestSurvey(Base):
    """İlgi anketi yanıtları (madde kodu → yanıt)."""

    __tablename__ = "interest_surveys"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    athlete_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    surveyed_on: Mapped[date] = mapped_column(Date, nullable=False)
    survey: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    answers: Mapped[dict] = mapped_column(JSON, nullable=False)  # madde sırası korunur (bkz. TestResult)
    created_at: Mapped[datetime] = _created_in_order()

    __table_args__ = (
        ForeignKeyConstraint(["athlete_id", "club_id"], ["athletes.id", "athletes.club_id"],
                             name="fk_interest_surveys_athlete_club", ondelete="CASCADE", deferrable=True, initially="IMMEDIATE"),
        CheckConstraint("json_typeof(answers) = 'object'", name="answers_object"),
        Index("ix_interest_surveys_athlete", "athlete_id", "surveyed_on"),
    )


class ChangeLogEntry(Base):
    """
    Kayıt düzeltme geçmişi (değer düzelt, taşı, sil, geri al, içe aktarma). Yalnız eklenir: tetikleyici
    UPDATE/DELETE'i reddeder; tek istisna bağlı satır silindiğinde yabancı anahtarın NULL'a çekilmesidir.
    """

    __tablename__ = "change_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    club_id: Mapped[uuid.UUID] = _club_fk()
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    result_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("test_results.id", ondelete="SET NULL"))
    athlete_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("athletes.id", ondelete="SET NULL"))
    field: Mapped[str] = mapped_column(String(200), nullable=False, server_default=text("''"))
    old_value: Mapped[dict | list | str | int | float | None] = mapped_column(JSONB)
    new_value: Mapped[dict | list | str | int | float | None] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))

    __table_args__ = (
        CheckConstraint("action IN ('correct', 'move', 'delete', 'restore', 'import')", name="action_valid"),
        Index("ix_change_log_club_occurred", "club_id", "occurred_at"),
        Index("ix_change_log_result", "result_id"),
    )


class SessionDraft(Base):
    """
    Saha modundaki Test Oturumu taslağı (eski `oturum_taslagi.json`). Ölçüm sırasında her değişiklikte sunucuya
    yazılır; tablet kapansa da kaybolmaz. `version` iyimser eşzamanlılık içindir: iki cihaz aynı taslağı
    yazarsa eski sürümle gelen yazma 409 alır (sessizce üzerine yazılmaz). `client_id` istemcinin ürettiği
    kimliktir: çevrimdışı oluşturulan taslak bağlantı gelince iki kez oluşmaz.
    Gönderilince (`submitted`) sonuçlar `test_results`'a yazılır ve taslak salt okunur kalır.

    `payload` biçimi (sessions_service.DraftPayload): testler, sporcu kimlikleri, oturum bilgisi,
    değerler {sporcu: {test: {değişken: "metin"}}}, notlar, durum (done/absent), konum.
    """

    __tablename__ = "session_drafts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    club_id: Mapped[uuid.UUID] = _club_fk()
    client_id: Mapped[uuid.UUID | None] = mapped_column()
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(nullable=False, server_default=text("1"))
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'open'"))
    submitted_session_id: Mapped[uuid.UUID | None] = mapped_column()
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (
        ForeignKeyConstraint(["submitted_session_id", "club_id"], ["test_sessions.id", "test_sessions.club_id"],
                             name="fk_session_drafts_session_club", ondelete="RESTRICT"),
        CheckConstraint("status IN ('open', 'submitted')", name="status_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload_object"),
        CheckConstraint("(status = 'submitted') = (submitted_session_id IS NOT NULL AND submitted_at IS NOT NULL)",
                        name="submitted_consistent"),
        Index("uq_session_drafts_club_client", "club_id", "client_id", unique=True,
              postgresql_where=text("client_id IS NOT NULL")),
        Index("ix_session_drafts_club_status", "club_id", "status", "updated_at"),
    )


# ── Faz 4c: katalog ve norm sürümleri (kulübe ait değil; RLS dışı) ─────────


class CatalogRelease(Base):
    """Yayınlanmış katalog/norm sürümü: yerleşik içeriğe göre farkların TAMAMI. Değiştirilemez, silinemez (tetikleyici)."""

    __tablename__ = "catalog_releases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    published_at: Mapped[datetime] = _created_at()
    published_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(String(1000), nullable=False, server_default=text("''"))
    # JSON (JSONB değil): eklenen testlerin sırası korunur.
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Bir önceki sürüme göre değişenler (gösterim için): [{"kind": "norm_changed", "name": …, "fields": […]}]
    changes: Mapped[list] = mapped_column(JSON, nullable=False)


class CatalogDraft(Base):
    """Yayınlanmamış değişiklikler: tek satır (id = 1). `version` iyimser eşzamanlılık içindir (iki yönetici)."""

    __tablename__ = "catalog_draft"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    version: Mapped[int] = mapped_column(nullable=False, server_default=text("1"))
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (CheckConstraint("id = 1", name="single_row"),
                      CheckConstraint("version >= 1", name="version_positive"))


class TextOverride(Base):
    """Arayüz/rapor metninde yöneticinin düzeltmesi ve gözden geçirme işareti (Faz 4d); yerleşik metin depodaki dosyada."""

    __tablename__ = "text_overrides"

    area: Mapped[str] = mapped_column(String(16), primary_key=True)
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    locale: Mapped[str] = mapped_column(String(5), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)  # NULL: yerleşik metin geçerli, yalnız gözden geçirildi
    reviewed: Mapped[str | None] = mapped_column(String(32))  # bakılan kaynak + çevirinin parmak izi
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (CheckConstraint("area IN ('messages', 'reports', 'catalog')", name="area"),
                      CheckConstraint("value IS NOT NULL OR reviewed IS NOT NULL", name="not_empty"))


class TextRevision(Base):
    """Metin değişikliklerinin geçmişi (yalnız ekleme). En büyük `id`, süreçlerin gördüğü sürüm numarasıdır."""

    __tablename__ = "text_revisions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    area: Mapped[str] = mapped_column(String(16), nullable=False)
    key: Mapped[str] = mapped_column(String(160), nullable=False)
    locale: Mapped[str] = mapped_column(String(5), nullable=False)
    action: Mapped[str] = mapped_column(String(10), nullable=False)  # edit | revert | review | import
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reviewed: Mapped[bool] = mapped_column(nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = _created_at()

    __table_args__ = (Index("ix_text_revisions_text", "area", "key", "locale", "id"),)


# ── Faz 4e: sistem (kulübe ait değil; RLS dışı) ────────────────────────────


class SystemSetting(Base):
    """Yöneticinin sistem ayarları: brand, smtp, features, backup (biçim ve denetim: settings_service)."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = _updated_at()


class BrandLogo(Base):
    """Kurum logosu (tek satır; PNG ya da JPEG, en çok 512 KB)."""

    __tablename__ = "brand_logo"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    content_type: Mapped[str] = mapped_column(String(20), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = _updated_at()

    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("content_type IN ('image/png', 'image/jpeg')", name="type"),
        CheckConstraint("octet_length(data) <= 524288", name="size"),
    )


class ServiceStatus(Base):
    """Arka plan hizmetlerinin son durumu: `backup` (yedek hizmetinin nabzı), `email` (son gönderim)."""

    __tablename__ = "service_status"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    detail: Mapped[str] = mapped_column(String(300), nullable=False, server_default=text("''"))
    seen_at: Mapped[datetime] = _created_at()


class BackupRun(Base):
    """Yedek kaydı. API yalnız satır açar (istek); sonucu ayrı yedek hizmeti yazar (deploy/backup/worker.sh)."""

    __tablename__ = "backup_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'queued'"))
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_at()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_name: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))
    schema_revision: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("kind IN ('manual', 'scheduled')", name="kind"),
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed', 'expired')", name="status"),
        CheckConstraint("file_name IS NULL OR file_name ~ '^performetre_[0-9]{8}-[0-9]{6}_[0-9a-f]{8}[.]dump$'",
                        name="file_name"),
        CheckConstraint("status <> 'done' OR (file_name IS NOT NULL AND size_bytes IS NOT NULL AND sha256 IS NOT NULL)",
                        name="done_has_file"),
        Index("ix_backup_runs_created", "created_at"),
        Index("uq_backup_runs_active", text("(true)"), unique=True,
              postgresql_where=text("status IN ('queued', 'running')")),
    )
