"""
Конфигурация приложения FishMind AI.
Все значения читаются из переменных окружения (файл .env).
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---------- BOT ----------
    bot_token: str = Field(..., alias="BOT_TOKEN")
    admin_telegram_ids: str = Field(default="", alias="ADMIN_TELEGRAM_IDS")

    # ---------- DATABASE ----------
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_user: str = Field(default="fishmind", alias="DB_USER")
    db_password: str = Field(default="", alias="DB_PASSWORD")
    db_name: str = Field(default="fishmind", alias="DB_NAME")
    db_url: Optional[str] = Field(default=None, alias="DB_URL")

    # ---------- ПЕРСОНАЛЬНЫЕ ДАННЫЕ ----------
    require_personal_data_consent: bool = Field(
        default=True, alias="REQUIRE_PERSONAL_DATA_CONSENT"
    )
    privacy_policy_url: str = Field(
        default="https://example.ru/privacy", alias="PRIVACY_POLICY_URL"
    )
    personal_data_consent_url: str = Field(
        default="https://example.ru/consent", alias="PERSONAL_DATA_CONSENT_URL"
    )
    privacy_policy_version: str = Field(default="1.0", alias="PRIVACY_POLICY_VERSION")
    personal_data_consent_version: str = Field(
        default="1.0", alias="PERSONAL_DATA_CONSENT_VERSION"
    )

    # ---------- AI: GigaChat ----------
    gigachat_auth_key: str = Field(default="", alias="GIGACHAT_AUTH_KEY")
    gigachat_client_id: str = Field(default="", alias="GIGACHAT_CLIENT_ID")
    gigachat_client_secret: str = Field(default="", alias="GIGACHAT_CLIENT_SECRET")
    gigachat_auth_url: str = Field(
        default="https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        alias="GIGACHAT_AUTH_URL",
    )
    gigachat_api_url: str = Field(
        default="https://gigachat.devices.sberbank.ru/api/v1",
        alias="GIGACHAT_API_URL",
    )
    gigachat_model_text: str = Field(default="GigaChat", alias="GIGACHAT_MODEL_TEXT")
    gigachat_model_vision: str = Field(
        default="GigaChat-Pro", alias="GIGACHAT_MODEL_VISION"
    )
    gigachat_token_ttl: int = Field(default=1800, alias="GIGACHAT_TOKEN_TTL")
    gigachat_scope: str = Field(default="GIGACHAT_API_PERS", alias="GIGACHAT_SCOPE")

    # ---------- Погода ----------
    weather_forecast_url: str = Field(
        default="https://api.open-meteo.com/v1/forecast",
        alias="WEATHER_FORECAST_URL",
    )
    weather_geocode_url: str = Field(
        default="https://geocoding-api.open-meteo.com/v1/search",
        alias="WEATHER_GEOCODE_URL",
    )
    weather_cache_ttl: int = Field(default=1800, alias="WEATHER_CACHE_TTL")

    # ---------- Тарифы ----------
    pro_price_rub: int = Field(default=499, alias="PRO_PRICE_RUB")
    pro_duration_days: int = Field(default=30, alias="PRO_DURATION_DAYS")
    first_purchase_bonus_days: int = Field(default=14, alias="FIRST_PURCHASE_BONUS_DAYS")

    # PRO на 180 дней
    pro_6m_price_rub: int = Field(default=2500, alias="PRO_6M_PRICE_RUB")
    pro_6m_duration_days: int = Field(default=180, alias="PRO_6M_DURATION_DAYS")
    first_purchase_bonus_6m_days: int = Field(
        default=30, alias="FIRST_PURCHASE_BONUS_6M_DAYS"
    )

    # ---------- Лимиты FREE ----------
    free_ai_requests_per_day: int = Field(default=2, alias="FREE_AI_REQUESTS_PER_DAY")
    free_forecasts_per_day: int = Field(default=1, alias="FREE_FORECASTS_PER_DAY")
    free_photo_analyses_per_day: int = Field(
        default=1, alias="FREE_PHOTO_ANALYSES_PER_DAY"
    )

    # ---------- Лимиты PRO ----------
    pro_ai_requests_per_day: int = Field(default=30, alias="PRO_AI_REQUESTS_PER_DAY")
    pro_forecasts_per_day: int = Field(default=10, alias="PRO_FORECASTS_PER_DAY")
    pro_photo_analyses_per_day: int = Field(
        default=10, alias="PRO_PHOTO_ANALYSES_PER_DAY"
    )

    # ---------- Telegram Stars ----------
    stars_price_pro: int = Field(default=250, alias="STARS_PRICE_PRO")

    # ---------- ЮKassa ----------
    yookassa_shop_id: str = Field(default="", alias="YOOKASSA_SHOP_ID")
    yookassa_secret_key: str = Field(default="", alias="YOOKASSA_SECRET_KEY")
    yookassa_return_url: str = Field(
        default="https://example.ru/payment/success", alias="YOOKASSA_RETURN_URL"
    )
    yookassa_webhook_path: str = Field(
        default="/payments/yookassa/webhook", alias="YOOKASSA_WEBHOOK_PATH"
    )
    yookassa_webhook_secret: str = Field(
        default="", alias="YOOKASSA_WEBHOOK_SECRET"
    )

    # ---------- FastAPI ----------
    webhook_host: str = Field(default="0.0.0.0", alias="WEBHOOK_HOST")
    webhook_port: int = Field(default=8080, alias="WEBHOOK_PORT")

    # ---------- Прочее ----------
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # ---------- Вычисляемые ----------
    @computed_field  # type: ignore[misc]
    @property
    def database_url(self) -> str:
        if self.db_url:
            return self.db_url
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @computed_field  # type: ignore[misc]
    @property
    def admin_ids(self) -> list[int]:
        if not self.admin_telegram_ids.strip():
            return []
        return [
            int(x.strip())
            for x in self.admin_telegram_ids.split(",")
            if x.strip().lstrip("-").isdigit()
        ]

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v = v.upper()
        if v not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v


settings = Settings()  # type: ignore[call-arg]