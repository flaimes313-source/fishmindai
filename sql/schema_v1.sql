-- ============================================================
-- FishMind AI — Schema v1
-- PostgreSQL. Выполнять при необходимости ручной инициализации.
-- ============================================================

-- ENUM-типы
CREATE TYPE consent_type_enum AS ENUM ('personal_data', 'marketing');
CREATE TYPE consent_status_enum AS ENUM ('accepted', 'rejected', 'revoked');
CREATE TYPE plan_enum AS ENUM ('free', 'pro', 'premium');
CREATE TYPE subscription_status_enum AS ENUM ('active', 'expired', 'cancelled', 'pending');
CREATE TYPE payment_provider_enum AS ENUM ('yookassa', 'telegram_stars');
CREATE TYPE payment_status_enum AS ENUM ('pending', 'succeeded', 'canceled', 'refunded');

-- Пользователи
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(64),
    first_name VARCHAR(128),
    last_name VARCHAR(128),
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX ix_users_telegram_id ON users(telegram_id);

-- Профили
CREATE TABLE user_profiles (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    region VARCHAR(128),
    favorite_fish TEXT,
    preferred_methods TEXT,
    experience_level VARCHAR(32),
    notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Согласия
CREATE TABLE user_consents (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT NOT NULL,
    user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    consent_type consent_type_enum NOT NULL DEFAULT 'personal_data',
    status consent_status_enum NOT NULL,
    consent_version VARCHAR(16) NOT NULL,
    policy_version VARCHAR(16) NOT NULL,
    consent_url VARCHAR(512),
    policy_url VARCHAR(512),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ
);
CREATE INDEX ix_user_consents_telegram_id ON user_consents(telegram_id);

-- Подписки
CREATE TABLE subscriptions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan plan_enum NOT NULL DEFAULT 'free',
    status subscription_status_enum NOT NULL DEFAULT 'active',
    expires_at TIMESTAMPTZ,
    first_purchase_bonus_used BOOLEAN NOT NULL DEFAULT FALSE,
    auto_renew BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Платежи
CREATE TABLE payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider payment_provider_enum NOT NULL,
    external_id VARCHAR(128) UNIQUE,
    amount NUMERIC(10,2) NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'RUB',
    status payment_status_enum NOT NULL DEFAULT 'pending',
    description TEXT,
    paid_at TIMESTAMPTZ,
    raw_payload TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- AI usage
CREATE TABLE ai_usage (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind VARCHAR(32) NOT NULL,
    scenario VARCHAR(64),
    tokens_in INTEGER,
    tokens_out INTEGER,
    success BOOLEAN NOT NULL DEFAULT TRUE,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- AI диалоги
CREATE TABLE ai_conversations (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(256),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ai_messages (
    id BIGSERIAL PRIMARY KEY,
    conversation_id BIGINT NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    file_id VARCHAR(256),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Дневник
CREATE TABLE fishing_sessions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    trip_date TIMESTAMPTZ NOT NULL,
    waterbody_name VARCHAR(256) NOT NULL,
    location_details TEXT,
    method VARCHAR(64),
    tackle_description TEXT,
    bait_used VARCHAR(256),
    weather_conditions TEXT,
    notes TEXT,
    photo_file_ids TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE catches (
    id BIGSERIAL PRIMARY KEY,
    session_id BIGINT NOT NULL REFERENCES fishing_sessions(id) ON DELETE CASCADE,
    fish_species VARCHAR(128) NOT NULL,
    weight_grams INTEGER,
    length_cm INTEGER,
    quantity INTEGER NOT NULL DEFAULT 1,
    released BOOLEAN NOT NULL DEFAULT FALSE,
    photo_file_id VARCHAR(256),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Справочник рыб
CREATE TABLE fish_species (
    id BIGSERIAL PRIMARY KEY,
    name_ru VARCHAR(128) UNIQUE NOT NULL,
    name_latin VARCHAR(128),
    description TEXT,
    habitat TEXT
);

-- Реклама
CREATE TABLE advertisers (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(256) NOT NULL,
    website_url VARCHAR(512),
    logo_url VARCHAR(512),
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ad_campaigns (
    id BIGSERIAL PRIMARY KEY,
    advertiser_id BIGINT NOT NULL REFERENCES advertisers(id) ON DELETE CASCADE,
    title VARCHAR(256) NOT NULL,
    ad_url VARCHAR(512) NOT NULL,
    categories TEXT,
    priority INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ad_clicks (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES ad_campaigns(id) ON DELETE CASCADE,
    user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Промпты и настройки
CREATE TABLE prompt_templates (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(64) UNIQUE NOT NULL,
    version VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE settings (
    id BIGSERIAL PRIMARY KEY,
    key VARCHAR(128) UNIQUE NOT NULL,
    value TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);