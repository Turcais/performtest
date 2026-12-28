"""
Uygulama yapılandırması.

Bütün değerler ortam değişkenlerinden (`PERFORMETRE_` önekli) okunur.
Üretimde (`PERFORMETRE_ENV=production`) güvenlik açısından kritik değerler
verilmezse uygulama BAŞLAMAZ — sessizce güvensiz bir varsayılana düşmez.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "production"]

# İki veritabanı rolü (Faz 1):
# - uygulama rolü `performetre_app`: yalnız veri okur/yazar; tablo sahibi değildir, RLS'yi aşamaz.
# - sahip rol `performetre`: göçleri (Alembic) ve içe aktarma aracını çalıştırır.
_DEV_DATABASE_URL = "postgresql+psycopg://performetre_app:performetre_app_dev@localhost:5432/performetre"
_DEV_MIGRATION_DATABASE_URL = "postgresql+psycopg://performetre:performetre_dev@localhost:5432/performetre"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PERFORMETRE_", env_file=".env", extra="ignore")

    env: Environment = "development"
    app_name: str = "Performetre"

    # API'nin bağlandığı rol (uygulama rolü).
    database_url: str = _DEV_DATABASE_URL
    # Göç ve içe aktarma (sahip rol). API kapsayıcısına verilmez; ayrı `migrate` hizmeti kullanır.
    migration_database_url: str = Field(default=_DEV_MIGRATION_DATABASE_URL, repr=False)
    # Göçün yetki verdiği uygulama rolünün adı.
    app_db_role: str = "performetre_app"
    # Bağlantı havuzu (süreç başına). Az bağlantı veren barındırmada (ör. ücretsiz demo) küçültülür.
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    # Bağlantıyı işlem başına paylaştıran havuz (Supabase/PgBouncer "transaction" kipi): hazır deyim kullanılamaz.
    # RLS bağlamı zaten işlem içinde kurulur (db._apply), bu kipte de geçerlidir.
    db_transaction_pooler: bool = False

    # Oturum çerezleri ve CSRF token'ı için ek gizli değer (HMAC). Üretimde zorunlu.
    secret_key: str = Field(default="", repr=False)

    # Tarayıcıdan API'ye istek atabilecek kökenler (virgülle ayrılmış).
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # Oturum süreleri
    session_idle_minutes: int = 12 * 60
    # Mobilde token telefonun güvenli deposunda; sahada günlerce bağlantı olmayabilir. Mutlak süre yine geçerli.
    mobile_session_idle_minutes: int = 7 * 24 * 60
    session_absolute_days: int = 30
    superadmin_session_absolute_hours: int = 12

    # Giriş sınırlama
    login_max_failures_per_account: int = 5
    login_max_failures_per_ip: int = 30
    login_window_minutes: int = 15

    # Sistem yöneticisi iki adımlı doğrulamayı kurmadan hiçbir ekranı kullanamaz. Üretimde kapatılamaz.
    superadmin_mfa_required: bool = True

    # Kulüp daveti bağlantısının geçerlilik süresi
    invitation_days: int = Field(default=7, ge=1, le=30)

    # Kullanıcıların tarayıcıda açtığı adres (e-postadaki bağlantılar). Boşsa ilk izinli köken.
    public_url: str = ""

    # Yedek hizmetinin dosyaları koyduğu klasör (API yalnız okur). Boşsa yedek indirilemez.
    backup_dir: str = ""

    # "Bu kullanıcı gibi gör" en çok bu kadar sürer.
    impersonation_minutes: int = Field(default=30, ge=5, le=60)

    # Çerezler
    cookie_secure: bool = True
    cookie_domain: str | None = None

    # Güvenilir ters vekil (nginx/caddy) arkasında X-Forwarded-For okunur mu?
    trust_proxy_headers: bool = False

    # Sunucuda PDF (Faz 3): başsız Chromium. Boşsa PATH'te aranır (chromium, google-chrome …); yoksa PDF 503.
    chromium_path: str = ""
    pdf_timeout_seconds: int = 20
    pdf_max_concurrent: int = 2

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip().rstrip("/") for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _production_guard(self) -> "Settings":
        if self.env == "production":
            problems: list[str] = []
            if len(self.secret_key) < 32:
                problems.append("PERFORMETRE_SECRET_KEY en az 32 karakter olmalı")
            if self.database_url in (_DEV_DATABASE_URL, _DEV_MIGRATION_DATABASE_URL):
                problems.append("PERFORMETRE_DATABASE_URL verilmeli")
            if not self.cors_origins:
                problems.append("PERFORMETRE_CORS_ORIGINS verilmeli (ör. https://app.performetre.com)")
            if "*" in self.cors_origins:
                problems.append("PERFORMETRE_CORS_ORIGINS '*' olamaz")
            if not self.cookie_secure:
                problems.append("Üretimde PERFORMETRE_COOKIE_SECURE kapatılamaz")
            if not self.superadmin_mfa_required:
                problems.append("Üretimde PERFORMETRE_SUPERADMIN_MFA_REQUIRED kapatılamaz")
            if problems:
                raise ValueError("Güvensiz üretim yapılandırması: " + "; ".join(problems))
        elif not self.secret_key:
            # Geliştirme/test: her çalıştırmada rastgele; kalıcı değil, bilinçli olarak.
            import secrets

            object.__setattr__(self, "secret_key", secrets.token_urlsafe(48))
        return self

    @property
    def web_url(self) -> str:
        return (self.public_url or next(iter(self.cors_origins), "http://localhost:3000")).rstrip("/")

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
