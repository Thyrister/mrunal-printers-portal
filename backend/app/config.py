import json
import secrets
import warnings
from typing import List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings

_PLACEHOLDER_SECRETS = {"", "changeme_generate_with_openssl_rand_hex_32", "local_dev_secret_key_change_in_production"}
DEFAULT_ADMIN_PASSWORD = "changeme_admin_password"


class Settings(BaseSettings):
    # "production" turns off /docs and refuses to start without a real SECRET_KEY.
    ENVIRONMENT: str = "development"

    # Database. Each worker process gets its own pool, so keep
    # workers x (DB_POOL_SIZE + DB_MAX_OVERFLOW) below Postgres max_connections.
    DATABASE_URL: str = "postgresql+asyncpg://mrunal_user:changeme@db:5432/mrunal_printers"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    # Auth
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Admin
    FIRST_ADMIN_EMAIL: str = "admin@mrunalprinters.com"
    FIRST_ADMIN_PASSWORD: str = DEFAULT_ADMIN_PASSWORD

    # CORS
    BACKEND_CORS_ORIGINS: str = '["http://localhost:5173","http://localhost:3000"]'

    # Shared store for login rate limits, e.g. redis://redis:6379/0. The default
    # keeps counts per worker process.
    RATE_LIMIT_STORAGE_URI: str = "memory://"

    # Logging: "text" for local use, "json" for log collectors.
    LOG_FORMAT: str = "text"
    LOG_LEVEL: str = "INFO"

    # Attachment storage. Only "local" (UPLOAD_DIR on disk or a mounted volume)
    # is built in; app/services/storage.py is the place to add object storage.
    STORAGE_BACKEND: str = "local"
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 5

    # How often the overdue-order check runs, in minutes.
    OVERDUE_CHECK_INTERVAL_MINUTES: int = 60

    # How often the notification service wakes to see which scheduled
    # notifications are due (day-end reminders, ...), in minutes.
    NOTIFIER_INTERVAL_MINUTES: int = 5
    # When the working day ends if no closing time is set under Settings, HH:MM
    # in BUSINESS_TIMEZONE. Operators are asked for their day-end inputs then.
    DEFAULT_DAY_END_TIME: str = "19:00"

    # Time zone the business keeps its days in. Work reports cut days, weeks,
    # months and quarters at midnight here.
    BUSINESS_TIMEZONE: str = "Asia/Kolkata"

    # Google Form order intake. URL of the Apps Script web app deployed from
    # google-forms-bridge/Code.gs, and the shared token it checks. Leave the
    # URL empty to turn the Google Form lookup off.
    GOOGLE_FORMS_SCRIPT_URL: str = ""
    GOOGLE_FORMS_SCRIPT_TOKEN: str = ""

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @model_validator(mode="after")
    def _require_secret_key(self) -> "Settings":
        if self.SECRET_KEY in _PLACEHOLDER_SECRETS:
            if self.is_production:
                raise ValueError("SECRET_KEY must be set in production (run: openssl rand -hex 32).")
            warnings.warn(
                "SECRET_KEY is not set; a random key was generated, so logins end on restart.",
                stacklevel=2,
            )
            self.SECRET_KEY = secrets.token_hex(32)
        return self

    @field_validator("BUSINESS_TIMEZONE")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"BUSINESS_TIMEZONE {value!r} is not a known time zone") from exc
        return value

    @property
    def business_tz(self) -> ZoneInfo:
        return ZoneInfo(self.BUSINESS_TIMEZONE)

    @property
    def cors_origins(self) -> List[str]:
        return json.loads(self.BACKEND_CORS_ORIGINS)

    class Config:
        env_file = ".env"
        case_sensitive = True
        # Deployed .env files may still carry retired keys such as FLOW_PROTOTYPE_ENABLED.
        extra = "ignore"


settings = Settings()
