"""
Все модели SQLAlchemy 2 для FishMind AI.
Соответствует ТЗ (п. 3.6) и сводному документу (раздел 10).
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import (
    ConsentStatus,
    ConsentType,
    PaymentProvider,
    PaymentStatus,
    PlanType,
    SubscriptionStatus,
)
from app.database.base import Base, IDMixin, TimestampMixin


# ============================================================
# ПОЛЬЗОВАТЕЛИ И ПРОФИЛЬ
# ============================================================

class User(Base, IDMixin, TimestampMixin):
    """Пользователь Telegram."""
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, index=True, nullable=False
    )
    username: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Связи
    profile: Mapped[Optional["UserProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    consents: Mapped[list["UserConsent"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    subscription: Mapped[Optional["Subscription"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    ai_usage: Mapped[list["AIUsage"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["AIConversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    fishing_sessions: Mapped[list["FishingSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserProfile(Base, IDMixin, TimestampMixin):
    """Профиль пользователя (регион, опыт, предпочтения)."""
    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    region: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    favorite_fish: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-список
    preferred_methods: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-список
    experience_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # novice/amateur/pro
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship(back_populates="profile")


# ============================================================
# СОГЛАСИЯ НА ОБРАБОТКУ ПД (ТЗ п. 3.6)
# ============================================================

class UserConsent(Base, IDMixin):
    """
    Согласия пользователя. Храним историю: accepted/rejected/revoked.
    Старые записи НЕ перезаписываются.
    """
    __tablename__ = "user_consents"

    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    consent_type: Mapped[ConsentType] = mapped_column(
        SAEnum(ConsentType, name="consent_type_enum"),
        default=ConsentType.PERSONAL_DATA,
        nullable=False,
    )
    status: Mapped[ConsentStatus] = mapped_column(
        SAEnum(ConsentStatus, name="consent_status_enum"), nullable=False
    )
    consent_version: Mapped[str] = mapped_column(String(16), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(16), nullable=False)
    consent_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    policy_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[Optional["User"]] = relationship(back_populates="consents")


# ============================================================
# ПОДПИСКИ И ПЛАТЕЖИ
# ============================================================

class Subscription(Base, IDMixin, TimestampMixin):
    """Текущая подписка пользователя."""
    __tablename__ = "subscriptions"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    plan: Mapped[PlanType] = mapped_column(
        SAEnum(PlanType, name="plan_enum"), default=PlanType.FREE, nullable=False
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        SAEnum(SubscriptionStatus, name="subscription_status_enum"),
        default=SubscriptionStatus.ACTIVE,
        nullable=False,
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    first_purchase_bonus_used: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="subscription")


class Payment(Base, IDMixin, TimestampMixin):
    """Платёж (ЮKassa или Telegram Stars)."""
    __tablename__ = "payments"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[PaymentProvider] = mapped_column(
        SAEnum(PaymentProvider, name="payment_provider_enum"), nullable=False
    )
    external_id: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True, nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="RUB", nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(PaymentStatus, name="payment_status_enum"),
        default=PaymentStatus.PENDING,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    raw_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON от провайдера

    user: Mapped["User"] = relationship(back_populates="payments")


# ============================================================
# AI: ИСПОЛЬЗОВАНИЕ И ДИАЛОГИ
# ============================================================

class AIUsage(Base, IDMixin):
    """Учёт каждого AI-запроса (для лимитов и стоимости)."""
    __tablename__ = "ai_usage"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # text/photo/forecast
    scenario: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tokens_in: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="ai_usage")


class AIConversation(Base, IDMixin, TimestampMixin):
    """Диалог пользователя (один чат = один conversation)."""
    __tablename__ = "ai_conversations"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    user: Mapped["User"] = relationship(back_populates="conversations")
    messages: Mapped[list["AIMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class AIMessage(Base, IDMixin):
    """Сообщение в диалоге (user/assistant)."""
    __tablename__ = "ai_messages"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user/assistant/system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    file_id: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation: Mapped["AIConversation"] = relationship(back_populates="messages")


# ============================================================
# ДНЕВНИК РЫБАЛКИ
# ============================================================

class FishingSession(Base, IDMixin, TimestampMixin):
    """Запись о рыболовной поездке."""
    __tablename__ = "fishing_sessions"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trip_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    waterbody_name: Mapped[str] = mapped_column(String(256), nullable=False)
    location_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    method: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tackle_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    bait_used: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    weather_conditions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    photo_file_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-список

    user: Mapped["User"] = relationship(back_populates="fishing_sessions")
    catches: Mapped[list["Catch"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class Catch(Base, IDMixin, TimestampMixin):
    """Пойманная рыба в рамках сессии."""
    __tablename__ = "catches"

    session_id: Mapped[int] = mapped_column(
        ForeignKey("fishing_sessions.id", ondelete="CASCADE"), nullable=False
    )
    fish_species: Mapped[str] = mapped_column(String(128), nullable=False)
    weight_grams: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    length_cm: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    released: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    photo_file_id: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    session: Mapped["FishingSession"] = relationship(back_populates="catches")


# ============================================================
# СПРАВОЧНИК ВИДОВ РЫБ
# ============================================================

class FishSpecies(Base, IDMixin):
    """Справочник видов рыб (для фотоанализа и дневника)."""
    __tablename__ = "fish_species"

    name_ru: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name_latin: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    habitat: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# ============================================================
# РЕКЛАМА (вариант А — управляемая ссылка)
# ============================================================

class Advertiser(Base, IDMixin, TimestampMixin):
    """Рекламодатель / магазин."""
    __tablename__ = "advertisers"

    name: Mapped[str] = mapped_column(String(256), nullable=False)
    website_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    logo_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AdCampaign(Base, IDMixin, TimestampMixin):
    """Рекламная кампания (ссылка + категории + срок)."""
    __tablename__ = "ad_campaigns"

    advertiser_id: Mapped[int] = mapped_column(
        ForeignKey("advertisers.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    ad_url: Mapped[str] = mapped_column(String(512), nullable=False)
    categories: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-список
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AdClick(Base, IDMixin):
    """Статистика переходов по рекламе."""
    __tablename__ = "ad_clicks"

    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("ad_campaigns.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ============================================================
# ПРОМПТЫ И НАСТРОЙКИ (для админ-панели)
# ============================================================

class PromptTemplate(Base, IDMixin, TimestampMixin):
    """Версии системных промптов (переопределяются в админке)."""
    __tablename__ = "prompt_templates"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # e.g. fishing_expert
    version: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Setting(Base, IDMixin, TimestampMixin):
    """Ключ-значение настройки (тексты, лимиты, ссылки) для админки."""
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)