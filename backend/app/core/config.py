from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PulsePrice — Аналитический терминал цен и мониторинга маркетплейсов"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "super-secret-jwt-key-change-in-production-9f8d7a6b5c4e3f2a1b0c"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    POSTGRES_USER: str = "pulseprice"
    POSTGRES_PASSWORD: str = "pulseprice_secret"
    POSTGRES_DB: str = "pulseprice_db"
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str = "postgresql+asyncpg://pulseprice:pulseprice_secret@postgres:5432/pulseprice_db"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://pulseprice:pulseprice_secret@postgres:5432/pulseprice_db"

    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/2"

    SCRAPER_RATE_LIMIT_PER_MIN: int = 30
    SCRAPER_MIN_JITTER_MS: int = 350
    SCRAPER_MAX_JITTER_MS: int = 1400
    SCRAPER_MAX_RETRIES: int = 3
    SCRAPER_FALLBACK_ON_BLOCK: bool = True
    SCRAPER_PROXY_URL: str = ""

    # LLM Provider (No VPN required in RU/BY: gigachat, yandexgpt, openrouter, deepseek, mistral, or local_nlp)
    LLM_PROVIDER: str = "local_nlp"
    GIGACHAT_AUTH_KEY: str = ""
    YANDEX_API_KEY: str = ""
    YANDEX_FOLDER_ID: str = ""
    LLM_API_KEY: str = ""
    LLM_API_BASE_URL: str = "https://api.mistral.ai/v1"
    LLM_MODEL: str = "mistral-small-latest"

    PAYMENT_WEBHOOK_SECRET: str = "whsec_pulseprice_emulator_hmac_secret_2026"
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    # SMTP Email Settings for real email verification
    SMTP_HOST: str = ""
    SMTP_PORT: int = 465
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "PulsePrice"
    SMTP_USE_TLS: bool = True

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = "PulsePriceTrackerBot"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
