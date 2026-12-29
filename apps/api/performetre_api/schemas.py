"""İstek/yanıt şemaları. İstek şemaları `extra="forbid"`: beklenmeyen alan (ör. `is_superadmin`) reddedilir — toplu atama engeli."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .accents import Accent

Locale = Literal["tr", "en", "de", "fr", "es", "ru", "ar"]
Role = Literal["club_admin", "coach", "parent"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── Kimlik doğrulama ───────────────────────────────────────────────────────


class LoginIn(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    # İki adımlı doğrulama açıksa: uygulamadaki 6 haneli kod ya da bir kurtarma kodu.
    mfa_code: str | None = Field(default=None, min_length=6, max_length=40)
    client: Literal["web", "mobile"] = "web"

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ClubRef(OutModel):
    id: uuid.UUID
    code: str
    name: str


class MembershipOut(OutModel):
    club: ClubRef
    role: Role


class MeOut(OutModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_superadmin: bool
    preferred_locale: Locale
    must_change_password: bool
    mfa_enabled: bool
    # Sistem yöneticisi: iki adımlı doğrulama kurulmadan öbür uçlar 403 (auth.mfa_setup_required).
    mfa_setup_required: bool
    memberships: list[MembershipOut]
    # Yöneticinin açık bıraktığı özellikler (ekran kapalı olanı göstermez; uç ayrıca reddeder).
    features: "FeaturesOut"
    # Dolu ise bu oturum sistem yöneticisinindir ve ekran `user`'ın gözünden, salt okunurdur.
    impersonation: "ImpersonationOut | None" = None


class LoginOut(BaseModel):
    user: MeOut
    # Yalnız client="mobile" için dolu; web'de token yalnız HttpOnly çerezde.
    token: str | None = None
    expires_at: datetime


class MeUpdateIn(StrictModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    preferred_locale: Locale | None = None


class PasswordChangeIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class MfaSetupIn(StrictModel):
    password: str = Field(min_length=1, max_length=256)


class MfaSetupOut(BaseModel):
    secret: str  # elle girmek için base32
    otpauth_uri: str  # karekod içeriği (web kendi içinde çizer; dışarı gönderilmez)


class MfaConfirmIn(StrictModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class MfaReauthIn(StrictModel):
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=40)


class RecoveryCodesOut(BaseModel):
    # YALNIZ bir kez gösterilir.
    recovery_codes: list[str]


# ── Kulüp ekibi ve davetler ────────────────────────────────────────────────


class LinkedAthleteOut(OutModel):
    id: uuid.UUID
    first_name: str
    last_name: str


class TeamMemberOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: Role
    is_active: bool
    is_self: bool
    joined_at: datetime
    athletes: list[LinkedAthleteOut]  # yalnız veli


class TeamMemberUpdateIn(StrictModel):
    role: Role | None = None
    # Velinin bağlı olduğu sporcuların TAM listesi (yalnız veli rolünde).
    athlete_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


class InvitationCreateIn(StrictModel):
    email: EmailStr
    role: Role
    athlete_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    locale: Locale = "tr"

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    locale: Locale
    created_at: datetime
    expires_at: datetime
    expired: bool
    athletes: list[LinkedAthleteOut]


class InvitationCreatedOut(BaseModel):
    invitation: InvitationOut
    # YALNIZ bir kez döner; bağlantı web'de kurulur: /<dil>/invite#<token>
    token: str
    # Bağlantı davetliye e-postayla gitti mi (kapalıysa ya da gidemediyse elle iletilir).
    email: Literal["sent", "failed", "off", "limited"] = "off"


class InvitationTokenIn(StrictModel):
    token: str = Field(min_length=20, max_length=200)


class InvitationPreviewOut(BaseModel):
    club_name: str
    email: str
    role: Role
    account_exists: bool
    expires_at: datetime


class InvitationRegisterIn(InvitationTokenIn):
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=256)
    preferred_locale: Locale = "tr"


class SessionOut(OutModel):
    id: uuid.UUID
    client: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    ip: str | None
    user_agent: str
    current: bool = False


# ── Yönetim: kullanıcılar ──────────────────────────────────────────────────


class MembershipIn(StrictModel):
    club_id: uuid.UUID
    role: Role


class AdminUserOut(OutModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_superadmin: bool
    is_active: bool
    preferred_locale: Locale
    must_change_password: bool
    mfa_enabled: bool
    anonymized_at: datetime | None
    created_at: datetime
    last_login_at: datetime | None
    memberships: list[MembershipOut]


class UserListOut(BaseModel):
    items: list[AdminUserOut]
    total: int


class UserCreateIn(StrictModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    is_superadmin: bool = False
    preferred_locale: Locale = "tr"
    memberships: list[MembershipIn] = Field(default_factory=list, max_length=50)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class UserCreatedOut(BaseModel):
    user: AdminUserOut
    # Geçici parola YALNIZ bir kez gösterilir; ilk girişte değiştirilmesi zorunludur.
    temporary_password: str


class UserUpdateIn(StrictModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None
    is_superadmin: bool | None = None
    preferred_locale: Locale | None = None


class MembershipsReplaceIn(StrictModel):
    memberships: list[MembershipIn] = Field(max_length=50)


class TemporaryPasswordOut(BaseModel):
    temporary_password: str


# ── Yönetim: kulüpler ──────────────────────────────────────────────────────


class ClubOut(OutModel):
    id: uuid.UUID
    code: str
    name: str
    city: str
    country: str
    comparison_consent: bool
    archived_at: datetime | None
    created_at: datetime
    member_count: int = 0


class ClubCreateIn(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
    city: str = Field(default="", max_length=120)
    country: str = Field(default="TR", pattern=r"^[A-Z]{2}$")
    comparison_consent: bool = False


class ClubUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    comparison_consent: bool | None = None
    archived: bool | None = None


# ── Denetim ────────────────────────────────────────────────────────────────


class AuditEventOut(OutModel):
    id: int
    occurred_at: datetime
    actor_user_id: uuid.UUID | None
    actor_email: str
    action: str
    outcome: str
    club_id: uuid.UUID | None
    target_type: str
    target_id: str
    ip: str | None
    request_id: str
    details: dict

    @field_validator("ip", mode="before")
    @classmethod
    def _ip_str(cls, v: object) -> object:
        return None if v is None else str(v)


class AuditPageOut(BaseModel):
    items: list[AuditEventOut]
    next_before_id: int | None


# ── Pano ───────────────────────────────────────────────────────────────────


class OverviewOut(BaseModel):
    clubs_active: int
    clubs_archived: int
    users_active: int
    users_inactive: int
    sessions_active: int
    failed_logins_24h: int
    denied_24h: int


class DashboardOut(BaseModel):
    user: MeOut
    overview: OverviewOut | None
    recent_activity: list[AuditEventOut]


# ── Faz 1: sporcu, sonuç, motor ─────────────────────────────────────────────


class AthleteOut(OutModel):
    id: uuid.UUID
    club_id: uuid.UUID
    first_name: str
    last_name: str
    sex: Literal["female", "male"]
    birth_date: date | None
    profile_age: float | None
    sport: str
    level: str
    group_name: str
    height_cm: float | None
    weight_kg: float | None
    weekly_training: str
    training_info_date: date | None
    archived_at: datetime | None
    anonymized_at: datetime | None


class AthleteListOut(BaseModel):
    items: list[AthleteOut]
    total: int


class SessionRefOut(OutModel):
    id: uuid.UUID
    name: str
    held_on: date | None


class ResultOut(BaseModel):
    id: uuid.UUID
    test_name: str
    category: str
    battery: str
    measured_on: date
    age_at_test: float | None
    session: SessionRefOut | None
    measures: dict[str, Any]
    methods: Methods | None = None
    notes: str


MeasureValue = Annotated[float | Annotated[str, Field(max_length=100)], Field(union_mode="left_to_right")]


class EvaluateIn(StrictModel):
    """Bir ölçümü kaydetmeden değerlendirir: türetilen değerler ve olağandışı değer uyarıları."""

    test_name: str = Field(min_length=1, max_length=300)
    measured_on: date
    values: dict[Annotated[str, Field(min_length=1, max_length=200)], MeasureValue] = Field(max_length=100)


class EvaluateOut(BaseModel):
    derived: dict[str, Any]
    derived_notes: list[str]
    age_at_test: float | None
    warnings: list[PlausibilityWarningOut]


class PlausibilityWarningOut(BaseModel):
    """
    Olağandışı değer uyarısı (kayıt ENGELLENMEZ). kind: norm (yaş/cinsiyet normunda ≈P1–P99 dışı), world_record
    (fiziksel olarak olası değil), previous (sporcunun önceki ölçümünün ×3'ü üstü / ÷3'ü altı). Metni istemci
    kullanıcının dilinde kurar; `text_tr` eski uygulamanın metnidir.
    """

    kind: Literal["norm", "world_record", "previous"]
    test: str
    variable: str
    value: float
    unit: str
    low: float | None = None
    high: float | None = None
    norm_age: float | None = None
    sex: Literal["female", "male"] | None = None
    birth_quarter: int | None = None
    record: float | None = None
    record_holder: str | None = None
    previous: float | None = None
    previous_date: str | None = None
    direction: Literal["above", "below"] | None = None
    text_tr: str


# ── Faz 2: katalog ─────────────────────────────────────────────────────────

CatalogCard = Literal["max_strength", "power", "muscular_endurance", "speed", "agility", "aerobic", "flexibility",
                      "balance", "body_size", "other"]
Component = Literal["anthropometry", "flexibility", "speed_agility", "power", "strength", "muscular_endurance", "cardio"]


class CatalogTestOut(BaseModel):
    name: str
    category: str
    battery: str | None
    branch: str | None
    quality: str | None
    card: CatalogCard
    component: Component | None
    variables: list[str]
    norm: Literal["norm", "sample", "none"]
    has_visual: bool
    age_range: list[int] | None
    bulk_entry: bool
    entry: Literal["standard", "swft"]
    # Sistem yöneticisi kullanıma kapattı: yeni oturumda seçilemez, eski kayıtlar ve raporlar etkilenmez.
    closed: bool


class CatalogShelfOut(BaseModel):
    category: str
    battery: str | None
    branch: str | None


class CatalogDetailOut(CatalogTestOut):
    protocol: str
    steps: str
    source: str
    battery_info: dict[str, str]
    visual_note: str | None
    no_visual_reason: str | None
    shelves: list[CatalogShelfOut]


class CatalogCategoryOut(BaseModel):
    name: str
    count: int


class CatalogCardOut(BaseModel):
    code: CatalogCard
    count: int


class CatalogLabelsOut(BaseModel):
    """Türkçe ad → istenen dildeki karşılığı (test, raf, değişken). Kayıtlarda ve isteklerde hep Türkçe ad kullanılır."""

    labels: dict[str, str]
    units: dict[str, str]  # Türkçe birim → karşılığı ("sn" → "s"); yalnız değişenler


class FigureTrackOut(BaseModel):
    role: Literal["olculen", "partner", "iz"]
    view: Literal["side", "front", "back"]
    water: bool
    spin: list[float] | None
    t: list[float]
    ch: dict[str, float | list[float]]


class FigureStageOut(BaseModel):
    back: str
    front: str
    figures: list[FigureTrackOut]


class CatalogStageOut(BaseModel):
    """Üç boyutlu gösterim: figürsüz sahne katmanları ve figürlerin hareketi (engine/figure.py)."""
    duration: float
    moving: FigureStageOut
    still: FigureStageOut


class CatalogVisualOut(BaseModel):
    name: str
    animated: str
    static: str
    note: str
    stage: CatalogStageOut | None = None


class OrderWarningsIn(StrictModel):
    tests: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(max_length=60)


class OrderWarningOut(BaseModel):
    earlier: str
    earlier_component: Component
    later: str
    later_component: Component


# ── Faz 2: sporcu yazma ve toplu içe aktarma ───────────────────────────────

Text120 = Annotated[str, Field(max_length=120)]


class AthleteIn(StrictModel):
    """Eksik/geçersiz alanlar 422 `athletes.invalid` ile alan alan döner (biçim denetimi `check`'te, tek yerde)."""

    first_name: str = Field(default="", max_length=100)
    last_name: str = Field(default="", max_length=100)
    sex: Literal["female", "male"] | None = None
    birth_date: date | None = None
    age: float | None = Field(default=None, ge=0, le=150)
    sport: Text120 = ""
    level: Text120 = ""
    height_cm: float | None = Field(default=None, ge=0, le=400)
    weight_kg: float | None = Field(default=None, ge=0, le=400)
    group_name: Text120 = ""
    weekly_training: Text120 = "Bilinmiyor"
    confirm_warnings: bool = False


class FieldProblemOut(BaseModel):
    field: str
    code: str
    limit: float | None = None


class AthleteCheckOut(BaseModel):
    errors: list[FieldProblemOut]
    warnings: list[dict[str, Any]]
    duplicates: list[uuid.UUID]
    first_name: str
    last_name: str
    age: float | None


class OptionOut(BaseModel):
    code: str
    value: str


class AthleteOptionsOut(BaseModel):
    sports: list[OptionOut]
    levels: list[OptionOut]
    training: list[OptionOut]


Cell = Annotated[str, Field(max_length=200)]
ImportField = Literal["full_name", "first_name", "last_name", "sex", "birth_date", "age", "height_cm", "weight_kg",
                      "sport", "level", "group_name", "weekly_training"]


class ImportParseIn(StrictModel):
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(min_length=4, max_length=2_900_000)


class ImportTableOut(BaseModel):
    columns: list[str]
    rows: list[list[str]]
    suggested_mapping: dict[str, str | None]


class ImportRowsIn(StrictModel):
    columns: list[Cell] = Field(min_length=1, max_length=60)
    rows: list[list[Cell]] = Field(min_length=1, max_length=2000)
    mapping: dict[ImportField, Cell | None]
    date_order: Literal["dmy", "mdy"] = "dmy"
    skip: list[int] = Field(default_factory=list, max_length=2000)
    confirm_warnings: bool = False


class ImportRowOut(BaseModel):
    index: int
    first_name: str
    last_name: str
    sex: str | None
    birth_date: date | None
    age: float | None
    height_cm: float | None
    weight_kg: float | None
    sport: str
    level: str
    group_name: str
    weekly_training: str
    errors: list[FieldProblemOut]
    warnings: list[dict[str, Any]]
    duplicate_existing: bool
    duplicate_in_file: int | None


class ImportPreviewOut(BaseModel):
    rows: list[ImportRowOut]
    ok: int
    with_warnings: int
    with_errors: int
    skipped: int


class ImportCommitOut(BaseModel):
    created: int



# ── Test Oturumu taslağı ve gönderim (Faz 2, saha modu) ─────────────────────

NoteTag = Literal["tired", "suspected_injury", "slippery_surface", "repeated"]
DraftValue = Annotated[str, Field(max_length=40)]


class DraftInfo(BaseModel):
    """Oturum bilgisi (eski Adım 3). Tarih boşsa gönderim günü; ad boşsa "OT-yyyymmdd-ssddss"."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field("", max_length=200)
    held_on: date | None = None
    location: str = Field("", max_length=200)
    administrator: str = Field("", max_length=200)


class DraftNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tags: list[NoteTag] = Field(default_factory=list, max_length=4)
    text: str = Field("", max_length=500)


class DraftPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test: str = Field(max_length=300)
    athlete_id: uuid.UUID


StudyTime = Annotated[str, Field(min_length=1, max_length=60)]


class DraftStudy(BaseModel):
    """Taslak bir çalışmanın ölçüm zamanına aitse: oturumun adı "çalışma · zaman" olur (info.name kullanılmaz)."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    time: StudyTime


class MeasureMethod(BaseModel):
    """
    Değerin elle değil kamerayla ölçüldüğünün kaydı (görüntü sunucuya gelmez, yalnız sonuç ve ölçüm bilgisi).
    version: ölçüm mantığının sürümü (`packages/field` CAMERA_VERSION); fps: çekim/işleme hızı; error: bir karelik
    kaymanın değerdeki karşılığı (değerin biriminde; tekrar sayımında yok); adjusted: antrenör önerilen sonucu değiştirdi.
    """

    model_config = ConfigDict(extra="forbid")

    by: Literal["camera"]
    version: str = Field(min_length=1, max_length=12, pattern=r"^[0-9A-Za-z.]+$")
    fps: float | None = Field(None, ge=0, le=2000)
    error: float | None = Field(None, ge=0, le=100)
    adjusted: bool = False


Methods = dict[str, MeasureMethod]


class DraftPayload(BaseModel):
    """
    Taslağın içeriği (eski `oturum_taslagi.json`): testler ve sporcular SIRALIDIR (Sıradaki kipinin kuyruğu
    test × sporcu bu sırayla). values: {sporcu: {test: {değişken: girilen metin}}} — sayı virgül ya da noktalı
    ("4,52"); denetim gönderimde. state: done (ölçüldü) / absent (gelmedi). methods: kamerayla ölçülen değişkenler.
    """

    model_config = ConfigDict(extra="forbid")

    tests: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=40)
    athletes: list[uuid.UUID] = Field(default_factory=list, max_length=300)
    info: DraftInfo = Field(default_factory=DraftInfo)
    study: DraftStudy | None = None
    values: dict[uuid.UUID, dict[str, dict[str, DraftValue]]] = Field(default_factory=dict)
    methods: dict[uuid.UUID, dict[str, Methods]] = Field(default_factory=dict)
    notes: dict[uuid.UUID, dict[str, DraftNote]] = Field(default_factory=dict)
    state: dict[uuid.UUID, dict[str, Literal["done", "absent"]]] = Field(default_factory=dict)
    position: DraftPosition | None = None


class DraftCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: uuid.UUID | None = None
    payload: DraftPayload = Field(default_factory=DraftPayload)


class DraftUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    payload: DraftPayload


class DraftOut(BaseModel):
    id: uuid.UUID
    club_id: uuid.UUID
    client_id: uuid.UUID | None
    version: int
    status: Literal["open", "submitted"]
    payload: DraftPayload
    submitted_session_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class DraftSummaryOut(BaseModel):
    id: uuid.UUID
    name: str
    held_on: date | None
    tests: int
    athletes: int
    values: int
    study_id: uuid.UUID | None = None
    version: int
    updated_at: datetime


class DraftProblemOut(BaseModel):
    """Taslaktaki hatalı hücre/anahtar. code: unknown_test, not_bulk_entry, unknown_athlete, unknown_variable,
    duplicate, not_a_number, not_in_draft, unknown_study, unknown_time (çalışma silinmiş ya da zamanı değişmiş)."""

    code: str
    athlete_id: uuid.UUID | None = None
    test: str | None = None
    variable: str | None = None


class SessionWarningOut(PlausibilityWarningOut):
    athlete_id: uuid.UUID


class DerivedNoteOut(BaseModel):
    athlete_id: uuid.UUID
    test: str
    text_tr: str


class JoinedSessionOut(BaseModel):
    """Çalışmanın bu zamanı için oturum zaten varsa kayıtlar ona eklenir. already_recorded: o oturumda ölçümü
    bulunan sporcu × test sayısı (engel değil; ikisi de kalır)."""

    session_id: uuid.UUID
    held_on: date | None
    already_recorded: int


class DraftCheckOut(BaseModel):
    """Gönderim öncesi denetim (yazmaz): kaç kayıt oluşacak, olağandışı değerler, hatalı hücreler."""

    joins: JoinedSessionOut | None = None

    records: int
    athletes: int
    session_name: str
    held_on: date
    warnings: list[SessionWarningOut]
    derived_notes: list[DerivedNoteOut]
    problems: list[DraftProblemOut]


class DraftSubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    confirm_warnings: bool = False


class DraftSubmitOut(BaseModel):
    session_id: uuid.UUID
    session_name: str
    records: int
    athletes: int
    already_submitted: bool = False


class SessionSummaryOut(BaseModel):
    id: uuid.UUID
    name: str
    held_on: date | None
    location: str
    administrator: str
    athlete_count: int
    result_count: int
    study_id: uuid.UUID | None = None
    study_name: str | None = None
    created_at: datetime


class SessionResultOut(BaseModel):
    id: uuid.UUID
    athlete_id: uuid.UUID
    test_name: str
    measured_on: date
    age_at_test: float | None
    notes: str
    measures: dict[str, Any]
    methods: Methods | None = None


class SessionDetailOut(SessionSummaryOut):
    results: list[SessionResultOut]



# ── Çalışmalar (tez deseni; Faz 4f) ─────────────────────────────────────────

StudyLabel = Annotated[str, Field(min_length=1, max_length=60)]


class StudyDesignIn(StrictModel):
    """Testler sıralıdır (saha modunda bu sırayla). assignments: sporcu → grup adı (gruplardan biri)."""

    name: str = Field(min_length=1, max_length=130)
    tests: list[Annotated[str, Field(max_length=300)]] = Field(min_length=1, max_length=40)
    groups: list[StudyLabel] = Field(default_factory=list, max_length=12)
    times: list[StudyLabel] = Field(min_length=1, max_length=12)
    assignments: dict[uuid.UUID, StudyLabel] = Field(default_factory=dict, max_length=1000)


class StudyUpdateIn(StudyDesignIn):
    """`updated_at`: düzenlemeye başlanan sürüm (arada değiştiyse 409). renamed_times: eski ad → yeni ad."""

    updated_at: datetime
    renamed_times: dict[StudyLabel, StudyLabel] = Field(default_factory=dict, max_length=12)


class StudyTimeOut(BaseModel):
    name: str
    session_id: uuid.UUID | None = None
    held_on: date | None = None
    athletes: int = 0
    records: int = 0
    draft_id: uuid.UUID | None = None


class StudyOut(BaseModel):
    """unresolved: eski dosyadan gelen ve kulüpte tek bir sporcuya bağlanamayan atama sayısı (adı gösterilmez)."""

    id: uuid.UUID
    club_id: uuid.UUID
    name: str
    tests: list[str]
    groups: list[str]
    times: list[StudyTimeOut]
    assignments: dict[uuid.UUID, str]
    unresolved: int
    updated_at: datetime


# ── İlgi anketi (Faz 4f) ────────────────────────────────────────────────────

PreferenceSide = Literal["a", "both", "b"]


class InterestItemOut(BaseModel):
    code: str
    group: str


class InterestDefinitionOut(BaseModel):
    """Maddeler SORULMA sırasıyla (gruplar karışık). Metinler arayüzde (`interest.item.<kod>`)."""

    items: list[InterestItemOut]
    preferences: list[str]


class InterestSurveyIn(StrictModel):
    """24 maddenin hepsi (1-5; 0 = bilmiyorum / hiç yapmadım) ve dört tercih."""

    surveyed_on: date
    answers: dict[str, Annotated[int, Field(ge=0, le=5)]] = Field(max_length=40)
    preferences: dict[str, PreferenceSide] = Field(max_length=10)


class InterestSurveyOut(BaseModel):
    """scores: grup → ortalama (1-5) ya da None (yeterli yanıt yok). current: bugünkü anket sürümü."""

    id: uuid.UUID
    surveyed_on: date
    current: bool
    answered: int
    unknown: int
    scores: dict[str, float | None]
    preferences: dict[str, PreferenceSide]


# ── Kayıt düzelt (eski Paket 38s) ───────────────────────────────────────────

ResultIds = Annotated[list[uuid.UUID], Field(min_length=1, max_length=2000)]
Note = Annotated[str, Field(max_length=500)]


class CorrectPreviewIn(StrictModel):
    variable: str = Field(min_length=1, max_length=200)
    value: str = Field(max_length=40)


class CorrectIn(CorrectPreviewIn):
    """`expected_updated_at`: önizlemedeki kaydın `updated_at`'i; kayıt o arada değiştiyse 409 (eski "dosya değişmiş")."""

    expected_updated_at: datetime
    note: Note = ""


class ChangeOut(BaseModel):
    """field: değişken adı, "Test Yaşı", "Sporcu" ({id, name}) ya da "Silindi" (zaman)."""

    field: str
    old: Any
    new: Any


class CorrectionPreviewOut(BaseModel):
    result_id: uuid.UUID
    updated_at: datetime
    changes: list[ChangeOut]
    warnings: list[PlausibilityWarningOut]


class MovePreviewIn(StrictModel):
    result_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=500)]
    target_athlete_id: uuid.UUID


class MoveIn(MovePreviewIn):
    expected: dict[uuid.UUID, datetime]
    note: Note = ""


class DeleteIn(StrictModel):
    result_ids: ResultIds
    expected: dict[uuid.UUID, datetime]
    note: Note = ""


class RestoreIn(StrictModel):
    result_ids: ResultIds
    note: Note = ""


class CorrectionDoneOut(BaseModel):
    results: int
    changes: int


class CorrectionResultOut(BaseModel):
    id: uuid.UUID
    athlete_id: uuid.UUID
    athlete_name: str
    session_id: uuid.UUID | None
    test_name: str
    measured_on: date
    age_at_test: float | None
    notes: str
    measures: dict[str, Any]
    methods: Methods | None = None
    entered_variables: list[str]
    deleted_at: datetime | None
    updated_at: datetime


class ChangeLogOut(BaseModel):
    id: int
    occurred_at: datetime
    actor_name: str | None
    action: Literal["correct", "move", "delete", "restore", "import"]
    result_id: uuid.UUID | None
    athlete_id: uuid.UUID | None
    athlete_name: str | None = None
    test_name: str | None = None
    field: str
    old_value: Any
    new_value: Any
    note: str


EvaluateOut.model_rebuild()


# ── Sonuçlar (Faz 3) ────────────────────────────────────────────────────────

PositionCode = Literal["icinde", "ustunde", "altinda", "ustunde_belirgin", "altinda_belirgin", "ustunde_cok",
                       "altinda_cok"]
QualityCode = Literal["max_strength", "power", "muscular_endurance", "speed", "agility", "aerobic", "flexibility",
                      "balance", "body_size"]
SportGroupCode = Literal["ball", "dance", "gymnastics", "martial", "racket", "swimming"]


class MeasurementPointOut(BaseModel):
    date: date | None
    value: float


class PeersOut(BaseModel):
    """
    Yaşıtlarına göre: aynı cinsiyet ve 2 yıllık yaş bandındaki sporcuların SON ölçümleri. Yalnız eski
    `veli_konum_uygun` ise dolu (yaş ≥ 11, n ≥ 20, yön tanımlı, vücut ölçüsü değil). Öbür sporcuların
    değerleri yoktur: yalnız aralık (P10–P90), sporcunun değeri ve yüzdelik (antrenör notu).
    """
    available: bool
    n: int | None = None
    low: float | None = None
    high: float | None = None
    value: float | None = None
    unit: str | None = None
    position: PositionCode | None = None
    percentile: int | None = None
    sex: Literal["female", "male"] | None = None
    age_band: list[int] | None = None
    reason: Literal["not_enough_data", "body_measure", "under_age", "small_group", "no_direction"] | None = None
    reason_args: dict[str, int] | None = None


class CurveBandOut(BaseModel):
    """Bir norm yaşının basamağı: yayımlanmış tablonun P10–P90 aralığı ve (varsa) P50'si."""
    from_age: float
    to_age: float
    norm_age: int
    low: float
    mid: float | None
    high: float


class CurvePointOut(BaseModel):
    date: date
    age: float
    value: float
    low: float | None
    high: float | None
    position: PositionCode | None


class CurveOut(BaseModel):
    """
    Gelişim eğrisi: bütün ölçümler (oturum süzgecinden bağımsız) yaş/cinsiyet normunun bandı üstünde. Normu
    olmayan yaşta bant ve yer yoktur; yaşlar arasında ara değer üretilmez.
    """
    available: bool
    reason: Literal["no_norm", "no_birth_date", "no_dated_measurement", "outside_norm_ages"] | None = None
    by_birth_year: bool = False
    exact: bool = True
    bands: list[CurveBandOut] = []
    points: list[CurvePointOut] = []
    source: str | None = None


class ResultPairOut(BaseModel):
    """Bir test × sonuç değişkeni: gelişim (son iki ölçümün farkı) ve yaşıt konumu."""
    test: str
    variable: str
    unit: str
    direction: Literal["lower_better", "higher_better"] | None
    measurements: list[MeasurementPointOut]
    first: bool
    diff: float | None
    percent: float | None
    good_direction: bool | None
    peers: PeersOut
    curve: CurveOut


class ResultsSummaryOut(BaseModel):
    tests: int
    measurements: int
    improving_tests: int
    noted_measurements: int
    last_measured_on: date | None


class StrengthOut(BaseModel):
    """Nitelik başına normatif seviye ortalaması (1–6); durum simge + sözcükle gösterilir. Yön göstericidir."""
    quality: QualityCode
    level: float
    tests: int
    state: Literal["strong", "middle", "develop"]


class GroupDistanceOut(BaseModel):
    group: SportGroupCode
    distance: float


class BranchOut(BaseModel):
    """
    Branş grubu eşleştirmesi (Opstoel 2015). status: too_few_qualities (en az `required_qualities` nitelik),
    unavailable (reason: no_age, age_out_of_range, too_few_tests), indistinguishable (yayılım < eşik: grup adı
    YOK), ok (window: sırasız yakın gruplar).
    """
    status: Literal["too_few_qualities", "unavailable", "indistinguishable", "ok"]
    required_qualities: int
    covered: list[QualityCode]
    threshold: float
    missing: list[QualityCode] | None = None
    reason: Literal["no_age", "age_out_of_range", "too_few_tests"] | None = None
    reason_args: dict[str, int] | None = None
    reason_tr: str | None = None
    spread: float | None = None
    distances: list[GroupDistanceOut] | None = None
    variables_used: int | None = None
    excluded_by_age: list[str] | None = None
    window: list[SportGroupCode] | None = None


class NormRowOut(BaseModel):
    """Yaş/cinsiyet normuna göre son ölçüm (antrenör görünümü). level 1–6: Çok düşük … Üstün."""
    test: str | None
    variable: str | None
    value: float | None
    date: date | None
    norm_age: float | None
    percentile: float | None
    level: int | None
    z: float | None
    kind: Literal["performance", "descriptive"]
    note_tr: str | None


class CompositeOut(BaseModel):
    name: str
    value: float | None
    missing: list[str]
    notes_tr: list[str]


class InterestOut(BaseModel):
    likes: list[str]
    physical: list[str]
    both: list[str]
    physical_indistinguishable: bool
    scores: dict[str, float | None]


class AnalysisOut(BaseModel):
    norms: list[NormRowOut]
    composites: list[CompositeOut]
    interest: InterestOut | None
    limits_tr: list[list[str]]
    sources: list[str]


class ResultsOverviewOut(BaseModel):
    """Sonuçlar ekranı: özet kutuları, dört kart ve ayrıntılı analiz. Metinler istemcide 7 dilde kurulur."""
    athlete_id: uuid.UUID
    session_id: uuid.UUID | None
    summary: ResultsSummaryOut
    pairs: list[ResultPairOut]
    default_pair: int | None
    strengths: list[StrengthOut]
    branch: BranchOut
    analysis: AnalysisOut


# ── Karşılaştırma (Faz 3) ──────────────────────────────────────────────────

IdList = Annotated[list[uuid.UUID], Field(max_length=2000)]
Direction = Literal["lower_better", "higher_better"]
Sex = Literal["female", "male"]


class CompareAthletesSelectionIn(StrictModel):
    group_a: IdList = []
    group_b: IdList = []
    session_ids: Annotated[list[uuid.UUID], Field(max_length=200)] = []


class CompareAthletesIn(CompareAthletesSelectionIn):
    test: str = Field(min_length=1, max_length=200)
    variable: str = Field(min_length=1, max_length=200)
    z: bool = False


class CompareSessionsSelectionIn(StrictModel):
    before: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]
    after: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]


class CompareSessionsIn(CompareSessionsSelectionIn):
    test: str = Field(min_length=1, max_length=200)
    variable: str = Field(min_length=1, max_length=200)
    stats: bool = False  # yalnız dışa aktarmada: istatistik sayfası/sütunları


class CompareClubsIn(StrictModel):
    test: str = Field(min_length=1, max_length=200)
    variable: str = Field(min_length=1, max_length=200)
    z: bool = False


class CompareVariableOut(BaseModel):
    name: str
    unit: str
    normed: bool


class CompareTestOut(BaseModel):
    test: str
    variables: list[CompareVariableOut]


class CompareAthletesOptionsOut(BaseModel):
    tests: list[CompareTestOut]
    mixed: bool
    both_groups: list[uuid.UUID]


class CompareSessionsOptionsOut(BaseModel):
    tests: list[CompareTestOut]


class GroupSummaryOut(BaseModel):
    n: int
    mean: float | None
    min: float | None
    max: float | None
    p25: float | None
    p75: float | None


class CompareAthleteRowOut(BaseModel):
    group: Literal["A", "B"]
    athlete_id: uuid.UUID
    name: str
    age: float | None
    sex: Sex | None
    measured_on: date | None
    value: float | None
    z: float | None


class CompareAthletesOut(BaseModel):
    """Genel: sporcu başına son ölçüm. `ranked` false ise (11 yaş altı ya da yön tanımsız) satırlar ada göre dizilidir."""
    test: str
    variable: str
    unit: str
    direction: Direction | None
    mixed: bool
    young: bool
    z_shown: bool
    ranked: bool
    unmeasured: list[uuid.UUID]
    rows: list[CompareAthleteRowOut]
    summary: dict[Literal["A", "B"], GroupSummaryOut]
    percentile_min_n: int


class CompareSessionRowOut(BaseModel):
    athlete_id: uuid.UUID
    name: str
    age: float | None
    before: float | None
    after: float | None
    diff: float | None
    verdict: Literal["better", "worse", "same", "increased", "decreased"]


class WilcoxonOut(BaseModel):
    """Wilcoxon işaretli sıra testi; n = sıfırdan farklı fark sayısı. n < min_n ise yalnız tanımlayıcı."""
    n: int
    insufficient: bool
    min_n: int
    method: Literal["exact", "normal"] | None
    w: float | None
    w_plus: float | None
    w_minus: float | None
    p: float | None
    r: float | None
    effect: Literal["negligible", "small", "medium", "large"] | None


class CompareSessionsOut(BaseModel):
    test: str
    variable: str
    unit: str
    direction: Direction | None
    young: bool
    rows: list[CompareSessionRowOut]
    n: int
    mean_diff: float | None
    stats: WilcoxonOut


class ClubLabelOut(BaseModel):
    """Seçili kulüp adıyla (`own`), ötekiler yalnız sıra numarasıyla ("Kulüp 1, 2…"); başka kulübün adı dönmez."""
    own: bool
    index: int | None
    name: str | None


class CompareClubsOptionsOut(BaseModel):
    status: Literal["ok", "no_consent", "too_few_clubs", "no_common_test"]
    consenting: int
    participants: list[ClubLabelOut]
    tests: list[CompareTestOut]
    min_n: int


class CompareClubRowOut(BaseModel):
    age_band: str
    sex: Sex
    club: ClubLabelOut
    n: int
    mean_age: float | None
    mean: float | None
    mean_z: float | None
    p25: float | None
    p75: float | None
    insufficient: bool


class CompareClubsOut(BaseModel):
    test: str
    variable: str
    unit: str
    z_shown: bool
    min_n: int
    rows: list[CompareClubRowOut]


# ── Faz 4b: KVKK, birleştirme, kulüp değiştirme ────────────────────────────


class AthleteImpactOut(BaseModel):
    results: int
    deleted_results: int
    surveys: int
    guardians: int
    open_drafts: int


class AnonymizeIn(StrictModel):
    """Yanlışlığa karşı: silinecek kişinin adı (sporcu) ya da e-postası (kullanıcı) elle yazılır."""

    confirm: str = Field(min_length=1, max_length=320)


class AnonymizeOut(BaseModel):
    results: int
    # Çalışma tasarımında ad geçiyor ama aynı adlı başka sporcu var: elle bakılmalı.
    ambiguous_studies: int
    athlete: AthleteOut


class MergePreviewIn(StrictModel):
    source_id: uuid.UUID


class MergeIn(StrictModel):
    source_id: uuid.UUID
    confirm_birth_date: bool = False


class MergePreviewOut(BaseModel):
    results: int
    duplicates: int
    recalculated: int
    filled_fields: list[str]
    sex_conflict: bool
    birth_date_conflict: bool
    open_drafts: int
    ambiguous_studies: int


class TransferIn(StrictModel):
    club_id: uuid.UUID


class TransferOut(BaseModel):
    results: int
    sessions: int
    guardians_removed: int
    athlete: AthleteOut


class RetentionIn(StrictModel):
    retention_years: int | None = Field(default=None, ge=1, le=50)


class RetentionItemOut(BaseModel):
    athlete: AthleteOut
    last_activity: date


class RetentionOut(BaseModel):
    retention_years: int | None
    due: list[RetentionItemOut]


# ── Katalog ve norm editörü (Faz 4c) ───────────────────────────────────────

TestName = Annotated[str, Field(min_length=1, max_length=200)]
VariableName = Annotated[str, Field(min_length=1, max_length=120)]
Direction = Literal["low", "high", "neutral"]
QualityCode = Literal["max_strength", "power", "strength_endurance", "anaerobic", "aerobic", "speed", "agility",
                      "flexibility", "balance_coordination", "anthropometry"]
BandName = Annotated[str, Field(pattern=r"^P[1-9]\d?$")]
EditStatus = Literal["builtin", "modified", "new", "removed"]


class CatalogUsageOut(BaseModel):
    results: int
    athletes: int
    open_drafts: int


class NormImpactOut(BaseModel):
    results: int
    athletes: int


class CatalogProblemOut(BaseModel):
    """Yapısal sorun; metin istemcide kullanıcının dilinde kurulur."""

    code: str
    test: str | None = None
    variable: str | None = None
    age: int | None = None
    sex: Literal["female", "male"] | None = None
    line: int | None = None
    column: str | None = None
    value: str | None = None
    count: int | None = None
    ranges: str | None = None
    composite: str | None = None


class CatalogChangeOut(BaseModel):
    kind: Literal["test_added", "test_changed", "test_closed", "test_reopened", "test_removed", "test_reverted",
                  "norm_added", "norm_changed", "norm_removed", "norm_reverted"]
    test: str
    variable: str | None
    fields: list[str]
    impact: NormImpactOut | None = None


class CatalogDraftOut(BaseModel):
    version: int
    release: int
    published_at: datetime | None
    engine: str
    changes: list[CatalogChangeOut]
    errors: list[CatalogProblemOut]
    warnings: list[CatalogProblemOut]


class AdminTestRowOut(BaseModel):
    name: str
    category: str
    battery: str | None
    branch: str | None
    variables: int
    norms: int
    status: EditStatus
    closed: bool
    pending: bool


class AdminTestListOut(BaseModel):
    version: int
    tests: list[AdminTestRowOut]
    shelves: list[CatalogShelfOut]


class AdminVariableOut(BaseModel):
    name: str
    fixed: bool
    locked: bool
    direction: Direction | None
    norm_direction: Direction | None


class AdminTestTextOut(BaseModel):
    protocol: str
    source: str


class AdminTestOut(BaseModel):
    version: int
    name: str
    category: str
    battery: str | None
    branch: str | None
    status: EditStatus
    pending: bool
    closed: bool
    protocol: str
    source: str
    quality: Literal["auto", "none"] | QualityCode
    automatic_quality: QualityCode | None
    variables: list[AdminVariableOut]
    norm_variables: list[str]
    usage: CatalogUsageOut
    builtin: AdminTestTextOut | None


class AdminTestIn(StrictModel):
    version: int = Field(ge=1)
    name: TestName
    protocol: str = Field(max_length=20_000)
    source: str = Field(max_length=4_000)
    quality: Literal["auto", "none"] | QualityCode = "auto"
    variables: list[VariableName] = Field(max_length=40)
    directions: dict[VariableName, Direction] = Field(default_factory=dict, max_length=40)
    closed: bool = False


class AdminTestCreateIn(AdminTestIn):
    category: str = Field(min_length=1, max_length=200)
    battery: str = Field(min_length=1, max_length=200)
    branch: str | None = Field(default=None, min_length=1, max_length=200)


class DraftVersionIn(StrictModel):
    version: int = Field(ge=1)


class AdminTestRefIn(DraftVersionIn):
    name: TestName


class AdminNormRowOut(BaseModel):
    test: str
    variable: str
    unit: str
    direction: Direction
    n: str
    source: str
    age_min: int
    age_max: int
    quarters: bool
    status: EditStatus
    pending: bool


class AdminNormListOut(BaseModel):
    version: int
    norms: list[AdminNormRowOut]


class NormBandRow(StrictModel):
    age: int = Field(ge=3, le=100)
    sex: Literal["female", "male"]
    bands: dict[BandName, float] = Field(min_length=1, max_length=99)


class AdminNormOut(BaseModel):
    version: int
    test: str
    variable: str
    exists: bool
    status: EditStatus
    pending: bool
    unit: str
    direction: Direction
    source: str
    n: str
    quarters: bool
    rows: list[NormBandRow]
    live_rows: list[NormBandRow]
    impact: NormImpactOut


class AdminNormIn(StrictModel):
    version: int = Field(ge=1)
    test: TestName
    variable: VariableName
    unit: str = Field(default="", max_length=30)
    direction: Direction = "high"
    source: str = Field(default="", max_length=4_000)
    n: str = Field(default="", max_length=200)
    # None: tablo değişmez (yalnız künye); kaldırırken yok sayılır.
    rows: list[NormBandRow] | None = Field(default=None, max_length=400)
    removed: bool = False


class AdminNormRefIn(DraftVersionIn):
    test: TestName
    variable: VariableName


class NormParseOut(BaseModel):
    rows: list[NormBandRow]
    problems: list[CatalogProblemOut]


class CatalogPublishIn(DraftVersionIn):
    note: str = Field(min_length=3, max_length=1000)


class CatalogReleaseOut(BaseModel):
    id: int
    published_at: datetime | None
    published_by: str
    note: str
    changes: list[CatalogChangeOut]
    live: bool


class CatalogRestoreOut(BaseModel):
    draft: CatalogDraftOut
    kept: list[str]


# ── Metin ve çeviri editörü (Faz 4d) ───────────────────────────────────────

TextArea = Literal["messages", "reports", "catalog"]
TextStatus = Literal["source", "missing", "unreviewed", "outdated", "reviewed"]
TextKey = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_.\-]+$")]
Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class PublicTextsOut(BaseModel):
    """Web sunucusunun yerleşik metinlerin üstüne koyduğu düzeltmeler."""

    revision: int
    messages: dict[str, str]


class TextOverviewRow(BaseModel):
    locale: Locale
    total: int
    edited: int
    missing: int
    unreviewed: int
    outdated: int
    reviewed: int


class TextOverviewOut(BaseModel):
    locales: list[TextOverviewRow]
    sections: dict[TextArea, list[str]]


class TextItemOut(BaseModel):
    area: TextArea
    key: str
    source: str
    value: str | None
    builtin: str | None
    edited: bool
    status: TextStatus
    ignored: str | None
    fingerprint: str


class TextListOut(BaseModel):
    items: list[TextItemOut]
    total: int


class TextProblemOut(BaseModel):
    code: str
    area: TextArea | None = None
    key: str | None = None
    names: list[str] = []
    count: int | None = None


class TextRevisionOut(BaseModel):
    id: int
    action: Literal["edit", "revert", "review", "import"]
    old_value: str | None
    new_value: str | None
    reviewed: bool
    changed_by: str
    changed_at: datetime


class TextEntryOut(TextItemOut):
    placeholders: list[str]
    others: dict[Locale, str]
    history: list[TextRevisionOut]


class TextSaveIn(BaseModel):
    # Boşluk kırpılmaz: liste ayırıcısı ", " gibi metinlerde sondaki boşluk anlamlıdır (kural text_service.normalize).
    model_config = ConfigDict(extra="forbid")

    area: TextArea
    key: TextKey
    locale: Locale
    value: str | None = Field(max_length=4_000)  # None: yerleşik metne dönüş
    reviewed: bool = True
    fingerprint: Fingerprint


class TextReviewItemIn(StrictModel):
    key: TextKey
    fingerprint: Fingerprint


class TextReviewIn(StrictModel):
    area: TextArea
    locale: Locale
    items: list[TextReviewItemIn] = Field(min_length=1, max_length=100)


class TextReviewOut(BaseModel):
    reviewed: int
    skipped: int


class TextImportIn(ImportParseIn):
    content_base64: str = Field(min_length=4, max_length=3_900_000)  # katalogla birlikte ~2 MB
    locale: Locale
    reviewed: bool = False
    # Önizlemede görülen sürüm; None: yalnız önizleme, hiçbir şey yazılmaz.
    apply_revision: int | None = Field(default=None, ge=0)


class TextImportChangeOut(BaseModel):
    area: TextArea
    key: str
    old: str | None
    new: str
    source_changed: bool


class TextImportOut(BaseModel):
    revision: int
    applied: bool
    changes: list[TextImportChangeOut]
    reviewed: int
    unchanged: int
    unknown: int
    source_changed: int
    problems: list[TextProblemOut]


# ── Faz 4e: sistem ─────────────────────────────────────────────────────────

# Tek satır; denetim karakteri yok (e-posta başlığına ve rapora girer).
_ONE_LINE = r"^[^\x00-\x1f\x7f\u2028\u2029]*$"
_HOST = r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$"


class BrandOut(BaseModel):
    """Herkese açık (giriş sayfası)."""

    org_name: str
    accent: Accent
    # Dolu ise logo vardır: /api/v1/brand/logo?v=<sürüm>
    logo_version: str | None


class BrandIn(StrictModel):
    org_name: str = Field("", max_length=60, pattern=_ONE_LINE)
    accent: Accent


class LogoIn(StrictModel):
    content_base64: str = Field(min_length=4, max_length=700_000)


class SmtpOut(BaseModel):
    enabled: bool
    host: str
    port: int
    security: Literal["starttls", "tls"]
    username: str
    has_password: bool  # parolanın kendisi hiçbir zaman dönmez
    from_email: str
    from_name: str
    # E-postadaki bağlantıların adresi (PERFORMETRE_PUBLIC_URL); buradan değişmez.
    public_url: str
    last_ok: bool | None = None
    last_code: str | None = None
    last_at: datetime | None = None


class SmtpIn(StrictModel):
    enabled: bool
    host: str = Field(max_length=253, pattern=_HOST)
    port: Literal[25, 465, 587, 2525]
    security: Literal["starttls", "tls"]
    username: str = Field("", max_length=200, pattern=_ONE_LINE)
    # Verilmezse eskisi kalır (sunucu, port ya da kullanıcı değişmediyse); "" parolayı siler.
    password: str | None = Field(None, max_length=500)
    from_email: EmailStr
    from_name: str = Field("", max_length=60, pattern=_ONE_LINE)


class FeaturesOut(BaseModel):
    club_comparison: bool
    parent_reports: bool
    server_pdf: bool
    athlete_import: bool
    camera_measurement: bool


class FeaturesIn(StrictModel):
    club_comparison: bool
    parent_reports: bool
    server_pdf: bool
    athlete_import: bool
    camera_measurement: bool


class BackupConfig(StrictModel):
    enabled: bool
    hour: int = Field(ge=0, le=23)  # UTC
    keep_days: int = Field(ge=1, le=365)


class BackupRunOut(OutModel):
    id: uuid.UUID
    kind: Literal["manual", "scheduled"]
    status: Literal["queued", "running", "done", "failed", "expired"]
    created_at: datetime
    finished_at: datetime | None
    size_bytes: int | None
    sha256: str | None
    schema_revision: str | None
    error: str | None


class BackupsOut(BaseModel):
    config: BackupConfig
    # Yedek hizmeti son 5 dakikada görüldü mü; görülmediyse yedek istenemez.
    worker_alive: bool
    worker_seen_at: datetime | None
    can_download: bool
    runs: list[BackupRunOut]


class ReauthIn(StrictModel):
    password: str = Field(min_length=1, max_length=256)
    code: str | None = Field(default=None, min_length=6, max_length=40)


class HealthCheckOut(BaseModel):
    name: Literal["database", "migrations", "storage", "pdf", "email", "backup", "catalog", "accounts"]
    status: Literal["ok", "warning", "error", "off"]
    code: str
    data: dict[str, Any]


class SystemHealthOut(BaseModel):
    version: str
    checked_at: datetime
    checks: list[HealthCheckOut]


class ImpersonateIn(StrictModel):
    reason: str = Field(min_length=5, max_length=300, pattern=_ONE_LINE)


class ImpersonationOut(BaseModel):
    admin_name: str
    expires_at: datetime


MeOut.model_rebuild()
